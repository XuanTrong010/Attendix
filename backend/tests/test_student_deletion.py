"""Comprehensive tests for unrestricted role-based student deletion, bulk delete, trash/restore,
multi-class isolation, face-profile deletion, AI/attendance sync, and FK integrity."""
from datetime import timedelta
from dataclasses import replace
from io import BytesIO
import pytest
from PIL import Image
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient


@pytest.fixture()
def del_env(tmp_path, monkeypatch):
    db_path = tmp_path / "student-del-test.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "0")
    monkeypatch.setenv("FACE_DATA_KEY", "a1" * 32)

    from backend.app import database as db_mod
    from backend.app import main as main_mod
    from backend.app import migrations
    from backend.app.config import settings
    from backend.app.face_crypto import FaceCipher
    from backend.app.models import (
        Account,
        AttendanceParticipant,
        AttendanceRecord,
        AttendanceRun,
        AttendanceSession,
        Class,
        ClassSubject,
        Cohort,
        Enrollment,
        FaceApproval,
        FaceImage,
        FaceProfile,
        FaceReview,
        Major,
        Student,
        Subject,
        TeacherClass,
    )
    from backend.app.routers import remote_vision as rv_router
    from backend.app.security import hash_password
    from backend.app.services import attendance as att_service
    from backend.app.services import face_images as fi_service
    from backend.app.services import remote_vision_hub as rv_hub

    test_engine = create_engine(URL.create("sqlite", database=str(db_path)), hide_parameters=True)
    SessionLocal = sessionmaker(bind=test_engine)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", SessionLocal)
    isolated_settings = replace(settings, database_path=db_path, face_data_key="a1" * 32)
    monkeypatch.setattr(main_mod, "settings", isolated_settings)
    monkeypatch.setattr(fi_service, "settings", isolated_settings)
    monkeypatch.setattr(fi_service, "SessionLocal", SessionLocal)
    monkeypatch.setattr(rv_router, "SessionLocal", SessionLocal)
    monkeypatch.setattr(rv_hub, "SessionLocal", SessionLocal)

    migrations.migrate_academic_schema(test_engine, db_mod.Base.metadata)
    cipher = FaceCipher("a1" * 32)

    with SessionLocal() as db:
        admin = Account(
            username="deladmin", login_key="deladmin", role="admin", status="active",
            password_hash=hash_password("AdminDelPass!2026"), full_name="Admin Test",
        )
        t1 = Account(
            username="gv1", login_key="gv1", role="teacher", status="active",
            password_hash=hash_password("Teacher1Pass!2026"), full_name="Giảng viên 1",
        )
        t2 = Account(
            username="gv2", login_key="gv2", role="teacher", status="active",
            password_hash=hash_password("Teacher2Pass!2026"), full_name="Giảng viên 2",
        )
        major = Major(code="CNTT", name="Công nghệ thông tin")
        cohort = Cohort(code="K24", name="Khóa 2024")
        subj = Subject(code="CS101", name="Lập trình")
        db.add_all([admin, t1, t2, major, cohort, subj])
        db.flush()

        cls_a = Class(class_code="D24A", name="Lớp A", major_id=major.id, cohort_id=cohort.id)
        cls_b = Class(class_code="D24B", name="Lớp B", major_id=major.id, cohort_id=cohort.id)
        db.add_all([cls_a, cls_b])
        db.flush()

        db.add_all([
            ClassSubject(class_id=cls_a.id, subject_id=subj.id),
            ClassSubject(class_id=cls_b.id, subject_id=subj.id),
            TeacherClass(teacher_id=t1.id, class_id=cls_a.id),
            TeacherClass(teacher_id=t2.id, class_id=cls_b.id),
        ])

        s1 = Student(student_code="SV001", full_name="Nguyễn An", email="sv001@test.edu", class_id=cls_a.id)
        s2 = Student(student_code="SV002", full_name="Trần Bình", email="sv002@test.edu", class_id=cls_a.id)
        s_multi = Student(student_code="SV003", full_name="Lê Chung", email="sv003@test.edu", class_id=cls_a.id)
        s_other = Student(student_code="SV004", full_name="Phạm Ngoài", email="sv004@test.edu", class_id=cls_b.id)
        db.add_all([s1, s2, s_multi, s_other])
        db.flush()

        # Multi-class enrollment for s_multi (in both cls_a and cls_b)
        db.add_all([
            Enrollment(student_id=s_multi.id, class_id=cls_a.id),
            Enrollment(student_id=s_multi.id, class_id=cls_b.id),
        ])

        # Linked student account for s1
        stu_acc = Account(
            username="sv001@test.edu", login_key="sv001@test.edu", role="student", status="active",
            password_hash=hash_password("StudentPass!2026"), full_name="Nguyễn An",
            student_code="SV001", student_id=s1.id,
        )
        db.add(stu_acc)

        # Approved face profile + encrypted photo for s1 and s_multi
        img_buf = BytesIO()
        Image.new("RGB", (200, 200), (140, 140, 140)).save(img_buf, format="JPEG")
        img_bytes = img_buf.getvalue()
        isolated_settings.face_image_dir.mkdir(parents=True, exist_ok=True)
        for idx, stu in enumerate((s1, s_multi), start=1):
            sname = f"{idx:032x}.jpg"
            (isolated_settings.face_image_dir / sname).write_bytes(cipher.encrypt_photo(img_bytes, stu.id, sname))
            db.add(FaceImage(
                student_id=stu.id, storage_name=sname, mime_type="image/jpeg",
                size_bytes=len(img_bytes), width=200, height=200,
            ))
            raw_vec = b"\x00\x00\x80?" + b"\x00" * (127 * 4)
            enc_vec = cipher.encrypt_embedding(raw_vec, stu.id, "sface-yunet-2023mar-v1")
            db.add(FaceProfile(student_id=stu.id, model_version="sface-yunet-2023mar-v1", embedding=enc_vec))
            now = att_service.utc_now()
            db.add(FaceReview(
                student_id=stu.id, status="active", revision=2, consent_at=now,
                consent_by=admin.id, policy_version="biometrics-2026-11-20",
                photo_expires_at=now + timedelta(days=30), reviewed_by=admin.id, reviewed_at=now,
            ))
            db.add(FaceApproval(
                student_id=stu.id, embedding=enc_vec, model_version="sface-yunet-2023mar-v1",
                approved_by=admin.id, approved_at=now, expires_at=now + timedelta(days=180),
            ))

        # Historical saved session in cls_a (s1 & s2 have official AttendanceRecords)
        now = att_service.utc_now().replace(microsecond=0)
        saved_sess = AttendanceSession(class_id=cls_a.id, subject_id=subj.id, starts_at=now - timedelta(days=1), status="closed")
        open_sess = AttendanceSession(class_id=cls_a.id, subject_id=subj.id, starts_at=now, status="open")
        db.add_all([saved_sess, open_sess])
        db.flush()
        db.add_all([
            AttendanceRun(session_id=saved_sess.id, state="saved", late_minutes=10, window_seconds=8),
            AttendanceRun(session_id=open_sess.id, state="running", late_minutes=10, window_seconds=8, generation=1),
        ])
        db.flush()
        db.add_all([
            AttendanceParticipant(session_id=saved_sess.id, student_id=s1.id, proposal="present"),
            AttendanceParticipant(session_id=saved_sess.id, student_id=s2.id, proposal="present"),
            AttendanceRecord(session_id=saved_sess.id, student_id=s1.id, status="present", confirmation_method="face"),
            AttendanceRecord(session_id=saved_sess.id, student_id=s2.id, status="late", confirmation_method="manual"),
            AttendanceParticipant(session_id=open_sess.id, student_id=s1.id),
            AttendanceParticipant(session_id=open_sess.id, student_id=s2.id),
            AttendanceParticipant(session_id=open_sess.id, student_id=s_multi.id),
        ])
        db.commit()

        ids = {
            "cls_a": cls_a.id,
            "cls_b": cls_b.id,
            "s1": s1.id,
            "s2": s2.id,
            "s_multi": s_multi.id,
            "s_other": s_other.id,
            "saved_sess": saved_sess.id,
            "open_sess": open_sess.id,
        }

    def _override_db():
        with SessionLocal() as s:
            yield s

    main_mod.app.dependency_overrides[db_mod.get_db] = _override_db
    try:
        with TestClient(main_mod.app) as client:
            yield {"client": client, "SessionLocal": SessionLocal, "engine": test_engine, "ids": ids}
    finally:
        main_mod.app.dependency_overrides.clear()
        test_engine.dispose()


