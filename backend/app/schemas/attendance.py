from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .management import EntityId


ResultStatus = Literal["present", "late", "absent", "excused"]


class SettingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    starts_at: AwareDatetime
    late_minutes: int = Field(default=10, ge=0, le=180)
    window_seconds: int = Field(default=8, ge=2, le=60)


class SessionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["start", "pause", "resume", "finish"]
    camera_consent: bool = False


class OfficialResult(BaseModel):
    student_id: EntityId
    status: ResultStatus


class ResultsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=0)
    results: list[OfficialResult] = Field(max_length=1500)
