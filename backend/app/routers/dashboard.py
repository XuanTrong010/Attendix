from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Query
from sqlalchemy import distinct, func, or_, select
from sqlalchemy.orm import joinedload

from ..config import settings
from ..models import (
    AttendanceChange,
    AttendanceParticipant,
    AttendanceRecord,
    AttendanceRun,
    AttendanceSession,
    Class,
    ClassJoinRequest,
    ClassSubject,
    FaceReviewEvent,
    Student,
    StudentDeletionEvent,
    Subject,
)
from ..security import RosterManager
from ..services.attendance import allowed_classes, as_utc, session_summary, utc_now
from .management import Db


router = APIRouter(tags=["dashboard"])

DashboardRange = Literal["7d", "30d", "6m"]
CLASS_WARNING_THRESHOLD = 75.0


def _local_now(offset_minutes: int) -> datetime:
    return utc_now() + timedelta(minutes=offset_minutes)


def _to_local(dt: datetime, offset_minutes: int) -> datetime:
    return dt + timedelta(minutes=offset_minutes)


def _month_keys(local_today: date, months: int = 6) -> list[tuple[int, int]]:
    year, month = local_today.year, local_today.month
    keys: list[tuple[int, int]] = []
    for _ in range(months):
        keys.append((year, month))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    keys.reverse()
    return keys


def _range_window(range_key: DashboardRange, offset_minutes: int) -> tuple[datetime, list[dict]]:
    """Return (utc_start_inclusive, ordered empty buckets) in configured local timezone."""
    local_today = _local_now(offset_minutes).date()
    offset = timedelta(minutes=offset_minutes)

    if range_key == "6m":
        months = _month_keys(local_today, 6)
        first_year, first_month = months[0]
        local_start = datetime(first_year, first_month, 1, 0, 0, 0)
        buckets = [
            {
                "key": f"{y:04d}-{m:02d}",
                "label": f"T{m}",
                "full_label": f"Tháng {m:02d}/{y:04d}",
                "attended": 0,
                "eligible": 0,
                "present": 0,
                "late": 0,
                "absent": 0,
                "excused": 0,
                "sessions": set(),
            }
            for y, m in months
        ]
        return local_start - offset, buckets

    days = 7 if range_key == "7d" else 30
    start_day = local_today - timedelta(days=days - 1)
    local_start = datetime(start_day.year, start_day.month, start_day.day, 0, 0, 0)
    buckets = []
    for i in range(days):
        d = start_day + timedelta(days=i)
        buckets.append(
            {
                "key": d.isoformat(),
                "label": d.strftime("%d/%m"),
                "full_label": d.strftime("%d/%m/%Y"),
                "attended": 0,
                "eligible": 0,
                "present": 0,
                "late": 0,
                "absent": 0,
                "excused": 0,
                "sessions": set(),
            }
        )
    return local_start - offset, buckets


