from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import logging
from os import fsync
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from cryptography.exceptions import InvalidTag
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal, begin_write
from ..errors import ApiError
from ..face_crypto import MAGIC, OVERHEAD, FaceCipher
from ..models import FaceApproval, FaceImage, FaceProfile, FaceRegistrationFailure, FaceReview, Student
from . import face_review
from ..face_access import check_actor
from ..biometric_guard import biometric_write
from .management import require_entity


logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_NORMALIZED_SIDE = 1600
FORMATS = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"),
           "WEBP": ("image/webp", "webp")}
HEIF_BRANDS = frozenset({b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"})
STORAGE_NAME = re.compile(r"[0-9a-f]{32}\.(jpg|png|webp)")


def _is_heif_signature(content: bytes) -> bool:
    return len(content) >= 12 and content[4:8] == b"ftyp" and content[8:12].lower() in HEIF_BRANDS


@dataclass(frozen=True)
class Photo:
    content: bytes
    mime_type: str
    extension: str
    width: int
    height: int


def validate_photo(content: bytes, position: int) -> Photo:
    if not content:
        raise ApiError(422, "empty_image", f"Ảnh {position} là tệp rỗng.")
    if len(content) > MAX_IMAGE_BYTES:
        raise ApiError(413, "image_too_large", f"Ảnh {position} vượt quá 5 MiB.")
    if _is_heif_signature(content):
        raise ApiError(
            415,
            "unsupported_image",
            f"Ảnh {position} đang ở định dạng HEIC/HEIF từ iPhone chưa được hỗ trợ trực tiếp trên máy chủ. "
            "Hãy tải bằng Safari mới nhất hoặc chọn ảnh JPEG, PNG, WEBP.",
        )
    try:
        with Image.open(BytesIO(content), formats=tuple(FORMATS)) as image:
            image_format = image.format
            mime_type, extension = FORMATS[image_format]
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise ApiError(413, "image_too_large", f"Ảnh {position} vượt quá 25 megapixel.")
            if getattr(image, "n_frames", 1) != 1:
                raise ApiError(415, "unsupported_image", f"Ảnh {position} phải là ảnh tĩnh.")
            image.verify()
        with Image.open(BytesIO(content), formats=(image_format,)) as decoded:
            try:
                ImageOps.exif_transpose(decoded, in_place=True)
            except (OSError, ValueError, KeyError, TypeError):
                # Malformed mobile EXIF must not crash decoding; continue with decoded pixels.
                pass
            if max(decoded.size) > MAX_NORMALIZED_SIDE:
                decoded.thumbnail((MAX_NORMALIZED_SIDE, MAX_NORMALIZED_SIDE), Image.Resampling.LANCZOS)
            mode = "RGBA" if image_format != "JPEG" and decoded.has_transparency_data else "RGB"
            with decoded.convert(mode) as clean:
                clean.info.clear()
                output = BytesIO()
                if image_format == "PNG":
                    clean.save(output, format="PNG", optimize=True)
                elif image_format == "JPEG":
                    clean.save(output, format="JPEG", quality=90, optimize=True)
                    if output.tell() > MAX_IMAGE_BYTES:
                        output = BytesIO()
                        clean.save(output, format="JPEG", quality=85, optimize=True)
                else:
                    clean.save(output, format="WEBP", quality=90)
                width, height = clean.size
    except UnidentifiedImageError:
        raise ApiError(415, "unsupported_image", f"Ảnh {position} phải là JPEG, PNG hoặc WEBP hợp lệ.") from None
    except Image.DecompressionBombError:
        raise ApiError(413, "image_too_large", f"Ảnh {position} vượt quá 25 megapixel.") from None
    except MemoryError:
        raise ApiError(503, "server_busy", "Máy chủ tạm thiếu bộ nhớ khi xử lý ảnh độ phân giải lớn. Hãy thử lại.") from None
    except (OSError, SyntaxError, ValueError):
        raise ApiError(422, "invalid_image", f"Không đọc được ảnh {position}.") from None
    sanitized = output.getvalue()
    if len(sanitized) > MAX_IMAGE_BYTES:
        raise ApiError(413, "image_too_large", f"Ảnh {position} vượt quá 5 MiB sau khi chuẩn hóa.")
    return Photo(sanitized, mime_type, extension, width, height)


def image_path(storage_name: str) -> Path:
    if not STORAGE_NAME.fullmatch(storage_name):
        raise ApiError(500, "invalid_storage_name", "Thông tin lưu ảnh không hợp lệ.")
    root = settings.face_image_dir.resolve()
    path = root / storage_name
    if path.is_symlink() or path.resolve().parent != root:
        raise ApiError(500, "invalid_storage_name", "Thông tin lưu ảnh không hợp lệ.")
    return path


def remove_file(path: Path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not clean up a registration photo. Startup will retry.")


def read_file(path: Path) -> bytes:
    with path.open("rb") as stream:
        content = stream.read(MAX_IMAGE_BYTES + OVERHEAD + 1)
    if len(content) > MAX_IMAGE_BYTES + OVERHEAD:
        raise ValueError("Stored registration photo exceeds its size limit")
    return content


def needs_encryption(image: FaceImage, cipher: FaceCipher) -> bool:
    path = image_path(image.storage_name)
    try:
        content = read_file(path)
    except FileNotFoundError:
        recovery = path.with_suffix(path.suffix + ".deleting")
        if not recovery.exists():
            return False
        content = read_file(recovery)
    if not content.startswith(MAGIC):
        return True
    plaintext = cipher.decrypt_photo(content, image.student_id, image.storage_name)
    # Reconcile metadata if startup was interrupted after the atomic replacement.
    with Image.open(BytesIO(plaintext), formats=tuple(FORMATS)) as decoded:
        image.width, image.height = decoded.size
    image.size_bytes = len(plaintext)
    return False


def migrate_image(image: FaceImage, cipher: FaceCipher) -> None:
    path = image_path(image.storage_name)
    photo = validate_photo(read_file(path), 1)
    temporary = path.with_suffix(path.suffix + ".encrypting")
    with temporary.open("xb") as stream:
        stream.write(cipher.encrypt_photo(photo.content, image.student_id, image.storage_name))
        stream.flush()
        fsync(stream.fileno())
    temporary.replace(path)
    image.mime_type = photo.mime_type
    image.size_bytes = len(photo.content)
    image.width, image.height = photo.width, photo.height


def prepare_storage(cipher: FaceCipher | None) -> None:
    root = settings.face_image_dir
    root.mkdir(parents=True, exist_ok=True)
    # Use the same write lock as photo requests while reconciling interrupted changes.
    with SessionLocal() as db:
        begin_write(db)
        images = list(db.scalars(select(FaceImage)))
        referenced = {image.storage_name for image in images}
        if cipher is None and (images or db.scalar(select(FaceProfile.id).limit(1)) or any(root.iterdir())):
            raise RuntimeError("Configure FACE_DATA_KEY to unlock and encrypt the registration store.")
        if db.scalar(select(FaceApproval.student_id).limit(1)) and cipher is None:
            raise RuntimeError("Configure the existing FACE_DATA_KEY to unlock approved embeddings.")
        # Authenticate referenced photos before reconciling any interrupted file operations.
        # A wrong key must not delete files from a store it cannot decrypt.
        try:
            legacy = [image for image in images if needs_encryption(image, cipher)] if cipher else []
            if cipher:
                for profile in list(db.scalars(select(FaceProfile))) + list(db.scalars(select(FaceApproval))):
                    if isinstance(profile, FaceApproval) or profile.embedding.startswith(MAGIC):
                        cipher.decrypt_embedding(profile.embedding, profile.student_id, profile.model_version)
        except (ApiError, InvalidTag, OSError, ValueError):
            raise RuntimeError("Could not secure the photo store. Check FACE_DATA_KEY and photo integrity.") from None
        for path in root.iterdir():
            if path.name.endswith(".deleting"):
                name = path.name.removesuffix(".deleting")
                if STORAGE_NAME.fullmatch(name):
                    destination = image_path(name)
                    if name in referenced and not destination.exists():
                        path.replace(destination)
                    else:
                        remove_file(path)
            elif STORAGE_NAME.fullmatch(path.name) and path.name not in referenced:
                remove_file(path)
            elif path.name.endswith(".encrypting") and STORAGE_NAME.fullmatch(
                path.name.removesuffix(".encrypting")
            ):
                remove_file(path)
        if cipher:
            try:
                for image in legacy:
                    migrate_image(image, cipher)
            except (ApiError, InvalidTag, OSError, ValueError):
                raise RuntimeError("Could not secure the photo store. Check FACE_DATA_KEY and photo integrity.") from None
        remove_file(root / ".access-key")
        db.commit()


def list_images(db: Session, student_id: int):
    require_entity(db, Student, student_id)
    return list(db.scalars(select(FaceImage).where(FaceImage.student_id == student_id)
                           .order_by(FaceImage.created_at, FaceImage.id)))


def require_image(db: Session, student_id: int, image_id: int):
    image = db.scalar(select(FaceImage).where(
        FaceImage.id == image_id, FaceImage.student_id == student_id,
    ))
    if image is None:
        raise ApiError(404, "image_not_found", "Không tìm thấy ảnh đăng ký.")
    return image


def image_content(db: Session, student_id: int, image_id: int, cipher: FaceCipher):
    # Read the bounded file before releasing the lock so replacement cannot race the view.
    begin_write(db)
    image = require_image(db, student_id, image_id)
    return read_registration_photo(image, cipher), image.mime_type


def read_registration_photo(image: FaceImage, cipher: FaceCipher) -> bytes:
    try:
        stored = read_file(image_path(image.storage_name))
        content = cipher.decrypt_photo(stored, image.student_id, image.storage_name)
    except FileNotFoundError:
        raise ApiError(404, "image_file_missing", "Tệp ảnh không còn trong kho lưu trữ.") from None
    except (InvalidTag, ValueError):
        raise ApiError(500, "photo_integrity_error", "Không thể xác thực hoặc giải mã ảnh.") from None
    if not 0 < len(content) == image.size_bytes <= MAX_IMAGE_BYTES:
        raise ApiError(500, "photo_integrity_error", "Kích thước ảnh không khớp với hồ sơ.")
    return content


def write_photo(photo: Photo, student_id: int, cipher: FaceCipher, created: list[Path]):
    name = f"{uuid4().hex}.{photo.extension}"
    path = image_path(name)
    with path.open("xb") as stream:
        created.append(path)
        stream.write(cipher.encrypt_photo(photo.content, student_id, name))
        stream.flush()
        fsync(stream.fileno())
    return {
        "storage_name": name, "mime_type": photo.mime_type, "size_bytes": len(photo.content),
        "width": photo.width, "height": photo.height,
    }


def invalidate_embedding(db: Session, student_id: int):
    db.execute(delete(FaceProfile).where(FaceProfile.student_id == student_id))
    db.execute(delete(FaceRegistrationFailure).where(FaceRegistrationFailure.student_id == student_id))


def unchanged_update(db, student_id, expected_snapshot, deadline):
    from time import monotonic
    from .face_ai import photo_snapshot
    if deadline is not None and monotonic() > deadline:
        raise ApiError(504, 'photo_validation_timeout', 'AI kiểm tra quá lâu; chưa lưu ảnh. Hãy thử lại.')
    if expected_snapshot is not None and photo_snapshot(list_images(db, student_id)) != expected_snapshot:
        raise ApiError(409, 'registration_changed', 'Bộ ảnh đã thay đổi trong khi kiểm tra. Hãy tải lại.')


@biometric_write
def upload_images(db: Session, student_id: int, photos: list[Photo], cipher: FaceCipher, *, actor=None,
                  expected_snapshot=None, deadline=None):
    begin_write(db)
    if actor:
        check_actor(db, actor, student_id)
    require_entity(db, Student, student_id)
    unchanged_update(db, student_id, expected_snapshot, deadline)
    count = db.scalar(select(func.count(FaceImage.id)).where(FaceImage.student_id == student_id))
    if not photos or not 1 <= count + len(photos) <= 5:
        raise ApiError(422, "invalid_image_count", "Tổng số ảnh sau khi tải lên phải từ 1 đến 5.")

    created: list[Path] = []
    try:
        for photo in photos:
            db.add(FaceImage(student_id=student_id, **write_photo(photo, student_id, cipher, created)))
        invalidate_embedding(db, student_id)
        face_review.uploaded(db, student_id, actor)
        db.flush()
        result = list_images(db, student_id)
        unchanged_update(db, student_id, None, deadline)
        db.commit()
    except BaseException:
        for path in created:
            remove_file(path)
        raise
    return result


def stage_removal(path: Path) -> Path | None:
    if not path.exists():
        return None
    staged = path.with_suffix(path.suffix + ".deleting")
    path.replace(staged)
    return staged


def finish_removal(db, student_id, paths, actor):
    pending = False
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pending = True
    if pending:
        begin_write(db)
        row = db.get(FaceReview, student_id)
        if row:
            code = require_entity(db, Student, student_id).student_code
            face_review.event(db, row, actor, 'cleanup_pending',
                              f'MSSV {code}: nhận diện đã vô hiệu hóa; xóa tệp chưa hoàn tất, startup sẽ thử lại.')
        db.commit()
        raise ApiError(503, 'photo_cleanup_pending',
                       'Đã vô hiệu hóa nhận diện nhưng chưa xóa hết tệp mã hóa. Quản trị viên cần kiểm tra quyền ổ đĩa và khởi động lại để hoàn tất.')


def audit_removal_failure(db, student_id, actor, operation):
    # Roll back the attempted mutation before writing an independent, safe audit
    # event. Never record exception text, paths, bytes or vectors.
    db.rollback()
    try:
        begin_write(db)
        check_actor(db, actor, student_id)
        code = require_entity(db, Student, student_id).student_code
        row = db.get(FaceReview, student_id) or FaceReview(student_id=student_id, revision=0)
        face_review.event(db, row, actor, operation, f'MSSV {code}: thất bại khi thao tác tệp; giao dịch đã rollback.')
        db.commit()
    except Exception:
        db.rollback()
        logger.error('Could not persist biometric deletion failure audit.')


@biometric_write
def change_image(db: Session, student_id: int, image_id: int, replacement: Photo | None,
                 cipher: FaceCipher, *, actor=None, expected_snapshot=None, deadline=None):
    begin_write(db)
    if actor:
        check_actor(db, actor, student_id)
    unchanged_update(db, student_id, expected_snapshot, deadline)
    image = require_image(db, student_id, image_id)
    old_path = image_path(image.storage_name)
    created: list[Path] = []
    staged = None
    try:
        staged = stage_removal(old_path)
        if replacement is None:
            db.delete(image)
        else:
            for field, value in write_photo(replacement, student_id, cipher, created).items():
                setattr(image, field, value)
            image.consent_at = datetime.now(timezone.utc).replace(tzinfo=None)
        invalidate_embedding(db, student_id)
        # Conservative source provenance: deleting/replacing any source invalidates
        # the approved snapshot, even if the remaining photos are still valid.
        db.execute(delete(FaceApproval).where(FaceApproval.student_id == student_id))
        if replacement is not None:
            face_review.uploaded(db, student_id, actor)
        else:
            review = db.get(FaceReview, student_id)
            if review is None:
                review = FaceReview(student_id=student_id, revision=0)
                db.add(review)
            review.revision += 1
            review.status = "draft"
            review.duplicate_warnings = []
            review.reason = 'Đã xóa ảnh và vô hiệu hóa embedding; cần xử lý và Admin duyệt lại.'
        review = db.get(FaceReview, student_id)
        if review:
            code = require_entity(db, Student, student_id).student_code
            operation = 'replace_image' if replacement is not None else 'delete_image'
            face_review.event(db, review, actor, operation,
                              f'MSSV {code}: thành công; vô hiệu hóa candidate/approval, cần xử lý và duyệt lại.')
        clear_pending_recognition(db, student_id)
        unchanged_update(db, student_id, None, deadline)
        db.commit()
    except BaseException:
        if staged is not None:
            staged.replace(old_path)
        for path in created:
            remove_file(path)
        raise
    if staged is not None:
        finish_removal(db, student_id, [staged], actor)
    return image


def clear_pending_recognition(db, student_id):
    from ..models import AttendanceParticipant, AttendanceRun
    for participant in db.scalars(select(AttendanceParticipant).join(AttendanceRun,
            AttendanceRun.session_id == AttendanceParticipant.session_id).where(
            AttendanceParticipant.student_id == student_id, AttendanceRun.state != 'saved')):
        participant.hits, participant.proposal, participant.stable_at = [], None, None


@biometric_write
def delete_registration(db: Session, student_id: int, *, actor=None, photos_only=False):
    begin_write(db)
    if photos_only:
        current = db.get(FaceReview, student_id)
        if not current or not current.photo_expires_at or current.photo_expires_at > face_review.now():
            return
    if actor:
        check_actor(db, actor, student_id)
    images = list_images(db, student_id)
    staged_files: list[tuple[Path, Path]] = []
    try:
        for image in images:
            old_path = image_path(image.storage_name)
            staged = stage_removal(old_path)
            if staged is not None:
                staged_files.append((staged, old_path))
            db.delete(image)
        invalidate_embedding(db, student_id)
        review = db.get(FaceReview, student_id)
        if review is None and not photos_only:
            review = FaceReview(student_id=student_id, revision=0)
            db.add(review)
        if review:
            review.revision += 1
            review.photo_expires_at = None
            if review.status == "pending_review":
                review.status = "draft"
        if not photos_only:
            db.execute(delete(FaceApproval).where(FaceApproval.student_id == student_id))
            if review:
                review.consent_at = None
                review.status = "deletion_requested" if actor and actor.role == "student" else "withdrawn"
                review.reason = "Đã rút đồng ý và xóa dữ liệu sinh trắc học; có thể điểm danh thủ công."
                code = require_entity(db, Student, student_id).student_code
                review.reason = f'MSSV {code}: xóa toàn bộ thành công; rút đồng ý, có thể điểm danh thủ công.'
                face_review.event(db, review, actor, "withdraw_delete", review.reason)
            clear_pending_recognition(db, student_id)
        db.commit()
    except BaseException:
        for staged, old_path in staged_files:
            staged.replace(old_path)
        raise
    finish_removal(db, student_id, [staged for staged, _ in staged_files], actor)
