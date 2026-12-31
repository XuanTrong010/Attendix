"""Modern Minimalist Excel (.xlsx) Attendance Report generator for Attendix.

Produces Microsoft Excel-compatible workbooks from real attendance records,
session metadata, lecturer assignments, and privacy-preserving Liveness audit
events without exposing any biometric vectors, photos, or fabricated data.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
import re
from urllib.parse import quote

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import and_, select

from ..config import settings
from ..errors import ApiError
from ..models import (
    Account,
    AttendanceChange,
    AttendanceParticipant,
    AttendanceRecord,
    AttendanceRun,
    LivenessAuditEvent,
    Student,
    TeacherClass,
)
from .attendance import as_utc, get_run, get_session, utc_now


EXCEL_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Modern Minimalist Design System Palette
COLOR_HEADER_NAVY = "233B50"
COLOR_ACCENT_BLUE = "336B87"
COLOR_PRESENT_BG = "DFF3E6"
COLOR_PRESENT_TEXT = "1B5E3A"
COLOR_LATE_BG = "FFF0CE"
COLOR_LATE_TEXT = "7C4A03"
COLOR_ABSENT_BG = "FCE3E5"
COLOR_ABSENT_TEXT = "9B1C26"
COLOR_EXCUSED_BG = "EEF2F7"
COLOR_EXCUSED_TEXT = "233B50"
COLOR_LIVENESS_OK_BG = "E8F3FA"
COLOR_LIVENESS_OK_TEXT = "1D4F72"
COLOR_ZEBRA_BG = "F4F7FA"
COLOR_TEXT_PRIMARY = "24394A"
COLOR_TEXT_MUTED = "5B7083"
COLOR_WHITE = "FFFFFF"
COLOR_BORDER_SUBTLE = "DCE4EC"

FONT_FAMILY = "Calibri"

STATUS_LABELS = {
    "present": "Đúng giờ",
    "late": "Đi muộn",
    "absent": "Vắng mặt",
    "excused": "Vắng có phép",
}

METHOD_LABELS = {
    "face": "Nhận diện AI",
    "manual": "Thủ công",
}

LIVENESS_LABELS = {
    "LIVE_VERIFIED": "Đạt",
    "SUSPECTED_SPOOF": "Nghi ngờ giả mạo",
    "UNVERIFIED": "Chưa xác minh",
    "CHECKING": "Chưa xác minh",
    "CHALLENGE_REQUIRED": "Chưa xác minh",
    "INCONCLUSIVE": "Chưa xác minh",
    "EXPIRED": "Hết hạn xác minh",
}

_STATUS_STYLE_MAP = {
    "Đúng giờ": (COLOR_PRESENT_BG, COLOR_PRESENT_TEXT),
    "Đi muộn": (COLOR_LATE_BG, COLOR_LATE_TEXT),
    "Vắng mặt": (COLOR_ABSENT_BG, COLOR_ABSENT_TEXT),
    "Vắng có phép": (COLOR_EXCUSED_BG, COLOR_EXCUSED_TEXT),
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def _safe_excel_text(value: str | None) -> str:
    """Neutralize spreadsheet formula injection while preserving Unicode Vietnamese text."""
    if not value:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    if text[0] in _FORMULA_PREFIXES or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _safe_filename_part(value: str | None, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (value or "").strip()).strip("._-")
    return cleaned[:48] or fallback


def build_excel_filename(class_code: str, starts_local: datetime, session_id: int) -> str:
    code_part = _safe_filename_part(class_code, f"Session{session_id}")
    date_part = starts_local.strftime("%Y-%m-%d")
    return f"Attendix_DiemDanh_{code_part}_{date_part}.xlsx"


def content_disposition_header(filename: str) -> str:
    ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    encoded = quote(filename, safe="")
    return f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{encoded}'


def _resolve_lecturer_name(db, class_id: int, actor) -> str:
    teachers = db.scalars(
        select(Account)
        .join(TeacherClass, TeacherClass.teacher_id == Account.id)
        .where(
            TeacherClass.class_id == class_id,
            Account.role == "teacher",
            Account.status == "active",
        )
        .order_by(Account.id)
    ).all()
    if teachers:
        names = [((t.full_name or "").strip() or t.username) for t in teachers]
        return ", ".join(dict.fromkeys(names))

    actor_account = db.get(Account, actor.account_id) if getattr(actor, "account_id", None) else None
    if actor_account is not None:
        return (actor_account.full_name or "").strip() or actor_account.username
    return getattr(actor, "username", "") or "—"


def _resolve_liveness_by_student(db, session_id: int) -> tuple[dict[int, str], dict[int, str]]:
    """Gather real Liveness audit status and manual-override note per student (never inferred)."""
    events = db.scalars(
        select(LivenessAuditEvent)
        .where(
            LivenessAuditEvent.session_id == session_id,
            LivenessAuditEvent.student_id.is_not(None),
        )
        .order_by(LivenessAuditEvent.id.asc())
    ).all()

    status_by_student: dict[int, str] = {}
    note_by_student: dict[int, str] = {}

    for ev in events:
        sid = int(ev.student_id)
        raw_status = (ev.liveness_status or "").upper()
        if raw_status in LIVENESS_LABELS:
            # Prefer verified status if achieved before/during session unless overridden by spoof alert
            prev = status_by_student.get(sid)
            if prev == "LIVE_VERIFIED" and raw_status not in {"SUSPECTED_SPOOF", "LIVE_VERIFIED"}:
                pass
            else:
                status_by_student[sid] = raw_status

        if ev.event_type == "manual_verification" and ev.reason_code:
            reason = ev.reason_code.strip()
            if reason and reason != "lecturer_manual_override":
                note_by_student[sid] = f"Đối chiếu thủ công: {reason}"
            elif sid not in note_by_student:
                note_by_student[sid] = "Giảng viên đối chiếu trực tiếp"
        elif ev.event_type == "suspected_spoof":
            note_by_student[sid] = "Cảnh báo nghi ngờ giả mạo"

    return status_by_student, note_by_student


def _resolve_latest_changes_by_student(db, session_id: int) -> dict[int, AttendanceChange]:
    rows = db.scalars(
        select(AttendanceChange)
        .where(AttendanceChange.session_id == session_id)
        .order_by(AttendanceChange.id.asc())
    ).all()
    latest: dict[int, AttendanceChange] = {}
    for row in rows:
        latest[int(row.student_id)] = row
    return latest


def _display_width(value: object) -> int:
    if value is None:
        return 0
    text = str(value)
    if text.startswith("="):
        return 10
    # Slight factor for uppercase/wide Vietnamese glyphs
    return int(len(text) * 1.12) + 2


def _make_border(
    *,
    left: str | None = None,
    right: str | None = None,
    top: str | None = None,
    bottom: str | None = None,
    color: str = COLOR_BORDER_SUBTLE,
    bottom_color: str | None = None,
    top_color: str | None = None,
) -> Border:
    return Border(
        left=Side(style=left, color=color) if left else None,
        right=Side(style=right, color=color) if right else None,
        top=Side(style=top, color=top_color or color) if top else None,
        bottom=Side(style=bottom, color=bottom_color or color) if bottom else None,
    )


def _apply_region_border(ws, min_row: int, max_row: int, min_col: int, max_col: int, border: Border) -> None:
    for r in range(min_row, max_row + 1):
        for c in range(min_col, max_col + 1):
            ws.cell(row=r, column=c).border = border


def export_excel(db, session_id: int, actor) -> tuple[bytes, str]:
    """Build a Modern Minimalist .xlsx attendance report for a saved session."""
    session = get_session(db, session_id, actor)
    run: AttendanceRun = get_run(db, session_id)
    if run.state != "saved":
        raise ApiError(409, "attendance_not_saved", "Chỉ xuất buổi đã xác nhận.")

    offset_minutes = settings.attendance_offset_minutes
    local_tz = timezone(timedelta(minutes=offset_minutes))
    starts_utc = as_utc(session.starts_at)
    starts_local = starts_utc.astimezone(local_tz)
    exported_local = utc_now().replace(tzinfo=timezone.utc).astimezone(local_tz)

    classroom = session.class_subject.classroom
    subject = session.class_subject.subject
    lecturer_name = _resolve_lecturer_name(db, session.class_id, actor)

    rows = db.execute(
        select(AttendanceParticipant, Student, AttendanceRecord)
        .join(Student, Student.id == AttendanceParticipant.student_id)
        .outerjoin(
            AttendanceRecord,
            and_(
                AttendanceRecord.session_id == session_id,
                AttendanceRecord.student_id == Student.id,
            ),
        )
        .where(AttendanceParticipant.session_id == session_id)
        .order_by(Student.student_code.asc())
    ).all()

    liveness_status_map, liveness_note_map = _resolve_liveness_by_student(db, session_id)
    changes_map = _resolve_latest_changes_by_student(db, session_id)

    has_excused = any(record is not None and record.status == "excused" for _, _, record in rows)

    wb = Workbook()
    ws = wb.active
    ws.title = "Báo cáo điểm danh"

    # Hide gridlines for a clean Modern Minimalist sheet
    ws.views.sheetView[0].showGridLines = False

    # Reusable fills, fonts, alignments, borders
    fill_header = PatternFill("solid", fgColor=COLOR_HEADER_NAVY)
    fill_zebra = PatternFill("solid", fgColor=COLOR_ZEBRA_BG)
    fill_white = PatternFill("solid", fgColor=COLOR_WHITE)
    fill_present = PatternFill("solid", fgColor=COLOR_PRESENT_BG)
    fill_late = PatternFill("solid", fgColor=COLOR_LATE_BG)
    fill_absent = PatternFill("solid", fgColor=COLOR_ABSENT_BG)
    fill_liveness_ok = PatternFill("solid", fgColor=COLOR_LIVENESS_OK_BG)

    font_title = Font(name=FONT_FAMILY, size=15, bold=True, color=COLOR_WHITE)
    font_subtitle = Font(name=FONT_FAMILY, size=9.5, italic=True, color=COLOR_TEXT_MUTED)
    font_meta_label = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_TEXT_MUTED)
    font_meta_value = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_TEXT_PRIMARY)
    font_section = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_HEADER_NAVY)
    font_kpi_label = Font(name=FONT_FAMILY, size=9, bold=True, color=COLOR_TEXT_MUTED)
    font_kpi_total = Font(name=FONT_FAMILY, size=15, bold=True, color=COLOR_HEADER_NAVY)
    font_kpi_present = Font(name=FONT_FAMILY, size=15, bold=True, color=COLOR_PRESENT_TEXT)
    font_kpi_late = Font(name=FONT_FAMILY, size=15, bold=True, color=COLOR_LATE_TEXT)
    font_kpi_absent = Font(name=FONT_FAMILY, size=15, bold=True, color=COLOR_ABSENT_TEXT)
    font_kpi_rate = Font(name=FONT_FAMILY, size=15, bold=True, color=COLOR_HEADER_NAVY)
    font_th = Font(name=FONT_FAMILY, size=10.5, bold=True, color=COLOR_WHITE)
    font_cell = Font(name=FONT_FAMILY, size=10, color=COLOR_TEXT_PRIMARY)
    font_cell_bold = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_TEXT_PRIMARY)
    font_cell_muted = Font(name=FONT_FAMILY, size=10, color=COLOR_TEXT_MUTED)
    font_footer = Font(name=FONT_FAMILY, size=8.5, italic=True, color=COLOR_TEXT_MUTED)

    align_left = Alignment(horizontal="left", vertical="center")
    align_left_indent = Alignment(horizontal="left", vertical="center", indent=1)
    align_center = Alignment(horizontal="center", vertical="center")
    align_wrap_left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    border_subtle = _make_border(left="thin", right="thin", top="thin", bottom="thin", color=COLOR_BORDER_SUBTLE)
    border_row = _make_border(bottom="thin", color=COLOR_BORDER_SUBTLE)
    border_th = _make_border(bottom="medium", bottom_color=COLOR_ACCENT_BLUE)
    border_accent_bottom = _make_border(bottom="medium", bottom_color=COLOR_ACCENT_BLUE)
    border_section = _make_border(bottom="thin", bottom_color=COLOR_ACCENT_BLUE)

    # ── 1. HEADER BANNER (Rows 1–2) ────────────────────────────────────────────
    ws.merge_cells("A1:H1")
    ws.row_dimensions[1].height = 36
    c_title = ws["A1"]
    c_title.value = "ATTENDIX | BÁO CÁO ĐIỂM DANH"
    c_title.font = font_title
    c_title.alignment = align_left_indent
    for col in range(1, 9):
        ws.cell(row=1, column=col).fill = fill_header

    ws.merge_cells("A2:H2")
    ws.row_dimensions[2].height = 20
    c_sub = ws["A2"]
    c_sub.value = "Hệ thống điểm danh thông minh bằng AI · Báo cáo xác nhận chính thức"
    c_sub.font = font_subtitle
    c_sub.alignment = align_left_indent
    for col in range(1, 9):
        cell = ws.cell(row=2, column=col)
        cell.fill = fill_zebra
        cell.border = border_accent_bottom

    ws.row_dimensions[3].height = 8

    # ── 2. SESSION METADATA BLOCK (Rows 4–6) ──────────────────────────────────
    subject_display = _safe_excel_text(f"{subject.name} ({subject.code})" if subject.code else subject.name)
    class_display = _safe_excel_text(
        f"{classroom.class_code} — {classroom.name}" if classroom.name and classroom.name != classroom.class_code else classroom.class_code
    )
    lecturer_display = _safe_excel_text(lecturer_name)

    meta_rows = [
        (4, "Môn học", subject_display, "Ngày học", starts_local.date(), "dd/mm/yyyy"),
        (5, "Lớp học", class_display, "Giờ bắt đầu điểm danh", starts_local.time().replace(microsecond=0), "HH:mm:ss"),
        (6, "Giảng viên", lecturer_display, "Thời gian xuất báo cáo", exported_local.replace(tzinfo=None, microsecond=0), "dd/mm/yyyy HH:mm:ss"),
    ]
    for r, left_label, left_val, right_label, right_val, right_fmt in meta_rows:
        ws.row_dimensions[r].height = 22
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
        ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=6)
        ws.merge_cells(start_row=r, start_column=7, end_row=r, end_column=8)

        c_ll = ws.cell(row=r, column=1, value=left_label)
        c_ll.font = font_meta_label
        c_ll.alignment = align_left_indent

        c_lv = ws.cell(row=r, column=3, value=left_val)
        c_lv.font = font_meta_value
        c_lv.alignment = align_left_indent

        c_rl = ws.cell(row=r, column=5, value=right_label)
        c_rl.font = font_meta_label
        c_rl.alignment = align_left_indent

        c_rv = ws.cell(row=r, column=7, value=right_val)
        c_rv.font = font_meta_value
        c_rv.alignment = align_left_indent
        if right_fmt:
            c_rv.number_format = right_fmt

        for col in range(1, 9):
            cell = ws.cell(row=r, column=col)
            cell.fill = fill_zebra if col in (1, 2, 5, 6) else fill_white
            cell.border = border_subtle

    ws.row_dimensions[7].height = 10

    # ── 3. ATTENDANCE SUMMARY KPI BLOCK (Rows 8–10, Live Excel Formulas) ──────
    ws.merge_cells("A8:H8")
    ws.row_dimensions[8].height = 20
    c_sec = ws["A8"]
    c_sec.value = "THỐNG KÊ TỔNG QUAN"
    c_sec.font = font_section
    c_sec.alignment = align_left
    for col in range(1, 9):
        ws.cell(row=8, column=col).border = border_section

    data_start_row = 13
    data_end_row = data_start_row + len(rows) - 1 if rows else data_start_row

    # KPI cells layout across columns A:H (5 cards)
    # A9:B10 Total | C9:C10 On-time | D9:D10 Late | E9:F10 Absent | G9:H10 Attendance Rate
    ws.row_dimensions[9].height = 18
    ws.row_dimensions[10].height = 28

    absent_label = "Vắng mặt (gồm có phép)" if has_excused else "Vắng mặt"
    kpi_specs = [
        (1, 2, "Tổng số sinh viên", f"=COUNTA(B{data_start_row}:B{data_end_row})", "#,##0", fill_zebra, font_kpi_total),
        (3, 3, "Đúng giờ", f'=COUNTIF(D{data_start_row}:D{data_end_row},"Đúng giờ")', "#,##0", fill_present, font_kpi_present),
        (4, 4, "Đi muộn", f'=COUNTIF(D{data_start_row}:D{data_end_row},"Đi muộn")', "#,##0", fill_late, font_kpi_late),
        (
            5,
            6,
            absent_label,
            f'=COUNTIF(D{data_start_row}:D{data_end_row},"Vắng mặt")+COUNTIF(D{data_start_row}:D{data_end_row},"Vắng có phép")',
            "#,##0",
            fill_absent,
            font_kpi_absent,
        ),
        (7, 8, "Tỷ lệ tham dự", "=IF(A10=0,0,(C10+D10)/A10)", "0.0%", fill_liveness_ok, font_kpi_rate),
    ]

    for c_start, c_end, label, formula, num_fmt, fill, val_font in kpi_specs:
        if c_end > c_start:
            ws.merge_cells(start_row=9, start_column=c_start, end_row=9, end_column=c_end)
            ws.merge_cells(start_row=10, start_column=c_start, end_row=10, end_column=c_end)

        lbl_cell = ws.cell(row=9, column=c_start, value=label)
        lbl_cell.font = font_kpi_label
        lbl_cell.alignment = align_center

        val_cell = ws.cell(row=10, column=c_start, value=formula)
        val_cell.font = val_font
        val_cell.alignment = align_center
        val_cell.number_format = num_fmt

        for r in (9, 10):
            for c in range(c_start, c_end + 1):
                cell = ws.cell(row=r, column=c)
                cell.fill = fill
                cell.border = _make_border(
                    left="thin" if c == c_start else None,
                    right="thin" if c == c_end else None,
                    top="thin" if r == 9 else None,
                    bottom="thin" if r == 10 else None,
                    color=COLOR_BORDER_SUBTLE,
                )

    ws.row_dimensions[11].height = 10

    # ── 4. ATTENDANCE TABLE HEADER (Row 12) ───────────────────────────────────
    headers = [
        ("STT", align_center),
        ("Mã sinh viên", align_left_indent),
        ("Họ và tên", align_left_indent),
        ("Trạng thái", align_center),
        ("Giờ điểm danh", align_center),
        ("Phương thức", align_center),
        ("Liveness", align_center),
        ("Ghi chú", align_left_indent),
    ]
    ws.row_dimensions[12].height = 28
    for col_idx, (title, align) in enumerate(headers, start=1):
        cell = ws.cell(row=12, column=col_idx, value=title)
        cell.font = font_th
        cell.fill = fill_header
        cell.alignment = align
        cell.border = border_th

    # ── 5. ATTENDANCE DATA ROWS (Rows 13..N) ──────────────────────────────────
    if not rows:
        ws.merge_cells(f"A{data_start_row}:H{data_start_row}")
        ws.row_dimensions[data_start_row].height = 28
        empty_cell = ws.cell(
            row=data_start_row,
            column=1,
            value="Chưa có sinh viên trong danh sách buổi điểm danh này.",
        )
        empty_cell.font = Font(name=FONT_FAMILY, size=10, italic=True, color=COLOR_TEXT_MUTED)
        empty_cell.alignment = align_center
        for col in range(1, 9):
            c = ws.cell(row=data_start_row, column=col)
            c.fill = fill_white
            c.border = border_row
    else:
        for idx, (participant, student, record) in enumerate(rows, start=1):
            r = data_start_row + idx - 1
            ws.row_dimensions[r].height = 23
            row_fill = fill_zebra if idx % 2 == 0 else fill_white

            official_status = record.status if record is not None else (participant.proposal or "absent")
            status_label = STATUS_LABELS.get(official_status, official_status)

            if participant.stable_at is not None:
                stable_local = as_utc(participant.stable_at).astimezone(local_tz)
                time_value: object = stable_local.time().replace(microsecond=0)
                time_fmt: str | None = "HH:mm:ss"
            else:
                time_value = "—"
                time_fmt = None

            method_raw = record.confirmation_method if record is not None else None
            method_label = METHOD_LABELS.get(method_raw, "—")

            raw_liveness = liveness_status_map.get(student.id)
            liveness_label = LIVENESS_LABELS.get(raw_liveness, "—") if raw_liveness else "—"

            # Real notes only (from LivenessAuditEvent or AttendanceChange; never fabricated)
            note_parts: list[str] = []
            lv_note = liveness_note_map.get(student.id)
            if lv_note:
                note_parts.append(lv_note)
            change = changes_map.get(student.id)
            if change is not None and method_raw == "manual":
                if change.previous is not None and change.previous != change.status:
                    prev_lbl = STATUS_LABELS.get(change.previous, change.previous)
                    note_parts.append(f"Điều chỉnh từ {prev_lbl} ({change.actor})")
                elif not lv_note and official_status == "excused":
                    note_parts.append(f"Xác nhận có phép ({change.actor})")
            note_text = _safe_excel_text("; ".join(note_parts))

            row_values = [
                idx,
                _safe_excel_text(student.student_code),
                _safe_excel_text(student.full_name),
                status_label,
                time_value,
                method_label,
                liveness_label,
                note_text,
            ]

            for col_idx, val in enumerate(row_values, start=1):
                cell = ws.cell(row=r, column=col_idx, value=val)
                cell.fill = row_fill
                cell.border = border_row

                if col_idx == 1:
                    cell.font = font_cell_muted
                    cell.alignment = align_center
                    cell.number_format = "#,##0"
                elif col_idx == 2:
                    cell.font = font_cell_bold
                    cell.alignment = align_left_indent
                elif col_idx == 3:
                    cell.font = font_cell
                    cell.alignment = align_left_indent
                elif col_idx == 4:
                    bg_hex, fg_hex = _STATUS_STYLE_MAP.get(status_label, (COLOR_WHITE, COLOR_TEXT_PRIMARY))
                    cell.fill = PatternFill("solid", fgColor=bg_hex)
                    cell.font = Font(name=FONT_FAMILY, size=10, bold=True, color=fg_hex)
                    cell.alignment = align_center
                elif col_idx == 5:
                    cell.font = font_cell if time_fmt else font_cell_muted
                    cell.alignment = align_center
                    if time_fmt:
                        cell.number_format = time_fmt
                elif col_idx == 6:
                    cell.font = font_cell if method_label != "—" else font_cell_muted
                    cell.alignment = align_center
                elif col_idx == 7:
                    if liveness_label == "Đạt":
                        cell.fill = fill_liveness_ok
                        cell.font = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_LIVENESS_OK_TEXT)
                    elif liveness_label == "Nghi ngờ giả mạo":
                        cell.fill = fill_absent
                        cell.font = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_ABSENT_TEXT)
                    else:
                        cell.font = font_cell_muted
                    cell.alignment = align_center
                else:
                    cell.font = font_cell_muted
                    cell.alignment = align_wrap_left

    # ── 6. CONDITIONAL FORMATTING (Dynamic Status & Liveness Colors in Excel) ─
    status_range = f"D{data_start_row}:D{data_end_row}"
    for label, (bg_hex, fg_hex) in _STATUS_STYLE_MAP.items():
        ws.conditional_formatting.add(
            status_range,
            CellIsRule(
                operator="equal",
                formula=[f'"{label}"'],
                stopIfTrue=True,
                fill=PatternFill("solid", fgColor=bg_hex),
                font=Font(name=FONT_FAMILY, size=10, bold=True, color=fg_hex),
            ),
        )

    liveness_range = f"G{data_start_row}:G{data_end_row}"
    ws.conditional_formatting.add(
        liveness_range,
        CellIsRule(
            operator="equal",
            formula=['"Đạt"'],
            stopIfTrue=True,
            fill=fill_liveness_ok,
            font=Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_LIVENESS_OK_TEXT),
        ),
    )
    ws.conditional_formatting.add(
        liveness_range,
        CellIsRule(
            operator="equal",
            formula=['"Nghi ngờ giả mạo"'],
            stopIfTrue=True,
            fill=fill_absent,
            font=Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_ABSENT_TEXT),
        ),
    )

    # ── 7. FOOTER METADATA ROW ────────────────────────────────────────────────
    footer_row = data_end_row + 2
    ws.merge_cells(f"A{footer_row}:H{footer_row}")
    ws.row_dimensions[footer_row].height = 18
    c_foot = ws.cell(
        row=footer_row,
        column=1,
        value=f"Báo cáo được tạo tự động bởi Attendix · Mã buổi #{session_id} · Múi giờ UTC{offset_minutes // 60:+03d}:{abs(offset_minutes) % 60:02d}",
    )
    c_foot.font = font_footer
    c_foot.alignment = align_left

    # ── 8. AUTO FILTER, FREEZE PANES & AUTO COLUMN WIDTHS ─────────────────────
    ws.auto_filter.ref = f"A12:H{data_end_row}"
    ws.freeze_panes = "A13"

    # Base minimum & maximum column widths tuned for Vietnamese labels & crisp print layout
    col_bounds = {
        1: (7, 10),    # STT
        2: (16, 24),   # Mã sinh viên
        3: (26, 38),   # Họ và tên
        4: (16, 20),   # Trạng thái
        5: (15, 19),   # Giờ điểm danh
        6: (16, 20),   # Phương thức
        7: (16, 22),   # Liveness
        8: (22, 42),   # Ghi chú
    }
    for col_idx, (min_w, max_w) in col_bounds.items():
        best = min_w
        # Check table header + all data rows (avoid merged banner/footer inflating narrow cols)
        for r in range(12, data_end_row + 1):
            if not rows and r == data_start_row:
                continue
            val = ws.cell(row=r, column=col_idx).value
            best = max(best, _display_width(val))
        # Also ensure KPI labels fit cleanly in columns 3 & 4 (unmerged KPI cells)
        if col_idx in (3, 4):
            best = max(best, _display_width(ws.cell(row=9, column=col_idx).value) + 2)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_w, best + 2)

    # ── 9. LANDSCAPE PRINT SETUP (Fit to 1 Page Wide) ─────────────────────────
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "12:12"
    ws.page_margins.left = 0.4
    ws.page_margins.right = 0.4
    ws.page_margins.top = 0.5
    ws.page_margins.bottom = 0.5
    ws.page_margins.header = 0.25
    ws.page_margins.footer = 0.25

    buf = BytesIO()
    wb.save(buf)
    filename = build_excel_filename(classroom.class_code, starts_local, session_id)
    return buf.getvalue(), filename
