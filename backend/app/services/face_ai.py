from io import BytesIO
import math
import struct
from hashlib import sha256

from PIL import Image
from cryptography.exceptions import InvalidTag
from sqlalchemy import exists, func, select

from ..config import settings
from ..database import begin_write
from ..errors import ApiError
from ..face_crypto import MAGIC
from ..models import Account, Class, FaceApproval, FaceImage, FaceProfile, FaceRegistrationFailure, FaceReview, Student
from . import face_review
from ..face_access import check_actor
from ..schemas.face_ai import FaceResult, FrameResult, RegistrationFailureView, RegistrationView
from ..security import MAX_FRAME_BYTES
from .ai_runtime import ProcessingError, failure_from_engine
from .face_images import MAX_IMAGE_PIXELS, list_images, read_registration_photo
from .management import registration_status, require_entity


def profile_for(db, student_id):
    return db.scalar(select(FaceProfile).where(FaceProfile.student_id == student_id))


def enrollment_view(db, student_id, image_count=None):
    if image_count is None:
        image_count = len(list_images(db, student_id))
    profile = profile_for(db, student_id)
    failure = db.get(FaceRegistrationFailure, student_id)
    review = face_review.view(db, student_id)
    registered = review["active"]
    result = RegistrationView(status=registration_status(image_count, registered, failure is not None),
                              image_count=image_count, review=review)
    if not registered and review["status"] in {"pending_review", "rejected"}:
        result.status = review["status"]
    if result.status == "registered":
        result.model_version = db.get(FaceApproval, student_id).model_version
    if failure:
        error = ProcessingError(failure.code, failure.image_index)
        result.failure = RegistrationFailureView(code=failure.code, message=error.detail,
                                                 image_index=failure.image_index)
    return result


def vector_is_valid(vector, size):
    return (len(vector) == size and all(math.isfinite(item) for item in vector)
            and math.isclose(sum(item * item for item in vector), 1.0, abs_tol=0.001))


def unpack_vector(cipher, encrypted, student_id, model_version, size):
    try:
        packed = cipher.decrypt_embedding(encrypted, student_id, model_version)
        vector = list(struct.unpack(f"<{size}f", packed))
    except (InvalidTag, ValueError, struct.error):
        return None
    return vector if vector_is_valid(vector, size) else None


def pack_enrollment(result, engine):
    try:
        vector = result["embedding"]
        if result["model_version"] != engine.model_version or not vector_is_valid(vector, engine.embedding_size):
            raise ValueError
        return struct.pack(f"<{engine.embedding_size}f", *vector)
    except (TypeError, ValueError, KeyError, OverflowError, struct.error):
        raise ProcessingError("INFERENCE_FAILED") from None


def photo_snapshot(images):
    return tuple((image.id, image.storage_name, image.consent_at) for image in images)


def require_unchanged_photos(db, student_id, snapshot):
    begin_write(db)
    if photo_snapshot(list_images(db, student_id)) != snapshot:
        raise ApiError(409, "registration_changed", "Bộ ảnh đã thay đổi. Hãy mở lại hồ sơ và xử lý lại.")


def record_failure(db, student_id, error):
    failure = db.get(FaceRegistrationFailure, student_id) or FaceRegistrationFailure(student_id=student_id)
    failure.code = error.code
    failure.image_index = error.image_index
    db.add(failure)
    db.commit()


def engine_image(content, mime_type, index):
    if mime_type in {"image/jpeg", "image/png"}:
        return {"data": content, "mime_type": mime_type}
    if mime_type != "image/webp":
        raise ProcessingError("UNSUPPORTED_IMAGE", index)
    try:
        with Image.open(BytesIO(content), formats=("WEBP",)) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ProcessingError("IMAGE_TOO_LARGE", index)
            if image.n_frames != 1:
                raise ProcessingError("UNSUPPORTED_IMAGE", index)
            output = BytesIO()
            with image.convert("RGB") as rgb:
                rgb.save(output, format="JPEG", quality=92)
            converted = output.getvalue()
    except Image.DecompressionBombError:
        raise ProcessingError("IMAGE_TOO_LARGE", index) from None
    except (OSError, ValueError):
        raise ProcessingError("INVALID_IMAGE", index) from None
    if len(converted) > MAX_FRAME_BYTES:
        raise ProcessingError("IMAGE_TOO_LARGE", index)
    return {"data": converted, "mime_type": "image/jpeg"}