def _login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


def test_admin_unrestricted_soft_delete_syncs_ai_roster_dashboard_and_preserves_history(del_env):
    from backend.app.models import AttendanceRun
    from backend.app.services.face_ai import candidate_rows

    client = del_env["client"]
    ids = del_env["ids"]
    SessionLocal = del_env["SessionLocal"]

    _login(client, "deladmin", "AdminDelPass!2026")
    dash_before = client.get("/api/dashboard").json()
    assert dash_before["students"] == 4
    assert dash_before["attended"] == 2 and dash_before["eligible"] == 2

    # Admin deletes s1 even though s1 has approved face, account, saved attendance AND active running session!
    resp = client.delete(f"/api/students/{ids['s1']}")
    assert resp.status_code == 200, resp.text
    assert resp.json()["mode"] == "soft_deleted"

    # Active student list, class count, dashboard active student count, Face Approval queue all exclude s1
    active_ids = [s["id"] for s in client.get("/api/students").json()["items"]]
    assert ids["s1"] not in active_ids
    assert client.get(f"/api/classes/{ids['cls_a']}").json()["student_count"] == 2

    dash_after = client.get("/api/dashboard").json()
    assert dash_after["students"] == 3
    # Historical attendance stats & denominator MUST remain untouched!
    assert dash_after["attended"] == 2 and dash_after["eligible"] == 2

    queue_ids = [r["id"] for r in client.get("/api/face-reviews?status=all").json()["items"]]
    assert ids["s1"] not in queue_ids

    # AI candidate_rows MUST exclude soft-deleted student immediately
    with SessionLocal() as db:
        cand_ids = [row.id for row in candidate_rows(db, ids["cls_a"], "sface-yunet-2023mar-v1")]
        assert ids["s1"] not in cand_ids
        assert ids["s_multi"] in cand_ids
        # Running session bumped generation to invalidate any in-flight frames
        run = db.get(AttendanceRun, ids["open_sess"])
        assert run.generation == 2

    # Open session roster dropped s1, while saved historical session still shows s1!
    open_participants = [p["student_id"] for p in client.get(f"/api/attendance/sessions/{ids['open_sess']}").json()["participants"]]
    assert ids["s1"] not in open_participants
    saved_participants = [p["student_id"] for p in client.get(f"/api/attendance/sessions/{ids['saved_sess']}").json()["participants"]]
    assert ids["s1"] in saved_participants

    # Appears in Trash & can be restored by Admin
    trash = client.get("/api/students/trash").json()
    assert [row["id"] for row in trash["items"]] == [ids["s1"]]
    assert trash["items"][0]["deleted_by_name"] == "Admin Test"

    restored = client.post(f"/api/students/{ids['s1']}/restore")
    assert restored.status_code == 200, restored.text
    assert ids["s1"] in [s["id"] for s in client.get("/api/students").json()["items"]]

    # Audit log recorded both soft_delete and restore
    audit = client.get(f"/api/students/deletion-audit?student_id={ids['s1']}").json()["items"]
    actions = [ev["action"] for ev in audit]
    assert "soft_delete" in actions and "restore" in actions

    # Foreign key integrity check
    with del_env["engine"].connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_key_check").first() is None


