import csv
from datetime import datetime, timedelta, timezone
from io import StringIO

from sqlalchemy import and_, exists, func, or_, select

from ..config import settings
from ..database import begin_write
from ..errors import ApiError
from ..security import validate_actor
from ..models import AttendanceChange, AttendanceParticipant, AttendanceRecord, AttendanceRun
from ..models import AttendanceSession, Class, ClassSubject, Student, Subject
from .academic import require_class_subject
from .accounts import attendance_scope


STATUSES = ("present", "late", "absent", "excused")
TRANSITIONS = {
    "start": ({"ready"}, "running"), "pause": ({"running"}, "paused"),
    "resume": ({"paused"}, "running"), "finish": ({"ready", "running", "paused"}, "review"),
}


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def as_utc(value):
    return value.replace(tzinfo=timezone.utc) if value is not None else None


def allowed_classes(actor):
    return attendance_scope(actor, settings.lecturer_attendance_classes)


def require_class(db, class_id, actor):
    classroom = db.scalar(select(Class).where(Class.id == class_id, allowed_classes(actor)))
    if classroom is None:
        raise ApiError(404, "attendance_class_not_found", "Không tìm thấy lớp được cấp quyền điểm danh.")
    return classroom


def get_session(db, session_id, actor):
    session = db.scalar(select(AttendanceSession).join(Class, Class.id == AttendanceSession.class_id)
                        .where(AttendanceSession.id == session_id, allowed_classes(actor)))
    if session is None:
        raise ApiError(404, "attendance_not_found", "Không tìm thấy buổi điểm danh được cấp quyền.")
    return session


def get_run(db, session_id):
    run = db.get(AttendanceRun, session_id)
    if run is None:
        raise ApiError(409, "attendance_not_prepared", "Hãy mở buổi điểm danh trước.")
    return run


def catalog(db, actor):
    classes = db.scalars(select(Class).where(allowed_classes(actor)).order_by(Class.class_code)).all()
    return {"utc_offset_minutes": settings.attendance_offset_minutes, "classes": [
        {"id": item.id, "code": item.class_code, "name": item.name, "major": item.major.name,
         "cohort": item.cohort.name} for item in classes
    ]}


def subjects(db, class_id, actor):
    require_class(db, class_id, actor)
    rows = db.scalars(select(Subject).join(ClassSubject).where(ClassSubject.class_id == class_id)
                      .order_by(Subject.code))
    return [{"id": item.id, "code": item.code, "name": item.name} for item in rows]


def counts_for(db, session_id):
    rows = db.execute(select(AttendanceRecord.status, func.count()).where(
        AttendanceRecord.session_id == session_id).group_by(AttendanceRecord.status))
    return dict.fromkeys(STATUSES, 0) | {status: count for status, count in rows}


def session_summary(db, session, run, counts=None):
    if counts is None:
        counts = counts_for(db, session.id)
    state = run.state if run else ("saved" if any(counts.values()) else "review" if session.status == "closed" else "ready")
    return {"id": session.id, "class_id": session.class_id, "subject_id": session.subject_id,
            "class_code": session.class_subject.classroom.class_code,
            "subject": session.class_subject.subject.name, "starts_at": as_utc(session.starts_at),
            "state": state, "initialized": run is not None, "counts": counts}


def list_sessions(db, actor, class_id=None, subject_id=None, history=False, page=1):
    if class_id is not None:
        require_class(db, class_id, actor)
        if subject_id is not None:
            require_class_subject(db, class_id, subject_id)
    query = (select(AttendanceSession, AttendanceRun).join(Class, Class.id == AttendanceSession.class_id)
             .outerjoin(AttendanceRun, AttendanceRun.session_id == AttendanceSession.id)
             .where(allowed_classes(actor)))
    if class_id is not None:
        query = query.where(AttendanceSession.class_id == class_id)
    if subject_id is not None:
        query = query.where(AttendanceSession.subject_id == subject_id)
    if history:
        query = query.where(or_(AttendanceRun.state == "saved", and_(
            AttendanceRun.session_id.is_(None), exists().where(AttendanceRecord.session_id == AttendanceSession.id),
        )))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(AttendanceSession.starts_at.desc(), AttendanceSession.id.desc())
                      .offset((page - 1) * 30).limit(30))
    return {"items": [session_summary(db, session, run) for session, run in rows],
            "total": total, "page": page, "page_size": 30}


