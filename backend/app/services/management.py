from datetime import datetime, timezone

from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import begin_write, search_key
from ..errors import ApiError
from ..models import (
    Account,
    AttendanceParticipant,
    AttendanceRecord,
    AttendanceRun,
    AttendanceSession,
    Class,
    ClassJoinRequest,
    ClassSubject,
    Cohort,
    Enrollment,
    FaceApproval,
    FaceImage,
    FaceProfile,
    FaceRegistrationFailure,
    FaceReview,
    Major,
    Student,
    StudentDeletionEvent,
    Subject,
    TeacherClass,
)
from ..schemas.management import (
    BulkDeleteResult,
    ClassInput,
    ClassView,
    DeletedStudentView,
    Page,
    StudentDeleteResult,
    StudentDeletionAuditView,
    StudentInput,
    StudentUpdate,
    StudentView,
)
from ..security import validate_actor


ENTITY_ERRORS = {
    Student: ("student_not_found", "Không tìm thấy sinh viên."),
    Class: ("class_not_found", "Không tìm thấy lớp sinh hoạt."),
    Major: ("major_not_found", "Không tìm thấy ngành học."),
    Cohort: ("cohort_not_found", "Không tìm thấy khóa tuyển sinh."),
    Subject: ("subject_not_found", "Không tìm thấy môn học."),
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def require_entity(db: Session, model, entity_id: int):
    entity = db.get(model, entity_id)
    if entity is None or (model is Student and entity.is_deleted):
        raise ApiError(404, *ENTITY_ERRORS[model])
    return entity


student_query = select(
    Student,
    select(func.count(FaceImage.id)).where(FaceImage.student_id == Student.id).scalar_subquery(),
    exists().where(FaceApproval.student_id == Student.id, FaceApproval.expires_at > func.current_timestamp()),
    exists().where(FaceRegistrationFailure.student_id == Student.id),
    select(FaceReview.status).where(FaceReview.student_id == Student.id).scalar_subquery(),
).options(
    joinedload(Student.classroom),
    selectinload(Student.legacy_enrollments).joinedload(Enrollment.classroom),
)


def registration_status(image_count: int, registered: bool, failed: bool):
    if registered:
        return "registered"
    if failed:
        return "failed"
    if image_count >= 1:
        return "registered" if registered else "pending_ai"
    return "incomplete" if image_count else "no_images"


def student_view(student: Student, image_count: int, registered: bool, failed: bool, review_status=None) -> StudentView:
    status = registration_status(image_count, registered, failed)
    if not registered and review_status in {"pending_review", "rejected"}:
        status = review_status
    return StudentView(
        id=student.id,
        student_code=student.student_code,
        full_name=student.full_name,
        email=student.email,
        image_count=image_count,
        face_status=status,
        classroom=student.classroom,
        legacy_classes=[] if student.class_id else sorted(
            (enrollment.classroom for enrollment in student.legacy_enrollments),
            key=lambda classroom: classroom.class_code,
        ),
    )


def get_student(db: Session, student_id: int) -> StudentView:
    row = db.execute(student_query.where(Student.id == student_id, Student.is_deleted.is_(False))).one_or_none()
    if row is None:
        raise ApiError(404, "student_not_found", "Không tìm thấy sinh viên.")
    return student_view(*row)


def list_students(
    db: Session, *, page: int, page_size: int, q: str = "", class_id: int | None = None,
    unassigned: bool = False, scope=None,
) -> Page[StudentView]:
    conditions = [Student.is_deleted.is_(False)]
    if scope is not None:
        conditions.append(Student.class_id.in_(scope))
    if q.strip():
        term = search_key(q.strip())
        conditions.append(
            func.search_key(Student.student_code).contains(term, autoescape=True)
            | func.search_key(Student.full_name).contains(term, autoescape=True)
            | func.search_key(func.coalesce(Student.email, "")).contains(term, autoescape=True)
        )
    if class_id is not None:
        conditions.append(Student.class_id == class_id)
    if unassigned:
        conditions.append(Student.class_id.is_(None))

    total = db.scalar(select(func.count(Student.id)).where(*conditions))
    rows = db.execute(
        student_query.where(*conditions).order_by(Student.student_code, Student.id)
        .offset((page - 1) * page_size).limit(page_size)
    )
    return Page[StudentView](
        items=[student_view(*row) for row in rows], total=total,
        page=page, page_size=page_size,
    )


def save_student(db: Session, values: StudentInput | StudentUpdate, student_id: int | None = None):
    begin_write(db)
    student = Student() if student_id is None else require_entity(db, Student, student_id)
    if student_id is None:
        require_entity(db, Class, values.class_id)
        student.class_id = values.class_id
    elif "class_id" in values.model_fields_set and values.class_id != student.class_id:
        raise ApiError(409, "transfer_confirmation_required", "Hãy dùng thao tác chuyển lớp có xác nhận.")
    code_query = select(Student.id, Student.is_deleted).where(func.upper(Student.student_code) == values.student_code)
    if student_id is not None:
        code_query = code_query.where(Student.id != student_id)
    existing_code = db.execute(code_query.limit(1)).first()
    if existing_code is not None:
        if existing_code.is_deleted:
            raise ApiError(
                409,
                "duplicate_student_code",
                "Mã sinh viên đang nằm trong Hồ sơ đã xóa. Hãy khôi phục hồ sơ cũ hoặc dùng mã khác.",
                student_code="Mã sinh viên đang nằm trong Hồ sơ đã xóa.",
            )
        raise ApiError(409, "duplicate_student_code", "Mã sinh viên đã tồn tại.",
                       student_code="Mã sinh viên đã tồn tại.")
    for field, value in values.model_dump(exclude={"class_id"}).items():
        setattr(student, field, value)
    db.add(student)
    db.flush()
    saved_id = student.id
    db.commit()
    return get_student(db, saved_id)


def transfer_student(db: Session, student_id: int, from_class_id: int | None, to_class_id: int):
    begin_write(db)
    student = require_entity(db, Student, student_id)
    require_entity(db, Class, to_class_id)
    if student.class_id != from_class_id:
        raise ApiError(409, "stale_primary_class", "Lớp chính đã thay đổi. Hãy tải lại hồ sơ và xác nhận lại.")
    if student.class_id == to_class_id:
        raise ApiError(422, "same_primary_class", "Hãy chọn lớp chính khác.")
    student.class_id = to_class_id
    db.commit()
    return get_student(db, student_id)


def _teacher_managed_class_ids(db: Session, actor) -> set[int] | None:
    """Return assigned class IDs for a restricted teacher, or None if unrestricted (admin/legacy)."""
    if getattr(actor, "is_demo", False):
        return set(db.scalars(select(Class.id).where(Class.class_code == "DEMO-AI01")).all())
    if actor.role == "admin":
        return None
    if actor.role == "teacher" and getattr(actor, "legacy_roster", False):
        return None
    return set(db.scalars(select(TeacherClass.class_id).where(TeacherClass.teacher_id == actor.account_id)).all())


def _record_deletion_audit(
    db: Session,
    *,
    student_id: int,
    actor,
    action: str,
    scope: str,
    result: str,
    detail: str | None = None,
):
    db.add(
        StudentDeletionEvent(
            student_id=student_id,
            actor_id=getattr(actor, "account_id", None),
            actor_username=getattr(actor, "username", None),
            actor_role=getattr(actor, "role", None),
            action=action,
            scope=scope,
            result=result,
            detail=(detail or "")[:300] or None,
        )
    )


def _cleanup_open_attendance_sessions(db: Session, student_id: int, *, class_id: int | None = None):
    """Remove student from non-saved attendance sessions without touching historical AttendanceRecord rows."""
    session_query = (
        select(AttendanceSession.id, AttendanceRun)
        .join(AttendanceRun, AttendanceRun.session_id == AttendanceSession.id)
        .join(AttendanceParticipant, AttendanceParticipant.session_id == AttendanceSession.id)
        .where(
            AttendanceParticipant.student_id == student_id,
            AttendanceRun.state != "saved",
            ~exists().where(
                AttendanceRecord.session_id == AttendanceSession.id,
                AttendanceRecord.student_id == student_id,
            ),
        )
    )
    if class_id is not None:
        session_query = session_query.where(AttendanceSession.class_id == class_id)
    affected = db.execute(session_query).all()
    if not affected:
        return 0
    affected_ids = [sid for sid, _ in affected]
    db.execute(
        delete(AttendanceParticipant).where(
            AttendanceParticipant.student_id == student_id,
            AttendanceParticipant.session_id.in_(affected_ids),
        )
    )
    for _, run in affected:
        if run.state == "running":
            run.generation += 1
    return len(affected_ids)


def _student_class_memberships(db: Session, student: Student) -> set[int]:
    memberships = set(db.scalars(select(Enrollment.class_id).where(Enrollment.student_id == student.id)).all())
    if student.class_id is not None:
        memberships.add(student.class_id)
    return memberships


def _execute_student_delete_in_tx(
    db: Session,
    student: Student,
    actor,
    managed_classes: set[int] | None,
    *,
    class_id: int | None = None,
) -> tuple[str, int | None, str]:
    """Perform role-scoped soft delete or class removal inside an active transaction."""
    now = utc_now()

    if actor.role == "admin":
        student.is_deleted = True
        student.deleted_at = now
        student.deleted_by = actor.account_id
        student.deleted_scope = "system"
        removed_sessions = _cleanup_open_attendance_sessions(db, student.id)
        _record_deletion_audit(
            db,
            student_id=student.id,
            actor=actor,
            action="soft_delete",
            scope="system",
            result="success",
            detail=f"Admin soft-deleted profile; removed from {removed_sessions} active session(s).",
        )
        return "soft_deleted", None, f"Đã xóa hồ sơ sinh viên {student.full_name} ({student.student_code})."

    # Lecturer scope validation
    memberships = _student_class_memberships(db, student)
    if managed_classes is not None:
        accessible_classes = memberships & managed_classes
    else:
        accessible_classes = memberships

    if class_id is not None:
        if class_id not in accessible_classes:
            _record_deletion_audit(
                db,
                student_id=student.id,
                actor=actor,
                action="soft_delete",
                scope=f"class:{class_id}",
                result="denied",
                detail="Lecturer attempted deletion outside assigned class.",
            )
            raise ApiError(403, "student_delete_forbidden", "Bạn chỉ có thể xóa sinh viên thuộc lớp mình phụ trách.")
        target_class_id = class_id
    else:
        if not accessible_classes:
            _record_deletion_audit(
                db,
                student_id=student.id,
                actor=actor,
                action="soft_delete",
                scope="out_of_scope",
                result="denied",
                detail="Lecturer attempted deletion of student outside assigned classes.",
            )
            raise ApiError(403, "student_delete_forbidden", "Bạn chỉ có thể xóa sinh viên thuộc lớp mình phụ trách.")
        target_class_id = student.class_id if student.class_id in accessible_classes else min(accessible_classes)

    other_classes = memberships - {target_class_id}
    other_teachers_on_class = False
    if managed_classes is not None:
        other_teachers_on_class = bool(
            db.scalar(
                select(TeacherClass.teacher_id).where(
                    TeacherClass.class_id == target_class_id,
                    TeacherClass.teacher_id != actor.account_id,
                ).limit(1)
            )
        )

    # Multi-class student (belongs to other classes): remove ONLY from lecturer's class; preserve shared profile!
    if other_classes:
        db.execute(
            delete(Enrollment).where(
                Enrollment.student_id == student.id,
                Enrollment.class_id == target_class_id,
            )
        )
        if student.class_id == target_class_id:
            remaining_outside = sorted(other_classes - (managed_classes or set()))
            next_primary = remaining_outside[0] if remaining_outside else sorted(other_classes)[0]
            student.class_id = next_primary
        removed_sessions = _cleanup_open_attendance_sessions(db, student.id, class_id=target_class_id)
        _record_deletion_audit(
            db,
            student_id=student.id,
            actor=actor,
            action="remove_from_class",
            scope=f"class:{target_class_id}",
            result="success",
            detail=(
                f"Removed multi-class student from class {target_class_id}; "
                f"preserved other class memberships and shared face profile ({removed_sessions} active session(s))."
            ),
        )
        return (
            "removed_from_class",
            target_class_id,
            f"Đã loại sinh viên {student.full_name} khỏi lớp phụ trách (giữ nguyên hồ sơ tại các lớp khác).",
        )

    # Single-class student within lecturer's scope: soft delete profile cleanly.
    student.is_deleted = True
    student.deleted_at = now
    student.deleted_by = actor.account_id
    student.deleted_scope = f"class:{target_class_id}"
    removed_sessions = _cleanup_open_attendance_sessions(db, student.id, class_id=target_class_id)
    _record_deletion_audit(
        db,
        student_id=student.id,
        actor=actor,
        action="soft_delete",
        scope=f"class:{target_class_id}",
        result="success",
        detail=(
            f"Lecturer soft-deleted student in class {target_class_id}; "
            f"shared_class={other_teachers_on_class}; removed from {removed_sessions} active session(s)."
        ),
    )
    return "soft_deleted", target_class_id, f"Đã xóa hồ sơ sinh viên {student.full_name} ({student.student_code})."


def delete_student(db: Session, student_id: int, actor, *, class_id: int | None = None) -> StudentDeleteResult:
    begin_write(db)
    validate_actor(db, actor, ("admin", "teacher"))
    student = db.get(Student, student_id)
    if student is None or student.is_deleted:
        raise ApiError(404, "student_not_found", "Không tìm thấy sinh viên.")
    managed_classes = _teacher_managed_class_ids(db, actor)
    try:
        mode, removed_class_id, message = _execute_student_delete_in_tx(
            db, student, actor, managed_classes, class_id=class_id,
        )
    except ApiError:
        db.commit()  # Persist denied audit log
        raise
    db.commit()
    return StudentDeleteResult(
        student_id=student_id,
        mode=mode,
        removed_class_id=removed_class_id,
        message=message,
    )


def bulk_delete_students(
    db: Session,
    student_ids: list[int],
    actor,
    *,
    class_id: int | None = None,
) -> BulkDeleteResult:
    begin_write(db)
    validate_actor(db, actor, ("admin", "teacher"))
    unique_ids = list(dict.fromkeys(student_ids))
    managed_classes = _teacher_managed_class_ids(db, actor)

    deleted_ids: list[int] = []
    removed_from_class_ids: list[int] = []
    denied_ids: list[int] = []
    not_found_ids: list[int] = []

    for sid in unique_ids:
        student = db.get(Student, sid)
        if student is None or student.is_deleted:
            not_found_ids.append(sid)
            continue
        try:
            mode, _, _ = _execute_student_delete_in_tx(
                db, student, actor, managed_classes, class_id=class_id,
            )
            if mode == "removed_from_class":
                removed_from_class_ids.append(sid)
            else:
                deleted_ids.append(sid)
        except ApiError as exc:
            if exc.status_code == 403:
                denied_ids.append(sid)
            else:
                not_found_ids.append(sid)

    db.commit()
    total_succeeded = len(deleted_ids) + len(removed_from_class_ids)
    total_requested = len(unique_ids)
    if total_succeeded == 0 and denied_ids:
        message = "Bạn không có quyền xóa các sinh viên đã chọn."
    elif total_succeeded == 0:
        message = "Không tìm thấy sinh viên nào có thể xóa."
    elif denied_ids or not_found_ids:
        message = (
            f"Đã xử lý {total_succeeded}/{total_requested} sinh viên "
            f"(bỏ qua {len(denied_ids)} ngoài phạm vi quyền, {len(not_found_ids)} không tồn tại)."
        )
    elif removed_from_class_ids and not deleted_ids:
        message = f"Đã loại {len(removed_from_class_ids)} sinh viên khỏi lớp phụ trách."
    else:
        message = f"Đã xóa {total_succeeded} hồ sơ sinh viên."

    return BulkDeleteResult(
        deleted_ids=deleted_ids,
        removed_from_class_ids=removed_from_class_ids,
        denied_ids=denied_ids,
        not_found_ids=not_found_ids,
        total_requested=total_requested,
        total_succeeded=total_succeeded,
        message=message,
    )


def list_deleted_students(
    db: Session,
    *,
    page: int,
    page_size: int,
    q: str = "",
    class_id: int | None = None,
    scope=None,
) -> Page[DeletedStudentView]:
    conditions = [Student.is_deleted.is_(True)]
    if scope is not None:
        scope_ids = list(db.scalars(select(Class.id).where(Class.id.in_(scope))).all())
        scope_tags = [f"class:{cid}" for cid in scope_ids]
        conditions.append(or_(Student.class_id.in_(scope_ids), Student.deleted_scope.in_(scope_tags)))
    if q.strip():
        term = search_key(q.strip())
        conditions.append(
            func.search_key(Student.student_code).contains(term, autoescape=True)
            | func.search_key(Student.full_name).contains(term, autoescape=True)
        )
    if class_id is not None:
        conditions.append(or_(Student.class_id == class_id, Student.deleted_scope == f"class:{class_id}"))

    total = db.scalar(select(func.count(Student.id)).where(*conditions))
    rows = db.execute(
        select(
            Student,
            Account.username,
            Account.full_name,
            select(func.count(FaceImage.id)).where(FaceImage.student_id == Student.id).scalar_subquery(),
            exists().where(FaceApproval.student_id == Student.id, FaceApproval.expires_at > func.current_timestamp()),
            exists().where(FaceRegistrationFailure.student_id == Student.id),
            select(FaceReview.status).where(FaceReview.student_id == Student.id).scalar_subquery(),
        )
        .outerjoin(Account, Account.id == Student.deleted_by)
        .options(joinedload(Student.classroom))
        .where(*conditions)
        .order_by(Student.deleted_at.desc(), Student.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for student, actor_user, actor_name, img_count, registered, failed, rev_status in rows:
        status = registration_status(img_count, registered, failed)
        if not registered and rev_status in {"pending_review", "rejected"}:
            status = rev_status
        items.append(
            DeletedStudentView(
                id=student.id,
                student_code=student.student_code,
                full_name=student.full_name,
                classroom=student.classroom,
                deleted_at=student.deleted_at,
                deleted_by_name=actor_name or actor_user,
                deleted_scope=student.deleted_scope,
                face_status=status,
            )
        )
    return Page[DeletedStudentView](items=items, total=total, page=page, page_size=page_size)


def restore_student(db: Session, student_id: int, actor) -> StudentView:
    begin_write(db)
    validate_actor(db, actor, ("admin", "teacher"))
    student = db.get(Student, student_id)
    if student is None or not student.is_deleted:
        raise ApiError(404, "deleted_student_not_found", "Không tìm thấy hồ sơ sinh viên đã xóa.")

    managed_classes = _teacher_managed_class_ids(db, actor)
    if managed_classes is not None:
        in_class = student.class_id in managed_classes
        in_scope = student.deleted_scope in {f"class:{cid}" for cid in managed_classes}
        if not (in_class or in_scope):
            _record_deletion_audit(
                db,
                student_id=student.id,
                actor=actor,
                action="restore",
                scope="out_of_scope",
                result="denied",
                detail="Lecturer attempted restore outside assigned classes.",
            )
            db.commit()
            raise ApiError(403, "student_restore_forbidden", "Bạn chỉ có thể khôi phục sinh viên thuộc lớp mình phụ trách.")

    # Never auto-reactivate permanently deleted biometrics or withdrawn biometric consent.
    review = db.get(FaceReview, student.id)
    if review and (review.status in {"withdrawn", "deletion_requested"} or review.consent_at is None):
        db.execute(delete(FaceApproval).where(FaceApproval.student_id == student.id))
        db.execute(delete(FaceProfile).where(FaceProfile.student_id == student.id))

    prev_scope = student.deleted_scope or "system"
    student.is_deleted = False
    student.deleted_at = None
    student.deleted_by = None
    student.deleted_scope = None
    _record_deletion_audit(
        db,
        student_id=student.id,
        actor=actor,
        action="restore",
        scope=prev_scope,
        result="success",
        detail="Restored soft-deleted student profile without reviving withdrawn biometrics.",
    )
    db.commit()
    return get_student(db, student_id)


def delete_student_face_profile(db: Session, student_id: int, actor) -> dict:
    """Allow Admin or sole-class Lecturer to delete a student's face profile without deleting the student."""
    from . import face_images as face_service

    begin_write(db)
    validate_actor(db, actor, ("admin", "teacher"))
    student = db.get(Student, student_id)
    if student is None:
        raise ApiError(404, "student_not_found", "Không tìm thấy sinh viên.")

    managed_classes = _teacher_managed_class_ids(db, actor)
    scope = "system"
    if managed_classes is not None:
        memberships = _student_class_memberships(db, student)
        if not (memberships & managed_classes):
            _record_deletion_audit(
                db,
                student_id=student.id,
                actor=actor,
                action="delete_face_profile",
                scope="out_of_scope",
                result="denied",
                detail="Lecturer attempted face profile deletion outside assigned classes.",
            )
            db.commit()
            raise ApiError(403, "face_delete_forbidden", "Bạn không có quyền xóa hồ sơ khuôn mặt của sinh viên này.")
        outside_classes = memberships - managed_classes
        if outside_classes:
            _record_deletion_audit(
                db,
                student_id=student.id,
                actor=actor,
                action="delete_face_profile",
                scope="shared_multi_class",
                result="denied",
                detail="Refused deleting shared face profile of a multi-class student by lecturer.",
            )
            db.commit()
            raise ApiError(
                403,
                "shared_face_profile_protected",
                "Sinh viên thuộc nhiều lớp học khác nhau; giảng viên không thể xóa hồ sơ khuôn mặt dùng chung toàn hệ thống.",
            )
        scope = f"class:{student.class_id}" if student.class_id else "lecturer_scope"

    db.rollback()
    face_service.delete_registration(db, student_id, actor=None)
    begin_write(db)
    _record_deletion_audit(
        db,
        student_id=student_id,
        actor=actor,
        action="delete_face_profile",
        scope=scope,
        result="success",
        detail="Removed face images, embeddings, candidate and approved biometric profile.",
    )
    db.commit()
    return {"student_id": student_id, "message": "Đã xóa toàn bộ hồ sơ khuôn mặt và vô hiệu hóa nhận diện AI."}


def list_deletion_audit(
    db: Session,
    actor,
    *,
    student_id: int | None = None,
    limit: int = 50,
) -> list[StudentDeletionAuditView]:
    validate_actor(db, actor, ("admin", "teacher"))
    safe_limit = max(1, min(100, limit))
    query = select(StudentDeletionEvent).order_by(StudentDeletionEvent.id.desc()).limit(safe_limit)
    managed_classes = _teacher_managed_class_ids(db, actor)
    if student_id is not None:
        query = query.where(StudentDeletionEvent.student_id == student_id)
    if managed_classes is not None:
        query = query.where(StudentDeletionEvent.actor_id == actor.account_id)
    rows = db.scalars(query).all()
    return [
        StudentDeletionAuditView(
            id=row.id,
            student_id=row.student_id,
            actor_id=row.actor_id,
            actor_username=row.actor_username,
            actor_role=row.actor_role,
            action=row.action,
            scope=row.scope,
            result=row.result,
            detail=row.detail,
            created_at=row.created_at,
        )
        for row in rows
    ]


class_query = select(
    Class,
    select(func.count(Student.id)).where(Student.class_id == Class.id, Student.is_deleted.is_(False)).scalar_subquery(),
    select(func.count(ClassSubject.subject_id)).where(ClassSubject.class_id == Class.id).scalar_subquery(),
).options(joinedload(Class.major), joinedload(Class.cohort))


def class_view(classroom: Class, student_count: int, subject_count: int) -> ClassView:
    return ClassView(
        id=classroom.id, class_code=classroom.class_code,
        name=classroom.name, student_count=student_count, subject_count=subject_count,
        major=classroom.major, cohort=classroom.cohort,
    )


def list_classes(db: Session, major_id: int | None = None, cohort_id: int | None = None, scope=None):
    query = class_query
    if scope is not None:
        query = query.where(Class.id.in_(scope))
    if major_id is not None:
        query = query.where(Class.major_id == major_id)
    if cohort_id is not None:
        query = query.where(Class.cohort_id == cohort_id)
    rows = db.execute(query.order_by(Class.class_code, Class.id))
    return [class_view(*row) for row in rows]


def get_class(db: Session, class_id: int) -> ClassView:
    row = db.execute(class_query.where(Class.id == class_id)).one_or_none()
    if row is None:
        raise ApiError(404, "class_not_found", "Không tìm thấy lớp học.")
    return class_view(*row)


def save_class(db: Session, values: ClassInput, class_id: int | None = None):
    begin_write(db)
    classroom = Class() if class_id is None else require_entity(db, Class, class_id)
    require_entity(db, Major, values.major_id)
    require_entity(db, Cohort, values.cohort_id)
    code_exists = select(Class.id).where(func.upper(Class.class_code) == values.class_code)
    if class_id is not None:
        code_exists = code_exists.where(Class.id != class_id)
    if db.scalar(code_exists.limit(1)) is not None:
        raise ApiError(409, "duplicate_class_code", "Mã lớp đã tồn tại.",
                       class_code="Mã lớp đã tồn tại.")
    classroom.class_code = values.class_code
    classroom.name = values.name
    classroom.major_id = values.major_id
    classroom.cohort_id = values.cohort_id
    db.add(classroom)
    db.flush()
    saved_id = classroom.id
    db.commit()
    return get_class(db, saved_id)


def delete_class(db: Session, class_id: int):
    begin_write(db)
    require_entity(db, Class, class_id)
    if db.scalar(select(exists().where(ClassJoinRequest.class_id == class_id))):
        raise ApiError(409, "class_has_join_requests", "Lớp có lịch sử yêu cầu tham gia.")
    if db.scalar(select(exists().where(AttendanceSession.class_id == class_id))):
        raise ApiError(409, "class_has_attendance", "Lớp có buổi điểm danh đã lưu.")
    if db.scalar(select(exists().where(Student.class_id == class_id, Student.is_deleted.is_(False)))):
        raise ApiError(409, "class_has_students", "Hãy chuyển sinh viên sang lớp khác trước.")
    if db.scalar(select(exists().where(ClassSubject.class_id == class_id))):
        raise ApiError(409, "class_has_subjects", "Hãy gỡ các môn học khỏi lớp trước.")
    if db.scalar(select(exists().where(Enrollment.class_id == class_id))):
        raise ApiError(409, "class_has_legacy_memberships", "Lớp có liên kết ghi danh cũ được lưu để đối soát.")
    # Detach any soft-deleted students pointing to this class so FK stays intact.
    for deleted_student in db.scalars(select(Student).where(Student.class_id == class_id, Student.is_deleted.is_(True))):
        deleted_student.class_id = None
    db.execute(delete(Class).where(Class.id == class_id))
    db.commit()


def assign_primary_class(db: Session, class_id: int, student_id: int):
    begin_write(db)
    require_entity(db, Class, class_id)
    student = require_entity(db, Student, student_id)
    if student.class_id == class_id:
        raise ApiError(409, "duplicate_enrollment", "Đây đã là lớp chính của sinh viên.")
    if student.class_id is not None:
        raise ApiError(409, "student_has_primary_class", "Sinh viên đã có lớp chính. Chuyển lớp trong hồ sơ sinh viên.")
    student.class_id = class_id
    db.commit()
