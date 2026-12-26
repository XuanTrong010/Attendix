"""Engine configuration.

Values here are tuning knobs, not part of the integration contract. The
public constructor of :class:`pipeline.FaceEngine` only accepts
``detector_path`` and ``recognizer_path`` as the contract requires; extra
settings are passed through the optional ``config`` keyword for tests and
for local tuning without touching the contract.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


# Weights + embedding recipe. Bump when either model or the alignment /
# aggregation logic changes in a way that invalidates stored vectors.
MODEL_VERSION = "sface-yunet-2023mar-v1"
EMBEDDING_SIZE = 128

DEFAULT_MODEL_DIR = Path(__file__).resolve().parent / "models"
DEFAULT_DETECTOR_FILENAME = "face_detection_yunet_2023mar.onnx"
DEFAULT_RECOGNIZER_FILENAME = "face_recognition_sface_2021dec.onnx"
DEFAULT_PAD_V2_FILENAME = "MiniFASNetV2.onnx"
DEFAULT_PAD_V1SE_FILENAME = "MiniFASNetV1SE.onnx"


@dataclass(frozen=True, slots=True)
class EngineConfig:
    # Image limits (contract: 10 MiB / 25 MP after conversion).
    max_image_bytes: int = 10 * 1024 * 1024
    max_image_pixels: int = 25_000_000
    max_image_side: int = 20_000  # guards absurd aspect ratios before decode

    # Detection. Long side is capped for CPU throughput; boxes are always
    # projected back to original-frame pixels.
    detection_input_size: int = 640
    min_detection_score: float = 0.65
    nms_threshold: float = 0.3
    top_k: int = 5000

    # Enrollment quality gates.
    enroll_min_faces: int = 1
    enroll_max_faces: int = 5
    enroll_min_face_pixels: int = 64
    enroll_min_sharpness: float = 18.0  # variance of Laplacian
    enroll_min_brightness: float = 35.0
    enroll_max_brightness: float = 225.0
    # Each photo's mean cosine similarity to the other 1-4 photos must pass.
    enroll_min_consistency: float = 0.42

    # Recognition.
    default_threshold: float = 0.363  # OpenCV reference value for SFace cosine
    min_face_pixels: int = 32
    min_candidate_norm: float = 1e-6

    @classmethod
    def from_env(cls) -> "EngineConfig":
        """Read optional overrides; unknown or invalid values are ignored."""
        raw = os.environ.get("FACE_RECOGNITION_THRESHOLD")
        if not raw:
            return cls()
        try:
            value = float(raw)
        except ValueError:
            return cls()
        if not -1.0 <= value <= 1.0:
            return cls()
        from dataclasses import replace

        return replace(cls(), default_threshold=value)


def model_file_ready(path: Path) -> bool:
    """True when ``path`` holds real weights, not a Git LFS pointer stub."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(64)
        size = path.stat().st_size
    except OSError:
        return False
    if head.startswith(b"version https://git-lfs"):
        return False
    return size > 4096


def _fallback_model_dirs() -> tuple[Path, ...]:
    """Search order when no explicit path is given.

    Bundled weights first, then ``FACE_MODEL_DIR``, then the backend's local
    store (where deployment keeps them). Tests and scripts benefit; the
    backend always passes explicit paths.
    """
    dirs = [DEFAULT_MODEL_DIR]
    override = os.environ.get("FACE_MODEL_DIR")
    if override:
        dirs.append(Path(override))
    dirs.append(DEFAULT_MODEL_DIR.parents[1] / "backend" / "data" / "ai-models")
    return tuple(dirs)


def resolve_model_paths(
    detector_path: str | os.PathLike[str] | None = None,
    recognizer_path: str | os.PathLike[str] | None = None,
) -> tuple[Path, Path]:
    """Resolve model paths; explicit arguments win over bundled and local stores.

    When a path is omitted, the first directory holding usable weights is used,
    so the engine starts without configuration on a dev machine where the
    backend already downloaded them.
    """
    detector = Path(detector_path) if detector_path else None
    recognizer = Path(recognizer_path) if recognizer_path else None
    if detector is not None and recognizer is not None:
        return detector, recognizer

    searched = _fallback_model_dirs()
    if detector is None:
        detector = _search(searched, DEFAULT_DETECTOR_FILENAME)
    if recognizer is None:
        # Prefer the directory the detector came from, then the full search path.
        recognizer = _search((detector.parent, *searched), DEFAULT_RECOGNIZER_FILENAME)
    return detector, recognizer


def resolve_pad_model_paths(
    pad_v2_path: str | os.PathLike[str] | None = None,
    pad_v1se_path: str | os.PathLike[str] | None = None,
) -> tuple[Path, Path]:
    """Resolve MiniFASNetV2 (scale 2.7) and MiniFASNetV1SE (scale 4.0) ONNX paths."""
    env_v2 = os.environ.get("FACE_PAD_V2_PATH", "").strip()
    env_v1se = os.environ.get("FACE_PAD_V1SE_PATH", "").strip()
    searched = _fallback_model_dirs()
    v2 = Path(pad_v2_path) if pad_v2_path else (Path(env_v2) if env_v2 else _search(searched, DEFAULT_PAD_V2_FILENAME))
    v1se = (
        Path(pad_v1se_path)
        if pad_v1se_path
        else (Path(env_v1se) if env_v1se else _search((v2.parent, *searched), DEFAULT_PAD_V1SE_FILENAME))
    )
    return v2, v1se


def _search(directories: tuple[Path, ...], filename: str) -> Path:
    """First usable file in ``directories``; otherwise the first path candidate.

    Returning a non-existent path keeps the failure at model-load time, where
    it surfaces as ``MODEL_UNAVAILABLE`` instead of a confusing earlier error.
    """
    for directory in directories:
        candidate = directory / filename
        if model_file_ready(candidate):
            return candidate
    return directories[0] / filename
