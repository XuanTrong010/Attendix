"""Public data contract for the face engine.

Mirrors ``shared/ai_contract.md`` exactly. Any change here requires a
matching change to the contract; do not extend these types unilaterally.
"""

from __future__ import annotations

from typing import Literal, Sequence, TypedDict


MimeType = Literal["image/jpeg", "image/png"]


class ImageInput(TypedDict):
    data: bytes
    mime_type: MimeType


class FrameInput(TypedDict):
    frame_id: int
    data: bytes
    mime_type: Literal["image/jpeg"]


class Box(TypedDict):
    x: int
    y: int
    width: int
    height: int


class FaceProfileResult(TypedDict):
    embedding: list[float]
    model_version: str


class Candidate(FaceProfileResult):
    student_id: int


class FaceMatch(TypedDict):
    bbox: Box
    status: Literal["matched", "unknown"]
    student_id: int | None
    similarity: float | None


class FrameResult(TypedDict):
    frame_id: int
    image_width: int
    image_height: int
    model_version: str
    faces: list[FaceMatch]


# Error codes from the contract's error table.
INVALID_IMAGE_COUNT = "INVALID_IMAGE_COUNT"
UNSUPPORTED_IMAGE = "UNSUPPORTED_IMAGE"
IMAGE_TOO_LARGE = "IMAGE_TOO_LARGE"
INVALID_IMAGE = "INVALID_IMAGE"
NO_FACE = "NO_FACE"
MULTIPLE_FACES = "MULTIPLE_FACES"
UNUSABLE_FACE = "UNUSABLE_FACE"
INVALID_FRAME_ID = "INVALID_FRAME_ID"
INVALID_CANDIDATE = "INVALID_CANDIDATE"
INVALID_THRESHOLD = "INVALID_THRESHOLD"
MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
INFERENCE_FAILED = "INFERENCE_FAILED"

ERROR_CODES = frozenset(
    {
        INVALID_IMAGE_COUNT,
        UNSUPPORTED_IMAGE,
        IMAGE_TOO_LARGE,
        INVALID_IMAGE,
        NO_FACE,
        MULTIPLE_FACES,
        UNUSABLE_FACE,
        INVALID_FRAME_ID,
        INVALID_CANDIDATE,
        INVALID_THRESHOLD,
        MODEL_UNAVAILABLE,
        INFERENCE_FAILED,
    }
)


class FaceEngineError(Exception):
    """Structured engine failure.

    ``message`` is safe for logs and API responses: it never contains image
    bytes, embeddings, file paths or other internal detail.
    """

    def __init__(self, code: str, message: str, image_index: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.image_index = image_index

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "message": self.message,
            "image_index": self.image_index,
        }

    def __repr__(self) -> str:  # keeps accidental logging free of payloads
        return f"FaceEngineError(code={self.code!r}, image_index={self.image_index!r})"


__all__: Sequence[str] = (
    "Box",
    "Candidate",
    "ERROR_CODES",
    "FaceEngineError",
    "FaceMatch",
    "FaceProfileResult",
    "FrameInput",
    "FrameResult",
    "ImageInput",
    "MimeType",
)
