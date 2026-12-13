"""Enrollment quality gates, consistency checks and profile output."""

from __future__ import annotations

import numpy as np
import pytest

from ai_engine.config import EngineConfig
from ai_engine.enrollment import register_profile
from ai_engine.schemas import FaceEngineError

from .conftest import FakeDetector, FakeFace, FakeRecognizer, blended, encode, noise_image, unit_vector

CFG = EngineConfig()
MODEL = "test-v1"


def png() -> dict:
    return {"data": encode(noise_image(320, 240, seed=11)), "mime_type": "image/png"}


def payload(count: int) -> list[dict]:
    return [png() for _ in range(count)]


def run(images, detector, recognizer, config=CFG):
    return register_profile(
        images,
        detector=detector,
        recognizer=recognizer,
        config=config,
        model_version=MODEL,
    )


def face(w=120, h=120, score=0.95) -> FakeFace:
    return FakeFace(50, 40, w, h, score)


def test_valid_enrollment_returns_normalised_embedding():
    detector = FakeDetector([face()])
    same_person = blended(unit_vector(0), unit_vector(1), 0.2)
    recognizer = FakeRecognizer([unit_vector(0), same_person, unit_vector(0)])
    result = run(payload(3), detector, recognizer)
    vector = np.asarray(result["embedding"], dtype=np.float32)
    assert result["model_version"] == MODEL
    assert vector.shape == (128,)
    assert np.all(np.isfinite(vector))
    assert float(np.linalg.norm(vector)) == pytest.approx(1.0, abs=1e-5)
    assert detector.calls == 3


@pytest.mark.parametrize("count", [0, 6])
def test_image_count_outside_one_to_five(count):
    with pytest.raises(FaceEngineError) as excinfo:
        run(payload(count), FakeDetector([face()]), FakeRecognizer([]))
    assert excinfo.value.code == "INVALID_IMAGE_COUNT"
    assert excinfo.value.image_index is None


@pytest.mark.parametrize('count', [1, 2, 3, 5])
def test_one_to_five_normalizes_without_skipping_quality_gates(count):
    detector = FakeDetector([face()])
    result = run(payload(count), detector, FakeRecognizer([unit_vector(0)] * count))
    assert np.allclose(result['embedding'], unit_vector(0))
    assert detector.calls == count


def test_no_face_reports_image_index():
    detector = FakeDetector([])
    detector.faces = [[face()], []]
    calls = {"n": 0}

    def flaky(image):  # noqa: ANN001 - duck typed
        calls["n"] += 1
        return [face()] if calls["n"] < 2 else []

    detector.detect = flaky
    with pytest.raises(FaceEngineError) as excinfo:
        run(payload(3), detector, FakeRecognizer([unit_vector(0), unit_vector(0)]))
    assert excinfo.value.code == "NO_FACE"
    assert excinfo.value.image_index == 1


def test_multiple_faces_rejected():
    detector = FakeDetector([face(), face(60, 60)])
    with pytest.raises(FaceEngineError) as excinfo:
        run(payload(3), detector, FakeRecognizer([unit_vector()] * 3))
    assert excinfo.value.code == "MULTIPLE_FACES"
    assert excinfo.value.image_index == 0


def test_small_face_is_unusable():
    detector = FakeDetector([face(40, 40)])
    with pytest.raises(FaceEngineError) as excinfo:
        run(payload(3), detector, FakeRecognizer([unit_vector()] * 3))
    assert excinfo.value.code == "UNUSABLE_FACE"


def test_blurry_face_is_unusable():
    flat = np.full((112, 112, 3), 130, dtype=np.uint8)
    detector = FakeDetector([face()])
    with pytest.raises(FaceEngineError) as excinfo:
        run(payload(3), detector, FakeRecognizer([unit_vector()] * 3, crop=flat))
    assert excinfo.value.code == "UNUSABLE_FACE"


def test_dark_face_is_unusable():
    dark = np.full((112, 112, 3), 5, dtype=np.uint8)
    detector = FakeDetector([face()])
    with pytest.raises(FaceEngineError) as excinfo:
        run(payload(3), detector, FakeRecognizer([unit_vector()] * 3, crop=dark))
    assert excinfo.value.code == "UNUSABLE_FACE"


def test_inconsistent_photos_rejected_with_worst_index():
    vectors = [unit_vector(0), unit_vector(0), unit_vector(1)]
    detector = FakeDetector([face()])
    with pytest.raises(FaceEngineError) as excinfo:
        run(payload(3), detector, FakeRecognizer(vectors))
    assert excinfo.value.code == "UNUSABLE_FACE"
    assert excinfo.value.image_index == 2


def test_similar_photos_are_accepted():
    vectors = [unit_vector(0), blended(unit_vector(0), unit_vector(1), 0.25), unit_vector(0)]
    result = run(payload(3), FakeDetector([face()]), FakeRecognizer(vectors))
    assert len(result["embedding"]) == 128


def test_four_consistent_images_cannot_hide_one_different_person():
    with pytest.raises(FaceEngineError) as error:
        run(payload(5), FakeDetector([face()]), FakeRecognizer([unit_vector(0)] * 4 + [unit_vector(1)]))
    assert error.value.code == 'UNUSABLE_FACE'
    assert error.value.image_index == 4


def test_bad_image_reports_its_index():
    images = payload(3)
    images[2]["data"] = b"not-an-image"
    with pytest.raises(FaceEngineError) as excinfo:
        run(images, FakeDetector([face()]), FakeRecognizer([unit_vector()] * 3))
    assert excinfo.value.code == "UNSUPPORTED_IMAGE"
    assert excinfo.value.image_index == 2


def test_result_exposes_no_image_payload():
    result = run(payload(3), FakeDetector([face()]), FakeRecognizer([unit_vector()] * 3))
    assert set(result) == {"embedding", "model_version"}
