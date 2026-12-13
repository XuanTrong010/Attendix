from typing import Literal
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


DEVICE_CATEGORIES = ("phone", "tablet", "desktop", "unknown")


def _clean_text(value: str | None, max_len: int = 100) -> str | None:
    if value is None:
        return None
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", " ", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return None
    return cleaned[:max_len]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreatePairingInput(StrictModel):
    attendance_session_id: int = Field(gt=0, le=2**31 - 1)
    replace_existing: bool = False


class JoinPairingInput(StrictModel):
    token: str | None = Field(default=None, min_length=20, max_length=128)
    code: str | None = Field(default=None, max_length=16)
    device_label: str | None = Field(default=None, max_length=120)
    device_category: Literal["phone", "tablet", "desktop", "unknown"] = "unknown"

    @field_validator("token")
    @classmethod
    def validate_token(cls, value: str | None):
        if value is None:
            return None
        cleaned = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", cleaned):
            raise ValueError("Mã QR không hợp lệ.")
        return cleaned

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str | None):
        if value is None:
            return None
        digits = re.sub(r"[\s-]+", "", value.strip())
        if not re.fullmatch(r"[0-9]{6}", digits):
            raise ValueError("Mã kết nối phải gồm đúng 6 chữ số.")
        return digits

    @field_validator("device_label")
    @classmethod
    def validate_device_label(cls, value: str | None):
        return _clean_text(value, 100)

    @model_validator(mode="after")
    def require_token_or_code(self):
        if bool(self.token) == bool(self.code):
            raise ValueError("Cần cung cấp chính xác mã QR hoặc mã kết nối 6 chữ số.")
        return self


class DisconnectPairingInput(StrictModel):
    reason: str | None = Field(default=None, max_length=120)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None):
        return _clean_text(value, 120)