def test_lecturer_scoped_delete_multiclass_isolation_bulk_and_student_forbidden(del_env):
    from backend.app.models import FaceApproval, Student

    client = del_env["client"]
    ids = del_env["ids"]
    SessionLocal = del_env["SessionLocal"]

    # Student role cannot delete anyone (403)
    _login(client, "sv001@test.edu", "StudentPass!2026")
    assert client.delete(f"/api/students/{ids['s2']}").status_code == 403
    assert client.post("/api/students/bulk-delete", json={"student_ids": [ids["s2"]]}).status_code == 403

    # Lecturer gv1 (assigned only to cls_a)
    _login(client, "gv1", "Teacher1Pass!2026")

    # Cannot delete student outside assigned class (s_other in cls_b)
    denied = client.delete(f"/api/students/{ids['s_other']}")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "student_delete_forbidden"

    # Multi-class student (s_multi in both cls_a & cls_b): removes ONLY from cls_a, preserves cls_b & shared face!
    multi_res = client.delete(f"/api/students/{ids['s_multi']}?class_id={ids['cls_a']}")
    assert multi_res.status_code == 200, multi_res.text
    assert multi_res.json()["mode"] == "removed_from_class"
    assert multi_res.json()["removed_class_id"] == ids["cls_a"]
    with SessionLocal() as db:
        stu = db.get(Student, ids["s_multi"])
        assert stu.is_deleted is False
        assert stu.class_id == ids["cls_b"]
        assert db.get(FaceApproval, ids["s_multi"]) is not None

    # Lecturer CANNOT delete shared face profile of multi-class student (now in cls_b, outside scope)
    assert client.delete(f"/api/students/{ids['s_multi']}/face-profile").status_code == 403

    # Bulk delete with mixed authorization: s2 (in cls_a) + s_other (in cls_b) + 999999 (missing)
    bulk = client.post(
        "/api/students/bulk-delete",
        json={"student_ids": [ids["s2"], ids["s_other"], 999999]},
    )
    assert bulk.status_code == 200, bulk.text
    data = bulk.json()
    assert data["deleted_ids"] == [ids["s2"]]
    assert data["denied_ids"] == [ids["s_other"]]
    assert data["not_found_ids"] == [999999]
    assert data["total_succeeded"] == 1

    # Lecturer gv1 sees s2 in Trash and can restore s2; lecturer gv2 CANNOT restore s2!
    assert [r["id"] for r in client.get("/api/students/trash").json()["items"]] == [ids["s2"]]
    _login(client, "gv2", "Teacher2Pass!2026")
    assert client.post(f"/api/students/{ids['s2']}/restore").status_code == 403

    _login(client, "gv1", "Teacher1Pass!2026")
    assert client.post(f"/api/students/{ids['s2']}/restore").status_code == 200