def _build_recent_activities(db, actor, allowed_class_ids: set[int]) -> list[dict]:
    """Gather real, role-scoped, PII-safe system activities without exposing biometric data."""
    events: list[dict] = []

    # 1. Completed attendance sessions (most recent 5)
    saved_sessions = db.execute(
        select(AttendanceSession, AttendanceRun, Class.class_code, Subject.name)
        .join(Class, Class.id == AttendanceSession.class_id)
        .join(Subject, Subject.id == AttendanceSession.subject_id)
        .outerjoin(AttendanceRun, AttendanceRun.session_id == AttendanceSession.id)
        .where(
            AttendanceSession.class_id.in_(allowed_class_ids),
            or_(AttendanceRun.state == "saved", AttendanceRun.session_id.is_(None)),
            AttendanceSession.starts_at <= utc_now(),
        )
        .order_by(AttendanceSession.updated_at.desc(), AttendanceSession.id.desc())
        .limit(5)
    ).all()
    for sess, _run, class_code, subject_name in saved_sessions:
        rec_counts = dict(
            db.execute(
                select(AttendanceRecord.status, func.count())
                .where(AttendanceRecord.session_id == sess.id)
                .group_by(AttendanceRecord.status)
            ).all()
        )
        total_rec = sum(rec_counts.values())
        if total_rec == 0:
            continue
        attended = rec_counts.get("present", 0) + rec_counts.get("late", 0)
        events.append(
            {
                "id": f"session-saved-{sess.id}",
                "kind": "session_saved",
                "tone": "success",
                "title": "Hoàn thành phiên điểm danh",
                "description": f"{subject_name} · {class_code} ({attended}/{total_rec} có mặt/muộn)",
                "occurred_at": as_utc(sess.updated_at or sess.starts_at),
                "link": f"/diem-danh?buoi={sess.id}",
            }
        )

    # 2. Manual attendance adjustments (most recent 4)
    changes = db.execute(
        select(AttendanceChange, Class.class_code, Subject.name)
        .join(AttendanceSession, AttendanceSession.id == AttendanceChange.session_id)
        .join(Class, Class.id == AttendanceSession.class_id)
        .join(Subject, Subject.id == AttendanceSession.subject_id)
        .where(
            AttendanceSession.class_id.in_(allowed_class_ids),
            AttendanceChange.previous.is_not(None),
        )
        .order_by(AttendanceChange.changed_at.desc(), AttendanceChange.id.desc())
        .limit(4)
    ).all()
    for chg, class_code, subject_name in changes:
        events.append(
            {
                "id": f"att-change-{chg.id}",
                "kind": "attendance_change",
                "tone": "warning",
                "title": "Điều chỉnh kết quả điểm danh",
                "description": f"{subject_name} · {class_code} (bởi {chg.actor})",
                "occurred_at": as_utc(chg.changed_at),
                "link": f"/diem-danh?buoi={chg.session_id}",
            }
        )

    # 3. Newly added students (most recent 4 in scope)
    is_scoped = actor.role != "admin" or bool(getattr(actor, "is_demo", False))
    new_students = db.execute(
        select(Student.id, Student.student_code, Student.full_name, Student.created_at, Class.class_code)
        .outerjoin(Class, Class.id == Student.class_id)
        .where(
            Student.is_deleted.is_(False),
            Student.class_id.in_(allowed_class_ids) if is_scoped else True,
        )
        .order_by(Student.created_at.desc(), Student.id.desc())
        .limit(4)
    ).all()
    for sid, scode, sname, created_at, class_code in new_students:
        if created_at is None:
            continue
        suffix = f" · {class_code}" if class_code else ""
        events.append(
            {
                "id": f"student-new-{sid}",
                "kind": "student_created",
                "tone": "info",
                "title": "Đăng ký sinh viên mới",
                "description": f"{sname} ({scode}){suffix}",
                "occurred_at": as_utc(created_at),
                "link": "/sinh-vien",
            }
        )

    # 4. Student profile deletion / restore audit events (most recent 4)
    del_q = (
        select(StudentDeletionEvent, Student.student_code)
        .join(Student, Student.id == StudentDeletionEvent.student_id)
        .where(StudentDeletionEvent.result == "success")
    )
    if is_scoped:
        del_q = del_q.where(StudentDeletionEvent.actor_id == actor.account_id)
    for ev, scode in db.execute(del_q.order_by(StudentDeletionEvent.created_at.desc(), StudentDeletionEvent.id.desc()).limit(4)).all():
        action_title = {
            "soft_delete": "Xóa hồ sơ sinh viên",
            "remove_from_class": "Gỡ sinh viên khỏi lớp",
            "restore": "Khôi phục hồ sơ sinh viên",
            "delete_face_profile": "Xóa hồ sơ khuôn mặt",
        }.get(ev.action, "Cập nhật hồ sơ sinh viên")
        events.append(
            {
                "id": f"student-del-{ev.id}",
                "kind": "student_update",
                "tone": "primary" if ev.action == "restore" else "warning",
                "title": action_title,
                "description": f"Mã SV {scode} · bởi {ev.actor_username or 'Hệ thống'}",
                "occurred_at": as_utc(ev.created_at),
                "link": "/sinh-vien",
            }
        )

    # 5. Class join requests (most recent 4 in scope)
    join_reqs = db.execute(
        select(ClassJoinRequest, Student.student_code, Class.class_code)
        .join(Student, Student.id == ClassJoinRequest.student_id)
        .join(Class, Class.id == ClassJoinRequest.class_id)
        .where(ClassJoinRequest.class_id.in_(allowed_class_ids))
        .order_by(ClassJoinRequest.updated_at.desc(), ClassJoinRequest.id.desc())
        .limit(4)
    ).all()
    for req, scode, class_code in join_reqs:
        status_label = {
            "pending": "đang chờ duyệt",
            "approved": "đã chấp nhận",
            "rejected": "đã từ chối",
            "cancelled": "đã hủy",
        }.get(req.status, req.status)
        events.append(
            {
                "id": f"join-req-{req.id}",
                "kind": "join_request",
                "tone": "primary" if req.status == "pending" else "info",
                "title": "Yêu cầu tham gia lớp học",
                "description": f"SV {scode} → {class_code} ({status_label})",
                "occurred_at": as_utc(req.updated_at or req.created_at),
                "link": "/yeu-cau-lop",
            }
        )

    # 6. Face review approvals/decisions (Admin ONLY — never leaked to lecturers or outside Demo scope)
    if actor.role == "admin":
        face_ev_q = (
            select(FaceReviewEvent, Student.student_code)
            .join(Student, Student.id == FaceReviewEvent.student_id)
            .where(FaceReviewEvent.action.in_(("approve", "reject", "submit", "complete_deletion")))
        )
        if getattr(actor, "is_demo", False):
            face_ev_q = face_ev_q.where(Student.class_id.in_(allowed_class_ids))
        face_events = db.execute(
            face_ev_q
            .order_by(FaceReviewEvent.created_at.desc(), FaceReviewEvent.id.desc())
            .limit(4)
        ).all()
        for fev, scode in face_events:
            fev_title = {
                "approve": "Phê duyệt hồ sơ khuôn mặt",
                "reject": "Từ chối hồ sơ khuôn mặt",
                "submit": "Hồ sơ khuôn mặt chờ duyệt",
                "complete_deletion": "Ghi nhận xóa dữ liệu khuôn mặt",
            }.get(fev.action, "Cập nhật hồ sơ khuôn mặt")
            events.append(
                {
                    "id": f"face-rev-{fev.id}",
                    "kind": "face_review",
                    "tone": "success" if fev.action == "approve" else "primary",
                    "title": fev_title,
                    "description": f"Mã sinh viên {scode}",
                    "occurred_at": as_utc(fev.created_at),
                    "link": "/duyet-khuon-mat",
                }
            )

    events.sort(
        key=lambda item: item["occurred_at"] or datetime(1970, 1, 1, tzinfo=timezone.utc),
        reverse=True,
    )
    return events[:6]


