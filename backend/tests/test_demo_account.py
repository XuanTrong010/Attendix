"""Security, data isolation, RBAC, and AutoFill API tests for Attendix Demo Account."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from backend.app.services.demo import (
    DEFAULT_DEMO_PASSWORD,
    DEFAULT_DEMO_USERNAME,
    DEMO_CLASS_CODE,
)


@pytest.fixture()
def demo_env(tmp_path, monkeypatch):
    db_path = tmp_path / "demo-security-test.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "0")
    monkeypatch.setenv("FACE_DATA_KEY", "f6" * 32)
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
        Major,
        Student,
        Subject,
    )
    from backend.app.security import hash_password
    from backend.app.services import face_images as fi_service

    test_engine = create_engine(URL.create("sqlite", database=str(db_path)), hide_parameters=True)
    SessionLocal = sessionmaker(bind=test_engine)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", SessionLocal)
    monkeypatch.setattr(fi_service, "SessionLocal", SessionLocal)
    isolated = replace(settings, database_path=db_path, face_data_key="f6" * 32)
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
        cohort = Cohort(code="K46", name="Khóa 46 Thật")
        major = Major(code="KTPM", name="Kỹ thuật phần mềm")
        subj = Subject(code="SE301", name="Kiến trúc phần mềm")
        db.add_all([real_admin, cohort, major, subj])
        db.flush()

        real_class = Class(class_code="REAL-SE46", name="Lớp Thật SE46", cohort_id=cohort.id, major_id=major.id)
        db.add(real_class)
        db.flush()
        db.add(ClassSubject(class_id=real_class.id, subject_id=subj.id))

        real_st1 = Student(student_code="REAL0001", full_name="Sinh viên Thật 01", email="real1@qnu.edu.vn", class_id=real_class.id)
        real_st2 = Student(student_code="REAL0002", full_name="Sinh viên Thật 02", email="real2@qnu.edu.vn", class_id=real_class.id)
        db.add_all([real_st1, real_st2])
        db.flush()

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
        }

    with TestClient(main_mod.app) as client:
        yield {
            "client": client,
            "real_ids": real_ids,
            "SessionLocal": SessionLocal,
            "AttendanceSession": AttendanceSession,
            "AttendanceRun": AttendanceRun,
            "Class": Class,
            "Student": Student,
        }
    test_engine.dispose()


def test_auth_status_exposes_only_isolated_demo_credentials_never_admin(demo_env):
    client = demo_env["client"]
    res = client.get("/api/auth/status")
    assert res.status_code == 200
    data = res.json()
    assert data["configured"] is True
    demo = data["demo_autofill"]
    assert demo["enabled"] is True
    assert demo["username"] == DEFAULT_DEMO_USERNAME
    assert demo["password"] == DEFAULT_DEMO_PASSWORD
    # Never leaks real admin credentials
    assert demo["username"] != "real_admin_secret"
    assert demo["password"] != "SuperSecretAdmin!999"


def test_demo_account_strict_isolation_and_backend_write_guards(demo_env):
    client = demo_env["client"]
    real = demo_env["real_ids"]

    # 1. Login using autofilled demo credentials
    login_res = client.post(
        "/api/auth/login",
        json={"username": DEFAULT_DEMO_USERNAME, "password": DEFAULT_DEMO_PASSWORD},
    )
    assert login_res.status_code == 200
    login_body = login_res.json()
    assert login_body["role"] == "teacher"
    assert login_body["is_demo"] is True

    # 2. Demo account sees ONLY isolated DEMO-AI01 class & 5 demo students — ZERO real data!
    classes_res = client.get("/api/classes")
    assert classes_res.status_code == 200
    class_items = classes_res.json()["items"]
    assert len(class_items) == 1
    assert class_items[0]["class_code"] == DEMO_CLASS_CODE
    demo_class_id = class_items[0]["id"]

    students_res = client.get("/api/students", params={"page_size": 50})
    assert students_res.status_code == 200
    student_items = students_res.json()["items"]
    assert len(student_items) == 5
    assert all(s["student_code"].startswith("DEMO") for s in student_items)
    assert all("REAL" not in s["student_code"] for s in student_items)
    demo_student_id = student_items[0]["id"]

    # 3. Direct access attempts to real production class/student/session are blocked!
    assert client.get(f"/api/classes/{real['class_id']}").status_code == 403
    assert client.get(f"/api/students/{real['student_id']}").status_code == 403
    assert client.get(f"/api/attendance/sessions/{real['session_id']}").status_code == 404
    assert client.get(f"/api/attendance/sessions/{real['session_id']}/excel").status_code == 404

    # 4. Admin endpoints are strictly blocked (403)
    assert client.get("/api/accounts/teachers").status_code == 403
    assert client.get("/api/accounts/registrations").status_code == 403
    assert client.get("/api/face-reviews").status_code == 403

    # 5. Demo Dashboard & History & Excel export work cleanly on isolated demo data
    dash_res = client.get("/api/dashboard", params={"range": "7d"})
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["classes"] == 1
    assert dash["students"] == 5

    hist_res = client.get("/api/attendance/sessions", params={"history": True})
    assert hist_res.status_code == 200
    saved_sessions = hist_res.json()["items"]
    assert len(saved_sessions) >= 2
    saved_demo_sid = saved_sessions[0]["id"]
    assert client.get(f"/api/attendance/sessions/{saved_demo_sid}/excel").status_code == 200

    # Find ready demo session
    all_sess_res = client.get("/api/attendance/sessions")
    assert all_sess_res.status_code == 200
    ready_demo_sid = next(item["id"] for item in all_sess_res.json()["items"] if item["state"] == "ready")

    # 6. ALL destructive / config / password mutations are blocked at backend (403 demo_account_restricted)
    r_pw = client.put(
        "/api/auth/password",
        json={"current_password": DEFAULT_DEMO_PASSWORD, "new_password": "HackedPassword!999"},
    )
    assert r_pw.status_code == 403
    assert r_pw.json()["error"]["code"] == "demo_account_restricted"

    assert client.post(
        "/api/students",
        json={"student_code": "HACK001", "full_name": "Injected", "email": "hack@x.com", "class_id": demo_class_id},
    ).status_code == 403
    assert client.delete(f"/api/students/{demo_student_id}").status_code == 403
    assert client.post("/api/students/bulk-delete", json={"student_ids": [demo_student_id]}).status_code == 403
    assert client.delete(f"/api/students/{real['student_id']}").status_code == 403
    assert client.put(f"/api/attendance/sessions/{ready_demo_sid}/liveness-mode", json={"mode": "off"}).status_code == 403
    assert client.put(
        f"/api/attendance/sessions/{saved_demo_sid}/results",
        json={"revision": 1, "results": []},
    ).status_code == 403

    # 7. Safe live-attendance preview (start/pause) allowed on open demo session, but 'finish' is blocked!
    assert client.post(
        f"/api/attendance/sessions/{ready_demo_sid}/actions",
        json={"action": "start", "camera_consent": True},
    ).status_code == 200
    assert client.post(
        f"/api/attendance/sessions/{ready_demo_sid}/actions",
        json={"action": "pause"},
    ).status_code == 200
    r_finish = client.post(
        f"/api/attendance/sessions/{ready_demo_sid}/actions",
        json={"action": "finish"},
    )
    assert r_finish.status_code == 403
    assert r_finish.json()["error"]["code"] == "demo_account_restricted"

    # 8. Logout works cleanly
    assert client.post("/api/auth/logout").status_code == 204


def test_real_admin_still_works_and_demo_kill_switch_disables_autofill(demo_env, monkeypatch):
    client = demo_env["client"]

    # Real admin logs in with full privileges (is_demo=False)
    r_admin = client.post(
        "/api/auth/login",
        json={"username": "real_admin_secret", "password": "SuperSecretAdmin!999"},
    )
    assert r_admin.status_code == 200
    assert r_admin.json()["role"] == "admin"
    assert r_admin.json()["is_demo"] is False
    assert client.get("/api/accounts/teachers").status_code == 200

    # Kill-switch disables demo autofill cleanly
    monkeypatch.setenv("DEMO_ACCOUNT_ENABLED", "0")
    r_status = client.get("/api/auth/status")
    assert r_status.status_code == 200
    assert r_status.json()["demo_autofill"] == {"enabled": False}
