"""Comprehensive QA tests for Attendix Modern Minimalist Attendance Excel (.xlsx) Export."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, time, timezone
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from backend.app.services.attendance_excel import (
    COLOR_ABSENT_BG,
    COLOR_HEADER_NAVY,
    COLOR_LATE_BG,
    COLOR_LIVENESS_OK_BG,
    COLOR_PRESENT_BG,
    COLOR_WHITE,
    COLOR_ZEBRA_BG,
    EXCEL_MEDIA_TYPE,
)


@pytest.fixture()
def excel_api_env(tmp_path, monkeypatch):
    db_path = tmp_path / "excel-export-test.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "0")
    monkeypatch.setenv("FACE_DATA_KEY", "e5" * 32)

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
        LivenessAuditEvent,
        Major,
        Student,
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
    isolated = replace(settings, database_path=db_path, face_data_key="e5" * 32, attendance_offset_minutes=420)
    monkeypatch.setattr(main_mod, "settings", isolated)
    monkeypatch.setattr(fi_service, "settings", isolated)

    migrations.migrate_academic_schema(test_engine, db_mod.Base.metadata)

    # 2026-05-15 07:30:00 UTC+7 == 2026-05-15 00:30:00 UTC
    session_start_utc = datetime(2026, 5, 15, 0, 30, 0)

    with SessionLocal() as db:
        admin = Account(
            username="excel_admin",
            login_key="excel_admin",
            password_hash=hash_password("AdminPass!123"),
            role="admin",
            status="active",
            full_name="Quản trị viên Hệ thống",
        )
        teacher = Account(
            username="gv_nguyenvana",
            login_key="gv_nguyenvana",
            password_hash=hash_password("TeachPass!123"),
            role="teacher",
            status="active",
            full_name="TS. Nguyễn Văn An",
        )
        other_teacher = Account(
            username="gv_other",
            login_key="gv_other",
            password_hash=hash_password("TeachPass!123"),
            role="teacher",
            status="active",
            full_name="ThS. Trần Thị Bình",
        )
        student_acc = Account(
            username="sv_user",
            login_key="sv_user",
            password_hash=hash_password("StudPass!123"),
            role="student",
            status="active",
            full_name="Sinh viên A",
        )
        cohort = Cohort(code="K45", name="Khóa 45")
        major = Major(code="CNTT", name="Công nghệ thông tin")
        db.add_all([admin, teacher, other_teacher, student_acc, cohort, major])
        db.flush()

        cls_main = Class(class_code="CNTT-K45A", name="Công nghệ thông tin K45A", cohort_id=cohort.id, major_id=major.id)
        cls_empty = Class(class_code="CNTT-EMPTY", name="Lớp Trống", cohort_id=cohort.id, major_id=major.id)
        cls_large = Class(class_code="CNTT-LARGE", name="Lớp Quy Mô Lớn", cohort_id=cohort.id, major_id=major.id)
        subj = Subject(code="IT402", name="Trí tuệ nhân tạo ứng dụng")
        db.add_all([cls_main, cls_empty, cls_large, subj])
        db.flush()

        db.add(TeacherClass(teacher_id=teacher.id, class_id=cls_main.id))
        db.add_all(
            [
                ClassSubject(class_id=cls_main.id, subject_id=subj.id),
                ClassSubject(class_id=cls_empty.id, subject_id=subj.id),
                ClassSubject(class_id=cls_large.id, subject_id=subj.id),
            ]
        )

        # 5 diverse students (including Vietnamese diacritics & formula-injection test)
        students = [
            Student(student_code="4551050001", full_name="Nguyễn Minh Quân", class_id=cls_main.id),
            Student(student_code="4551050002", full_name="Trần Thị Ánh Tuyết", class_id=cls_main.id),
            Student(student_code="4551050003", full_name="Lê Hoàng Phúc", class_id=cls_main.id),
            Student(student_code="4551050004", full_name="Phạm Ngọc Thảo Vy", class_id=cls_main.id),
            Student(student_code="4551050005", full_name="=SUM(A1:A10)", class_id=cls_main.id),
        ]
        db.add_all(students)
        db.flush()

        # Saved main session
        sess_saved = AttendanceSession(class_id=cls_main.id, subject_id=subj.id, starts_at=session_start_utc, status="closed")
        db.add(sess_saved)
        db.flush()
        db.add(AttendanceRun(session_id=sess_saved.id, state="saved", late_minutes=15, window_seconds=8, revision=1))
        db.flush()

        # Participant & record setup covering all 4 real statuses + liveness audit states
        db.add_all(
            [
                AttendanceParticipant(session_id=sess_saved.id, student_id=students[0].id, proposal="present", stable_at=datetime(2026, 5, 15, 0, 32, 15)),
                AttendanceParticipant(session_id=sess_saved.id, student_id=students[1].id, proposal="late", stable_at=datetime(2026, 5, 15, 0, 48, 5)),
                AttendanceParticipant(session_id=sess_saved.id, student_id=students[2].id, proposal=None, stable_at=None),
                AttendanceParticipant(session_id=sess_saved.id, student_id=students[3].id, proposal=None, stable_at=None),
                AttendanceParticipant(session_id=sess_saved.id, student_id=students[4].id, proposal="present", stable_at=datetime(2026, 5, 15, 0, 35, 0)),
            ]
        )
        db.add_all(
            [
                AttendanceRecord(session_id=sess_saved.id, student_id=students[0].id, status="present", confirmation_method="face"),
                AttendanceRecord(session_id=sess_saved.id, student_id=students[1].id, status="late", confirmation_method="face"),
                AttendanceRecord(session_id=sess_saved.id, student_id=students[2].id, status="absent", confirmation_method="manual"),
                AttendanceRecord(session_id=sess_saved.id, student_id=students[3].id, status="excused", confirmation_method="manual"),
                AttendanceRecord(session_id=sess_saved.id, student_id=students[4].id, status="present", confirmation_method="manual"),
            ]
        )
        db.add_all(
            [
                LivenessAuditEvent(
                    session_id=sess_saved.id,
                    student_id=students[0].id,
                    actor_id=teacher.id,
                    actor_username=teacher.username,
                    event_type="liveness_verified",
                    liveness_status="LIVE_VERIFIED",
                    mode="enforced",
                    camera_source="local",
                    reason_code="passive_pad_passed",
                ),
                LivenessAuditEvent(
                    session_id=sess_saved.id,
                    student_id=students[1].id,
                    actor_id=teacher.id,
                    actor_username=teacher.username,
                    event_type="challenge_passed",
                    liveness_status="LIVE_VERIFIED",
                    mode="enforced",
                    camera_source="remote",
                    reason_code="blink",
                ),
                LivenessAuditEvent(
                    session_id=sess_saved.id,
                    student_id=students[4].id,
                    actor_id=teacher.id,
                    actor_username=teacher.username,
                    event_type="manual_verification",
                    liveness_status="UNVERIFIED",
                    mode="enforced",
                    camera_source="local",
                    reason_code="Kính cận phản quang",
                ),
            ]
        )
        db.add(
            AttendanceChange(
                session_id=sess_saved.id,
                student_id=students[3].id,
                previous="absent",
                status="excused",
                actor=teacher.username,
            )
        )

        # Unsaved session (for 409 check)
        sess_unsaved = AttendanceSession(
            class_id=cls_main.id,
            subject_id=subj.id,
            starts_at=datetime(2026, 5, 16, 0, 30, 0),
            status="open",
        )
        db.add(sess_unsaved)
        db.flush()
        db.add(AttendanceRun(session_id=sess_unsaved.id, state="review"))

        # Empty saved session (0 students)
        sess_empty = AttendanceSession(
            class_id=cls_empty.id,
            subject_id=subj.id,
            starts_at=datetime(2026, 5, 17, 1, 0, 0),
            status="closed",
        )
        db.add(sess_empty)
        db.flush()
        db.add(AttendanceRun(session_id=sess_empty.id, state="saved", revision=1))

        # Large saved session (120 students)
        sess_large = AttendanceSession(
            class_id=cls_large.id,
            subject_id=subj.id,
            starts_at=datetime(2026, 5, 18, 2, 0, 0),
            status="closed",
        )
        db.add(sess_large)
        db.flush()
        db.add(AttendanceRun(session_id=sess_large.id, state="saved", revision=1))
        db.flush()
        large_students = [
            Student(student_code=f"455109{i:04d}", full_name=f"Nguyễn Văn Thứ {i}", class_id=cls_large.id)
            for i in range(1, 121)
        ]
        db.add_all(large_students)
        db.flush()
        statuses_cycle = ("present", "present", "late", "absent")
        for idx, st in enumerate(large_students):
            st_status = statuses_cycle[idx % len(statuses_cycle)]
            method = "face" if st_status in ("present", "late") else "manual"
            stable = datetime(2026, 5, 18, 2, 5, idx % 60) if method == "face" else None
            db.add(AttendanceParticipant(session_id=sess_large.id, student_id=st.id, proposal=st_status if method == "face" else None, stable_at=stable))
            db.add(AttendanceRecord(session_id=sess_large.id, student_id=st.id, status=st_status, confirmation_method=method))
        db.commit()

        ids = {
            "saved": sess_saved.id,
            "unsaved": sess_unsaved.id,
            "empty": sess_empty.id,
            "large": sess_large.id,
        }

    with TestClient(main_mod.app) as client:
        yield {"client": client, "ids": ids}
    test_engine.dispose()


def _login(client: TestClient, username: str, password: str) -> None:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text


def test_standard_excel_export_design_formulas_and_data(excel_api_env):
    client = excel_api_env["client"]
    sid = excel_api_env["ids"]["saved"]
    _login(client, "gv_nguyenvana", "TeachPass!123")

    res = client.get(f"/api/attendance/sessions/{sid}/excel")
    assert res.status_code == 200
    assert res.headers["content-type"] == EXCEL_MEDIA_TYPE
    cd = res.headers["content-disposition"]
    assert "Attendix_DiemDanh_CNTT-K45A_2026-05-15.xlsx" in cd

    wb = load_workbook(BytesIO(res.content), data_only=False)
    ws = wb.active
    assert ws.title == "Báo cáo điểm danh"

    # Gridlines hidden, auto filter, freeze panes, print landscape fit to width
    assert ws.views.sheetView[0].showGridLines is False
    assert ws.freeze_panes == "A13"
    assert ws.auto_filter.ref == "A12:H17"
    assert ws.page_setup.orientation == ws.ORIENTATION_LANDSCAPE
    assert ws.sheet_properties.pageSetUpPr.fitToPage is True
    assert ws.page_setup.fitToWidth == 1
    assert ws.page_setup.fitToHeight == 0

    # Header & Design System colors
    assert ws["A1"].value == "ATTENDIX | BÁO CÁO ĐIỂM DANH"
    assert ws["A1"].fill.fgColor.rgb.endswith(COLOR_HEADER_NAVY)

    # Real session metadata & formatting
    assert ws["C4"].value == "Trí tuệ nhân tạo ứng dụng (IT402)"
    assert ws["C5"].value == "CNTT-K45A — Công nghệ thông tin K45A"
    assert ws["C6"].value == "TS. Nguyễn Văn An"
    assert ws["G4"].number_format == "dd/mm/yyyy"
    assert ws["G5"].value == time(7, 30, 0)
    assert ws["G5"].number_format == "HH:mm:ss"
    assert ws["G6"].number_format == "dd/mm/yyyy HH:mm:ss"

    # Dynamic summary Excel formulas (rows 13..17)
    assert ws["A10"].value == "=COUNTA(B13:B17)"
    assert ws["C10"].value == '=COUNTIF(D13:D17,"Đúng giờ")'
    assert ws["D10"].value == '=COUNTIF(D13:D17,"Đi muộn")'
    assert ws["E10"].value == '=COUNTIF(D13:D17,"Vắng mặt")+COUNTIF(D13:D17,"Vắng có phép")'
    assert ws["G10"].value == "=IF(A10=0,0,(C10+D10)/A10)"
    assert ws["G10"].number_format == "0.0%"

    # Table headers (Row 12)
    expected_headers = ["STT", "Mã sinh viên", "Họ và tên", "Trạng thái", "Giờ điểm danh", "Phương thức", "Liveness", "Ghi chú"]
    assert [ws.cell(row=12, column=c).value for c in range(1, 9)] == expected_headers
    assert ws["A12"].fill.fgColor.rgb.endswith(COLOR_HEADER_NAVY)

    # Row 13: Present via AI + LIVE_VERIFIED (odd row -> white bg)
    assert ws["A13"].value == 1
    assert ws["B13"].value == "4551050001"
    assert ws["C13"].value == "Nguyễn Minh Quân"
    assert ws["D13"].value == "Đúng giờ"
    assert ws["D13"].fill.fgColor.rgb.endswith(COLOR_PRESENT_BG)
    assert ws["E13"].value == time(7, 32, 15)
    assert ws["E13"].number_format == "HH:mm:ss"
    assert ws["F13"].value == "Nhận diện AI"
    assert ws["G13"].value == "Đạt"
    assert ws["G13"].fill.fgColor.rgb.endswith(COLOR_LIVENESS_OK_BG)
    assert ws["C13"].fill.fgColor.rgb.endswith(COLOR_WHITE)

    # Row 14: Late via AI + LIVE_VERIFIED (even row -> zebra #F4F7FA)
    assert ws["C14"].value == "Trần Thị Ánh Tuyết"
    assert ws["D14"].value == "Đi muộn"
    assert ws["D14"].fill.fgColor.rgb.endswith(COLOR_LATE_BG)
    assert ws["C14"].fill.fgColor.rgb.endswith(COLOR_ZEBRA_BG)
    assert ws["G14"].value == "Đạt"

    # Row 15: Absent manual (no fabricated liveness, no fabricated time)
    assert ws["D15"].value == "Vắng mặt"
    assert ws["D15"].fill.fgColor.rgb.endswith(COLOR_ABSENT_BG)
    assert ws["E15"].value == "—"
    assert ws["F15"].value == "Thủ công"
    assert ws["G15"].value == "—"

    # Row 16: Excused with real audit change note
    assert ws["D16"].value == "Vắng có phép"
    assert "Điều chỉnh từ Vắng mặt" in ws["H16"].value

    # Row 17: Formula-injection neutralized + manual liveness override honestly shown as Chưa xác minh
    assert ws["C17"].value == "'=SUM(A1:A10)"
    assert ws["G17"].value == "Chưa xác minh"
    assert "Kính cận phản quang" in ws["H17"].value

    # Conditional formatting rules registered on status & liveness columns
    cf_ranges = {str(cf.sqref) for cf in ws.conditional_formatting}
    assert "D13:D17" in cf_ranges
    assert "G13:G17" in cf_ranges

    # Legacy CSV export still works cleanly
    csv_res = client.get(f"/api/attendance/sessions/{sid}/csv")
    assert csv_res.status_code == 200


def test_empty_session_excel_export_avoids_div_zero(excel_api_env):
    client = excel_api_env["client"]
    sid = excel_api_env["ids"]["empty"]
    _login(client, "excel_admin", "AdminPass!123")

    res = client.get(f"/api/attendance/sessions/{sid}/excel")
    assert res.status_code == 200
    assert "Attendix_DiemDanh_CNTT-EMPTY_2026-05-17.xlsx" in res.headers["content-disposition"]

    wb = load_workbook(BytesIO(res.content), data_only=False)
    ws = wb.active
    assert ws["A10"].value == "=COUNTA(B13:B13)"
    assert ws["B13"].value is None
    assert ws["G10"].value == "=IF(A10=0,0,(C10+D10)/A10)"
    assert "Chưa có sinh viên" in ws["A13"].value


def test_large_120_student_excel_export(excel_api_env):
    client = excel_api_env["client"]
    sid = excel_api_env["ids"]["large"]
    _login(client, "excel_admin", "AdminPass!123")

    res = client.get(f"/api/attendance/sessions/{sid}/excel")
    assert res.status_code == 200
    assert "Attendix_DiemDanh_CNTT-LARGE_2026-05-18.xlsx" in res.headers["content-disposition"]

    wb = load_workbook(BytesIO(res.content), data_only=False)
    ws = wb.active
    assert ws.auto_filter.ref == "A12:H132"
    assert ws["A10"].value == "=COUNTA(B13:B132)"
    assert ws["A13"].value == 1
    assert ws["A132"].value == 120
    assert ws["C132"].value == "Nguyễn Văn Thứ 120"
    # Verify zebra striping on row 13 (odd=white) vs row 14 (even=#F4F7FA)
    assert ws["C13"].fill.fgColor.rgb.endswith(COLOR_WHITE)
    assert ws["C14"].fill.fgColor.rgb.endswith(COLOR_ZEBRA_BG)


def test_excel_export_authorization_and_state_guards(excel_api_env):
    client = excel_api_env["client"]
    saved_id = excel_api_env["ids"]["saved"]
    unsaved_id = excel_api_env["ids"]["unsaved"]

    # Unauthenticated -> 401
    assert client.get(f"/api/attendance/sessions/{saved_id}/excel").status_code == 401

    # Student -> 403
    _login(client, "sv_user", "StudPass!123")
    assert client.get(f"/api/attendance/sessions/{saved_id}/excel").status_code == 403

    # Lecturer without class assignment -> 404
    _login(client, "gv_other", "TeachPass!123")
    assert client.get(f"/api/attendance/sessions/{saved_id}/excel").status_code == 404

    # Assigned lecturer exporting unsaved session -> 409
    _login(client, "gv_nguyenvana", "TeachPass!123")
    assert client.get(f"/api/attendance/sessions/{unsaved_id}/excel").status_code == 409
