from collections import Counter
from hashlib import sha256
import hmac
from io import BytesIO
import json
import re
from time import monotonic
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from ..database import begin_write, search_key
from ..errors import ApiError
from ..models import Class, Student
from ..schemas.management import Code, Name
from ..security import Session
from .management import require_entity


HEADERS = ("student_code", "full_name", "major", "cohort", "class_code")
MAX_ROWS = 1000
MAX_COLUMNS = 64
MAX_UNPACKED_BYTES = 24 * 1024 * 1024
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
CODE = TypeAdapter(Code)
NAME = TypeAdapter(Name)


class ImportRow(BaseModel):
    row: int
    student_code: str
    full_name: str
    major: str
    cohort: str
    class_code: str
    errors: list[str]
    class_id: int | None = Field(default=None, exclude=True)


class ImportPreview(BaseModel):
    rows: list[ImportRow]
    valid_count: int
    error_count: int
    token: str | None = None


def check_archive(content: bytes):
    with ZipFile(BytesIO(content)) as archive:
        members = archive.infolist()
        if len(members) > 512 or sum(member.file_size for member in members) > MAX_UNPACKED_BYTES:
            raise ApiError(413, "xlsx_too_large", "Tệp Excel vượt giới hạn sau khi giải nén.")
        content_types = fromstring(archive.read("[Content_Types].xml"))
        if not any(item.get("ContentType") == XLSX_TYPE for item in content_types):
            raise InvalidFileException("Invalid XLSX content type")


def cell_text(cell, name: str, errors: list[str]) -> str:
    value = cell.value
    if value is None:
        return ""
    if cell.data_type in {"f", "e"}:
        errors.append(f"{name} chứa công thức hoặc ô lỗi.")
        return ""
    if isinstance(value, str):
        return value.strip()
    if (name != "full_name" and type(value) in {int, float}
            and 0 <= value <= 999_999_999_999_999 and int(value) == value):
        code = str(int(value))
        return code.zfill(len(cell.number_format)) if re.fullmatch(r"0{1,30}", cell.number_format or "") else code
    errors.append(f"{name} phải là văn bản hoặc mã hợp lệ.")
    return ""


def read_rows(content: bytes) -> list[ImportRow]:
    try:
        check_archive(content)
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            sheet = workbook.worksheets[0]
            sheet.reset_dimensions()
            cells = sheet.iter_rows(max_col=MAX_COLUMNS)
            header = [str(cell.value or "").strip().lstrip("\ufeff").casefold()
                      for cell in next(cells, ())]
            if any(header.count(name) != 1 for name in HEADERS):
                raise ApiError(422, "xlsx_headers", "Dòng 1 cần đúng một cột cho mỗi tên: " + ", ".join(HEADERS) + ".")
            indices = {name: header.index(name) for name in HEADERS}
            rows = []
            for row_number, cells_in_row in enumerate(cells, start=2):
                if row_number > MAX_ROWS + 1:
                    raise ApiError(413, "xlsx_row_limit", "Danh sách chỉ hỗ trợ tối đa 1.000 dòng dữ liệu.")
                selected = {name: cells_in_row[index] for name, index in indices.items()}
                if all(cell.value is None or cell.value == "" for cell in selected.values()):
                    continue
                errors = []
                values = {name: cell_text(cell, name, errors) for name, cell in selected.items()}
                for name, value in values.items():
                    if not value:
                        if selected[name].value is None or selected[name].value == "":
                            errors.append(f"Thiếu {name}.")
                        elif isinstance(selected[name].value, str) and not selected[name].value.strip():
                            errors.append(f"Thiếu {name}.")
                        continue
                    try:
                        values[name] = (CODE if name in {"student_code", "class_code"} else NAME).validate_python(value)
                    except ValidationError:
                        errors.append(f"{name} vượt độ dài cho phép.")
                rows.append(ImportRow(row=row_number, errors=errors,
                                      **{key: value[:150] for key, value in values.items()}))
            if not rows:
                raise ApiError(422, "xlsx_empty", "Bảng tính đầu tiên chưa có sinh viên.")
            return rows
        finally:
            workbook.close()
    except ApiError:
        raise
    except (BadZipFile, DefusedXmlException, ParseError, InvalidFileException, OSError,
            KeyError, IndexError, TypeError, ValueError, RuntimeError, OverflowError):
        raise ApiError(422, "invalid_xlsx", "Không đọc được tệp Excel .xlsx hợp lệ.") from None


def matches_catalog(value, item) -> bool:
    return value.upper() == item.code.upper() or search_key(value).strip() == search_key(item.name).strip()


def validate_rows(db, rows: list[ImportRow], class_id: int | None) -> ImportPreview:
    if class_id is not None:
        require_entity(db, Class, class_id)
    counts = Counter(row.student_code.upper() for row in rows if row.student_code)
    existing = {code.upper() for code in db.scalars(select(Student.student_code))}
    classrooms = {}
    for classroom in db.scalars(select(Class).options(joinedload(Class.major), joinedload(Class.cohort))):
        classrooms.setdefault(classroom.class_code.upper(), []).append(classroom)
    for row in rows:
        code = row.student_code.upper()
        if counts[code] > 1:
            row.errors.append("Trùng mã sinh viên trong tệp.")
        if code in existing:
            row.errors.append("Mã sinh viên đã tồn tại trong hệ thống.")
        matches = classrooms.get(row.class_code.upper(), [])
        if len(matches) != 1:
            if row.class_code:
                row.errors.append("Mã lớp không tồn tại hoặc không xác định duy nhất.")
            continue
        classroom = matches[0]
        if class_id is not None and class_id != classroom.id:
            row.errors.append("Dòng này thuộc lớp khác với lớp đang mở.")
        if row.major and not matches_catalog(row.major, classroom.major):
            row.errors.append("Ngành không khớp với lớp.")
        if row.cohort and not matches_catalog(row.cohort, classroom.cohort):
            row.errors.append("Khóa tuyển sinh không khớp với lớp.")
        row.class_id = classroom.id
    invalid = sum(bool(row.errors) for row in rows)
    return ImportPreview(rows=rows, valid_count=len(rows) - invalid, error_count=invalid)


def sign_preview(key: bytes, active: Session, content: bytes, class_id: int | None, expires: int):
    message = json.dumps([active.username, active.role, class_id, expires, sha256(content).hexdigest()])
    digest = hmac.digest(key, message.encode("utf-8"), "sha256").hex()
    return f"{expires}.{digest}"


def preview_import(db, content, class_id, active, key):
    preview = validate_rows(db, read_rows(content), class_id)
    if preview.error_count == 0:
        preview.token = sign_preview(key, active, content, class_id, int(monotonic()) + 600)
    return preview


def confirm_import(db, content, class_id, token, active, key):
    match = re.fullmatch(r"([0-9]{1,14})\.[0-9a-f]{64}", token or "")
    expires = int(match[1]) if match else 0
    if expires <= monotonic() or not hmac.compare_digest(token, sign_preview(key, active, content, class_id, expires)):
        raise ApiError(409, "import_preview_required", "Hãy xem trước lại đúng tệp Excel trước khi xác nhận.")
    rows = read_rows(content)
    begin_write(db)
    preview = validate_rows(db, rows, class_id)
    if preview.error_count:
        raise ApiError(409, "import_changed", "Dữ liệu đã thay đổi sau khi xem trước.", **{
            str(row.row): " · ".join(row.errors) for row in rows if row.errors
        })
    db.add_all(Student(student_code=row.student_code, full_name=row.full_name, class_id=row.class_id) for row in rows)
    db.commit()
    return len(rows)
