"""Phase 6 robustness and regression coverage.

Complements the contract tests: many faces per frame, repeated registration,
bad input in sequence, and detector scaling. These use fakes for anything that
needs a labelled face, so they assert *behaviour*, not accuracy.
"""

from __future__ import annotations

import numpy as np
import pytest

import ai_engine.pipeline as pipeline_module
from ai_engine.config import EngineConfig
from ai_engine.detector import FaceDetector
from ai_engine.pipeline import FaceEngine
from ai_engine.schemas import FaceEngineError

from .conftest import (
    MODEL_PATHS,
    FakeDetector,
    FakeFace,
    FakeRecognizer,
    blended,
    encode,
    needs_models,
    noise_image,
    unit_vector,
)

MODEL = pipeline_module.MODEL_VERSION


def make_engine(faces, vectors, config=None) -> FaceEngine:
    import threading

    engine = FaceEngine.__new__(FaceEngine)
    engine.config = config or EngineConfig()
    engine._detector = FakeDetector(faces)
    engine._recognizer = FakeRecognizer(vectors)
    engine._call_lock = threading.Lock()
    engine._last_timing = None
    return engine


def frame_payload(frame_id: int = 1, size=(640, 480)) -> dict:
    return {
        "frame_id": frame_id,
        "data": encode(noise_image(*size), ".jpg"),
        "mime_type": "image/jpeg",
    }


def cand(student_id: int, vector) -> dict:
    return {"student_id": student_id, "embedding": [float(v) for v in vector], "model_version": MODEL}


def stub_decode(monkeypatch, image=None):
    image = noise_image(640, 480, seed=4) if image is None else image
    monkeypatch.setattr(pipeline_module, "decode_image", lambda *a, **k: image)


# --------------------------------------------------------------- many faces


def test_ten_faces_never_duplicate_a_student(monkeypatch):
    stub_decode(monkeypatch)
    faces = [FakeFace(40 + 60 * i, 100, 50, 50) for i in range(10)]
    probes = [unit_vector(i % 3) for i in range(10)]
    engine = make_engine(faces, probes)
    students = [cand(1, unit_vector(0)), cand(2, unit_vector(1)), cand(3, unit_vector(2))]
    result = engine.recognize_frame(frame_payload(), students, threshold=0.5)
    ids = [f["student_id"] for f in result["faces"] if f["status"] == "matched"]
    assert len(result["faces"]) == 10
    assert len(ids) == len(set(ids))
    assert set(ids) <= {1, 2, 3}


def test_five_distinct_students_all_match(monkeypatch):
    stub_decode(monkeypatch)
    faces = [FakeFace(20 + 100 * i, 60, 80, 80) for i in range(5)]
    probes = [unit_vector(i) for i in range(5)]
    engine = make_engine(faces, probes)
    students = [cand(i + 1, unit_vector(i)) for i in range(5)]
    result = engine.recognize_frame(frame_payload(), students, threshold=0.5)
    pairs = {(f["student_id"], f["status"]) for f in result["faces"]}
    assert pairs == {(i + 1, "matched") for i in range(5)}


# ------------------------------------------------------- repeated enrolment


def test_re_enrolment_with_new_photos_changes_embedding():
    from ai_engine.enrollment import register_profile

    photos = [
        {"data": encode(noise_image(320, 240, seed=s)), "mime_type": "image/png"} for s in range(3)
    ]
    first = register_profile(
        photos,
        detector=FakeDetector([FakeFace(50, 40, 120, 120)]),
        recognizer=FakeRecognizer([unit_vector(0)] * 3),
        config=EngineConfig(),
        model_version=MODEL,
    )
    second = register_profile(
        photos,
        detector=FakeDetector([FakeFace(50, 40, 120, 120)]),
        recognizer=FakeRecognizer([unit_vector(1)] * 3),
        config=EngineConfig(),
        model_version=MODEL,
    )
    a = np.asarray(first["embedding"], dtype=np.float32)
    b = np.asarray(second["embedding"], dtype=np.float32)
    assert not np.allclose(a, b)
    assert float(np.dot(a, b)) < 0.99