def register(db, student_id, cipher, runtime, *, reprocess, actor=None, deadline=None):
    # Serialize enrollment jobs in the local worker without locking SQLite for inference.
    if not runtime.enrollment_lock.acquire(blocking=False):
        raise ApiError(429, "enrollment_busy", "AI đang xử lý một hồ sơ khác. Hãy thử lại sau.")
    try:
        engine = runtime.get()
        begin_write(db)
        if actor:
            check_actor(db, actor, student_id)
        images = list_images(db, student_id)
        count = len(images)
        if not 1 <= count <= 5:
            raise ProcessingError("INVALID_IMAGE_COUNT")
        if any(image.consent_at is None for image in images):
            raise ApiError(422, "consent_required", "Chỉ xử lý những ảnh đã được đồng ý sử dụng.")
        profile = profile_for(db, student_id)
        if (not reprocess and profile and profile.model_version == engine.model_version
                and not db.get(FaceRegistrationFailure, student_id)
                and unpack_vector(cipher, profile.embedding, student_id, profile.model_version, engine.embedding_size)):
            return enrollment_view(db, student_id, count)

        snapshot = photo_snapshot(images)
        inputs = []
        for index, image in enumerate(images):
            try:
                inputs.append((read_registration_photo(image, cipher), image.mime_type))
            except (ApiError, OSError):
                error = ProcessingError("INVALID_IMAGE", index)
                record_failure(db, student_id, error)
                raise error from None
        db.commit()

        try:
            ready = [engine_image(data, mime_type, index) for index, (data, mime_type) in enumerate(inputs)]
            try:
                result = engine.register_profile(ready)
            except Exception as exc:
                raise failure_from_engine(exc, count) from None
            packed = pack_enrollment(result, engine)
            encrypted = cipher.encrypt_embedding(packed, student_id, engine.model_version)
            if unpack_vector(cipher, encrypted, student_id, engine.model_version, engine.embedding_size) is None:
                raise ProcessingError("INFERENCE_FAILED")
        except ProcessingError as error:
            if error.code != "MODEL_UNAVAILABLE":
                require_unchanged_photos(db, student_id, snapshot)
                if actor:
                    check_actor(db, actor, student_id)
                if deadline is not None:
                    from time import monotonic
                    if monotonic() > deadline:
                        raise ApiError(504, "enrollment_timeout", "Candidate không được lưu do vượt thời gian.") from None
                record_failure(db, student_id, error)
            raise

        require_unchanged_photos(db, student_id, snapshot)
        if deadline is not None:
            from time import monotonic
            if monotonic() > deadline:
                raise ApiError(504, "enrollment_timeout", "AI xử lý quá lâu; candidate không được lưu.")
        if actor:
            check_actor(db, actor, student_id)
        review = db.get(FaceReview, student_id)
        if not review or not review.consent_at or not review.photo_expires_at or review.photo_expires_at <= face_review.now():
            raise ApiError(422, "consent_required", "Ảnh/đồng ý đã hết hạn. Cần đăng ký lại.")
        profile = profile_for(db, student_id) or FaceProfile(student_id=student_id)
        profile.embedding = encrypted
        profile.model_version = engine.model_version
        db.add(profile)
        face_review.pending(db, student_id, actor, cipher, encrypted, engine)
        failure = db.get(FaceRegistrationFailure, student_id)
        if failure:
            db.delete(failure)
        db.commit()
        return enrollment_view(db, student_id, count)
    finally:
        runtime.enrollment_lock.release()


def candidate_rows(db, class_id, model_version):
    return db.execute(select(Student.id, Student.student_code, Student.full_name, FaceApproval.embedding)
                      .join(FaceApproval, FaceApproval.student_id == Student.id)
                      .join(FaceReview, FaceReview.student_id == Student.id).where(
        Student.class_id == class_id,
        Student.is_deleted.is_(False),
        FaceApproval.model_version == model_version,
        FaceApproval.expires_at > face_review.now(),
        FaceReview.consent_at.is_not(None),
        FaceReview.status.not_in(["deletion_requested", "withdrawn"]),
        ~exists().where(Account.student_id == Student.id, Account.status != "active"),
    )).all()


