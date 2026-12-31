"""Isolated Demo Account provisioning, read/preview scope, and backend write guards.

Security invariants:
- The Demo Account is ALWAYS a dedicated ``teacher`` account (``legacy_source='demo'``),
  NEVER an ``admin`` account, and NEVER shares credentials with any real user.
- Its ``TeacherClass`` assignment is strictly restricted to the isolated ``DEMO-AI01``
  class containing only fictional demo students and sample sessions.
- All destructive or persistent write endpoints are blocked at the backend via
  ``require_session`` + ``is_demo_write_allowed`` (fail-closed allowlist).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import re

from sqlalchemy import delete, select

from .. import database as db_mod
from ..database import begin_write
from ..models import (
    Account,
    AttendanceParticipant,
    AttendanceRecord,
    AttendanceRun,
    AttendanceSession,
    Class,
    ClassSubject,
    Cohort,
    LivenessAuditEvent,
    Major,
    Student,
    Subject,
    TeacherClass,
)
from ..security import hash_password, login_key


DEMO_LEGACY_SOURCE = "demo"
DEMO_COHORT_CODE = "DEMO"
DEMO_MAJOR_CODE = "DEMO"
DEMO_SUBJECT_CODE = "DEMO101"
DEMO_CLASS_CODE = "DEMO-AI01"

DEFAULT_DEMO_USERNAME = "demo_giangvien"
DEFAULT_DEMO_PASSWORD = "AttendixDemo@2026"

_DEMO_STUDENTS = (
    ("DEMO001", "Nguyễn Minh Anh (Demo)", "demo001@demo.attendix.edu.vn"),
    ("DEMO002", "Trần Hoàng Nam (Demo)", "demo002@demo.attendix.edu.vn"),
    ("DEMO003", "Lê Thảo Vy (Demo)", "demo003@demo.attendix.edu.vn"),
    ("DEMO004", "Phạm Quốc Bảo (Demo)", "demo004@demo.attendix.edu.vn"),
    ("DEMO005", "Võ Ngọc Hân (Demo)", "demo005@demo.attendix.edu.vn"),
)

# Strict backend allowlist for Demo Account HTTP write requests.
# Every other POST/PUT/PATCH/DELETE endpoint returns 403 demo_account_restricted.
_DEMO_ALLOWED_WRITES = (
    ("POST", re.compile(r"^/api/auth/logout/?$")),
    ("POST", re.compile(r"^/api/attendance/sessions/[0-9]+/initialize/?$")),
    ("POST", re.compile(r"^/api/attendance/sessions/[0-9]+/actions/?$")),
    ("POST", re.compile(r"^/api/attendance/sessions/[0-9]+/frames/?$")),
    ("POST", re.compile(r"^/api/attendance/sessions/[0-9]+/liveness-challenge/?$")),
    ("POST", re.compile(r"^/api/remote-vision/pairings/?$")),
    ("POST", re.compile(r"^/api/remote-vision/pairings/[A-Za-z0-9-]+/revoke/?$")),
)


def demo_account_enabled() -> bool:
    """Enabled by default in production/runtime; opt-in during unrelated pytest suites."""
    raw = os.getenv("DEMO_ACCOUNT_ENABLED")
    if raw is not None and raw.strip() != "":
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    return True


def demo_username() -> str:
    value = os.getenv("DEMO_ACCOUNT_USERNAME", DEFAULT_DEMO_USERNAME).strip()
    return value or DEFAULT_DEMO_USERNAME


def demo_password() -> str:
    value = os.getenv("DEMO_ACCOUNT_PASSWORD", DEFAULT_DEMO_PASSWORD)
    return value if len(value) >= 12 else DEFAULT_DEMO_PASSWORD


def is_demo_write_allowed(method: str, path: str) -> bool:
    method_upper = (method or "").upper()
    clean_path = (path or "").split("?", 1)[0]
    for allowed_method, pattern in _DEMO_ALLOWED_WRITES:
        if method_upper == allowed_method and pattern.fullmatch(clean_path):
            return True
    return False


def _ensure_demo_in_db(db) -> Account | None:
    if not demo_account_enabled():
        return None
    if db.scalar(select(Account.id).where(Account.role == "admin").limit(1)) is None:
        return None

    username = demo_username()
    key = login_key(username)
    password = demo_password()

    existing = db.scalar(select(Account).where(Account.legacy_source == DEMO_LEGACY_SOURCE))
    if existing is not None:
        # Never elevate or alter a non-teacher account
        if existing.role != "teacher":
            return None
        # Keep demo class link intact; do not re-hash on every request
        demo_cls = db.scalar(select(Class).where(Class.class_code == DEMO_CLASS_CODE))
        if demo_cls is not None:
            linked = db.scalars(
                select(TeacherClass.class_id).where(TeacherClass.teacher_id == existing.id)
            ).all()
            if linked == [demo_cls.id]:
                return existing

    begin_write(db)
    demo_account = db.scalar(select(Account).where(Account.legacy_source == DEMO_LEGACY_SOURCE))
    if demo_account is None:
        conflict = db.scalar(
            select(Account).where(Account.login_key == key, Account.status != "rejected")
        )
        if conflict is not None:
            # Never hijack an existing real admin/teacher/student account
            db.rollback()
            return None
        demo_account = Account(
            username=username,
            login_key=key,
            role="teacher",
            status="active",
            password_hash=hash_password(password),
            full_name="Giảng viên Demo",
            legacy_source=DEMO_LEGACY_SOURCE,
            legacy_roster=False,
        )
        db.add(demo_account)
        db.flush()
    elif demo_account.role != "teacher":
        db.rollback()
        return None

    cohort = db.scalar(select(Cohort).where(Cohort.code == DEMO_COHORT_CODE))
    if cohort is None:
        cohort = Cohort(code=DEMO_COHORT_CODE, name="Khóa Demo (Minh họa)")
        db.add(cohort)
        db.flush()

    major = db.scalar(select(Major).where(Major.code == DEMO_MAJOR_CODE))
    if major is None:
        major = Major(code=DEMO_MAJOR_CODE, name="Công nghệ Thông tin (Demo)")
        db.add(major)
        db.flush()

    subject = db.scalar(select(Subject).where(Subject.code == DEMO_SUBJECT_CODE))
    if subject is None:
        subject = Subject(code=DEMO_SUBJECT_CODE, name="Trí tuệ Nhân tạo Ứng dụng (Demo)")
        db.add(subject)
        db.flush()

    classroom = db.scalar(select(Class).where(Class.class_code == DEMO_CLASS_CODE))
    if classroom is None:
        classroom = Class(
            class_code=DEMO_CLASS_CODE,
            name="Lớp Điểm Danh Demo — AI01",
            major_id=major.id,
            cohort_id=cohort.id,
        )
        db.add(classroom)
        db.flush()

    if db.get(ClassSubject, (classroom.id, subject.id)) is None:
        db.add(ClassSubject(class_id=classroom.id, subject_id=subject.id))
        db.flush()

    # Enforce strict isolation: Demo teacher ONLY has access to DEMO-AI01
    db.execute(delete(TeacherClass).where(TeacherClass.teacher_id == demo_account.id))
    db.add(TeacherClass(teacher_id=demo_account.id, class_id=classroom.id))
    db.flush()

    # Seed isolated demo students (idempotent)
    demo_students: list[Student] = []
    for code, full_name, email in _DEMO_STUDENTS:
        student = db.scalar(select(Student).where(Student.student_code == code))
        if student is None:
            student = Student(
                student_code=code,
                full_name=full_name,
                email=email,
                class_id=classroom.id,
            )
            db.add(student)
            db.flush()
        demo_students.append(student)

    # Seed sample attendance sessions once so Dashboard, History, Excel Export, and Live Attendance work immediately
    existing_sessions = db.scalar(
        select(AttendanceSession.id).where(AttendanceSession.class_id == classroom.id).limit(1)
    )
    if existing_sessions is None:
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
        base_day = now_utc.replace(hour=0, minute=30)  # 07:30 UTC+7

        # Session 1 (2 days ago — saved)
        s1_start = base_day - timedelta(days=2)
        s1 = AttendanceSession(class_id=classroom.id, subject_id=subject.id, starts_at=s1_start, status="closed")
        db.add(s1)
        db.flush()
        db.add(AttendanceRun(session_id=s1.id, state="saved", late_minutes=15, window_seconds=8, revision=1))
        db.flush()
        s1_plan = [
            ("present", "face", s1_start + timedelta(minutes=2, seconds=12), "LIVE_VERIFIED"),
            ("present", "face", s1_start + timedelta(minutes=3, seconds=40), "LIVE_VERIFIED"),
            ("present", "face", s1_start + timedelta(minutes=4, seconds=5), "LIVE_VERIFIED"),
            ("late", "face", s1_start + timedelta(minutes=18, seconds=22), "LIVE_VERIFIED"),
            ("absent", "manual", None, None),
        ]
        for st, (status, method, stable_at, lv_status) in zip(demo_students, s1_plan):
            db.add(AttendanceParticipant(session_id=s1.id, student_id=st.id, proposal=status if method == "face" else None, stable_at=stable_at))
            db.add(AttendanceRecord(session_id=s1.id, student_id=st.id, status=status, confirmation_method=method))
            if lv_status:
                db.add(
                    LivenessAuditEvent(
                        session_id=s1.id,
                        student_id=st.id,
                        actor_id=demo_account.id,
                        actor_username=demo_account.username,
                        event_type="liveness_verified",
                        liveness_status=lv_status,
                        mode="enforced",
                        camera_source="local",
                        reason_code="demo_sample",
                    )
                )

        # Session 2 (yesterday — saved)
        s2_start = base_day - timedelta(days=1)
        s2 = AttendanceSession(class_id=classroom.id, subject_id=subject.id, starts_at=s2_start, status="closed")
        db.add(s2)
        db.flush()
        db.add(AttendanceRun(session_id=s2.id, state="saved", late_minutes=15, window_seconds=8, revision=1))
        db.flush()
        s2_plan = [
            ("present", "face", s2_start + timedelta(minutes=1, seconds=35), "LIVE_VERIFIED"),
            ("present", "face", s2_start + timedelta(minutes=2, seconds=48), "LIVE_VERIFIED"),
            ("late", "face", s2_start + timedelta(minutes=17, seconds=10), "LIVE_VERIFIED"),
            ("present", "face", s2_start + timedelta(minutes=5, seconds=4), "LIVE_VERIFIED"),
            ("excused", "manual", None, None),
        ]
        for st, (status, method, stable_at, lv_status) in zip(demo_students, s2_plan):
            db.add(AttendanceParticipant(session_id=s2.id, student_id=st.id, proposal=status if method == "face" else None, stable_at=stable_at))
            db.add(AttendanceRecord(session_id=s2.id, student_id=st.id, status=status, confirmation_method=method))
            if lv_status:
                db.add(
                    LivenessAuditEvent(
                        session_id=s2.id,
                        student_id=st.id,
                        actor_id=demo_account.id,
                        actor_username=demo_account.username,
                        event_type="liveness_verified",
                        liveness_status=lv_status,
                        mode="enforced",
                        camera_source="local",
                        reason_code="demo_sample",
                    )
                )

        # Session 3 (today — ready for live camera preview in Command Center)
        s3_start = base_day
        s3 = AttendanceSession(class_id=classroom.id, subject_id=subject.id, starts_at=s3_start, status="open")
        db.add(s3)
        db.flush()
        db.add(AttendanceRun(session_id=s3.id, state="ready", late_minutes=15, window_seconds=8, revision=0))
        db.flush()
        for st in demo_students:
            db.add(AttendanceParticipant(session_id=s3.id, student_id=st.id))

    db.commit()
    return demo_account


def ensure_demo_environment(db=None) -> Account | None:
    if not demo_account_enabled():
        return None
    if db is not None:
        return _ensure_demo_in_db(db)
    with db_mod.SessionLocal() as owned_db:
        return _ensure_demo_in_db(owned_db)


def demo_autofill_payload(db) -> dict:
    """Return safe public Demo AutoFill metadata; NEVER returns real Admin or personal credentials."""
    if not demo_account_enabled():
        return {"enabled": False}
    account = _ensure_demo_in_db(db)
    if (
        account is None
        or account.status != "active"
        or account.role != "teacher"
        or account.legacy_source != DEMO_LEGACY_SOURCE
    ):
        return {"enabled": False}
    return {
        "enabled": True,
        "username": account.username,
        "password": demo_password(),
    }
