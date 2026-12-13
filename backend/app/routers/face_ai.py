from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ..errors import ApiError
from ..face_access import FaceActor
from ..schemas.face_ai import FrameResult, RegistrationInput, RegistrationView
from ..security import MAX_FRAME_BYTES, MAX_FRAME_REQUEST_BYTES, require_admin, Authenticated, validate_actor
from ..response_guard import GuardedJSONResponse
from ..services import face_ai as service
from ..services.face_images import MAX_IMAGE_PIXELS
from .face_images import Cipher
from .management import Db, PositiveId


router = APIRouter(tags=["face AI"])
ENROLLMENT_TIMEOUT_SECONDS = 20


class MemoryFrameParser(MultiPartParser):
    spool_max_size = MAX_FRAME_REQUEST_BYTES


def limit_inference(request: Request):
    request.app.state.admin_security.limit("face_ai", 20)


def validate_frame(content: bytes, max_bytes: int, max_pixels: int):
    if not content:
        raise ApiError(422, "INVALID_IMAGE", "Frame JPEG trống.")
    if len(content) > max_bytes:
        raise ApiError(413, "IMAGE_TOO_LARGE", "Frame vượt giới hạn dung lượng.")
    try:
        with Image.open(BytesIO(content), formats=("JPEG",)) as frame:
            if frame.width * frame.height > max_pixels:
                raise ApiError(413, "IMAGE_TOO_LARGE", "Frame vượt giới hạn kích thước.")
            if getattr(frame, "n_frames", 1) != 1:
                raise ApiError(415, "UNSUPPORTED_IMAGE", "Hãy dùng tệp JPEG một khung.")
            frame.load()
    except UnidentifiedImageError:
        raise ApiError(415, "UNSUPPORTED_IMAGE", "Hãy chọn tệp JPEG hợp lệ.") from None
    except Image.DecompressionBombError:
        raise ApiError(413, "IMAGE_TOO_LARGE", "Frame vượt quá 25 megapixel.") from None
    except (OSError, ValueError, SyntaxError):
        raise ApiError(422, "INVALID_IMAGE", "Không đọc được frame JPEG.") from None


async def read_frame(request: Request, _cipher: Cipher, _limit: Annotated[None, Depends(limit_inference)]):
    return await receive_jpeg(request, MAX_FRAME_BYTES, MAX_IMAGE_PIXELS)


async def receive_jpeg(request: Request, max_bytes: int, max_pixels: int):
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "multipart/form-data":
        raise ApiError(415, "UNSUPPORTED_IMAGE", "Gửi trường frame qua multipart/form-data.")
    parser = MemoryFrameParser(request.headers, request.stream(), max_files=1, max_fields=0)
    async with request.app.state.photo_slots:
        try:
            form = await parser.parse()
        except MultiPartException:
            raise ApiError(422, "INVALID_IMAGE", "Chỉ gửi một tệp JPEG trong trường frame.") from None
        try:
            frame = form.get("frame")
            if not isinstance(frame, UploadFile):
                raise ApiError(422, "INVALID_IMAGE", "Thiếu tệp frame.")
            content = await frame.read(max_bytes + 1)
            await run_in_threadpool(validate_frame, content, max_bytes, max_pixels)
            return content
        finally:
            await form.close()


@router.get("/students/{student_id}/face-registration", response_model=RegistrationView)
def get_registration(student_id: PositiveId, db: Db, actor: FaceActor):
    return service.enrollment_view(db, student_id)


@router.post("/students/{student_id}/face-registration", response_model=RegistrationView,
             dependencies=[Depends(limit_inference)])
async def process_registration(student_id: PositiveId, body: RegistrationInput, request: Request, cipher: Cipher, actor: FaceActor):
    import anyio
    from time import monotonic
    from ..database import SessionLocal
    deadline = monotonic() + ENROLLMENT_TIMEOUT_SECONDS
    def job():
        with SessionLocal() as db:
            return service.register(db, student_id, cipher, request.app.state.face_runtime,
                                    reprocess=body.reprocess, actor=actor, deadline=deadline)
    try:
        with anyio.fail_after(ENROLLMENT_TIMEOUT_SECONDS):
            return await anyio.to_thread.run_sync(job, abandon_on_cancel=True)
    except TimeoutError:
        raise ApiError(504, "enrollment_timeout", "AI xử lý quá lâu; không lưu candidate. Hãy thử ảnh nhỏ và rõ hơn.") from None


@router.post("/classes/{class_id}/face-recognition/test", response_model=FrameResult, dependencies=[Depends(require_admin)], openapi_extra={
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["frame"], "properties": {"frame": {"type": "string", "format": "binary"}},
    }}}},
})
def test_frame(class_id: PositiveId, request: Request, data: Annotated[bytes, Depends(read_frame)], db: Db,
               cipher: Cipher, actor: Authenticated):
    validate_actor(db, actor, ('admin',))
    result = service.recognize(db, class_id, data, cipher, request.app.state.face_runtime)
    def authorize(current):
        validate_actor(current, actor, ('admin',))
        service.verify_frame_registrations(current, result)
    return GuardedJSONResponse(result, actor, authorize, biometric=True)
