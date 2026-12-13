from dataclasses import dataclass
from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from ..errors import ApiError
from ..security import MAX_IMPORT_BYTES, MAX_IMPORT_REQUEST_BYTES, RosterManager
from ..services import student_import as service
from ..services.accounts import require_teacher_classes
from .management import Db, OptionalClassId


router = APIRouter(prefix="/students/import", tags=["student import"])


class MemoryWorkbookParser(MultiPartParser):
    spool_max_size = MAX_IMPORT_REQUEST_BYTES


@dataclass(frozen=True)
class WorkbookUpload:
    content: bytes
    token: str | None


async def read_upload(request: Request, _active: RosterManager):
    request.app.state.admin_security.limit("student_import", 20)
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "multipart/form-data":
        raise ApiError(415, "invalid_import_form", "Gửi tệp Excel bằng multipart/form-data.")
    parser = MemoryWorkbookParser(request.headers, request.stream(), max_files=1,
                                  max_fields=1, max_part_size=1024)
    try:
        form = await parser.parse()
    except MultiPartException:
        raise ApiError(422, "invalid_import_form", "Chỉ chọn một tệp .xlsx.") from None
    try:
        file = form.get("file")
        token = form.get("token")
        if not isinstance(file, UploadFile) or PurePath(file.filename or "").suffix.casefold() != ".xlsx":
            raise ApiError(415, "unsupported_xlsx", "Chọn tệp Excel .xlsx.")
        content = await file.read(MAX_IMPORT_BYTES + 1)
        if len(content) > MAX_IMPORT_BYTES:
            raise ApiError(413, "xlsx_too_large", "Tệp Excel tối đa 2 MiB.")
        return WorkbookUpload(content, token if isinstance(token, str) else None)
    finally:
        await form.close()


Upload = Annotated[WorkbookUpload, Depends(read_upload)]


@router.post("/preview", response_model=service.ImportPreview)
def preview(request: Request, active: RosterManager, upload: Upload, db: Db, class_id: OptionalClassId = None):
    require_teacher_classes(db, active, [class_id])
    return service.preview_import(db, upload.content, class_id, active, request.app.state.import_key)


@router.post("/confirm", status_code=201)
def confirm(request: Request, active: RosterManager, upload: Upload, db: Db, class_id: OptionalClassId = None):
    require_teacher_classes(db, active, [class_id])
    total = service.confirm_import(db, upload.content, class_id, upload.token, active, request.app.state.import_key)
    return {"imported_count": total}
