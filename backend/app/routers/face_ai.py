from hashlib import sha256
from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict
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
from ..services.liveness import liveness_store
from .face_images import Cipher
from .management import Db, PositiveId


class LivenessTestChallengeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["blink", "turn_left", "turn_right", "nod"] | None = None
    reset: bool = False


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
    if getattr(actor, "is_demo", False):
        from ..services.demo import is_demo_class
        if not is_demo_class(db, class_id):
            raise ApiError(403, "demo_account_restricted", "Tài khoản Admin Demo chỉ được kiểm thử trên lớp minh họa.")
    result = service.recognize(
        db,
        class_id,
        data,
        cipher,
        request.app.state.face_runtime,
        include_liveness=True,
        passive_liveness=True,
    )
    # Single static photo can evaluate Face Quality + Passive PAD ONLY — never claims Active Liveness passed!
    for idx, face in enumerate(result.faces):
        sig = result._liveness_signals[idx] if idx < len(result._liveness_signals) else None
        if sig:
            pad = sig.get("passive_pad") or {}
            qual = sig.get("quality") or {}
            verdict = pad.get("verdict", "inconclusive")
            if verdict == "model_unavailable":
                st = "INCONCLUSIVE"
                guidance = "Mô hình chống giả mạo chưa sẵn sàng — cần xác minh trực tiếp."
            elif verdict == "suspected_spoof":
                st = "SUSPECTED_SPOOF"
                guidance = "Nghi ngờ giả mạo khuôn mặt — cần xác minh trực tiếp."
            elif not qual.get("passed", True):
                st = "INCONCLUSIVE"
                guidance = qual.get("guidance") or "Chất lượng ảnh chưa đạt."
            elif verdict == "pass":
                st = "INCONCLUSIVE"
                guidance = "Passive PAD đạt trên ảnh đơn; ảnh tĩnh KHÔNG vượt qua Active Liveness và không thể tự động điểm danh."
            else:
                st = "INCONCLUSIVE"
                guidance = "Chưa đủ bằng chứng người thật trên một ảnh đơn."
            face.liveness = {
                "status": st,
                "passive_only": True,
                "active_liveness_verified": False,
                "passive_verdict": verdict,
                "neural_ready": pad.get("neural_ready", False),
                "real_prob": pad.get("real_prob"),
                "spoof_prob": pad.get("spoof_prob"),
                "guidance": guidance,
                "quality": qual,
                "pose": sig.get("pose"),
                "reason_codes": pad.get("reason_codes", []),
                "cues": pad.get("cues", {}),
                "model_version": sig.get("model_version"),
                "pad_model_version": pad.get("model_version"),
                "latency_ms": sig.get("latency_ms"),
            }

    def authorize(current):
        validate_actor(current, actor, ('admin',))
        service.verify_frame_registrations(current, result)
    return GuardedJSONResponse(result, actor, authorize, biometric=True)


@router.post("/liveness/test-challenge", dependencies=[Depends(require_admin)])
def create_test_challenge(body: LivenessTestChallengeInput, db: Db, actor: Authenticated):
    """Issue a live-camera Active Liveness test challenge (Admin-only, never writes attendance records)."""
    validate_actor(db, actor, ('admin',))
    synthetic_session_id = -(int(actor.account_id) + 100000)
    if body.reset:
        liveness_store.reset_session(synthetic_session_id)
    return liveness_store.issue_challenge(
        session_id=synthetic_session_id,
        generation=1,
        camera_source="local",
        action=body.action,
    )


@router.post("/liveness/test-frame", dependencies=[Depends(require_admin)])
def test_live_camera_frame(
    request: Request,
    data: Annotated[bytes, Depends(read_frame)],
    db: Db,
    actor: Authenticated,
    frame_id: Annotated[int, Query(gt=0, le=2**31 - 1)] = 1,
    reset: Annotated[bool, Query()] = False,
):
    """Evaluate a live camera frame for Quality + Blink + Head Pose + Active Challenge + Passive PAD (no attendance records)."""
    validate_actor(db, actor, ('admin',))
    synthetic_session_id = -(int(actor.account_id) + 100000)
    if reset:
        liveness_store.reset_session(synthetic_session_id)
    engine = request.app.state.face_runtime.get()
    raw = engine.recognize_frame(
        {"frame_id": frame_id, "mime_type": "image/jpeg", "data": data},
        [],
        threshold=0.363,
        include_liveness=True,
        passive_liveness=True,
    )
    faces_payload = []
    patches = []
    for f in raw["faces"]:
        faces_payload.append(
            {
                "bounding_box": f["bbox"],
                "student_id": None,
                "student_code": None,
                "full_name": None,
                "similarity": None,
                "status": "unknown",
                "_liveness_signals": f.get("liveness_signals"),
            }
        )
        patches.append(f.get("_liveness_patch"))

    enriched, _ = liveness_store.evaluate_frame(
        session_id=synthetic_session_id,
        generation=1,
        frame_id=frame_id,
        camera_source="local",
        faces_payload=faces_payload,
        patches=patches,
        frame_digest=sha256(data).digest()[:16],
    )
    return {
        "frame_id": frame_id,
        "image_width": raw["image_width"],
        "image_height": raw["image_height"],
        "model_version": raw["model_version"],
        "liveness_model_version": raw.get("liveness_model_version"),
        "liveness_latency_ms": raw.get("liveness_latency_ms"),
        "total_latency_ms": raw.get("total_latency_ms"),
        "faces": enriched,
    }
