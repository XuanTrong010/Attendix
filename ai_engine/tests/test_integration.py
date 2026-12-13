"""Integration tests against the real YuNet + SFace weights.

Skipped unless the ONNX files are present in ``ai_engine/models``. The
identity tests additionally need portrait photos in ``tests/fixtures``
(or ``FACE_TEST_FIXTURE_DIR``); no synthetic numbers are reported for
precision/recall when no such data exists.
"""

from __future__ import annotations

import time
from hashlib import sha256
from io import BytesIO

import numpy as np
import pytest

from ai_engine.image_utils import decode_image
from ai_engine.pipeline import FaceEngine
from ai_engine.evaluate import sweep
from ai_engine import fetch_models

from .conftest import MODEL_PATHS, encode, needs_models, needs_portraits, noise_image, portrait_images


@pytest.fixture(scope="module")
def engine():
    assert MODEL_PATHS is not None
    instance = FaceEngine(detector_path=str(MODEL_PATHS[0]), recognizer_path=str(MODEL_PATHS[1]))
    yield instance
    instance.close()


@needs_models
def test_models_load_and_version_is_exposed(engine):
    assert engine.model_version
    assert engine.embedding_size == 128


@needs_models
def test_real_sface_features_are_normalized_and_reuse_the_model(engine):
    model = engine._recognizer._model
    detector = engine._detector._model
    crop = noise_image(112, 112)
    first = engine._recognizer.embed_aligned(crop)
    second = engine._recognizer.embed_aligned(crop)
    assert first.shape == (engine.embedding_size,)
    assert np.linalg.norm(first) == pytest.approx(1.0, abs=1e-6)
    np.testing.assert_allclose(first, second, atol=1e-6)
    assert engine._recognizer._model is model
    assert engine._detector._model is detector


def test_metric_sweep_counts_wrong_identity_and_unusable_probes():
    row = sweep([0.9, 0.8, -np.inf], [0.2, 0.8, -np.inf], [True, False, False], [0.5])[0]
    assert row == pytest.approx({"threshold": 0.5, "precision": 1 / 3, "recall": 1 / 3,
        "false_match_rate": 1 / 3, "unknown_rate": 2 / 3, "known_unknown_rate": 1 / 3})


def test_model_download_replaces_only_after_verification(tmp_path, monkeypatch):
    payload = b"test fixture model"
    target = tmp_path / "test.onnx"
    target.write_bytes(b"existing bytes")
    monkeypatch.setattr(fetch_models, "ASSETS", {
        target.name: ("https://example.invalid/model.onnx", sha256(payload).hexdigest(), len(payload)),
    })
    monkeypatch.setattr(fetch_models.urllib.request, "urlopen", lambda *_a, **_k: BytesIO(b"x" * len(payload)))
    assert fetch_models.main(["--directory", str(tmp_path)]) == 1
    assert target.read_bytes() == b"existing bytes"
    assert list(tmp_path.iterdir()) == [target]
    monkeypatch.setattr(fetch_models.urllib.request, "urlopen", lambda *_a, **_k: BytesIO(payload))
    assert fetch_models.main(["--directory", str(tmp_path)]) == 0
    assert target.read_bytes() == payload


@needs_models
def test_blank_image_has_no_faces(engine):
    result = engine.recognize_frame(
        {"frame_id": 1, "data": encode(noise_image(640, 480, seed=1), ".jpg"), "mime_type": "image/jpeg"},
        [],
        threshold=0.363,
    )
    assert result["faces"] == []
    assert result["image_width"] == 640


@needs_models
def test_benchmark_frame_throughput(engine):
    payload = {
        "frame_id": 1,
        "data": encode(noise_image(1280, 720, seed=9), ".jpg"),
        "mime_type": "image/jpeg",
    }
    engine.recognize_frame(payload, [], threshold=0.363)  # warm-up
    samples = []
    for frame_id in range(2, 22):
        payload["frame_id"] = frame_id
        started = time.perf_counter()
        engine.recognize_frame(payload, [], threshold=0.363)
        samples.append((time.perf_counter() - started) * 1000.0)
    samples.sort()
    median = samples[len(samples) // 2]
    assert median < 1000.0, f"median frame time {median:.1f} ms exceeds budget"
    print(f"\n1280x720 no-face frame: median {median:.1f} ms, p95 {samples[-2]:.1f} ms")


@needs_portraits
def test_enrollment_and_recognition_roundtrip(engine):
    photos = portrait_images()
    images = [
        {"data": p.read_bytes(), "mime_type": "image/jpeg" if p.suffix.lower() in (".jpg", ".jpeg") else "image/png"}
        for p in photos[:3]
    ]
    profile = engine.register_profile(images)
    candidate = {"student_id": 7, "embedding": profile["embedding"], "model_version": profile["model_version"]}
    probe = photos[3]
    data = probe.read_bytes()
    assert all(data != image["data"] for image in images), "Probe must be independent of enrollment photos."
    if probe.suffix.lower() == ".png":
        data = encode(decode_image(data, "image/png", engine.config), ".jpg")
    frame = {"frame_id": 1, "data": data, "mime_type": "image/jpeg"}
    result = engine.recognize_frame(frame, [candidate], threshold=0.363)
    assert any(face["status"] == "matched" and face["student_id"] == 7 for face in result["faces"])
