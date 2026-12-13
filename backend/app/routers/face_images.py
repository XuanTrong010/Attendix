import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from python_multipart.exceptions import FormParserError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ..errors import ApiError
from ..face_crypto import FaceCipher
from ..face_access import FaceActor
from ..security import Authenticated, require_admin, COOKIE_NAME
from ..account_guard import account_gate
from ..schemas.management import Collection, FaceImageView
from ..services import face_images as service
from ..services.face_review import POLICY_VERSION
from .management import Db, PositiveId


logger = logging.getLogger(__name__)
CACHE_HEADERS = {"Cache-Control": "private, no-store"}
REQUEST_TOO_LARGE = "Registration photo request exceeded its byte limit"
PHOTO_VALIDATION_TIMEOUT_SECONDS = 45


class MemoryPhotoParser(MultiPartParser):
    # The request cap prevents this parser from rolling a plaintext image to disk.
    spool_max_size = 5 * service.MAX_IMAGE_BYTES + 64 * 1024


def require_cipher(request: Request) -> FaceCipher:
    cipher = request.app.state.face_cipher
    if cipher is None:
        raise ApiError(503, "face_data_unconfigured",
                       "Chưa có khóa mã hóa FACE_DATA_KEY. Quản trị viên cần chạy "
                       "python -m backend.app.setup_security --face-key trên máy chủ, rồi khởi động lại backend.")
    return cipher


def limit_image_writes(request: Request):
    if request.method in {"POST", "PUT", "DELETE"}:
        request.app.state.admin_security.limit("face_writes", 20)


Cipher = Annotated[FaceCipher, Depends(require_cipher)]


router = APIRouter(
    prefix="/students/{student_id}/face-images",
    tags=["face images"],
    dependencies=[Depends(limit_image_writes)],
)
admin_router = APIRouter(prefix='/admin/students/{student_id}/face-images', tags=['admin face images'],
                         dependencies=[Depends(require_admin), Depends(limit_image_writes)])


def read_photos(files: list[UploadFile]):
    photos = []
    for index, file in enumerate(files, start=1):
        content = file.file.read(service.MAX_IMAGE_BYTES + 1)
        photos.append(service.validate_photo(content, index))
    return photos


async def parse_photos(request: Request, max_files: int):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise ApiError(415, "unsupported_form", "Tải ảnh bằng multipart/form-data.")
    limit = max_files * service.MAX_IMAGE_BYTES + 64 * 1024
    length = request.headers.get("content-length")
    if length and length.isdecimal() and (len(length) > 10 or int(length) > limit):
        raise ApiError(413, "upload_too_large", "Yêu cầu tải ảnh vượt quá dung lượng cho phép.")

    async def bounded_stream():
        received = 0
        async for chunk in request.stream():
            received += len(chunk)
            if received > limit:
                raise MultiPartException(REQUEST_TOO_LARGE)
            yield chunk

    parser = MemoryPhotoParser(request.headers, bounded_stream(), max_files=max_files,
                               max_fields=2, max_part_size=1024)
    try:
        async with request.app.state.photo_slots:
            form = await parser.parse()
            try:
                if form.getlist("consent") != ["true"]:
                    raise ApiError(422, "consent_required", "Cần xác nhận người được chụp đã đồng ý.")
                if form.getlist("policy_version") != [POLICY_VERSION]:
                    raise ApiError(422, "policy_changed", "Cần đọc và đồng ý chính sách hiện hành. Hãy tải lại biểu mẫu.")
                files = form.getlist("files")
                if not files or any(not isinstance(file, UploadFile) for file in files):
                    raise ApiError(422, "images_required", "Hãy chọn ảnh để tải lên.")
                if len(form.multi_items()) != len(files) + 2:
                    raise ApiError(422, "invalid_form", "Biểu mẫu tải ảnh có trường không hợp lệ.")
                return await run_in_threadpool(read_photos, files)
            finally:
                await form.close()
    except MultiPartException as exc:
        if exc.message == REQUEST_TOO_LARGE:
            raise ApiError(413, "upload_too_large", "Yêu cầu tải ảnh vượt quá dung lượng cho phép.") from None
        raise ApiError(422, "invalid_form", f"Biểu mẫu ảnh không hợp lệ. Tối đa {max_files} ảnh mỗi lần.") from None
    except FormParserError:
        raise ApiError(422, "invalid_form", "Không đọc được biểu mẫu tải ảnh.") from None


async def batch(request: Request):
    return await parse_photos(request, max_files=5)


async def single(request: Request):
    return (await parse_photos(request, max_files=1))[0]


def upload_body(max_files: int):
    return {"requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {
            "type": "object", "required": ["consent", "policy_version", "files"],
            "properties": {
                "consent": {"type": "string", "example": "true"},
                "policy_version": {"type": "string", "enum": [POLICY_VERSION]},
                "files": {"type": "array", "minItems": 1, "maxItems": max_files,
                          "items": {"type": "string", "format": "binary"}},
            },
        },
    }}}}


def collection(images):
    return Collection[FaceImageView](items=images, total=len(images))


@router.get("", response_model=Collection[FaceImageView])
def list_images(student_id: PositiveId, db: Db, response: Response):
    response.headers.update(CACHE_HEADERS)
    return collection(service.list_images(db, student_id))


