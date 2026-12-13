"""Shared fixtures for the AI engine test suite.

Tests that need the real YuNet/SFace weights or portrait photos skip when the
files are absent, so the suite runs on a bare checkout without inventing
results. Set ``FACE_TEST_FIXTURE_DIR`` to a directory holding portrait photos
to enable the model-backed tests.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from ai_engine.config import model_file_ready, resolve_model_paths

FIXTURE_DIR = Path(os.environ.get("FACE_TEST_FIXTURE_DIR", ROOT / "tests" / "fixtures"))

MODEL_PATHS = resolve_model_paths(os.getenv("FACE_DETECTOR_PATH"), os.getenv("FACE_RECOGNIZER_PATH"))
MODELS_AVAILABLE = all(map(model_file_ready, MODEL_PATHS))

needs_models = pytest.mark.skipif(
    MODELS_AVAILABLE is False,
    reason="YuNet/SFace ONNX weights were not found.",
)


def portrait_images() -> list[Path]:
    """Single-face photos of one consented identity, with an independent probe."""
    if not FIXTURE_DIR.is_dir():
        return []
    suffixes = {".jpg", ".jpeg", ".png"}
    return sorted(p for p in FIXTURE_DIR.iterdir() if p.is_file() and p.suffix.lower() in suffixes)


# Identity evaluation needs at least two distinct people; that is never assumed.
def identity_images() -> dict[str, list[Path]]:
    result: dict[str, list[Path]] = {}
    if not FIXTURE_DIR.is_dir():
        return result
    for person_dir in sorted(p for p in FIXTURE_DIR.iterdir() if p.is_dir()):
        photos = sorted(
            p for p in person_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        )
        if photos:
            result[person_dir.name] = photos
    return result


needs_portraits = pytest.mark.skipif(
    MODELS_AVAILABLE is False or len(portrait_images()) < 4,
    reason="Portrait fixtures need 3 enrollment images and a distinct probe.",
)

needs_identities = pytest.mark.skipif(
    MODELS_AVAILABLE is False or len(identity_images()) < 2,
    reason="Identity fixtures (two people with >=2 photos each) are not available.",
)


def encode(image: np.ndarray, fmt: str = ".png") -> bytes:
    ok, buffer = False, None
    import cv2

    if fmt == ".png":
        ok, buffer = cv2.imencode(".png", image)
    else:
        ok, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok and buffer is not None
    return buffer.tobytes()


def noise_image(width: int = 320, height: int = 240, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)


def flat_image(width: int = 320, height: int = 240) -> np.ndarray:
    return np.full((height, width, 3), 128, dtype=np.uint8)


# ------------------------------------------------------------------ fakes


class FakeFace(tuple):
    """Stand-in for ``detector.DetectedFace`` without importing OpenCV types."""

    __slots__ = ()

    def __new__(cls, x: int, y: int, w: int, h: int, score: float = 0.95):
        return super().__new__(cls, (x, y, w, h, score))

    x = property(lambda self: self[0])
    y = property(lambda self: self[1])
    width = property(lambda self: self[2])
    height = property(lambda self: self[3])
    score = property(lambda self: self[4])

    @property
    def raw(self) -> np.ndarray:
        row = np.zeros(15, dtype=np.float32)
        row[:4] = (self.x, self.y, self.width, self.height)
        row[14] = self.score
        return row


class FakeDetector:
    def __init__(self, faces=None):
        self.faces = list(faces or [])
        self.calls = 0

    def detect(self, image):  # noqa: ANN001 - duck typed
        self.calls += 1
        return list(self.faces)

    def close(self):
        self.faces = []


class FakeRecognizer:
    """Returns preset embeddings in order; align yields a 112x112 crop."""

    embedding_size = 128

    def __init__(self, vectors, crop: np.ndarray | None = None):
        self.vectors = list(vectors)
        self.calls = 0
        self.crop = crop

    def align(self, image, face_row):  # noqa: ANN001 - duck typed
        if self.crop is not None:
            return self.crop
        return noise_image(112, 112, seed=3)

    def embed(self, image, face_row):  # noqa: ANN001 - duck typed
        self.calls += 1
        vector = self.vectors.pop(0)
        return np.asarray(vector, dtype=np.float32)

    def embed_aligned(self, aligned):  # noqa: ANN001 - duck typed
        self.calls += 1
        if not self.vectors:
            raise AssertionError("unexpected extra embedding call")
        return np.asarray(self.vectors.pop(0), dtype=np.float32)


def unit_vector(index: int = 0, size: int = 128) -> np.ndarray:
    vector = np.zeros(size, dtype=np.float32)
    vector[index % size] = 1.0
    return vector


def blended(vector: np.ndarray, other: np.ndarray, weight: float) -> np.ndarray:
    mixed = (1.0 - weight) * vector.astype(np.float64) + weight * other.astype(np.float64)
    return (mixed / np.linalg.norm(mixed)).astype(np.float32)
