"""Frame-level contract: validation, ordering, metrics and engine reuse."""

from __future__ import annotations

import pytest

import ai_engine.pipeline as pipeline_module
from ai_engine.config import EngineConfig
from ai_engine.pipeline import FaceEngine
from ai_engine.schemas import FaceEngineError

from .conftest import FakeDetector, FakeFace, FakeRecognizer, encode, noise_image, unit_vector

MODEL = pipeline_module.MODEL_VERSION


def make_engine(faces, vectors, config: EngineConfig | None = None) -> FaceEngine:
    engine = FaceEngine.__new__(FaceEngine)
    engine.config = config or EngineConfig()
    engine._detector = FakeDetector(faces)
    engine._recognizer = FakeRecognizer(vectors)
    import threading

    engine._call_lock = threading.Lock()
    engine._last_timing = None
    return engine


def decode_stub(monkeypatch, image=None):
    frame = image if image is not None else noise_image(640, 480, seed=5)
    monkeypatch.setattr(pipeline_module, "decode_image", lambda *a, **k: frame)
    return frame


def frame_payload(frame_id: object = 1) -> dict:
    return {"frame_id": frame_id, "data": encode(noise_image(640, 480)), "mime_type": "image/jpeg"}


def cand(student_id: int, vector) -> dict:
    return {
        "student_id": student_id,
        "embedding": [float(v) for v in vector],
        "model_version": MODEL,
    }


def test_frame_without_faces(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([], [])
    result = engine.recognize_frame(frame_payload(17), [], threshold=0.5)
    assert result["frame_id"] == 17
    assert (result["image_width"], result["image_height"]) == (640, 480)
    assert result["model_version"] == MODEL
    assert result["faces"] == []


def test_frame_with_one_face_unknown(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([FakeFace(90, 96, 134, 142)], [unit_vector(3)])
    result = engine.recognize_frame(frame_payload(), [cand(42, unit_vector(0))], threshold=0.5)
    face = result["faces"][0]
    assert face["status"] == "unknown"
    assert face["student_id"] is None
    assert face["bbox"] == {"x": 90, "y": 96, "width": 134, "height": 142}


def test_frame_matches_known_student(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([FakeFace(10, 20, 100, 100)], [unit_vector(0)])
    result = engine.recognize_frame(frame_payload(), [cand(42, unit_vector(0))], threshold=0.55)
    face = result["faces"][0]
    assert face["status"] == "matched"
    assert face["student_id"] == 42
    assert face["similarity"] == pytest.approx(1.0, abs=1e-4)


def test_multiple_faces_no_duplicate_student(monkeypatch):
    decode_stub(monkeypatch)
    probe = unit_vector(0)
    engine = make_engine([FakeFace(90, 96, 134, 142), FakeFace(401, 110, 128, 139)], [probe, probe])
    result = engine.recognize_frame(frame_payload(), [cand(42, unit_vector(0))], threshold=0.5)
    ids = [f["student_id"] for f in result["faces"]]
    assert ids.count(42) == 1
    assert result["faces"][0]["status"] == "matched"


def test_faces_sorted_by_y_then_x(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine(
        [FakeFace(400, 300, 80, 80), FakeFace(20, 50, 80, 80), FakeFace(200, 50, 80, 80)],
        [unit_vector(i) for i in range(3)],
    )
    result = engine.recognize_frame(frame_payload(), [], threshold=0.5)
    coords = [(f["bbox"]["y"], f["bbox"]["x"]) for f in result["faces"]]
    assert coords == [(50, 20), (50, 200), (300, 400)]


def test_repeated_frames_reuse_loaded_models(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([FakeFace(0, 0, 90, 90)], [unit_vector()] * 30)
    detector = engine._detector
    recognizer = engine._recognizer
    students = [cand(1, unit_vector(0))]
    for frame_id in range(1, 31):
        result = engine.recognize_frame(frame_payload(frame_id), students, threshold=0.4)
        assert result["frame_id"] == frame_id
        assert result["faces"][0]["status"] == "matched"
    assert detector.calls == 30
    assert recognizer.calls == 30
    assert engine._detector is detector and engine._recognizer is recognizer


def test_no_candidates_skips_embedding_work(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([FakeFace(0, 0, 90, 90)], [])
    result = engine.recognize_frame(frame_payload(), [], threshold=0.4)
    assert result["faces"][0]["status"] == "unknown"
    assert engine._recognizer.calls == 0


def test_empty_candidates_mean_unknown_without_similarity(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([FakeFace(0, 0, 90, 90)], [unit_vector()])
    result = engine.recognize_frame(frame_payload(), [], threshold=0.4)
    assert result["faces"][0]["similarity"] is None


def test_tiny_face_is_unknown_and_frame_still_succeeds(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([FakeFace(0, 0, 10, 10)], [])
    result = engine.recognize_frame(frame_payload(), [cand(1, unit_vector(0))], threshold=0.4)
    assert result["faces"][0]["status"] == "unknown"
    assert result["faces"][0]["similarity"] is None
    assert engine._recognizer.calls == 0


@pytest.mark.parametrize("bad", [0, -3, "1", 1.5, True, None])
def test_invalid_frame_id(monkeypatch, bad):
    decode_stub(monkeypatch)
    engine = make_engine([], [])
    with pytest.raises(FaceEngineError) as excinfo:
        engine.recognize_frame(frame_payload(bad), [], threshold=0.5)
    assert excinfo.value.code == "INVALID_FRAME_ID"
    assert excinfo.value.image_index is None


def test_frame_dimensions_come_from_decoded_image(monkeypatch):
    decode_stub(monkeypatch, noise_image(1280, 720, seed=2))
    engine = make_engine([], [])
    result = engine.recognize_frame(frame_payload(), [], threshold=0.5)
    assert (result["image_width"], result["image_height"]) == (1280, 720)


def test_timing_metrics_populated(monkeypatch):
    decode_stub(monkeypatch)
    engine = make_engine([FakeFace(0, 0, 90, 90)], [unit_vector()])
    engine.recognize_frame(frame_payload(), [cand(1, unit_vector(0))], threshold=0.4)
    timing = engine.last_frame_timing
    assert timing is not None
    assert timing.total_ms > 0
    assert timing.faces == 1


def test_error_repr_contains_no_payload():
    error = FaceEngineError("NO_FACE", "No face found.", 1)
    assert "embedding" not in repr(error)
    assert error.to_dict() == {"code": "NO_FACE", "message": "No face found.", "image_index": 1}