async def validated_update(request, student_id, photos, cipher, actor, image_id=None):
    import anyio
    from time import monotonic
    from ..database import SessionLocal
    from ..services.face_ai import validate_photo_update
    deadline = monotonic() + PHOTO_VALIDATION_TIMEOUT_SECONDS
    security, token = request.app.state.admin_security, request.cookies.get(COOKIE_NAME)
    def require_live_session():
        if security.session(token) != actor:
            raise ApiError(401, 'authentication_required', 'Phiên đã bị thu hồi. Hãy đăng nhập lại.')
    def validation_job():
        with SessionLocal() as db:
            require_live_session()
            return validate_photo_update(db, student_id, photos, cipher,
                                         request.app.state.face_runtime, actor, image_id=image_id)
    try:
        with anyio.fail_after(PHOTO_VALIDATION_TIMEOUT_SECONDS):
            snapshot = await anyio.to_thread.run_sync(validation_job, abandon_on_cancel=True)
    except TimeoutError:
        raise ApiError(504, 'photo_validation_timeout', 'AI kiểm tra quá lâu; chưa lưu ảnh. Hãy thử lại.') from None
    def write_job():
        with SessionLocal() as db:
            with account_gate(actor.account_id):
                require_live_session()
                if image_id is None:
                    return collection(service.upload_images(db, student_id, photos, cipher, actor=actor,
                                                             expected_snapshot=snapshot, deadline=deadline))
                return FaceImageView.model_validate(service.change_image(db, student_id, image_id, photos[0], cipher, actor=actor,
                                                                         expected_snapshot=snapshot, deadline=deadline))
    # No abandoned thread can ever write after a validation timeout. Once the
    # short file/DB mutation starts, wait for its commit/compensation result.
    return await anyio.to_thread.run_sync(write_job)


@router.post("", response_model=Collection[FaceImageView], status_code=201, openapi_extra=upload_body(5))
async def upload_images(student_id: PositiveId, cipher: Cipher, photos: Annotated[list[service.Photo], Depends(batch)],
                        request: Request, response: Response, actor: FaceActor):
    response.headers.update(CACHE_HEADERS)
    try:
        return await validated_update(request, student_id, photos, cipher, actor)
    except MemoryError:
        logger.error("Out of memory while storing registration photos")
        raise ApiError(503, "server_busy", "Máy chủ đang bận xử lý ảnh. Hãy thử lại sau ít giây.") from None
    except OSError:
        logger.error("Could not store registration photos")
        raise ApiError(500, "photo_storage_error", "Không thể lưu ảnh. Hãy thử lại.") from None


@router.get("/{image_id}", response_class=Response, responses={
    200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}},
})
def view_image(student_id: PositiveId, image_id: PositiveId, db: Db, cipher: Cipher):
    try:
        content, mime_type = service.image_content(db, student_id, image_id, cipher)
    except OSError:
        logger.error("Could not read a registration photo")
        raise ApiError(500, "photo_storage_error", "Không thể đọc ảnh. Hãy thử lại.") from None
    return Response(content, media_type=mime_type, headers={
        **CACHE_HEADERS, "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-site",
    })


@router.put("/{image_id}", response_model=FaceImageView, openapi_extra=upload_body(1))
async def replace_image(student_id: PositiveId, image_id: PositiveId, cipher: Cipher, request: Request,
                        photo: Annotated[service.Photo, Depends(single)], response: Response, actor: FaceActor):
    response.headers.update(CACHE_HEADERS)
    try:
        return await validated_update(request, student_id, [photo], cipher, actor, image_id)
    except MemoryError:
        logger.error("Out of memory while replacing a registration photo")
        raise ApiError(503, "server_busy", "Máy chủ đang bận xử lý ảnh. Hãy thử lại sau ít giây.") from None
    except OSError:
        logger.error("Could not replace a registration photo")
        raise ApiError(500, "photo_storage_error", "Không thể thay ảnh. Hãy thử lại.") from None


@router.delete("/{image_id}", status_code=204)
def delete_image(student_id: PositiveId, image_id: PositiveId, db: Db, cipher: Cipher, actor: FaceActor):
    try:
        service.change_image(db, student_id, image_id, None, cipher, actor=actor)
    except OSError:
        service.audit_removal_failure(db, student_id, actor, 'delete_image_failed')
        logger.error("Could not delete a registration photo")
        raise ApiError(500, "photo_storage_error", "Không thể xóa ảnh. Hãy thử lại.") from None
    return Response(status_code=204, headers=CACHE_HEADERS)


@router.delete("", status_code=204)
def delete_registration(student_id: PositiveId, db: Db, actor: FaceActor):
    try:
        service.delete_registration(db, student_id, actor=actor)
    except OSError:
        service.audit_removal_failure(db, student_id, actor, 'delete_profile_failed')
        logger.error("Could not delete the face registration")
        raise ApiError(500, "photo_storage_error", "Không thể xóa hồ sơ đăng ký. Hãy thử lại.") from None
    return Response(status_code=204, headers=CACHE_HEADERS)


@admin_router.delete('/{image_id}', status_code=204)
def admin_delete_image(student_id: PositiveId, image_id: PositiveId, db: Db, cipher: Cipher, actor: Authenticated):
    return delete_image(student_id, image_id, db, cipher, actor)


@admin_router.delete('', status_code=204)
def admin_delete_registration(student_id: PositiveId, db: Db, actor: Authenticated):
    return delete_registration(student_id, db, actor)