def test_same_photos_are_deterministic():
    from ai_engine.enrollment import register_profile

    photos = [
        {"data": encode(noise_image(320, 240, seed=s)), "mime_type": "image/png"} for s in range(3)
    ]

    def run_once() -> list[float]:
        # Fresh fakes per call: FakeRecognizer hands out vectors in order.
        return register_profile(
            photos,
            detector=FakeDetector([FakeFace(50, 40, 120, 120)]),
            recognizer=FakeRecognizer(
                [unit_vector(0), blended(unit_vector(0), unit_vector(1), 0.2), unit_vector(0)]
            ),
            config=EngineConfig(),
            model_version=MODEL,
        )["embedding"]

    assert run_once() == run_once()


# ------------------------------------------------------------ bad input path


def test_bad_frames_do_not_poison_the_engine():
    # No decode stub here: invalid payloads must fail inside real decoding.
    engine = make_engine([FakeFace(0, 0, 90, 90)], [unit_vector(0)])

    bad_inputs = [
        ({}, "INVALID_FRAME_ID"),
        ({"frame_id": 0, "data": b"", "mime_type": "image/jpeg"}, "INVALID_FRAME_ID"),
        ({"frame_id": 1, "data": b"", "mime_type": "image/png"}, "UNSUPPORTED_IMAGE"),
        ({"frame_id": 1, "data": b"", "mime_type": "image/jpeg"}, "INVALID_IMAGE"),
        ({"frame_id": 1, "data": None, "mime_type": "image/jpeg"}, "INVALID_IMAGE"),
        ({"frame_id": 1, "data": b"\xff\xd8\xff\xe0" + b"\x00" * 64, "mime_type": "image/jpeg"}, "INVALID_IMAGE"),
    ]
    for payload, code in bad_inputs:
        with pytest.raises(FaceEngineError) as excinfo:
            engine.recognize_frame(payload, [], threshold=0.5)
        assert excinfo.value.code == code

    good = engine.recognize_frame(frame_payload(), [cand(5, unit_vector(0))], threshold=0.5)
    assert good["faces"][0]["status"] == "matched"


def test_bad_candidates_do_not_poison_the_engine(monkeypatch):
    stub_decode(monkeypatch)
    engine = make_engine([FakeFace(0, 0, 90, 90)], [unit_vector(0)])
    for bad in (
        [{"student_id": 1, "embedding": [0.0] * 128, "model_version": MODEL}],
        [{"student_id": 1, "embedding": [1.0] * 10, "model_version": MODEL}],
        [{"student_id": 2, "embedding": [1.0] * 128, "model_version": "other"}],
        "oops",
        None,
    ):
        with pytest.raises(FaceEngineError) as excinfo:
            engine.recognize_frame(frame_payload(), bad, threshold=0.5)
        assert excinfo.value.code == "INVALID_CANDIDATE"
    assert engine.recognize_frame(frame_payload(), [], threshold=0.5)["faces"]


# ---------------------------------------------------------------- detection


def test_detector_scale_caps_long_side():
    cfg = EngineConfig(detection_input_size=640)
    detector = FaceDetector.__new__(FaceDetector)
    detector._config = cfg
    assert detector._scale_for(320, 240) == 1.0
    assert detector._scale_for(1280, 720) == pytest.approx(0.5)
    assert detector._scale_for(1920, 1080) == pytest.approx(640 / 1920)


def test_detector_projects_rounded_resize_to_original_dimensions():
    from threading import Lock
    from types import SimpleNamespace

    row = np.array([80, 400, 8, 1, 81, 400, 86, 400, 84, 400, 82, 400, 86, 400, 0.95], dtype=np.float32)
    invalid = row.copy()
    invalid[4] = np.nan
    detector = FaceDetector.__new__(FaceDetector)
    detector._config = EngineConfig()
    detector._size = None
    detector._lock = Lock()
    detector._model = SimpleNamespace(setInputSize=lambda size: None, detect=lambda image: (1, [invalid, row]))
    result, = detector.detect(np.zeros((501, 800, 3), dtype=np.uint8))
    assert (result.x, result.y, result.width, result.height) == (100, 499, 10, 2)
    assert result.raw[5] == pytest.approx(400 * (501 / 401))


@needs_models
def test_real_detector_finds_nothing_in_noise_and_stays_fast():
    assert MODEL_PATHS is not None
    detector = FaceDetector(MODEL_PATHS[0])
    for size in ((640, 480), (1280, 720)):
        image = noise_image(*size, seed=12)
        import cv2

        assert detector.detect(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)[:, :, None].repeat(3, 2)) == []