def safe_result(result, engine, identities, threshold, frame_id=1):
    try:
        width, height = result["image_width"], result["image_height"]
        if (type(result["frame_id"]) is not int or result["frame_id"] != frame_id or result["model_version"] != engine.model_version
                or type(width) is not int or type(height) is not int
                or min(width, height) < 1 or width * height > MAX_IMAGE_PIXELS):
            raise ValueError
        faces = []
        raw_signals = []
        raw_patches = []
        for face in result["faces"]:
            box = face["bbox"]
            x, y, w, h = (box[name] for name in ("x", "y", "width", "height"))
            if (any(type(value) is not int for value in (x, y, w, h)) or min(x, y) < 0
                    or min(w, h) < 1 or x + w > width or y + h > height):
                raise ValueError
            similarity = face["similarity"]
            if similarity is not None and (type(similarity) not in (int, float) or not -1 <= similarity <= 1):
                raise ValueError
            student_id = face["student_id"]
            identity = identities.get(student_id) if type(student_id) is int else None
            match = (face["status"] == "matched" and identity and similarity is not None
                     and similarity >= threshold)
            faces.append(FaceResult(
                bounding_box=box, student_id=identity.id if match else None,
                student_code=identity.student_code if match else None,
                full_name=identity.full_name if match else None,
                similarity=similarity if match or face["status"] == "unknown" else None,
                status="matched" if match else "unknown",
            ))
            raw_signals.append(face.get("liveness_signals"))
            raw_patches.append(face.get("_liveness_patch"))
        frame_res = FrameResult(
            frame_id=frame_id,
            image_width=width,
            image_height=height,
            model_version=engine.model_version,
            liveness_model_version=result.get("liveness_model_version"),
            liveness_latency_ms=result.get("liveness_latency_ms"),
            total_latency_ms=result.get("total_latency_ms"),
            faces=faces,
        )
        frame_res._liveness_signals = raw_signals
        frame_res._liveness_patches = raw_patches
        return frame_res
    except (TypeError, KeyError, ValueError, AttributeError):
        raise ProcessingError("INFERENCE_FAILED") from None


def recognize(db, class_id, data, cipher, runtime, *, frame_id=1, roster=None, include_liveness=False, passive_liveness=True):
    require_entity(db, Class, class_id)
    try:
        threshold = float(settings.face_threshold)
        if not -1 <= threshold <= 1:
            raise ValueError
    except ValueError:
        raise ApiError(503, "ai_threshold_invalid", "Ngưỡng AI phải nằm trong khoảng từ -1 đến 1.") from None
    engine = runtime.get()
    candidates, fingerprints = [], {}
    for row in candidate_rows(db, class_id, engine.model_version):
        if roster is not None and row.id not in roster:
            continue
        vector = unpack_vector(cipher, row.embedding, row.id, engine.model_version, engine.embedding_size)
        if vector is not None:
            fingerprints[row.id] = row.embedding
            candidates.append({"student_id": row.id, "model_version": engine.model_version, "embedding": vector})
    db.commit()
    try:
        result = engine.recognize_frame(
            {"frame_id": frame_id, "mime_type": "image/jpeg", "data": data},
            candidates,
            threshold=threshold,
            include_liveness=include_liveness,
            passive_liveness=passive_liveness,
        )
    except Exception as exc:
        raise failure_from_engine(exc) from None
    # Re-check identities after inference in case a student moved class or revoked registration.
    identities = {row.id: row for row in candidate_rows(db, class_id, engine.model_version)
                  if fingerprints.get(row.id) == row.embedding}
    safe = safe_result(result, engine, identities, threshold, frame_id)
    safe._approval_fingerprints = {row.id: sha256(row.embedding).digest() for row in identities.values()}
    safe._class_id = class_id
    return safe


def verify_frame_registrations(db, result):
    """Check the exact approved snapshots again under the delivery/write gate."""
    if result._approval_fingerprints is None:
        raise ProcessingError('INFERENCE_FAILED')
    current = {row.id: sha256(row.embedding).digest()
               for row in candidate_rows(db, result._class_id, result.model_version)}
    for face in result.faces:
        if face.status == 'matched' and (face.student_id not in current or
                current[face.student_id] != result._approval_fingerprints.get(face.student_id)):
            raise ApiError(409, 'registration_changed', 'Hồ sơ khuôn mặt đã thay đổi; bỏ qua frame và thử lại.')


def validate_photo_update(db, student_id, photos, cipher, runtime, actor, *, image_id=None):
    """Validate all proposed images without persisting an embedding or holding SQLite."""
    check_actor(db, actor, student_id)
    images = list_images(db, student_id)
    snapshot = photo_snapshot(images)
    if image_id is not None and not any(image.id == image_id for image in images):
        raise ApiError(404, 'image_not_found', 'Không tìm thấy ảnh đăng ký.')
    proposed = [(read_registration_photo(image, cipher), image.mime_type) for image in images
                if image.id != image_id]
    proposed += [(photo.content, photo.mime_type) for photo in photos]
    if not photos or not 1 <= len(proposed) <= 5:
        raise ProcessingError('INVALID_IMAGE_COUNT')
    db.rollback()
    if not runtime.enrollment_lock.acquire(blocking=False):
        raise ApiError(429, 'enrollment_busy', 'AI đang kiểm tra hồ sơ khác. Hãy thử lại.')
    try:
        engine = runtime.get()
        ready = [engine_image(data, mime, i) for i, (data, mime) in enumerate(proposed)]
        try:
            result = engine.register_profile(ready)
        except Exception as exc:
            raise failure_from_engine(exc, len(ready)) from None
        pack_enrollment(result, engine)
    finally:
        runtime.enrollment_lock.release()
    return snapshot
