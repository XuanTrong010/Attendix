"""SFace embedding extraction and alignment."""

from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

from .config import EMBEDDING_SIZE, model_file_ready
from .schemas import FaceEngineError, INFERENCE_FAILED, MODEL_UNAVAILABLE


class FaceRecognizer:
    """Wraps ``cv2.FaceRecognizerSF`` (SFace 2021dec).

    Alignment reuses YuNet's landmarks, which is the alignment the SFace
    weights were evaluated with. Embeddings are L2-normalised float32.
    """

    embedding_size = EMBEDDING_SIZE

    def __init__(self, model_path: str | Path) -> None:
        path = Path(model_path)
        if not model_file_ready(path):
            raise FaceEngineError(MODEL_UNAVAILABLE, "Recognizer model file is not available.")
        try:
            self._model = cv2.FaceRecognizerSF.create(
                model=str(path),
                config="",
                backend_id=cv2.dnn.DNN_BACKEND_DEFAULT,
                target_id=cv2.dnn.DNN_TARGET_CPU,
            )
        except cv2.error as exc:  # pragma: no cover - depends on local files
            raise FaceEngineError(MODEL_UNAVAILABLE, "Recognizer model could not be loaded.") from exc
        self._lock = threading.Lock()

    def align(self, image: np.ndarray, face_row: np.ndarray) -> np.ndarray:
        with self._lock:
            try:
                return self._model.alignCrop(image, face_row)
            except cv2.error as exc:
                raise FaceEngineError(INFERENCE_FAILED, "Face alignment failed.") from exc

    def embed_aligned(self, aligned: np.ndarray) -> np.ndarray:
        """Feature vector for a 112x112 aligned crop."""
        if aligned is None or aligned.size == 0:
            raise FaceEngineError(INFERENCE_FAILED, "Aligned face is empty.")
        with self._lock:
            try:
                feature = self._model.feature(aligned)
            except cv2.error as exc:
                raise FaceEngineError(INFERENCE_FAILED, "Embedding extraction failed.") from exc
        return _normalize(np.asarray(feature, dtype=np.float32).reshape(-1))

    def embed(self, image: np.ndarray, face_row: np.ndarray) -> np.ndarray:
        return self.embed_aligned(self.align(image, face_row))


def _normalize(vector: np.ndarray) -> np.ndarray:
    vector = np.asarray(vector, dtype=np.float32)
    if vector.shape != (EMBEDDING_SIZE,):
        raise FaceEngineError(INFERENCE_FAILED, "Embedding has an unexpected size.")
    if not np.all(np.isfinite(vector)):
        raise FaceEngineError(INFERENCE_FAILED, "Embedding contains non-finite values.")
    norm = float(np.linalg.norm(vector))
    if norm < 1e-6:
        raise FaceEngineError(INFERENCE_FAILED, "Embedding has zero magnitude.")
    return (vector / norm).astype(np.float32)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Plain cosine similarity in [-1, 1]; inputs are expected to be normalised."""
    return float(np.clip(np.dot(a, b), -1.0, 1.0))
