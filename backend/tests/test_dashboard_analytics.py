"""Backend tests for Obsidian Analytics Dashboard (/api/dashboard?range=7d|30d|6m):
- Strict Admin vs Lecturer RBAC scoping
- Official confirmed attendance formula (unconfirmed AI proposals excluded)
- No-data day (rate=None) vs 0.0% day (rate=0.0)
- 7d / 30d / 6m range aggregation & class_analytics sorting + attention threshold
- Today's sessions official progress
- Recent activities real data & Admin-only FaceReviewEvent isolation
- Soft-deleted student excluded from active count while preserving historical records
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient


@pytest.fixture()
def dash_env(tmp_path, monkeypatch):
    db_path = tmp_path / "dashboard-analytics-test.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "0")
    monkeypatch.setenv("FACE_DATA_KEY", "b2" * 32)

    from backend.app import database as db_mod
    from backend.app import main as main_mod
    from backend.app import migrations
    from backend.app.config import settings
    from backend.app.models import (
        Account,
        AttendanceChange,
        AttendanceParticipant,
        AttendanceRecord,
        AttendanceRun,
        AttendanceSession,
        Class,
        ClassSubject,
        Cohort,
        FaceReviewEvent,
        Major,
        Student,
        Subject,
        TeacherClass,
    )
    from backend.app.routers import dashboard as dash_router
    from backend.app.security import hash_password

    test_engine = create_engine(URL.create("sqlite", database=str(db_path)), hide_parameters=True)
    SessionLocal = sessionmaker(bind=test_engine)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", SessionLocal)
    isolated_settings = replace(settings, database_path=db_path, face_data_key="b2" * 32, attendance_offset_minutes=420)
    monkeypatch.setattr(main_mod, "settings", isolated_settings)
    monkeypatch.setattr(dash_router, "settings", isolated_settings)

    migrations.migrate_academic_schema(test_engine, db_mod.Base.metadata)

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    # Build UTC times guaranteed to fall on local today, 2 days ago, 15 days ago, 60 days ago
    offset_td = timedelta(minutes=420)
    local_today = (now_utc + offset_td).date()
    local_today_noon_utc = datetime(local_today.year, local_today.month, local_today.day, 9, 0, 0) - offset_td
    two_days_ago_utc = local_today_noon_utc - timedelta(days=2)
    fifteen_days_ago_utc = local_today_noon_utc - timedelta(days=15)
    sixty_days_ago_utc = local_today_noon_utc - timedelta(days=60)

    with SessionLocal() as db:
        admin = Account(username="dash_admin", login_key="dash_admin", password_hash=hash_password("AdminPass!123"), role="admin", status="active")
        teacher = Account(username="dash_teacher", login_key="dash_teacher", password_hash=hash_password("TeachPass!123"), role="teacher", status="active")
        student_acc = Account(username="dash_student", login_key="dash_student", password_hash=hash_password("StudPass!123"), role="student", status="active")
        db.add_all([admin, teacher, student_acc])

        cohort = Cohort(code="K26", name="Khóa 2026")
        major = Major(code="CNTT", name="Công nghệ thông tin")
        db.add_all([cohort, major])
        db.flush()

        cls_a = Class(class_code="D26-A", name="CNTT Lớp A", cohort_id=cohort.id, major_id=major.id)
        cls_b = Class(class_code="D26-B", name="CNTT Lớp B", cohort_id=cohort.id, major_id=major.id)
        subj_1 = Subject(code="AI101", name="Trí tuệ nhân tạo")
        subj_2 = Subject(code="CV202", name="Thị giác máy tính")
        db.add_all([cls_a, cls_b, subj_1, subj_2])
        db.flush()

        db.add(TeacherClass(teacher_id=teacher.id, class_id=cls_a.id))
        db.add_all([
            ClassSubject(class_id=cls_a.id, subject_id=subj_1.id),
            ClassSubject(class_id=cls_b.id, subject_id=subj_2.id),
        ])

        # Students in Class A (2 active + 1 soft-deleted) and Class B (2 active)
        sa1 = Student(student_code="SVA01", full_name="Nguyễn Văn An", class_id=cls_a.id, created_at=now_utc - timedelta(days=1))
        sa2 = Student(student_code="SVA02", full_name="Trần Thị Bình", class_id=cls_a.id, created_at=now_utc - timedelta(days=1))
        sa_del = Student(
            student_code="SVA03",
            full_name="Lê Đã Xóa",
            class_id=cls_a.id,
            created_at=now_utc - timedelta(days=2),
            is_deleted=True,
            deleted_at=now_utc - timedelta(hours=1),
        )
        sb1 = Student(student_code="SVB01", full_name="Phạm Minh Châu", class_id=cls_b.id, created_at=now_utc - timedelta(days=1))
        sb2 = Student(student_code="SVB02", full_name="Hoàng Quốc Dũng", class_id=cls_b.id, created_at=now_utc - timedelta(days=1))
        db.add_all([sa1, sa2, sa_del, sb1, sb2])
        db.flush()

        # Session 1 (Class A, TODAY, saved): 1 present, 1 late, 1 excused -> 2/2 = 100%
        sess_a_today = AttendanceSession(class_id=cls_a.id, subject_id=subj_1.id, starts_at=local_today_noon_utc, status="closed")
        # Session 2 (Class A, TODAY, running — unconfirmed AI proposal MUST NOT enter official stats)
        sess_a_live = AttendanceSession(class_id=cls_a.id, subject_id=subj_1.id, starts_at=local_today_noon_utc + timedelta(hours=2), status="open")
        # Session 3 (Class A, 2 days ago, saved, genuine 0% day): 2 absent -> 0/2 = 0.0%
        sess_a_zero = AttendanceSession(class_id=cls_a.id, subject_id=subj_1.id, starts_at=two_days_ago_utc, status="closed")
        # Session 4 (Class B, 2 days ago, saved): 1 present, 1 absent -> 1/2 = 50% (< 75% needs_attention)
        sess_b_recent = AttendanceSession(class_id=cls_b.id, subject_id=subj_2.id, starts_at=two_days_ago_utc, status="closed")
        # Session 5 (Class A, 15 days ago, saved — only in 30d & 6m): 2 present -> 2/2 = 100%
        sess_a_15d = AttendanceSession(class_id=cls_a.id, subject_id=subj_1.id, starts_at=fifteen_days_ago_utc, status="closed")
        # Session 6 (Class B, 60 days ago, saved — only in 6m): 2 present -> 2/2 = 100%
        sess_b_60d = AttendanceSession(class_id=cls_b.id, subject_id=subj_2.id, starts_at=sixty_days_ago_utc, status="closed")
        db.add_all([sess_a_today, sess_a_live, sess_a_zero, sess_b_recent, sess_a_15d, sess_b_60d])
        db.flush()

        db.add_all([
            AttendanceRun(session_id=sess_a_today.id, state="saved"),
            AttendanceRun(session_id=sess_a_live.id, state="running"),
            AttendanceRun(session_id=sess_a_zero.id, state="saved"),
            AttendanceRun(session_id=sess_b_recent.id, state="saved"),
            AttendanceRun(session_id=sess_a_15d.id, state="saved"),
            AttendanceRun(session_id=sess_b_60d.id, state="saved"),
        ])
        db.flush()

        # Unconfirmed AI proposal on running session (must NOT count in distribution/trend)
        db.add(AttendanceParticipant(session_id=sess_a_live.id, student_id=sa1.id, proposal="present"))
        db.add(AttendanceParticipant(session_id=sess_a_live.id, student_id=sa2.id, proposal=None))

        # Confirmed records
        db.add_all([
            # sess_a_today: present + late + excused (for soft-deleted student)
            AttendanceRecord(session_id=sess_a_today.id, student_id=sa1.id, status="present", confirmation_method="manual"),
            AttendanceRecord(session_id=sess_a_today.id, student_id=sa2.id, status="late", confirmation_method="manual"),
            AttendanceRecord(session_id=sess_a_today.id, student_id=sa_del.id, status="excused", confirmation_method="manual"),
            # sess_a_zero (2 days ago): 0% genuine attendance
            AttendanceRecord(session_id=sess_a_zero.id, student_id=sa1.id, status="absent", confirmation_method="manual"),
            AttendanceRecord(session_id=sess_a_zero.id, student_id=sa2.id, status="absent", confirmation_method="manual"),
            # sess_b_recent (2 days ago): 50%
            AttendanceRecord(session_id=sess_b_recent.id, student_id=sb1.id, status="present", confirmation_method="manual"),
            AttendanceRecord(session_id=sess_b_recent.id, student_id=sb2.id, status="absent", confirmation_method="manual"),
            # sess_a_15d: 100%
            AttendanceRecord(session_id=sess_a_15d.id, student_id=sa1.id, status="present", confirmation_method="manual"),
            AttendanceRecord(session_id=sess_a_15d.id, student_id=sa2.id, status="present", confirmation_method="manual"),
            # sess_b_60d: 100%
            AttendanceRecord(session_id=sess_b_60d.id, student_id=sb1.id, status="present", confirmation_method="manual"),
            AttendanceRecord(session_id=sess_b_60d.id, student_id=sb2.id, status="present", confirmation_method="manual"),
        ])

        # Manual attendance change & Admin-only FaceReviewEvent
        db.add(
            AttendanceChange(
                session_id=sess_a_today.id,
                student_id=sa2.id,
                previous="absent",
                status="late",
                actor="dash_teacher",
                changed_at=now_utc - timedelta(minutes=10),
            )
        )
        db.add(
            FaceReviewEvent(
                student_id=sa1.id,
                action="approve",
                actor_id=admin.id,
                reason="Đạt chuẩn sinh trắc",
                revision=1,
                created_at=now_utc + timedelta(seconds=5),
            )
        )
        db.commit()

    with TestClient(main_mod.app) as client:
        yield {
            "client": client,
            "local_today_key": local_today.isoformat(),
            "two_days_ago_key": (local_today - timedelta(days=2)).isoformat(),
            "one_day_ago_key": (local_today - timedelta(days=1)).isoformat(),
        }


def _login(client: TestClient, username: str, password: str):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text


def test_dashboard_auth_guards(dash_env):
    client = dash_env["client"]
    assert client.get("/api/dashboard").status_code == 401
    _login(client, "dash_student", "StudPass!123")
    assert client.get("/api/dashboard").status_code == 403


def test_dashboard_teacher_rbac_and_exact_metrics(dash_env):
    client = dash_env["client"]
    _login(client, "dash_teacher", "TeachPass!123")

    r7 = client.get("/api/dashboard?range=7d")
    assert r7.status_code == 200, r7.text
    data = r7.json()

    # Soft-deleted student excluded from active count; Class B completely excluded
    assert data["students"] == 2
    assert data["classes"] == 1
    assert data["range"] == "7d"

    # 7d distribution for Class A ONLY (sess_a_today + sess_a_zero; running sess_a_live excluded!)
    dist = data["distribution"]
    assert dist["present"] == 1
    assert dist["late"] == 1
    assert dist["absent"] == 2
    assert dist["excused"] == 1
    assert dist["total"] == 5
    assert dist["attended"] == 2
    assert dist["eligible"] == 4
    assert dist["attendance_rate"] == 50.0

    # Trend points: 7 buckets; today=100.0%, yesterday=None (no data), 2 days ago=0.0% (genuine zero)
    pts = {p["key"]: p for p in data["trend"]["points"]}
    assert len(data["trend"]["points"]) == 7
    assert pts[dash_env["local_today_key"]]["rate"] == 100.0
    assert pts[dash_env["one_day_ago_key"]]["rate"] is None
    assert pts[dash_env["two_days_ago_key"]]["rate"] == 0.0
    assert data["trend"]["average_rate"] == 50.0

    # Today sessions for Class A ONLY (2 sessions: saved + running)
    today_codes = [s["class_code"] for s in data["today_sessions"]]
    assert today_codes == ["D26-A", "D26-A"]
    assert data["today_sessions"][0]["state"] == "saved"
    assert data["today_sessions"][0]["progress_percent"] == 100.0
    assert data["today_sessions"][1]["state"] == "running"
    # Running session has 0 confirmed records (AI proposal not counted as official confirmation)
    assert data["today_sessions"][1]["confirmed_count"] == 0
    assert data["today_sessions"][1]["progress_percent"] == 0.0

    # Class analytics: Class A ONLY, 50% < 75% -> needs_attention True
    assert len(data["class_analytics"]) == 1
    assert data["class_analytics"][0]["code"] == "D26-A"
    assert data["class_analytics"][0]["rate"] == 50.0
    assert data["class_analytics"][0]["needs_attention"] is True

    # Recent activities: NO Admin-only face_review event leaked to lecturer!
    kinds = {ev["kind"] for ev in data["recent_activities"]}
    assert "face_review" not in kinds
    assert "session_saved" in kinds or "attendance_change" in kinds

    # Switching to 30d includes sess_a_15d (+2 present) -> 4/6 = 66.7%
    r30 = client.get("/api/dashboard?range=30d")
    assert r30.status_code == 200
    d30 = r30.json()
    assert len(d30["trend"]["points"]) == 30
    assert d30["distribution"]["present"] == 3
    assert d30["distribution"]["attended"] == 4
    assert d30["distribution"]["eligible"] == 6
    assert d30["distribution"]["attendance_rate"] == 66.7


def test_dashboard_admin_full_scope_and_ranges(dash_env):
    client = dash_env["client"]
    _login(client, "dash_admin", "AdminPass!123")

    r7 = client.get("/api/dashboard?range=7d")
    assert r7.status_code == 200
    d7 = r7.json()

    # Admin sees active students across Class A (2) + Class B (2) = 4
    assert d7["students"] == 4
    assert d7["classes"] == 2
    assert len(d7["class_analytics"]) == 2

    # Admin sees FaceReviewEvent in recent_activities
    kinds = {ev["kind"] for ev in d7["recent_activities"]}
    assert "face_review" in kinds

    # 6m includes sess_b_60d (+2 present for Class B -> Class B: 3/4 = 75.0%, needs_attention=False)
    r6m = client.get("/api/dashboard?range=6m")
    assert r6m.status_code == 200
    d6m = r6m.json()
    assert len(d6m["trend"]["points"]) == 6
    assert d6m["class_analytics"][0]["code"] == "D26-B"
    assert d6m["class_analytics"][0]["rate"] == 75.0
    assert d6m["class_analytics"][0]["needs_attention"] is False
    assert d6m["class_analytics"][1]["code"] == "D26-A"
    assert d6m["class_analytics"][1]["rate"] == 66.7
    assert d6m["class_analytics"][1]["needs_attention"] is True