def test_face_profile_deletion_and_no_biometric_revival_on_restore(del_env):
    from backend.app.models import FaceApproval, FaceImage, FaceProfile

    client = del_env["client"]
    ids = del_env["ids"]
    SessionLocal = del_env["SessionLocal"]

    # Sole-class lecturer gv1 deletes s1's face profile without deleting s1
    _login(client, "gv1", "Teacher1Pass!2026")
    fp_res = client.delete(f"/api/students/{ids['s1']}/face-profile")
    assert fp_res.status_code == 200, fp_res.text

    # Student s1 still exists, but face images/profile/approval are permanently gone
    assert client.get(f"/api/students/{ids['s1']}").status_code == 200
    with SessionLocal() as db:
        assert db.get(FaceApproval, ids["s1"]) is None
        assert db.scalar(select(FaceProfile).where(FaceProfile.student_id == ids["s1"])) is None
        assert db.scalar(select(FaceImage).where(FaceImage.student_id == ids["s1"])) is None

    # Soft-delete and restore s1: biometrics MUST stay deleted/withdrawn (never revived)
    assert client.delete(f"/api/students/{ids['s1']}").status_code == 200
    assert client.post(f"/api/students/{ids['s1']}/restore").status_code == 200
    with SessionLocal() as db:
        assert db.get(FaceApproval, ids["s1"]) is None
        assert db.scalar(select(FaceProfile).where(FaceProfile.student_id == ids["s1"])) is None
