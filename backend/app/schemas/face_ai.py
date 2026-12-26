from typing import Literal

from pydantic import BaseModel, ConfigDict, PrivateAttr

from .management import FaceStatus


class RegistrationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reprocess: bool = False


class RegistrationFailureView(BaseModel):
    code: str
    message: str
    image_index: int | None


class RegistrationView(BaseModel):
    status: FaceStatus
    image_count: int
    model_version: str | None = None
    failure: RegistrationFailureView | None = None
    review: dict | None = None


class BoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int


class FaceResult(BaseModel):
    bounding_box: BoundingBox
    student_id: int | None
    student_code: str | None
    full_name: str | None
    similarity: float | None
    status: Literal["matched", "unknown"]
    liveness: dict | None = None


class FrameResult(BaseModel):
    # Server-only fingerprints & ephemeral liveness signals, never accepted from API input.
    _approval_fingerprints: dict | None = PrivateAttr(default=None)
    _class_id: int | None = PrivateAttr(default=None)
    _liveness_signals: list = PrivateAttr(default_factory=list)
    _liveness_patches: list = PrivateAttr(default_factory=list)
    frame_id: int = 1
    image_width: int
    image_height: int
    model_version: str
    liveness_model_version: str | None = None
    liveness_latency_ms: float | None = None
    total_latency_ms: float | None = None
    faces: list[FaceResult]
