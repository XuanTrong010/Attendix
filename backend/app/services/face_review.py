from datetime import datetime, timedelta, timezone
import math

from sqlalchemy import delete, select, func

from ..errors import ApiError
from ..config import settings
from ..face_access import check_actor
from ..biometric_guard import biometric_write
from ..models import FaceApproval, FaceImage, FaceProfile, FaceReview, FaceReviewEvent, Student

POLICY_VERSION = "biometrics-2026-11-20"
PHOTO_DAYS = 30
EMBEDDING_DAYS = 180
POLICY = {"version": POLICY_VERSION, "photo_days": PHOTO_DAYS, "embedding_days": EMBEDDING_DAYS,
          "purpose": "Chỉ đăng ký, kiểm tra tính nhất quán/trùng hồ sơ để admin xác minh và so khớp phục vụ điểm danh lớp của bạn; giảng viên xác nhận trước khi lưu.",
          "access": "Bạn và admin được xem ảnh; AI xử lý trong bộ nhớ. Giảng viên chỉ thấy kết quả cần thiết của lớp được phân công.",
          "retention": "Ảnh/candidate có hạn 30 ngày từ ảnh cũ nhất trong bộ; mất quyền sử dụng khi hết hạn và được dọn khi truy cập hoặc trong chu kỳ tối đa 1 giờ. Embedding đã duyệt có hạn 180 ngày từ lần đồng ý; cần đăng ký lại khi hết hạn.",
          "withdrawal": "Có thể rút đồng ý và xóa dữ liệu bất cứ lúc nào; chọn điểm danh thủ công với giảng viên, không bắt buộc cung cấp khuôn mặt.",
          "verification": "Admin phải đối chiếu danh tính trực tiếp hoặc qua kênh chính thức. Chưa có liveness đã kiểm chứng; ảnh chụp giấy/màn hình có thể giả mạo.",
          "backup": "Bản sao lưu được bảo vệ riêng; dữ liệu đã xóa không được đưa lại vào vận hành khi phục hồi. Thời hạn backup phải được nhà trường xác nhận trước khi dùng dữ liệu thật."}


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def event(db, row, actor, action, reason):
    db.add(FaceReviewEvent(student_id=row.student_id, actor_id=actor.account_id if actor else None,
                          action=action, reason=reason, revision=row.revision, policy_version=row.policy_version))


def uploaded(db, student_id, actor):
    if actor:
        check_actor(db, actor, student_id)
    row = db.get(FaceReview, student_id)
    if row is None:
        row = FaceReview(student_id=student_id, revision=0)
        db.add(row)
    row.revision += 1
    row.status, row.reason = "draft", None
    row.consent_at, row.consent_by = now(), actor.account_id if actor else None
    row.policy_version = POLICY_VERSION
    oldest = db.scalar(select(func.min(FaceImage.consent_at)).where(FaceImage.student_id == student_id))
    row.photo_expires_at = (oldest or now()) + timedelta(days=PHOTO_DAYS)
    row.duplicate_warnings = []
    event(db, row, actor, "consent_upload", "Đồng ý chính sách và gửi/thay bộ ảnh; chưa được dùng candidate để điểm danh.")


def duplicate_warnings(db, student_id, cipher, packed, model_version, size):
    from .face_ai import unpack_vector
    vector = unpack_vector(cipher, packed, student_id, model_version, size)
    if vector is None:
        raise ApiError(422, "invalid_candidate", "Candidate không xác thực được.")
    try:
        threshold = float(settings.face_threshold)
        if not -1 <= threshold <= 1:
            raise ValueError()
    except ValueError:
        raise ApiError(503, "ai_threshold_invalid", "Ngưỡng kiểm tra tương đồng chưa được cấu hình hợp lệ.") from None
    warnings = []
    for active in db.scalars(
        select(FaceApproval)
        .join(Student, Student.id == FaceApproval.student_id)
        .where(
            FaceApproval.student_id != student_id,
            Student.is_deleted.is_(False),
            FaceApproval.model_version == model_version,
            FaceApproval.expires_at > now(),
        )
        .order_by(FaceApproval.student_id)
        .limit(2000)
    ):
        if len(warnings) >= 20:
            break
        other = unpack_vector(cipher, active.embedding, active.student_id, active.model_version, size)
        if other and math.fsum(a*b for a,b in zip(vector, other)) >= threshold:
            warnings.append({"student_id": active.student_id, "possible_duplicate": True})
    return warnings


