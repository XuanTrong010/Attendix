from datetime import timezone

from sqlalchemy import delete, exists, func, select

from ..database import begin_write
from ..errors import ApiError
from ..models import AttendanceRecord, AttendanceRun, AttendanceSession, Class, ClassSubject, Cohort, Major, Subject
from ..schemas.management import SessionView
from .management import require_entity


REFERENCES = {Major: Class.major_id, Cohort: Class.cohort_id, Subject: ClassSubject.subject_id}


def list_catalog(db, model):
    return list(db.scalars(select(model).order_by(model.code)))


def save_catalog(db, model, values, entity_id=None):
    begin_write(db)
    entity = model() if entity_id is None else require_entity(db, model, entity_id)
    duplicate = select(model.id).where(func.upper(model.code) == values.code)
    if entity_id is not None:
        duplicate = duplicate.where(model.id != entity_id)
    if db.scalar(duplicate) is not None:
        raise ApiError(409, "duplicate_catalog_code", "Mã đã tồn tại.", code="Mã đã tồn tại.")
    entity.code = values.code
    entity.name = values.name
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


def delete_catalog(db, model, entity_id):
    begin_write(db)
    require_entity(db, model, entity_id)
    if db.scalar(select(exists().where(REFERENCES[model] == entity_id))):
        raise ApiError(409, "catalog_in_use", "Danh mục đang được sử dụng trong lớp sinh hoạt.")
    db.execute(delete(model).where(model.id == entity_id))
    db.commit()


def list_class_subjects(db, class_id):
    require_entity(db, Class, class_id)
    return list(db.scalars(
        select(Subject).join(ClassSubject).where(ClassSubject.class_id == class_id)
        .order_by(Subject.code)
    ))


def require_class_subject(db, class_id, subject_id):
    assignment = db.get(ClassSubject, (class_id, subject_id))
    if assignment is None:
        raise ApiError(404, "class_subject_not_found", "Môn học chưa được gán cho lớp này.")
    return assignment


def add_class_subject(db, class_id, subject_id):
    begin_write(db)
    require_entity(db, Class, class_id)
    subject = require_entity(db, Subject, subject_id)
    if db.get(ClassSubject, (class_id, subject_id)) is not None:
        raise ApiError(409, "duplicate_class_subject", "Môn học đã được gán cho lớp.")
    db.add(ClassSubject(class_id=class_id, subject_id=subject_id))
    db.commit()
    return subject


def remove_class_subject(db, class_id, subject_id):
    begin_write(db)
    assignment = require_class_subject(db, class_id, subject_id)
    if db.scalar(select(exists().where(
        AttendanceSession.class_id == class_id, AttendanceSession.subject_id == subject_id,
    ))):
        raise ApiError(409, "class_subject_has_sessions", "Môn học có buổi điểm danh trong lớp này.")
    db.delete(assignment)
    db.commit()


results_count = select(func.count(AttendanceRecord.id)).where(
    AttendanceRecord.session_id == AttendanceSession.id
).scalar_subquery()


def session_view(session, count):
    return SessionView(
        id=session.id, class_id=session.class_id, subject_id=session.subject_id,
        starts_at=session.starts_at.replace(tzinfo=timezone.utc), status=session.status, result_count=count,
    )


def list_sessions(db, class_id, subject_id):
    require_class_subject(db, class_id, subject_id)
    rows = db.execute(select(AttendanceSession, results_count).where(
        AttendanceSession.class_id == class_id, AttendanceSession.subject_id == subject_id,
    ).order_by(AttendanceSession.starts_at.desc(), AttendanceSession.id.desc()))
    return [session_view(*row) for row in rows]


def require_session(db, class_id, session_id):
    session = db.scalar(select(AttendanceSession).where(
        AttendanceSession.id == session_id, AttendanceSession.class_id == class_id,
    ))
    if session is None:
        raise ApiError(404, "session_not_found", "Không tìm thấy buổi điểm danh của lớp.")
    return session


def save_session(db, class_id, values, session_id=None):
    begin_write(db)
    require_class_subject(db, class_id, values.subject_id)
    session = (AttendanceSession(class_id=class_id) if session_id is None
               else require_session(db, class_id, session_id))
    if session_id is not None and db.get(AttendanceRun, session_id):
        raise ApiError(409, "attendance_managed", "Hãy quản lý buổi này trong mục Điểm danh.")
    starts_at = values.starts_at.astimezone(timezone.utc).replace(tzinfo=None)
    duplicate = select(AttendanceSession.id).where(
        AttendanceSession.class_id == class_id, AttendanceSession.subject_id == values.subject_id,
        AttendanceSession.starts_at == starts_at,
    )
    if session_id is not None:
        duplicate = duplicate.where(AttendanceSession.id != session_id)
    if db.scalar(duplicate) is not None:
        raise ApiError(409, "duplicate_session", "Môn học đã có buổi vào thời điểm này.",
                       starts_at="Thời điểm trùng với một buổi của môn này.")
    session.subject_id = values.subject_id
    session.starts_at = starts_at
    session.status = values.status
    db.add(session)
    db.flush()
    result = session_view(session, db.scalar(select(func.count(AttendanceRecord.id)).where(
        AttendanceRecord.session_id == session.id,
    )))
    db.commit()
    return result


def delete_session(db, class_id, session_id):
    begin_write(db)
    session = require_session(db, class_id, session_id)
    if db.get(AttendanceRun, session_id):
        raise ApiError(409, "attendance_managed", "Buổi đã có danh sách điểm danh cần giữ.")
    if db.scalar(select(exists().where(AttendanceRecord.session_id == session_id))):
        raise ApiError(409, "session_has_results", "Buổi này đã có kết quả điểm danh.")
    db.execute(delete(AttendanceSession).where(AttendanceSession.id == session.id))
    db.commit()
