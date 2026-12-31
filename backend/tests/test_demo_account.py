"""Security, strict data isolation, Admin UI access, and AutoFill API tests for Attendix Admin Demo."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from backend.app.services.demo import (
    DEFAULT_DEMO_PASSWORD,
    DEFAULT_DEMO_USERNAME,
    DEMO_CLASS_CODE,
    DEMO_COHORT_CODE,
    DEMO_MAJOR_CODE,
    DEMO_SUBJECT_CODE,
)


@pytest.fixture()
def admin_demo_env(tmp_path, monkeypatch):
    db_path = tmp_path / "admin-demo-security-test.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "0")
    monkeypatch.setenv("FACE_DATA_KEY", "a7" * 32)
    monkeypatch.setenv("DEMO_ACCOUNT_ENABLED", "1")
    monkeypatch.delenv("DEMO_ACCOUNT_USERNAME", raising=False)
    monkeypatch.delenv("DEMO_ACCOUNT_PASSWORD", raising=False)

    from backend.app import database as db_mod
    from backend.app import main as main_mod
    from backend.app import migrations
    from backend.app.config import settings
    from backend.app.models import (
        Account,
        AttendanceParticipant,
        AttendanceRecord,
        AttendanceRun,
        AttendanceSession,
        Class,
        ClassSubject,
        Cohort,
        FaceReview,
        Major,
        Student,
        StudentDeletionEvent,
        Subject,
        TeacherClass,
    )
    from backend.app.security import hash_password
    from backend.app.services import face_images as fi_service

    test_engine = create_engine(URL.create("sqlite", database=str(db_path)), hide_parameters=True)
    SessionLocal = sessionmaker(bind=test_engine)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", SessionLocal)
    monkeypatch.setattr(fi_service, "SessionLocal", SessionLocal)
    isolated = replace(settings, database_path=db_path, face_data_key="a7" * 32)
    monkeypatch.setattr(main_mod, "settings", isolated)
    monkeypatch.setattr(fi_service, "settings", isolated)

    migrations.migrate_academic_schema(test_engine, db_mod.Base.metadata)

    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    with SessionLocal() as db:
        real_admin = Account(
            username="real_admin_secret",
            login_key="real_admin_secret",
            password_hash=hash_password("SuperSecretAdmin!999"),
            role="admin",
            status="active",
            full_name="Quản trị viên Thật",
        )
        real_teacher = Account(
            username="real_teacher_01",
            login_key="real_teacher_01",
            password_hash=hash_password("RealTeacherPass!123"),
            role="teacher",
            status="active",
            full_name="TS. Giảng viên Thật",
        )
        real_student_reg = Account(
            username="real_pending@qnu.edu.vn",
            login_key="real_pending@qnu.edu.vn",
            password_hash=hash_password("RealStudentPass!123"),
            role="student",
            status="pending",
            full_name="Sinh viên Chờ Duyệt Thật",
            student_code="REAL9999",
        )
        cohort = Cohort(code="K46", name="Khóa 46 Thật")
        major = Major(code="KTPM", name="Kỹ thuật phần mềm")
        subj = Subject(code="SE301", name="Kiến trúc phần mềm")
        db.add_all([real_admin, real_teacher, real_student_reg, cohort, major, subj])
        db.flush()

        real_class = Class(class_code="REAL-SE46", name="Lớp Thật SE46", cohort_id=cohort.id, major_id=major.id)
        db.add(real_class)
        db.flush()
        db.add(TeacherClass(teacher_id=real_teacher.id, class_id=real_class.id))
        db.add(ClassSubject(class_id=real_class.id, subject_id=subj.id))

        real_st1 = Student(student_code="REAL0001", full_name="Sinh viên Thật 01", email="real1@qnu.edu.vn", class_id=real_class.id)
        real_st2 = Student(student_code="REAL0002", full_name="Sinh viên Thật 02", email="real2@qnu.edu.vn", class_id=real_class.id)
        db.add_all([real_st1, real_st2])
        db.flush()

        db.add(FaceReview(student_id=real_st1.id, status="pending_review"))
        db.add(
            StudentDeletionEvent(
                student_id=real_st2.id,
                actor_id=real_admin.id,
                actor_username=real_admin.username,
                actor_role="admin",
                action="soft_delete",
                scope="system",
                result="success",
            )
        )

        real_sess = AttendanceSession(class_id=real_class.id, subject_id=subj.id, starts_at=now, status="closed")
        db.add(real_sess)
        db.flush()
        db.add(AttendanceRun(session_id=real_sess.id, state="saved", revision=1))
        db.flush()
        for st in (real_st1, real_st2):
            db.add(AttendanceParticipant(session_id=real_sess.id, student_id=st.id, proposal="present", stable_at=now))
            db.add(AttendanceRecord(session_id=real_sess.id, student_id=st.id, status="present", confirmation_method="manual"))
        db.commit()

        real_ids = {
            "class_id": real_class.id,
            "student_id": real_st1.id,
            "session_id": real_sess.id,
            "reg_account_id": real_student_reg.id,
            "teacher_id": real_teacher.id,
        }

    with TestClient(main_mod.app) as client:
        yield {"client": client, "real_ids": real_ids}
    test_engine.dispose()


def test_auth_status_exposes_only_admin_demo_credentials_never_real_admin(admin_demo_env):
    client = admin_demo_env["client"]
    res = client.get("/api/auth/status")
    assert res.status_code == 200
    data = res.json()
    assert data["configured"] is True
    demo = data["demo_autofill"]
    assert demo["enabled"] is True
    assert demo["role"] == "admin"
    assert demo["username"] == DEFAULT_DEMO_USERNAME
    assert demo["password"] == DEFAULT_DEMO_PASSWORD
    # Never exposes real production admin
    assert demo["username"] != "real_admin_secret"
    assert demo["password"] != "SuperSecretAdmin!999"


def test_admin_demo_has_admin_role_full_isolated_data_and_strict_write_guards(admin_demo_env):
    client = admin_demo_env["client"]
    real = admin_demo_env["real_ids"]

    # 1. Login with Admin Demo AutoFill credentials -> role MUST be 'admin' (NOT 'teacher')
    login_res = client.post(
        "/api/auth/login",
        json={"username": DEFAULT_DEMO_USERNAME, "password": DEFAULT_DEMO_PASSWORD},
    )
    assert login_res.status_code == 200
    body = login_res.json()
    assert body["role"] == "admin"
    assert body["is_demo"] is True

    # 2. Admin UI endpoints succeed cleanly while returning ONLY isolated Demo data (ZERO real data!)
    # Classes
    classes_res = client.get("/api/classes")
    assert classes_res.status_code == 200
    class_items = classes_res.json()["items"]
    assert [c["class_code"] for c in class_items] == [DEMO_CLASS_CODE]
    demo_class_id = class_items[0]["id"]

    # Students
    students_res = client.get("/api/students", params={"page_size": 50})
    assert students_res.status_code == 200
    student_items = students_res.json()["items"]
    assert len(student_items) == 5
    assert all(s["student_code"].startswith("DEMO") for s in student_items)
    assert all("REAL" not in s["student_code"] for s in student_items)
    demo_student_id = student_items[0]["id"]

    # Academic catalogs (Majors, Cohorts, Subjects) -> ONLY DEMO items!
    assert [m["code"] for m in client.get("/api/majors").json()["items"]] == [DEMO_MAJOR_CODE]
    assert [c["code"] for c in client.get("/api/cohorts").json()["items"]] == [DEMO_COHORT_CODE]
    assert [s["code"] for s in client.get("/api/subjects").json()["items"]] == [DEMO_SUBJECT_CODE]

    # Accounts management UI (Teachers & Student Registrations) -> ZERO real accounts leaked!
    assert client.get("/api/accounts/teachers").json() == {"items": []}
    assert client.get("/api/accounts/registrations", params={"status": "pending"}).json()["items"] == []
    assert client.get(f"/api/accounts/registrations/{real['reg_account_id']}").status_code == 404

    # Face Review Queue -> ZERO real pending_review students leaked!
    fr_res = client.get("/api/face-reviews", params={"status": "all"})
    assert fr_res.status_code == 200
    assert all(item["student_code"].startswith("DEMO") for item in fr_res.json()["items"])
    assert client.get(f"/api/face-reviews/{real['student_id']}/events").status_code == 403
    assert client.get(f"/api/students/{real['student_id']}/face-review").status_code == 403
    assert client.get(f"/api/students/{real['student_id']}/face-images").status_code == 403

    # Deletion audit -> ZERO real admin deletion events leaked!
    assert client.get("/api/students/deletion-audit").json()["items"] == []

    # Direct access to real production class/student/session/subjects blocked!
    assert client.get(f"/api/classes/{real['class_id']}").status_code == 403
    assert client.get(f"/api/classes/{real['class_id']}/subjects").status_code == 403
    assert client.get(f"/api/students/{real['student_id']}").status_code == 403
    assert client.get(f"/api/attendance/sessions/{real['session_id']}").status_code == 404
    assert client.get(f"/api/attendance/sessions/{real['session_id']}/excel").status_code == 404

    # Dashboard & History & Excel Export work cleanly on isolated demo data
    dash = client.get("/api/dashboard", params={"range": "7d"}).json()
    assert dash["classes"] == 1
    assert dash["students"] == 5
    assert dash["subjects"] == 1

    hist = client.get("/api/attendance/sessions", params={"history": True}).json()["items"]
    assert len(hist) >= 2
    saved_demo_sid = hist[0]["id"]
    assert client.get(f"/api/attendance/sessions/{saved_demo_sid}/excel").status_code == 200

    ready_demo_sid = next(
        item["id"] for item in client.get("/api/attendance/sessions").json()["items"] if item["state"] == "ready"
    )

    # 3. ALL Admin write/config/delete mutations are BLOCKED at backend (403 demo_account_restricted)!
    blocked_calls = [
        client.put("/api/auth/password", json={"current_password": DEFAULT_DEMO_PASSWORD, "new_password": "HackedPassword!999"}),
        client.post("/api/students", json={"student_code": "HACK01", "full_name": "Injected", "email": "h@x.com", "class_id": demo_class_id}),
        client.delete(f"/api/students/{demo_student_id}"),
        client.delete(f"/api/students/{real['student_id']}"),
        client.post("/api/students/bulk-delete", json={"student_ids": [demo_student_id]}),
        client.post("/api/classes", json={"class_code": "HACK-CLS", "name": "Hack", "major_id": 1, "cohort_id": 1}),
        client.delete(f"/api/classes/{real['class_id']}"),
        client.post("/api/majors", json={"code": "HACK", "name": "Hacked Major"}),
        client.post("/api/accounts/teachers", json={"username": "evil_gv", "full_name": "Evil", "password": "EvilPassword!123", "class_ids": []}),
        client.put(f"/api/attendance/sessions/{ready_demo_sid}/liveness-mode", json={"mode": "off"}),
        client.put(f"/api/attendance/sessions/{saved_demo_sid}/results", json={"revision": 1, "results": []}),
        client.post(f"/api/attendance/sessions/{ready_demo_sid}/actions", json={"action": "finish"}),
    ]
    for resp in blocked_calls:
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
        assert resp.json()["error"]["code"] == "demo_account_restricted"

    # 4. Safe live-attendance preview & logout succeed
    assert client.post(
        f"/api/attendance/sessions/{ready_demo_sid}/actions",
        json={"action": "start", "camera_consent": True},
    ).status_code == 200
    assert client.post(
        f"/api/attendance/sessions/{ready_demo_sid}/actions",
        json={"action": "pause"},
    ).status_code == 200
    assert client.post("/api/auth/logout").status_code == 204


def test_real_admin_retains_full_production_access_and_kill_switch_works(admin_demo_env, monkeypatch):
    client = admin_demo_env["client"]
    real = admin_demo_env["real_ids"]

    r_admin = client.post(
        "/api/auth/login",
        json={"username": "real_admin_secret", "password": "SuperSecretAdmin!999"},
    )
    assert r_admin.status_code == 200
    assert r_admin.json()["role"] == "admin"
    assert r_admin.json()["is_demo"] is False

    # Real admin still sees real teachers, real registrations, and real classes
    assert any(t["username"] == "real_teacher_01" for t in client.get("/api/accounts/teachers").json()["items"])
    assert any(c["id"] == real["class_id"] for c in client.get("/api/classes").json()["items"])

    # Kill-switch disables demo autofill cleanly
    monkeypatch.setenv("DEMO_ACCOUNT_ENABLED", "0")
    assert client.get("/api/auth/status").json()["demo_autofill"] == {"enabled": False}
