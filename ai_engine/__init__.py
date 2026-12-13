"""AI face engine for CampusCheck.

Public surface: :class:`FaceEngine` plus the types and errors defined in
``shared/ai_contract.md``.
"""

from .config import EMBEDDING_SIZE, MODEL_VERSION, EngineConfig
from .detector import DetectedFace, FaceDetector
from .enrollment import register_profile
from .pipeline import FaceEngine, FrameTiming
from .recognizer import FaceRecognizer, cosine_similarity
from .schemas import (
    Box,
    Candidate,
    FaceEngineError,
    FaceMatch,
    FaceProfileResult,
    FrameInput,
    FrameResult,
    ImageInput,
)

__all__ = [
    "Box",
    "Candidate",
    "DetectedFace",
    "EMBEDDING_SIZE",
    "EngineConfig",
    "FaceDetector",
    "FaceEngine",
    "FaceEngineError",
    "FaceMatch",
    "FaceProfileResult",
    "FaceRecognizer",
    "FrameInput",
    "FrameResult",
    "FrameTiming",
    "ImageInput",
    "MODEL_VERSION",
    "cosine_similarity",
    "register_profile",
]
