from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints
from sqlalchemy import func, select

from ..errors import ApiError
from ..models import Account, Class, ClassJoinRequest
from ..schemas.management import EntityId, Name
from ..security import Authenticated, RosterManager, Session, require_admin
from ..services import accounts as service
from .management import Db, PositiveId


router = APIRouter(prefix="/accounts", tags=["accounts"])
Admin = Annotated[Session, Depends(require_admin)]


def require_student(active: Authenticated) -> Session:
    if active.role != "student":
        raise ApiError(403, "student_required", "Chức năng dành cho sinh viên.")
    return active


ActiveStudent = Annotated[Session, Depends(require_student)]


class TeacherInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    full_name: Name
    password: SecretStr | None = Field(default=None, min_length=12, max_length=256)
    active: bool = True
    class_ids: list[EntityId] = Field(default_factory=list, max_length=200)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool = Field(strict=True)


class IdentityReview(ReviewInput):
    identity_verified: bool = Field(default=False, strict=True)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)] | None = None


class BulkReview(IdentityReview):
    approve: bool = Field(default=True, strict=True)
    account_ids: list[EntityId] = Field(min_length=1, max_length=50)
    confirmed: bool = Field(strict=True)


class JoinInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    class_id: EntityId


@router.get("/teachers")
def teachers(db: Db, admin: Admin):
    if admin.is_demo:
        return {"items": []}
    rows = db.scalars(select(Account).where(Account.role == "teacher").order_by(Account.username))
    return {"items": [service.teacher_view(db, row) for row in rows]}


@router.post("/teachers", status_code=201)
def create_teacher(body: TeacherInput, request: Request, db: Db, _admin: Admin):
    return service.save_teacher(db, body, request.app.state.admin_security.new_password_hash)


@router.put("/teachers/{account_id}")
def update_teacher(account_id: PositiveId, body: TeacherInput, request: Request, db: Db, _admin: Admin):
    return service.save_teacher(db, body, request.app.state.admin_security.new_password_hash, account_id)


@router.get("/registrations")
def registrations(db: Db, admin: Admin, status: Literal["pending", "active", "rejected"] = "pending",
                  page: int = 1, page_size: int = 50):
    if not 1 <= page <= 10000 or not 1 <= page_size <= 100:
        raise ApiError(422, "invalid_page", "Trang hoặc số dòng không hợp lệ.")
    if admin.is_demo:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}
    condition = Account.status.in_(("pending", "approved")) if status == "pending" else Account.status == status
    query = select(Account).where(Account.role == "student", condition)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Account.created_at, Account.id).offset((page-1)*page_size).limit(page_size))
    return {"items": [service.registration_view(db, row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/registrations/bulk-review")
def bulk_review(body: BulkReview, db: Db, admin: Admin):
    if not body.confirmed or not body.approve:
        raise ApiError(422, "confirmation_required", "Cần xác nhận trước khi duyệt hàng loạt.")
    return {"items": service.review_registrations(db, body.account_ids, body, admin)}


@router.get("/registrations/{account_id}")
def registration_detail(account_id: PositiveId, db: Db, admin: Admin):
    if admin.is_demo:
        raise ApiError(404, "registration_not_found", "Không tìm thấy đăng ký sinh viên.")
    row = db.get(Account, account_id)
    if row is None or row.role != "student":
        raise ApiError(404, "registration_not_found", "Không tìm thấy đăng ký sinh viên.")
    return {**service.registration_view(db, row), "events": service.registration_events(db, account_id)}


@router.post("/registrations/{account_id}/review")
def review_registration(account_id: PositiveId, body: IdentityReview, db: Db, admin: Admin):
    return service.review_registration(db, account_id, body, admin)


@router.get("/student")
def student_portal(db: Db, active: ActiveStudent):
    student = service.student_for(db, active)
    history = db.scalars(select(ClassJoinRequest).where(ClassJoinRequest.student_id == student.id)
                         .order_by(ClassJoinRequest.id.desc()).limit(30)).all()
    classes = db.scalars(select(Class).order_by(Class.class_code)) if student.class_id is None else []
    return {"student_code": student.student_code, "full_name": student.full_name,
            "classroom": service.class_view(student.classroom) if student.classroom else None,
            "classes": [service.class_view(item) for item in classes],
            "requests": [service.join_view(db, row, student) for row in history]}


@router.post("/student/requests", status_code=201)
def request_class(body: JoinInput, db: Db, active: ActiveStudent):
    return service.request_class(db, active, body.class_id)


@router.delete("/student/requests/{request_id}", status_code=204)
def cancel_request(request_id: PositiveId, db: Db, active: ActiveStudent):
    service.cancel_class_request(db, active, request_id)
    return Response(status_code=204)


@router.get("/class-requests")
def class_requests(db: Db, actor: RosterManager):
    rows = db.scalars(select(ClassJoinRequest).join(Class, Class.id == ClassJoinRequest.class_id)
                      .where(ClassJoinRequest.status == "pending", service.attendance_scope(actor))
                      .order_by(ClassJoinRequest.id)).all()
    return {"items": [service.join_view(db, row) for row in rows]}


@router.post("/class-requests/{request_id}/review")
def review_class(request_id: PositiveId, body: ReviewInput, db: Db, actor: RosterManager):
    return service.review_class_request(db, actor, request_id, body.approve)