def pending(db, student_id, actor, cipher, packed, engine):
    row = db.get(FaceReview, student_id)
    if row is None or row.consent_at is None:
        raise ApiError(422, "consent_required", "Cần gửi ảnh và xác nhận đồng ý chính sách trước khi xử lý.")
    if actor:
        check_actor(db, actor, student_id)
    warnings = duplicate_warnings(db, student_id, cipher, packed, engine.model_version, engine.embedding_size)
    row.status, row.duplicate_warnings, row.reason = "pending_review", warnings, None
    row.revision += 1
    event(db, row, actor, "submit", "AI tạo candidate hợp lệ; cần admin đối chiếu danh tính trực tiếp. So sánh trùng chỉ là cảnh báo, không kết luận gian lận.")


def view(db, student_id, *, admin=False):
    row, active = db.get(FaceReview, student_id), db.get(FaceApproval, student_id)
    valid = bool(active and active.expires_at > now() and row and row.consent_at
                 and row.status not in {"deletion_requested", "withdrawn"})
    result = {"status": row.status if row else "draft", "revision": row.revision if row else 0,
              "reason": row.reason if row else None, "consent_at": row.consent_at if row else None,
              "policy_version": row.policy_version if row else None, "active": valid,
              "expires_at": active.expires_at if valid else None,
              "photo_expires_at": row.photo_expires_at if row else None,
              "reviewed_at": row.reviewed_at if row else None}
    if admin:
        result.update(duplicate_warnings=row.duplicate_warnings if row else [], reviewed_by=row.reviewed_by if row else None)
    return result


@biometric_write
def decide(db, student_id, actor, body, cipher):
    from ..database import begin_write
    from .face_ai import unpack_vector
    begin_write(db)
    account = check_actor(db, actor, student_id)
    if account.role != "admin":
        raise ApiError(403, "admin_required", "Chỉ quản trị viên được duyệt hồ sơ.")
    row = db.get(FaceReview, student_id)
    if row is None or row.revision != body.revision:
        raise ApiError(409, "review_changed", "Hồ sơ đã thay đổi. Tải lại trước khi duyệt.")
    if body.action == "complete_deletion":
        if row.status != "deletion_requested":
            raise ApiError(409, "review_state", "Không có yêu cầu xóa đang chờ.")
        row.status = "withdrawn"
    else:
        if row.status != "pending_review":
            raise ApiError(409, "review_state", "Hồ sơ chưa ở trạng thái chờ duyệt.")
        if body.action == "approve":
            profile = db.scalar(select(FaceProfile).where(FaceProfile.student_id == student_id))
            if (not body.identity_verified or not row.consent_at or not row.photo_expires_at or row.photo_expires_at <= now()
                    or not profile or not body.duplicate_acknowledged):
                raise ApiError(422, "verification_required", "Cần ảnh còn hạn, đồng ý hợp lệ, xác minh trực tiếp và kiểm tra nguy cơ ảnh trùng.")
            # SFace uses 128 floats; validation authenticates ciphertext before approval.
            if unpack_vector(cipher, profile.embedding, student_id, profile.model_version, 128) is None:
                raise ApiError(422, "invalid_candidate", "Candidate không xác thực được. Cần xử lý lại ảnh.")
            current_warnings = duplicate_warnings(db, student_id, cipher, profile.embedding, profile.model_version, 128)
            if current_warnings != row.duplicate_warnings:
                row.duplicate_warnings = current_warnings
                row.revision += 1
                event(db, row, actor, "warnings_changed", "Cảnh báo trùng đã thay đổi; phải xem lại trước khi duyệt.")
                db.commit()
                raise ApiError(409, "review_changed", "Cảnh báo trùng vừa thay đổi. Đóng và mở lại hồ sơ trước khi duyệt.")
            active = db.get(FaceApproval, student_id) or FaceApproval(student_id=student_id)
            active.embedding, active.model_version = profile.embedding, profile.model_version
            active.approved_by, active.approved_at = actor.account_id, now()
            active.expires_at = row.consent_at + timedelta(days=EMBEDDING_DAYS)
            db.add(active)
            row.status = "active"
        else:
            row.status = "rejected"
            # An existing approved snapshot is preserved while a replacement is rejected.
            db.execute(delete(FaceProfile).where(FaceProfile.student_id == student_id))
    row.reviewed_by, row.reviewed_at, row.reason = actor.account_id, now(), body.reason
    row.revision += 1
    event(db, row, actor, body.action, body.reason)
    db.commit()
    return view(db, student_id, admin=True)