def add_roster(db, session_id, ids):
    db.add_all(AttendanceParticipant(session_id=session_id, student_id=student_id) for student_id in sorted(set(ids)))


def initialize(db, session_id, actor):
    begin_write(db)
    session = get_session(db, session_id, actor)
    run = db.get(AttendanceRun, session_id)
    if run is None:
        official = list(db.scalars(select(AttendanceRecord.student_id).where(AttendanceRecord.session_id == session_id)))
        roster = list(db.scalars(select(Student.id).where(Student.class_id == session.class_id, Student.is_deleted.is_(False))))
        if official:
            roster = official  # A historical roster is defined by the rows actually saved at that time.
        run = AttendanceRun(session_id=session_id, state="saved" if official else
                            "review" if session.status == "closed" else "ready")
        db.add(run)
        db.flush()
        add_roster(db, session_id, roster)
    db.commit()
    return detail(db, session_id, actor)


def ensure_unique_start(db, class_id, subject_id, starts_at, session_id=None):
    query = select(AttendanceSession.id).where(AttendanceSession.class_id == class_id,
        AttendanceSession.subject_id == subject_id, AttendanceSession.starts_at == starts_at)
    if session_id is not None:
        query = query.where(AttendanceSession.id != session_id)
    if db.scalar(query) is not None:
        raise ApiError(409, "duplicate_session", "Môn học đã có buổi bắt đầu vào thời điểm này.")


