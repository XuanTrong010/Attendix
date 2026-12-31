from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import exists, select, func

from ..errors import ApiError
from ..face_access import FaceActor
from ..models import Account, Class, FaceImage, FaceApproval, FaceReview, FaceReviewEvent, Student
from ..security import Authenticated, Session, require_admin
from ..services import face_review as service
from ..services.demo import DEMO_CLASS_CODE, is_demo_student
from .face_images import Cipher
from .management import Db, PositiveId, Search, OptionalClassId
from ..database import search_key

router = APIRouter(tags=["face review"])


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "reject", "complete_deletion"]
    revision: int = Field(ge=1, strict=True)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    identity_verified: bool = Field(default=False, strict=True)
    duplicate_acknowledged: bool = Field(default=False, strict=True)


@router.get("/face-policy")
def policy():
    return service.POLICY


@router.get("/accounts/student/face-profile")
def own_profile(db: Db, actor: Authenticated):
    account = db.get(Account, actor.account_id)
    if actor.role != "student" or account.student_id is None:
        raise ApiError(403, "student_profile_required", "Cần hồ sơ sinh viên đã được admin xác minh và kích hoạt.")
    student = db.get(Student, account.student_id)
    if student is None or student.is_deleted:
        raise ApiError(404, "student_not_found", "Không tìm thấy hồ sơ đã liên kết.")
    return {"id": student.id, "student_code": student.student_code, "full_name": student.full_name,
            "review": service.view(db, student.id)}


@router.get("/face-reviews")
def queue(db: Db, admin: Annotated[Session, Depends(require_admin)], status: Literal["all", "pending_review", "deletion_requested", "rejected", "active", "draft", "withdrawn"] = "pending_review",
          page: int = 1, q: Search = '', class_id: OptionalClassId = None):
    if not 1 <= page <= 10000:
        raise ApiError(422, "invalid_page", "Trang không hợp lệ.")
    condition = FaceReview.status == status
    if status == "active":
        condition = (exists().where(FaceApproval.student_id == FaceReview.student_id, FaceApproval.expires_at > service.now())
                     & FaceReview.consent_at.is_not(None) & FaceReview.status.not_in(["withdrawn", "deletion_requested"]))
    query = select(Student).outerjoin(FaceReview, Student.id == FaceReview.student_id).outerjoin(Class, Student.class_id == Class.id).where(Student.is_deleted.is_(False))
    if admin.is_demo:
        query = query.where(Class.class_code == DEMO_CLASS_CODE)
    if status != 'all':
        query = query.where(condition)
    if class_id is not None:
        query = query.where(Student.class_id == class_id)
    if q.strip():
        term = search_key(q.strip())
        query = query.where(func.search_key(Student.student_code).contains(term, autoescape=True)
                            | func.search_key(Student.full_name).contains(term, autoescape=True)
                            | func.search_key(func.coalesce(Class.class_code, '')).contains(term, autoescape=True))
    rows = db.scalars(query.order_by(Student.student_code, Student.id).offset((page-1)*20).limit(21)).all()
    return {"items": [{"id": student.id, "student_code": student.student_code, "full_name": student.full_name,
                        "class_code": student.classroom.class_code if student.classroom else None,
                        "image_count": db.scalar(select(func.count(FaceImage.id)).where(FaceImage.student_id == student.id)),
                        "review": service.view(db, student.id, admin=True)} for student in rows[:20]],
            "page": page, "has_more": len(rows) > 20}


@router.get("/students/{student_id}/face-review")
def detail(student_id: PositiveId, db: Db, actor: FaceActor):
    return service.view(db, student_id, admin=actor.role == "admin")


@router.get("/face-reviews/{student_id}/events")
def events(student_id: PositiveId, db: Db, admin: Annotated[Session, Depends(require_admin)]):
    if admin.is_demo and not is_demo_student(db, student_id):
        raise ApiError(403, "demo_account_restricted", "Tài khoản Admin Demo chỉ được xem hồ sơ minh họa.")
    rows = db.scalars(select(FaceReviewEvent).where(FaceReviewEvent.student_id == student_id)
                      .order_by(FaceReviewEvent.id.desc()).limit(100)).all()
    return {"items": [{"action": row.action, "actor_id": row.actor_id, "reason": row.reason,
                       "revision": row.revision, "created_at": row.created_at, "policy_version": row.policy_version} for row in rows]}


@router.post("/face-reviews/{student_id}/decision", dependencies=[Depends(require_admin)])
def decision(student_id: PositiveId, body: Decision, db: Db, actor: Authenticated, cipher: Cipher):
    return service.decide(db, student_id, actor, body, cipher)