@router.get("/dashboard")
def dashboard(
    db: Db,
    actor: RosterManager,
    range: DashboardRange = Query(default="7d"),
):
    offset_minutes = settings.attendance_offset_minutes
    classes_subq = select(Class.id).where(allowed_classes(actor))
    allowed_class_ids = set(db.scalars(classes_subq).all())
    sessions = select(AttendanceSession).where(AttendanceSession.class_id.in_(classes_subq))
    students = select(func.count(Student.id)).where(Student.is_deleted.is_(False))
    subjects = select(func.count(Subject.id))
    if actor.role != "admin" or getattr(actor, "is_demo", False):
        students = students.where(Student.class_id.in_(classes_subq))
        subjects = select(func.count(distinct(ClassSubject.subject_id))).where(ClassSubject.class_id.in_(classes_subq))

    # Overall confirmed historical stats (preserved 100% for KPI & backward compatibility)
    confirmed = (
        select(
            AttendanceSession.class_id,
            AttendanceSession.subject_id,
            func.count().filter(AttendanceRecord.status.in_(("present", "late"))).label("attended"),
            func.count().filter(AttendanceRecord.status != "excused").label("eligible"),
        )
        .select_from(AttendanceRecord)
        .join(AttendanceSession, AttendanceSession.id == AttendanceRecord.session_id)
        .outerjoin(AttendanceRun, AttendanceRun.session_id == AttendanceSession.id)
        .where(
            AttendanceSession.class_id.in_(classes_subq),
            or_(AttendanceRun.state == "saved", AttendanceRun.session_id.is_(None)),
        )
        .group_by(AttendanceSession.class_id, AttendanceSession.subject_id)
        .cte("confirmed")
    )

    def breakdown(entity, foreign_key, code):
        rows = db.execute(
            select(entity.id, code, entity.name, func.sum(confirmed.c.attended), func.sum(confirmed.c.eligible))
            .join(confirmed, foreign_key == entity.id)
            .group_by(entity.id, code, entity.name)
            .having(func.sum(confirmed.c.eligible) > 0)
            .order_by(code)
        )
        return [
            {"id": entity_id, "code": label, "name": name, "attended": attended, "eligible": eligible}
            for entity_id, label, name, attended, eligible in rows
        ]

    by_class = breakdown(Class, confirmed.c.class_id, Class.class_code)
    by_subject = breakdown(Subject, confirmed.c.subject_id, Subject.code)

    recent = db.execute(
        sessions.add_columns(AttendanceRun)
        .outerjoin(AttendanceRun, AttendanceRun.session_id == AttendanceSession.id)
        .options(
            joinedload(AttendanceSession.class_subject).joinedload(ClassSubject.classroom),
            joinedload(AttendanceSession.class_subject).joinedload(ClassSubject.subject),
        )
        .where(AttendanceSession.starts_at <= utc_now())
        .order_by(AttendanceSession.starts_at.desc(), AttendanceSession.id.desc())
        .limit(5)
    )

    # --- Range-scoped Analytics (Attendance Trend, Distribution, Class Analytics) ---
    utc_start, buckets = _range_window(range, offset_minutes)
    bucket_by_key = {b["key"]: b for b in buckets}

    dist_counts = {"present": 0, "late": 0, "absent": 0, "excused": 0}
    class_map: dict[int, dict] = {}
    range_session_ids: set[int] = set()

    if allowed_class_ids:
        range_rows = db.execute(
            select(
                AttendanceSession.id,
                AttendanceSession.starts_at,
                AttendanceSession.class_id,
                Class.class_code,
                Class.name,
                AttendanceRecord.status,
            )
            .select_from(AttendanceRecord)
            .join(AttendanceSession, AttendanceSession.id == AttendanceRecord.session_id)
            .join(Class, Class.id == AttendanceSession.class_id)
            .outerjoin(AttendanceRun, AttendanceRun.session_id == AttendanceSession.id)
            .where(
                AttendanceSession.class_id.in_(allowed_class_ids),
                AttendanceSession.starts_at >= utc_start,
                or_(AttendanceRun.state == "saved", AttendanceRun.session_id.is_(None)),
            )
        ).all()

        for sess_id, starts_at, cid, ccode, cname, status in range_rows:
            if status not in dist_counts:
                continue
            range_session_ids.add(sess_id)
            dist_counts[status] += 1

            local_dt = _to_local(starts_at, offset_minutes)
            bkey = f"{local_dt.year:04d}-{local_dt.month:02d}" if range == "6m" else local_dt.date().isoformat()
            bucket = bucket_by_key.get(bkey)
            if bucket is not None:
                bucket[status] += 1
                bucket["sessions"].add(sess_id)
                if status in ("present", "late"):
                    bucket["attended"] += 1
                if status != "excused":
                    bucket["eligible"] += 1

            cls_stat = class_map.setdefault(
                cid,
                {
                    "id": cid,
                    "code": ccode,
                    "name": cname,
                    "attended": 0,
                    "eligible": 0,
                    "present": 0,
                    "late": 0,
                    "absent": 0,
                    "excused": 0,
                    "sessions": set(),
                },
            )
            cls_stat[status] += 1
            cls_stat["sessions"].add(sess_id)
            if status in ("present", "late"):
                cls_stat["attended"] += 1
            if status != "excused":
                cls_stat["eligible"] += 1

    trend_points = []
    trend_attended = 0
    trend_eligible = 0
    for b in buckets:
        trend_attended += b["attended"]
        trend_eligible += b["eligible"]
        rate_val = round(100.0 * b["attended"] / b["eligible"], 1) if b["eligible"] > 0 else None
        trend_points.append(
            {
                "key": b["key"],
                "label": b["label"],
                "full_label": b["full_label"],
                "rate": rate_val,
                "attended": b["attended"],
                "eligible": b["eligible"],
                "present": b["present"],
                "late": b["late"],
                "absent": b["absent"],
                "excused": b["excused"],
                "sessions_count": len(b["sessions"]),
            }
        )

    trend_avg = round(100.0 * trend_attended / trend_eligible, 1) if trend_eligible > 0 else None

    dist_total = sum(dist_counts.values())
    dist_attended = dist_counts["present"] + dist_counts["late"]
    dist_eligible = dist_counts["present"] + dist_counts["late"] + dist_counts["absent"]
    dist_rate = round(100.0 * dist_attended / dist_eligible, 1) if dist_eligible > 0 else None

    class_analytics = []
    for item in class_map.values():
        if item["eligible"] <= 0:
            continue
        cls_rate = round(100.0 * item["attended"] / item["eligible"], 1)
        class_analytics.append(
            {
                "id": item["id"],
                "code": item["code"],
                "name": item["name"],
                "attended": item["attended"],
                "eligible": item["eligible"],
                "rate": cls_rate,
                "present": item["present"],
                "late": item["late"],
                "absent": item["absent"],
                "excused": item["excused"],
                "sessions_count": len(item["sessions"]),
                "needs_attention": cls_rate < CLASS_WARNING_THRESHOLD,
            }
        )
    class_analytics.sort(key=lambda row: (-row["rate"], -row["eligible"], row["code"]))

    # --- Today's Attendance Sessions (local calendar date) ---
    local_today = _local_now(offset_minutes).date()
    offset_td = timedelta(minutes=offset_minutes)
    today_utc_start = datetime(local_today.year, local_today.month, local_today.day, 0, 0, 0) - offset_td
    today_utc_end = today_utc_start + timedelta(days=1)

    today_sessions = []
    if allowed_class_ids:
        today_rows = db.execute(
            select(AttendanceSession, AttendanceRun, Class.class_code, Class.name, Subject.name)
            .join(Class, Class.id == AttendanceSession.class_id)
            .join(Subject, Subject.id == AttendanceSession.subject_id)
            .outerjoin(AttendanceRun, AttendanceRun.session_id == AttendanceSession.id)
            .where(
                AttendanceSession.class_id.in_(allowed_class_ids),
                AttendanceSession.starts_at >= today_utc_start,
                AttendanceSession.starts_at < today_utc_end,
            )
            .order_by(AttendanceSession.starts_at.asc(), AttendanceSession.id.asc())
        ).all()

        for sess, run, class_code, class_name, subject_name in today_rows:
            rec_rows = dict(
                db.execute(
                    select(AttendanceRecord.status, func.count())
                    .where(AttendanceRecord.session_id == sess.id)
                    .group_by(AttendanceRecord.status)
                ).all()
            )
            confirmed_count = sum(rec_rows.values())
            attended_count = rec_rows.get("present", 0) + rec_rows.get("late", 0)
            participant_count = db.scalar(
                select(func.count(AttendanceParticipant.student_id)).where(
                    AttendanceParticipant.session_id == sess.id
                )
            ) or 0
            if participant_count == 0:
                if confirmed_count > 0:
                    total_students = confirmed_count
                else:
                    total_students = db.scalar(
                        select(func.count(Student.id)).where(
                            Student.class_id == sess.class_id,
                            Student.is_deleted.is_(False),
                        )
                    ) or 0
            else:
                total_students = participant_count

            state = (
                run.state
                if run
                else ("saved" if confirmed_count > 0 else "review" if sess.status == "closed" else "ready")
            )
            # Official progress strictly based on confirmed AttendanceRecord vs eligible session roster
            progress_percent = round(100.0 * confirmed_count / total_students, 1) if total_students > 0 else 0.0
            today_sessions.append(
                {
                    "id": sess.id,
                    "class_id": sess.class_id,
                    "class_code": class_code,
                    "class_name": class_name,
                    "subject": subject_name,
                    "starts_at": as_utc(sess.starts_at),
                    "state": state,
                    "confirmed_count": confirmed_count,
                    "attended_count": attended_count,
                    "total_students": total_students,
                    "progress_percent": min(100.0, progress_percent),
                }
            )

    recent_activities = _build_recent_activities(db, actor, allowed_class_ids) if allowed_class_ids else []

    return {
        "students": db.scalar(students),
        "classes": db.scalar(select(func.count()).select_from(classes_subq.subquery())),
        "subjects": db.scalar(subjects),
        "sessions": db.scalar(select(func.count()).select_from(sessions.subquery())),
        "attended": sum(row["attended"] for row in by_class),
        "eligible": sum(row["eligible"] for row in by_class),
        "by_class": by_class,
        "by_subject": by_subject,
        "utc_offset_minutes": offset_minutes,
        "recent": [session_summary(db, session, run) for session, run in recent],
        "range": range,
        "trend": {
            "range": range,
            "average_rate": trend_avg,
            "attended": trend_attended,
            "eligible": trend_eligible,
            "sessions_count": len(range_session_ids),
            "points": trend_points,
        },
        "distribution": {
            "present": dist_counts["present"],
            "late": dist_counts["late"],
            "absent": dist_counts["absent"],
            "excused": dist_counts["excused"],
            "total": dist_total,
            "attended": dist_attended,
            "eligible": dist_eligible,
            "attendance_rate": dist_rate,
        },
        "today_sessions": today_sessions,
        "class_analytics": class_analytics,
        "class_warning_threshold": CLASS_WARNING_THRESHOLD,
        "recent_activities": recent_activities,
    }