def local_sql_time(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def create(db, class_id, subject_id, values, actor):
    begin_write(db)
    require_class(db, class_id, actor)
    require_class_subject(db, class_id, subject_id)
    starts = local_sql_time(values.starts_at)
    ensure_unique_start(db, class_id, subject_id, starts)
    session = AttendanceSession(class_id=class_id, subject_id=subject_id, starts_at=starts, status="open")
    db.add(session)
    db.flush()
    session_id = session.id
    db.add(AttendanceRun(session_id=session_id, late_minutes=values.late_minutes, window_seconds=values.window_seconds))
    db.flush()
    add_roster(db, session_id, db.scalars(select(Student.id).where(Student.class_id == class_id, Student.is_deleted.is_(False))))
    db.commit()
    return detail(db, session_id, actor)


def configure(db, session_id, values, actor):
    begin_write(db)
    session = get_session(db, session_id, actor)
    run = get_run(db, session_id)
    if run.state != "ready":
        raise ApiError(409, "attendance_locked", "Chỉ đổi cấu hình trước khi bắt đầu buổi.")
    starts = local_sql_time(values.starts_at)
    ensure_unique_start(db, session.class_id, session.subject_id, starts, session_id)
    session.starts_at = starts
    run.late_minutes, run.window_seconds = values.late_minutes, values.window_seconds
    db.commit()
    return detail(db, session_id, actor)


def detail(db, session_id, actor):
    session = get_session(db, session_id, actor)
    run = get_run(db, session_id)
    rows = db.execute(select(AttendanceParticipant, Student, AttendanceRecord)
        .join(Student, Student.id == AttendanceParticipant.student_id)
        .outerjoin(AttendanceRecord, and_(AttendanceRecord.session_id == session_id,
                                          AttendanceRecord.student_id == Student.id))
        .where(AttendanceParticipant.session_id == session_id).order_by(Student.student_code))
    participants = [
        {"student_id": student.id, "student_code": student.student_code, "full_name": student.full_name,
         "proposal": member.proposal or "pending", "stable_at": as_utc(member.stable_at),
         "official": record.status if record else None}
        for member, student, record in rows
    ]
    counts = dict.fromkeys(STATUSES, 0)
    for row in participants:
        if row["official"]:
            counts[row["official"]] += 1
    changes = db.execute(select(AttendanceChange, Student.student_code)
        .join(Student, Student.id == AttendanceChange.student_id)
        .where(AttendanceChange.session_id == session_id).order_by(AttendanceChange.id.desc()).limit(50))
    from .liveness import liveness_store
    return session_summary(db, session, run, counts) | {
        "late_minutes": run.late_minutes, "window_seconds": run.window_seconds, "generation": run.generation,
        "last_frame": run.last_frame, "revision": run.revision, "server_time": as_utc(utc_now()),
        "liveness": liveness_store.get_mode(session_id),
        "participants": participants,
        "changes": [{"student_code": code, "previous": row.previous, "status": row.status,
                     "actor": row.actor, "at": as_utc(row.changed_at)} for row, code in changes],
    }


def transition(db, session_id, values, actor):
    if getattr(actor, "is_demo", False) and values.action == "finish":
        raise ApiError(
            403,
            "demo_account_restricted",
            "Tài khoản Demo không thể kết thúc hoặc ghi đè buổi điểm danh minh họa.",
        )
    begin_write(db)
    session = get_session(db, session_id, actor)
    run = get_run(db, session_id)
    sources, target = TRANSITIONS[values.action]
    if target == "running" and not values.camera_consent:
        raise ApiError(422, "camera_consent_required", "Xác nhận khu vực camera chỉ có người đồng ý tham gia.")
    if run.state != target:
        if run.state not in sources:
            raise ApiError(409, "invalid_attendance_action", "Thao tác không phù hợp với trạng thái buổi.")
        run.state = target
        run.generation += 1
        run.last_sample_at = None
        from .liveness import liveness_store
        liveness_store.reset_session(session_id)
        for member in db.scalars(select(AttendanceParticipant).where(
            AttendanceParticipant.session_id == session_id, AttendanceParticipant.stable_at.is_(None),
        )):
            member.hits = []
        if target == "review":
            session.status = "closed"
            from .remote_vision import revoke_session_pairings
            revoke_session_pairings(
                db,
                session_id,
                actor_account_id=actor.account_id,
                actor_role=actor.role,
                reason="session_ended",
            )
    db.commit()
    return detail(db, session_id, actor)


def reserve_frame(db, session_id, generation, frame_id, actor):
    begin_write(db)
    validate_actor(db, actor, ('admin', 'teacher'))
    session = get_session(db, session_id, actor)
    run = get_run(db, session_id)
    if run.state != "running" or run.generation != generation or frame_id <= run.last_frame:
        raise ApiError(409, "stale_attendance_frame", "Frame không thuộc lượt camera hiện tại.")
    now = utc_now()
    if run.last_sample_at and (now - run.last_sample_at).total_seconds() < 0.32:
        raise ApiError(429, "attendance_frame_rate", "Máy chủ đang giới hạn tốc độ frame.")
    run.last_frame, run.last_sample_at = frame_id, now
    class_id = session.class_id
    roster = set(db.scalars(select(AttendanceParticipant.student_id).where(
        AttendanceParticipant.session_id == session_id,
    )))
    db.commit()
    return class_id, roster


def apply_frame(db, session_id, generation, frame_id, matches, actor, *, liveness_proof=None):
    from .liveness import LivenessVerificationProof, liveness_store

    begin_write(db)
    validate_actor(db, actor, ('admin', 'teacher'))
    session = get_session(db, session_id, actor)
    run = get_run(db, session_id)
    if run.state != "running" or run.generation != generation or run.last_frame != frame_id:
        raise ApiError(409, "stale_attendance_frame", "Buổi hoặc lượt camera đã thay đổi.")

    # Strict backend-only Liveness enforcement gate (fail-closed in enforced mode; never trusts client flags)
    mode = liveness_store.get_mode(session_id)["mode"]
    raw_matches = {int(sid) for sid in matches if isinstance(sid, int)}
    spoof_ids: set[int] = set()
    if mode == "enforced":
        if (
            isinstance(liveness_proof, LivenessVerificationProof)
            and liveness_proof.session_id == session_id
            and liveness_proof.generation == generation
            and liveness_proof.frame_id == frame_id
            and liveness_proof.mode == "enforced"
        ):
            verified_matches = raw_matches & set(liveness_proof.verified_student_ids)
            spoof_ids = set(liveness_proof.spoof_student_ids)
        else:
            # Fail-closed: missing or mismatched backend proof NEVER admits automatic attendance
            verified_matches = set()
    elif mode == "advisory":
        if (
            isinstance(liveness_proof, LivenessVerificationProof)
            and liveness_proof.session_id == session_id
            and liveness_proof.generation == generation
            and liveness_proof.frame_id == frame_id
        ):
            spoof_ids = set(liveness_proof.spoof_student_ids)
        # Even in advisory mode, suspected spoof faces are NEVER auto-proposed as present
        verified_matches = raw_matches - spoof_ids
    else:
        verified_matches = raw_matches

    now = utc_now()
    stamp = now.replace(tzinfo=timezone.utc).timestamp()
    cutoff = stamp - run.window_seconds
    deadline = session.starts_at + timedelta(minutes=run.late_minutes)
    lookup_ids = raw_matches | spoof_ids
    current = (
        list(
            db.scalars(
                select(AttendanceParticipant)
                .join(Student, Student.id == AttendanceParticipant.student_id)
                .where(
                    AttendanceParticipant.session_id == session_id,
                    Student.class_id == session.class_id,
                    Student.is_deleted.is_(False),
                    AttendanceParticipant.student_id.in_(lookup_ids),
                )
            )
        )
        if lookup_ids
        else []
    )
    stable = []
    for participant in current:
        if participant.student_id in spoof_ids and participant.stable_at is None:
            # Immediately wipe unconfirmed hit streak when spoof is detected
            participant.hits = []
            continue
        if participant.student_id not in verified_matches:
            continue
        if participant.stable_at is not None:
            continue
        participant.hits = [hit for hit in participant.hits if hit >= cutoff] + [stamp]
        if len(participant.hits) >= 3:
            participant.stable_at = now
            participant.proposal = "late" if now > deadline else "present"
            participant.hits = []
            stable.append({"student_id": participant.student_id, "proposal": participant.proposal,
                           "stable_at": as_utc(now)})
    allowed = {row.student_id for row in current}
    db.commit()
    return stable, allowed


def save_results(db, session_id, payload, actor):
    begin_write(db)
    validate_actor(db, actor, ('admin', 'teacher'))
    session = get_session(db, session_id, actor)
    run = get_run(db, session_id)
    if run.state not in {"review", "saved"}:
        raise ApiError(409, "attendance_not_finished", "Hãy kết thúc buổi trước khi lưu.")
    roster = {row.student_id: row for row in db.scalars(select(AttendanceParticipant).where(
        AttendanceParticipant.session_id == session_id))}
    wanted = {item.student_id: item.status for item in payload.results}
    if len(wanted) != len(payload.results) or roster.keys() != wanted.keys():
        raise ApiError(422, "attendance_results_incomplete", "Cần đúng một trạng thái xác nhận cho mỗi sinh viên.")
    existing = {row.student_id: row for row in db.scalars(select(AttendanceRecord).where(
        AttendanceRecord.session_id == session_id))}
    same = {key: item.status for key, item in existing.items()} == wanted
    if run.state == "saved" and same:
        db.commit()
        return detail(db, session_id, actor)
    if run.revision != payload.revision:
        raise ApiError(409, "attendance_revision_conflict", "Kết quả đã được cập nhật. Hãy nạp lại trước khi sửa.")
    for student_id, status in wanted.items():
        record = existing.get(student_id)
        previous = record.status if record else None
        if previous == status:
            continue
        if record is None:
            record = AttendanceRecord(session_id=session_id, student_id=student_id)
        record.status = status
        record.confirmation_method = "face" if previous is None and roster[student_id].proposal == status else "manual"
        db.add(record)
        db.add(AttendanceChange(session_id=session_id, student_id=student_id, previous=previous,
                                status=status, actor=actor.username))
    run.revision += 1
    run.state = "saved"
    session.status = "closed"
    db.commit()
    return detail(db, session_id, actor)


def csv_cell(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


def export_csv(db, session_id, actor):
    content = detail(db, session_id, actor)
    if content["state"] != "saved":
        raise ApiError(409, "attendance_not_saved", "Chỉ xuất buổi đã xác nhận.")
    offset = timezone(timedelta(minutes=settings.attendance_offset_minutes))
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["class_code", "subject", "session_id", "starts_at", "student_code", "full_name", "status", "stable_at"])
    for row in content["participants"]:
        timestamp = row["stable_at"]
        writer.writerow([csv_cell(content["class_code"]), csv_cell(content["subject"]), session_id,
            content["starts_at"].astimezone(offset).isoformat(),
            csv_cell(row["student_code"]), csv_cell(row["full_name"]),
            row["official"], timestamp.astimezone(offset).isoformat() if timestamp else ""])
    return "\ufeff" + output.getvalue()
