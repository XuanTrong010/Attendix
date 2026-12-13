import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException


logger = logging.getLogger(__name__)


class ApiError(HTTPException):
    def __init__(self, status: int, error_code: str, message: str, **fields: str):
        self.code = error_code
        self.fields = fields
        super().__init__(status_code=status, detail=message)


def error_response(status: int, code: str, message: str, fields: dict[str, str] | None = None,
                   headers: dict[str, Any] | None = None):
    error: dict[str, Any] = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    return JSONResponse({"error": error}, status_code=status, headers=headers)


async def http_error(_request: Request, exc: HTTPException):
    if isinstance(exc, ApiError):
        return error_response(exc.status_code, exc.code, exc.detail, exc.fields, exc.headers)
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "request_error")
    return error_response(exc.status_code, code, str(exc.detail), headers=exc.headers)


async def validation_error(_request: Request, exc: RequestValidationError):
    fields = {}
    for error in exc.errors():
        field = str(error["loc"][-1])
        error_type = error["type"]
        if error_type in {"missing", "string_too_short"}:
            message = "Trường này là bắt buộc."
        elif error_type == "string_too_long":
            message = f"Tối đa {error['ctx']['max_length']} ký tự."
        else:
            message = "Giá trị không hợp lệ."
        fields.setdefault(field, message)
    return error_response(422, "validation_error", "Kiểm tra lại dữ liệu đã nhập.", fields)


async def database_error(_request: Request, exc: SQLAlchemyError):
    if isinstance(exc, IntegrityError):
        return error_response(409, "database_conflict", "Dữ liệu bị trùng hoặc đang được tham chiếu.")
    if isinstance(exc, OperationalError) and "database is locked" in str(exc.orig):
        return error_response(503, "database_busy", "Cơ sở dữ liệu đang bận. Hãy thử lại.")
    logger.error("Database error (%s)", type(exc).__name__)
    return error_response(500, "database_error", "Có lỗi khi truy cập cơ sở dữ liệu.")


async def unexpected_error(_request: Request, exc: Exception):
    logger.error("Unhandled server error (%s)", type(exc).__name__)
    return error_response(500, "server_error", "Không thể xử lý yêu cầu trên máy chủ. Hãy thử lại.")
