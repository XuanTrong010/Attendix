"""YuNet face detection wrapper (OpenCV Zoo, 2023mar weights).

The model is created once per :class:`FaceDetector` instance. Detection runs
on a downscaled copy for CPU throughput; every box and landmark is projected
back to original-image pixels before it leaves this module.
"""

from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

from .config import EngineConfig, model_file_ready
from .schemas import FaceEngineError, INFERENCE_FAILED, MODEL_UNAVAILABLE


class DetectedFace(NamedTuple):
    """One detection in original-image pixel coordinates."""

    x: int
    y: int
    width: int
    height: int
    score: float
    landmarks: np.ndarray  # shape (5, 2), float32, original pixels
    raw: np.ndarray  # the 15-value YuNet row (bbox, 5 landmarks, score)


class FaceDetector:
    def __init__(self, model_path: str | Path, config: EngineConfig | None = None) -> None:
        self._config = config or EngineConfig()
        path = Path(model_path)
        if not model_file_ready(path):
            raise FaceEngineError(MODEL_UNAVAILABLE, "Detector model file is not available.")
        try:
            self._model = cv2.FaceDetectorYN.create(
                model=str(path),
                config="",
                input_size=(320, 320),
                score_threshold=float(self._config.min_detection_score),
                nms_threshold=float(self._config.nms_threshold),
                top_k=int(self._config.top_k),
                backend_id=cv2.dnn.DNN_BACKEND_DEFAULT,
                target_id=cv2.dnn.DNN_TARGET_CPU,
            )
        except cv2.error as exc:  # pragma: no cover - depends on local files
            raise FaceEngineError(MODEL_UNAVAILABLE, "Detector model could not be loaded.") from exc
        self._lock = threading.Lock()
        self._size: tuple[int, int] | None = None

    def close(self) -> None:
        self._model = None  # type: ignore[assignment]

    def detect(self, image: np.ndarray) -> list[DetectedFace]:
        """Detect faces in a BGR image. Returns boxes sorted by y then x."""
        height, width = image.shape[:2]
        if height == 0 or width == 0:
            return []

        scale = self._scale_for(width, height)
        if scale < 1.0:
            resized = cv2.resize(
                image,
                (max(1, round(width * scale)), max(1, round(height * scale))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            resized = image
        rh, rw = resized.shape[:2]

        with self._lock:
            try:
                if self._size != (rw, rh):
                    self._model.setInputSize((rw, rh))
                    self._size = (rw, rh)
                _, rows = self._model.detect(resized)
            except cv2.error as exc:
                raise FaceEngineError(INFERENCE_FAILED, "Face detection failed.") from exc
        if rows is None or len(rows) == 0:
            return []

        faces: list[DetectedFace] = []
        to_original = np.array([width / rw, height / rh], dtype=np.float32)
        row_scale = np.tile(to_original, 7)
        for row in np.asarray(rows, dtype=np.float32):
            score = float(row[14])
            if score < self._config.min_detection_score or not np.isfinite(row).all():
                continue
            raw = row.copy()
            raw[:14] *= row_scale
            fx, fy, fw, fh = map(float, raw[:4])
            box = _clip_box(fx, fy, fw, fh, width, height)
            if box is None:
                continue
            landmarks = raw[4:14].reshape(5, 2).copy()
            landmarks[:, 0] = np.clip(landmarks[:, 0], 0, width - 1)
            landmarks[:, 1] = np.clip(landmarks[:, 1], 0, height - 1)
            faces.append(
                DetectedFace(
                    x=box[0],
                    y=box[1],
                    width=box[2],
                    height=box[3],
                    score=score,
                    landmarks=landmarks,
                    raw=raw,
                )
            )
        faces.sort(key=lambda f: (f.y, f.x))
        return faces

    def _scale_for(self, width: int, height: int) -> float:
        longest = max(width, height)
        limit = max(64, int(self._config.detection_input_size))
        return 1.0 if longest <= limit else limit / float(longest)


def _clip_box(
    x: float, y: float, w: float, h: float, img_w: int, img_h: int
) -> tuple[int, int, int, int] | None:
    """Clip a float box to the image; returns integer half-open box or None."""
    x0 = max(0.0, min(x, float(img_w)))
    y0 = max(0.0, min(y, float(img_h)))
    x1 = max(0.0, min(x + w, float(img_w)))
    y1 = max(0.0, min(y + h, float(img_h)))
    ix0, iy0, ix1, iy1 = math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)
    if ix1 <= ix0 or iy1 <= iy0:
        return None
    return ix0, iy0, ix1 - ix0, iy1 - iy0
