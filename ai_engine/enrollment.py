"""Enrollment orchestration: 1-5 photos -> one normalised profile vector.

No image or embedding is written anywhere. Errors carry the failing photo's
0-based ``image_index``.
"""

from __future__ import annotations

from typing import Sequence

import cv2
import numpy as np

from .config import EngineConfig
from .detector import FaceDetector
from .image_utils import decode_image, laplacian_variance
from .recognizer import FaceRecognizer
from .schemas import (
    FaceEngineError,
    INVALID_IMAGE_COUNT,
    ImageInput,
    MULTIPLE_FACES,
    NO_FACE,
    UNUSABLE_FACE,
)


def _consistent_score(face_score: float, config: EngineConfig) -> bool:
    return face_score >= config.min_detection_score


def register_profile(
    images: Sequence[ImageInput],
    *,
    detector: FaceDetector,
    recognizer: FaceRecognizer,
    config: EngineConfig,
    model_version: str,
) -> dict[str, object]:
    if isinstance(images, (str, bytes, bytearray)) or not isinstance(images, Sequence):
        raise FaceEngineError(INVALID_IMAGE_COUNT, "Registration needs 1 to 5 images.")
    count = len(images)
    if count < config.enroll_min_faces or count > config.enroll_max_faces:
        raise FaceEngineError(INVALID_IMAGE_COUNT, "Registration needs 1 to 5 images.")

    embeddings: list[np.ndarray] = []
    for index, item in enumerate(images):
        if not isinstance(item, dict):
            raise FaceEngineError(UNUSABLE_FACE, "Registration image entry is malformed.", index)
        image = decode_image(item.get("data"), item.get("mime_type"), config, image_index=index)

        faces = detector.detect(image)
        if not faces:
            raise FaceEngineError(NO_FACE, "No face found in registration photo.", index)
        if len(faces) > 1:
            raise FaceEngineError(
                MULTIPLE_FACES, "Registration photo must contain exactly one face.", index
            )

        face = faces[0]
        if not _consistent_score(face.score, config):
            raise FaceEngineError(UNUSABLE_FACE, "Face is below the quality threshold.", index)
        if min(face.width, face.height) < config.enroll_min_face_pixels:
            raise FaceEngineError(UNUSABLE_FACE, "Face is too small in the frame.", index)

        try:
            aligned = recognizer.align(image, face.raw)
        except FaceEngineError as exc:
            raise FaceEngineError(UNUSABLE_FACE, "Face could not be aligned.", index) from exc
        if aligned is None or aligned.size == 0:
            raise FaceEngineError(UNUSABLE_FACE, "Face could not be aligned.", index)

        gray = cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY)
        brightness = float(gray.mean())
        if (
            laplacian_variance(gray) < config.enroll_min_sharpness
            or brightness < config.enroll_min_brightness
            or brightness > config.enroll_max_brightness
        ):
            raise FaceEngineError(UNUSABLE_FACE, "Face is too blurry or badly exposed.", index)

        try:
            embeddings.append(recognizer.embed_aligned(aligned))
        except FaceEngineError as exc:
            raise FaceEngineError(UNUSABLE_FACE, "Face features could not be extracted.", index) from exc

    _check_consistency(embeddings, config)
    centroid = np.mean(np.stack(embeddings, axis=0), axis=0, dtype=np.float32)
    norm = float(np.linalg.norm(centroid))
    if not np.isfinite(norm) or norm < 1e-6:
        raise FaceEngineError(UNUSABLE_FACE, "Registration photos do not yield a usable profile.")
    profile = (centroid / norm).astype(np.float32)
    return {"embedding": [float(v) for v in profile], "model_version": model_version}


def _check_consistency(embeddings: list[np.ndarray], config: EngineConfig) -> None:
    stack = np.stack(embeddings, axis=0)
    sims = stack @ stack.T
    count = len(embeddings)
    if count < 2:
        return
    per_image = (sims.sum(axis=1) - np.diag(sims)) / (count - 1)
    if float(per_image.min()) >= config.enroll_min_consistency:
        return
    # Report the photo that agrees least with the rest. The contract has no
    # dedicated code for this yet, so it stays UNUSABLE_FACE; see README for the
    # proposed INCONSISTENT_PROFILE code (already mapped by the backend).
    worst = int(np.argmax(-per_image))
    raise FaceEngineError(
        UNUSABLE_FACE,
        "Registration photos do not look like the same person.",
        worst,
    )
