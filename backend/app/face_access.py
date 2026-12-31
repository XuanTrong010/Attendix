from typing import Annotated

from fastapi import Depends, Request

from . import database as db_mod
from .errors import ApiError
from .models import Account, FaceReview
from .security import Authenticated, Session


def check_actor(db, actor, student_id):
    account = db.get(Account, actor.account_id)
    if (not account or account.status != "active" or account.credentials_version != actor.credentials_version
            or account.role != actor.role):
        raise ApiError(401, "authentication_required", "Tài khoản không còn hoạt động. Hãy đăng nhập lại.")
    if account.role == "admin":
        if getattr(actor, "is_demo", False):
            from .services.demo import is_demo_student
            if not is_demo_student(db, student_id):
                raise ApiError(403, "demo_account_restricted", "Tài khoản Admin Demo chỉ được xem hồ sơ minh họa.")
        return account
    if account.role != "student":
        raise ApiError(403, "face_access_denied", "Chỉ sinh viên sở hữu hồ sơ hoặc quản trị viên được thao tác.")
    if account.student_id != student_id:
        raise ApiError(404, "face_registration_not_found", "Không tìm thấy hồ sơ khuôn mặt.")
    return account


def require_face_owner(student_id: int, request: Request, actor: Authenticated):
    with db_mod.SessionLocal() as db:
        check_actor(db, actor, student_id)
        from .services.face_review import now
        review = db.get(FaceReview, student_id)
        expired = bool(review and review.photo_expires_at and review.photo_expires_at <= now())
    if expired:
        from .services.face_images import delete_registration
        with db_mod.SessionLocal() as db:
            delete_registration(db, student_id, actor=actor, photos_only=True)
    request.app.state.admin_security.limit(f"face_access:{actor.account_id}", 100)
    if request.method in {"POST", "PUT", "DELETE"}:
        request.app.state.admin_security.limit(f"face_write:{actor.account_id}", 12)
    return actor


FaceActor = Annotated[Session, Depends(require_face_owner)]
