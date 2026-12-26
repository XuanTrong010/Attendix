"""``FaceEngine``: the single object the backend holds for its lifetime.

Models load once in ``__init__``; calls are serialised with a lock so the
backend may invoke the engine from worker threads. No state is carried
between frames or registrations other than the loaded models and timing
metrics, so each frame is processed independently as the contract requires.
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .config import (
    EMBEDDING_SIZE,
    MODEL_VERSION,
    EngineConfig,
    resolve_model_paths,
)
from .detector import FaceDetector
from .enrollment import register_profile
from .image_utils import decode_image
from .recognizer import FaceRecognizer
from .schemas import (
    Box,
    Candidate,
    FaceEngineError,
    FaceMatch,
    FaceProfileResult,
    FrameInput,
    FrameResult,
    INVALID_CANDIDATE,
    INVALID_FRAME_ID,
    INVALID_THRESHOLD,
    ImageInput,
    UNSUPPORTED_IMAGE,
)

@dataclass(frozen=True, slots=True)
class FrameTiming:
    """Last-frame instrumentation. Contains no image data."""

    decode_ms: float
    detect_ms: float
    embed_ms: float
    match_ms: float
    total_ms: float
    faces: int


class FaceEngine:
    model_version: str = MODEL_VERSION
    embedding_size: int = EMBEDDING_SIZE

    def __init__(
        self,
        *,
        detector_path: str | None = None,
        recognizer_path: str | None = None,
        pad_v2_path: str | None = None,
        pad_v1se_path: str | None = None,
        config: EngineConfig | None = None,
    ) -> None:
        from .liveness import PassiveAntiSpoofModel

        cfg = config or EngineConfig.from_env()
        detector_file, recognizer_file = resolve_model_paths(detector_path, recognizer_path)
        self.config = cfg
        self._detector = FaceDetector(detector_file, cfg)
        self._recognizer = FaceRecognizer(recognizer_file)
        # Singleton MiniFASNetV2 + V1SE Passive PAD ensemble loaded once per process.
        self._pad_model = PassiveAntiSpoofModel(pad_v2_path=pad_v2_path, pad_v1se_path=pad_v1se_path)
        self._call_lock = threading.Lock()
        self._last_timing: FrameTiming | None = None

    @property
    def pad_model_ready(self) -> bool:
        return self._pad_model.ready

    @property
    def pad_model_version(self) -> str:
        return self._pad_model.model_version

    @property
    def pad_loaded_models(self) -> list[str]:
        return self._pad_model.loaded_models

    # ------------------------------------------------------------------ API

    def register_profile(self, images: Sequence[ImageInput]) -> FaceProfileResult:
        """Build one L2-normalised profile vector from 1-5 photos.

        The embedding is returned to the caller and never persisted here.
        """
        with self._call_lock:
            result = register_profile(
                images,
                detector=self._detector,
                recognizer=self._recognizer,
                config=self.config,
                model_version=self.model_version,
            )
        return result  # type: ignore[return-value]

    def recognize_frame(
        self,
        frame: FrameInput,
        candidates: Sequence[Candidate],
        *,
        threshold: float,
        include_liveness: bool = False,
        passive_liveness: bool = True,
    ) -> FrameResult:
        with self._call_lock:
            return self._recognize_frame(
                frame,
                candidates,
                threshold,
                include_liveness=include_liveness,
                passive_liveness=passive_liveness,
            )

    def _recognize_frame(
        self,
        frame: FrameInput,
        candidates: Sequence[Candidate],
        threshold: float,
        *,
        include_liveness: bool = False,
        passive_liveness: bool = True,
    ) -> FrameResult:
        started = time.perf_counter()
        frame_id = _validate_frame_id(frame)
        if frame.get("mime_type") != "image/jpeg":
            raise FaceEngineError(UNSUPPORTED_IMAGE, "Frames must be JPEG images.")
        limit = _validate_threshold(threshold)
        parsed = _validate_candidates(candidates, self.model_version, self.config)

        image = decode_image(frame.get("data"), frame.get("mime_type"), self.config)
        height, width = image.shape[:2]
        decode_ms = (time.perf_counter() - started) * 1000.0

        detect_started = time.perf_counter()
        faces = self._detector.detect(image)
        detect_ms = (time.perf_counter() - detect_started) * 1000.0

        embed_started = time.perf_counter()
        # SFace inference is the most expensive step; with no enrolled candidate
        # no identity can be produced, so skip it entirely for that frame.
        probes = self._embed_faces(image, faces) if parsed else [None] * len(faces)
        embed_ms = (time.perf_counter() - embed_started) * 1000.0

        match_started = time.perf_counter()
        matches = _match_faces(faces, probes, parsed, limit, width, height)
        match_ms = (time.perf_counter() - match_started) * 1000.0

        liveness_ms = 0.0
        if include_liveness and faces:
            from .liveness import LIVENESS_MODEL_VERSION, MAX_LIVENESS_FACES, analyze_face_liveness

            lv_started = time.perf_counter()
            # ``faces`` and ``matches`` are both sorted by (y, x)
            for idx, match in enumerate(matches):
                if idx >= MAX_LIVENESS_FACES or idx >= len(faces):
                    break
                signals, patch_64 = analyze_face_liveness(
                    image,
                    faces[idx],
                    passive_enabled=passive_liveness,
                    pad_model=self._pad_model,
                )
                match["liveness_signals"] = signals  # type: ignore[typeddict-unknown-key]
                match["_liveness_patch"] = patch_64  # type: ignore[typeddict-unknown-key]
            liveness_ms = (time.perf_counter() - lv_started) * 1000.0

        self._last_timing = FrameTiming(
            decode_ms=decode_ms,
            detect_ms=detect_ms,
            embed_ms=embed_ms,
            match_ms=match_ms,
            total_ms=(time.perf_counter() - started) * 1000.0,
            faces=len(faces),
        )

        result: FrameResult = {
            "frame_id": frame_id,
            "image_width": int(width),
            "image_height": int(height),
            "model_version": self.model_version,
            "faces": matches,
        }
        if include_liveness:
            from .liveness import LIVENESS_MODEL_VERSION

            result["liveness_model_version"] = LIVENESS_MODEL_VERSION  # type: ignore[typeddict-unknown-key]
            result["liveness_latency_ms"] = round(liveness_ms, 2)  # type: ignore[typeddict-unknown-key]
            result["total_latency_ms"] = round(self._last_timing.total_ms, 2)  # type: ignore[typeddict-unknown-key]
        return result

    @property
    def last_frame_timing(self) -> FrameTiming | None:
        return self._last_timing

    def close(self) -> None:
        with self._call_lock:
            self._detector.close()

    # ------------------------------------------------------------- internal

    def _embed_faces(self, image: np.ndarray, faces: list) -> list[np.ndarray | None]:
        """Embed each detected face; failures degrade that face to ``unknown``."""
        probes: list[np.ndarray | None] = []
        for face in faces:
            if min(face.width, face.height) < self.config.min_face_pixels:
                probes.append(None)
                continue
            try:
                probes.append(self._recognizer.embed(image, face.raw))
            except FaceEngineError:
                probes.append(None)
        return probes


# --------------------------------------------------------------- validation


def _validate_frame_id(frame: object) -> int:
    if not isinstance(frame, dict):
        raise FaceEngineError(INVALID_FRAME_ID, "Frame payload is malformed.")
    frame_id = frame.get("frame_id")
    if isinstance(frame_id, bool) or not isinstance(frame_id, int) or frame_id <= 0:
        raise FaceEngineError(INVALID_FRAME_ID, "frame_id must be a positive integer.")
    return frame_id


def _validate_threshold(threshold: object) -> float:
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise FaceEngineError(INVALID_THRESHOLD, "threshold must be a number in [-1, 1].")
    value = float(threshold)
    if not math.isfinite(value) or value < -1.0 or value > 1.0:
        raise FaceEngineError(INVALID_THRESHOLD, "threshold must be a number in [-1, 1].")
    return value


def _validate_candidates(
    candidates: object, model_version: str, config: EngineConfig
) -> list[tuple[int, np.ndarray]]:
    if candidates is None or isinstance(candidates, (str, bytes, bytearray, dict)):
        raise FaceEngineError(INVALID_CANDIDATE, "candidates must be a sequence.")
    try:
        items = list(candidates)  # type: ignore[arg-type]
    except TypeError as exc:
        raise FaceEngineError(INVALID_CANDIDATE, "candidates must be a sequence.") from exc

    seen: set[int] = set()
    ids = []
    vectors = []
    for item in items:
        if not isinstance(item, dict):
            raise FaceEngineError(INVALID_CANDIDATE, "Candidate entry is malformed.")
        student_id = item.get("student_id")
        if isinstance(student_id, bool) or not isinstance(student_id, int) or student_id <= 0:
            raise FaceEngineError(INVALID_CANDIDATE, "student_id must be a positive integer.")
        if student_id in seen:
            raise FaceEngineError(INVALID_CANDIDATE, "student_id must be unique per call.")
        seen.add(student_id)
        if item.get("model_version") != model_version:
            raise FaceEngineError(INVALID_CANDIDATE, "Candidate model version does not match.")

        raw = item.get("embedding")
        try:
            vector = np.asarray(raw, dtype=np.float64)
        except (TypeError, ValueError, OverflowError) as exc:
            raise FaceEngineError(INVALID_CANDIDATE, "Candidate embedding is malformed.") from exc
        if vector.shape != (EMBEDDING_SIZE,):
            raise FaceEngineError(INVALID_CANDIDATE, "Candidate embedding has the wrong size.")
        ids.append(student_id)
        vectors.append(vector)
    if not vectors:
        return []
    matrix = np.stack(vectors)
    if not np.all(np.isfinite(matrix)) or np.max(np.abs(matrix)) > np.finfo(np.float32).max:
        raise FaceEngineError(INVALID_CANDIDATE, "Candidate embedding has invalid values.")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if np.any(norms <= config.min_candidate_norm):
        raise FaceEngineError(INVALID_CANDIDATE, "Candidate embedding is a zero vector.")
    return list(zip(ids, matrix / norms))


# ---------------------------------------------------------------- matching


def _match_faces(
    faces: list,
    probes: list[np.ndarray | None],
    candidates: list[tuple[int, np.ndarray]],
    threshold: float,
    width: int,
    height: int,
) -> list[FaceMatch]:
    """Greedy global assignment: strongest pair first, one ID per frame.

    Ties between equal similarities resolve to the smaller ``student_id``;
    faces are emitted sorted by y then x (detector already sorts them).
    """
    assigned: dict[int, tuple[int, float]] = {}
    best: dict[int, float] = {}
    taken: set[int] = set()
    usable = [index for index, probe in enumerate(probes) if probe is not None]
    if candidates and usable:
        matrix = np.stack([probes[index] for index in usable], dtype=np.float64)
        enrolled = np.stack([vector for _, vector in candidates], dtype=np.float64)
        scores = np.clip(matrix @ enrolled.T, -1.0, 1.0)
        best = dict(zip(usable, scores.max(axis=1).tolist()))
        rows, columns = np.nonzero(scores >= threshold)
        pairs = [
            (float(scores[row, column]), usable[row], candidates[column][0])
            for row, column in zip(rows, columns)
        ]
        pairs.sort(key=lambda p: (-p[0], p[2], p[1]))
        for sim, face_index, student_id in pairs:
            if face_index in assigned or student_id in taken:
                continue
            assigned[face_index] = (student_id, sim)
            taken.add(student_id)

    results: list[FaceMatch] = []
    for i, face in enumerate(faces):
        bbox: Box = {"x": face.x, "y": face.y, "width": face.width, "height": face.height}
        if i in assigned:
            student_id, sim = assigned[i]
            results.append(
                {
                    "bbox": bbox,
                    "status": "matched",
                    "student_id": student_id,
                    "similarity": sim,
                }
            )
        else:
            results.append(
                {
                    "bbox": bbox,
                    "status": "unknown",
                    "student_id": None,
                    "similarity": best.get(i),
                }
            )
    results.sort(key=lambda r: (r["bbox"]["y"], r["bbox"]["x"]))
    return results
