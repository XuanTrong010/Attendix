from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import ApiError
from ..models import Class, Student
from ..schemas.management import (
    BulkDeleteInput,
    BulkDeleteResult,
    ClassInput,
    ClassView,
    Collection,
    DeletedStudentView,
    Page,
    StudentDeleteResult,
    StudentDeletionAuditView,
    StudentInput,
    StudentTransfer,
    StudentUpdate,
    StudentView,
)
from ..security import RosterManager, require_admin
from ..services import management as service
from ..services.accounts import require_teacher_classes, restricted_teacher, teacher_ids


Db = Annotated[Session, Depends(get_db)]
MAX_ID = 2**63 - 1
PositiveId = Annotated[int, Path(gt=0, le=MAX_ID)]
OptionalClassId = Annotated[int | None, Query(gt=0, le=MAX_ID)]
PageNumber = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str, Query(max_length=150)]

students = APIRouter(prefix="/students", tags=["students"])
classes = APIRouter(prefix="/classes", tags=["classes"])


class EnrollmentInput(BaseModel):
    student_id: int = Field(gt=0, le=MAX_ID)


def roster_student(student: StudentView, active: RosterManager):
    return student if active.role == "admin" else student.model_copy(
        update={"image_count": None, "face_status": None},
    )


def roster_page(result: Page[StudentView], active: RosterManager):
    return result.model_copy(update={"items": [roster_student(student, active) for student in result.items]})


@students.get("", response_model=Page[StudentView])
def list_students(
    db: Db, active: RosterManager, q: Search = "", class_id: OptionalClassId = None,
    unassigned: bool = False, page: PageNumber = 1, page_size: PageSize = 10,
):
    result = service.list_students(db, q=q, class_id=class_id, unassigned=unassigned,
                                   page=page, page_size=page_size,
                                   scope=teacher_ids(active) if restricted_teacher(active) else None)
    return roster_page(result, active)


@students.post("", response_model=StudentView, status_code=201)
def create_student(body: StudentInput, db: Db, active: RosterManager):
    require_teacher_classes(db, active, [body.class_id])
    return roster_student(service.save_student(db, body), active)


@students.get("/trash", response_model=Page[DeletedStudentView])
def list_deleted_students(
    db: Db, active: RosterManager, q: Search = "", class_id: OptionalClassId = None,
    page: PageNumber = 1, page_size: PageSize = 10,
):
    result = service.list_deleted_students(
        db,
        q=q,
        class_id=class_id,
        page=page,
        page_size=page_size,
        scope=teacher_ids(active) if restricted_teacher(active) else None,
    )
    if active.role != "admin":
        result = result.model_copy(
            update={"items": [item.model_copy(update={"face_status": None}) for item in result.items]}
        )
    return result


@students.get("/deletion-audit", response_model=Collection[StudentDeletionAuditView])
def list_deletion_audit(
    db: Db,
    active: RosterManager,
    student_id: OptionalClassId = None,
    limit: int = Query(default=50, ge=1, le=100),
):
    items = service.list_deletion_audit(db, active, student_id=student_id, limit=limit)
    return Collection[StudentDeletionAuditView](items=items, total=len(items))


@students.post("/bulk-delete", response_model=BulkDeleteResult)
def bulk_delete_students(body: BulkDeleteInput, db: Db, active: RosterManager):
    return service.bulk_delete_students(db, body.student_ids, active, class_id=body.class_id)


@students.get("/{student_id}", response_model=StudentView)
def get_student(student_id: PositiveId, db: Db, active: RosterManager):
    if restricted_teacher(active):
        student = service.require_entity(db, Student, student_id)
        require_teacher_classes(db, active, [student.class_id])
    return roster_student(service.get_student(db, student_id), active)


@students.put("/{student_id}", response_model=StudentView, dependencies=[Depends(require_admin)])
def update_student(student_id: PositiveId, body: StudentUpdate, db: Db):
    return service.save_student(db, body, student_id)


@students.post("/{student_id}/transfer", response_model=StudentView)
def transfer_student(student_id: PositiveId, body: StudentTransfer, db: Db, active: RosterManager):
    require_teacher_classes(db, active, [body.from_class_id, body.to_class_id])
    result = service.transfer_student(db, student_id, body.from_class_id, body.to_class_id)
    return roster_student(result, active)


@students.delete("/{student_id}", response_model=StudentDeleteResult)
def delete_student(student_id: PositiveId, db: Db, active: RosterManager, class_id: OptionalClassId = None):
    return service.delete_student(db, student_id, active, class_id=class_id)


@students.post("/{student_id}/restore", response_model=StudentView)
def restore_student(student_id: PositiveId, db: Db, active: RosterManager):
    return roster_student(service.restore_student(db, student_id, active), active)


@students.delete("/{student_id}/face-profile")
def delete_student_face_profile(student_id: PositiveId, db: Db, active: RosterManager):
    return service.delete_student_face_profile(db, student_id, active)


@classes.get("", response_model=Collection[ClassView])
def list_classes(db: Db, active: RosterManager, major_id: OptionalClassId = None, cohort_id: OptionalClassId = None):
    items = service.list_classes(db, major_id, cohort_id, teacher_ids(active) if restricted_teacher(active) else None)
    return Collection[ClassView](items=items, total=len(items))


@classes.post("", response_model=ClassView, status_code=201, dependencies=[Depends(require_admin)])
def create_class(body: ClassInput, db: Db):
    return service.save_class(db, body)


@classes.get("/{class_id}", response_model=ClassView)
def get_class(class_id: PositiveId, db: Db, active: RosterManager):
    require_teacher_classes(db, active, [class_id])
    return service.get_class(db, class_id)


@classes.put("/{class_id}", response_model=ClassView, dependencies=[Depends(require_admin)])
def update_class(class_id: PositiveId, body: ClassInput, db: Db):
    return service.save_class(db, body, class_id)


@classes.delete("/{class_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_class(class_id: PositiveId, db: Db):
    service.delete_class(db, class_id)
    return Response(status_code=204)


@classes.get("/{class_id}/enrollments", response_model=Page[StudentView])
def list_enrollments(class_id: PositiveId, db: Db, active: RosterManager,
                     page: PageNumber = 1, page_size: PageSize = 10,
                     q: Search = ""):
    require_teacher_classes(db, active, [class_id])
    service.require_entity(db, Class, class_id)
    result = service.list_students(db, class_id=class_id, q=q, page=page, page_size=page_size)
    return roster_page(result, active)


@classes.post("/{class_id}/enrollments", status_code=201)
def add_enrollment(class_id: PositiveId, body: EnrollmentInput, db: Db, active: RosterManager):
    if restricted_teacher(active):
        raise ApiError(403, "join_review_required", "Hãy duyệt yêu cầu tham gia lớp do sinh viên gửi.")
    service.assign_primary_class(db, class_id, body.student_id)
    return {"student_id": body.student_id, "class_id": class_id}
