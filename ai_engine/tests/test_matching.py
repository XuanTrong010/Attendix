"""Identity matching rules: thresholds, uniqueness and ordering."""

from __future__ import annotations

import numpy as np
import pytest

from ai_engine.config import EngineConfig
from ai_engine.pipeline import _match_faces, _validate_candidates, _validate_threshold
from ai_engine.schemas import FaceEngineError

from .conftest import FakeFace, blended, unit_vector


def cand(student_id: int, vector) -> tuple[int, np.ndarray]:
    vector = np.asarray(vector, dtype=np.float32)
    return student_id, (vector / np.linalg.norm(vector)).astype(np.float32)


def faces(*boxes) -> list[FakeFace]:
    return [FakeFace(*box) for box in boxes]


def test_no_candidates_yields_unknown_without_similarity():
    result = _match_faces(faces((10, 10, 100, 100)), [unit_vector()], [], 0.4, 640, 480)
    assert result[0]["status"] == "unknown"
    assert result[0]["student_id"] is None
    assert result[0]["similarity"] is None


def test_below_threshold_is_unknown_with_best_score():
    result = _match_faces(
        faces((0, 0, 90, 90)), [unit_vector(0)], [cand(7, unit_vector(1))], 0.4, 640, 480
    )
    assert result[0]["status"] == "unknown"
    assert result[0]["student_id"] is None
    assert result[0]["similarity"] == pytest.approx(0.0)


def test_at_threshold_matches():
    probe = blended(unit_vector(0), unit_vector(1), 0.3)
    best = float(np.dot(probe, cand(1, unit_vector(0))[1]))
    result = _match_faces(faces((0, 0, 90, 90)), [probe], [cand(1, unit_vector(0))], best, 640, 480)
    assert result[0]["status"] == "matched"
    assert result[0]["student_id"] == 1
    assert result[0]["similarity"] == pytest.approx(best, abs=1e-4)


def test_reported_similarity_stays_above_the_threshold():
    probe = np.zeros(128, dtype=np.float32)
    probe[0], probe[1] = 0.50123, np.sqrt(1 - 0.50123**2)
    threshold = 0.50122
    result = _match_faces(faces((0, 0, 90, 90)), [probe], [cand(1, unit_vector(0))], threshold, 640, 480)
    assert result[0]["status"] == "matched"
    assert result[0]["similarity"] >= threshold


def test_student_id_assigned_once_per_frame():
    probe = unit_vector(0)
    result = _match_faces(
        faces((0, 0, 90, 90), (200, 0, 90, 90)),
        [probe, probe],
        [cand(42, unit_vector(0))],
        0.4,
        640,
        480,
    )
    matched = [f for f in result if f["status"] == "matched"]
    assert len(matched) == 1
    assert matched[0]["student_id"] == 42
    unknown = [f for f in result if f["status"] == "unknown"]
    assert unknown[0]["similarity"] == pytest.approx(1.0)


def test_equal_scores_pick_smaller_student_id():
    probe = unit_vector(0)
    result = _match_faces(
        faces((0, 0, 90, 90)),
        [probe],
        [cand(9, unit_vector(0)), cand(3, unit_vector(0))],
        0.4,
        640,
        480,
    )
    assert result[0]["student_id"] == 3


def test_multiple_embeddings_per_student():
    probe_a = unit_vector(5)
    result = _match_faces(
        faces((0, 0, 90, 90)),
        [probe_a],
        [cand(5, unit_vector(0)), cand(5, unit_vector(5))],
        0.4,
        640,
        480,
    )
    assert result[0]["status"] == "matched"
    assert result[0]["student_id"] == 5


def test_two_people_two_faces_no_cross_assignment():
    a, b = unit_vector(0), unit_vector(1)
    result = _match_faces(
        faces((0, 0, 90, 90), (200, 0, 90, 90)),
        [a, b],
        [cand(1, a), cand(2, b)],
        0.5,
        640,
        480,
    )
    assert [(f["student_id"], f["status"]) for f in result] == [(1, "matched"), (2, "matched")]


def test_results_sorted_by_y_then_x():
    probe = unit_vector(0)
    result = _match_faces(
        faces((300, 50, 80, 80), (100, 50, 80, 80), (10, 5, 80, 80)),
        [probe, probe, probe],
        [cand(1, unit_vector(0)), cand(2, unit_vector(1)), cand(3, unit_vector(2))],
        0.5,
        640,
        480,
    )
    coords = [(f["bbox"]["y"], f["bbox"]["x"]) for f in result]
    assert coords == sorted(coords)


@pytest.mark.parametrize("threshold", [-1.0, 0.0])
def test_unusable_probe_stays_unknown(threshold):
    result = _match_faces(
        faces((0, 0, 20, 20)), [None], [cand(1, unit_vector(0))], threshold, 640, 480
    )
    assert result[0]["status"] == "unknown"
    assert result[0]["similarity"] is None


def test_bbox_values_are_integers_and_inside_frame():
    result = _match_faces(faces((3, 4, 90, 90)), [unit_vector()], [], 0.4, 640, 480)
    box = result[0]["bbox"]
    assert all(isinstance(box[k], int) for k in ("x", "y", "width", "height"))
    assert box["width"] > 0 and box["height"] > 0


@pytest.mark.parametrize("bad", [-1.01, 1.01, float("nan"), "0.5", True, None])
def test_invalid_threshold(bad):
    with pytest.raises(FaceEngineError) as excinfo:
        _validate_threshold(bad)
    assert excinfo.value.code == "INVALID_THRESHOLD"
    assert excinfo.value.image_index is None


@pytest.mark.parametrize(
    "payload",
    [
        [{"student_id": 0, "embedding": list(unit_vector()), "model_version": "v"}],
        [{"student_id": True, "embedding": list(unit_vector()), "model_version": "v"}],
        [
            {"student_id": 1, "embedding": list(unit_vector()), "model_version": "v"},
            {"student_id": 1, "embedding": list(unit_vector()), "model_version": "v"},
        ],
        [{"student_id": 1, "embedding": [1.0, 0.0], "model_version": "v"}],
        [{"student_id": 1, "embedding": [0.0] * 128, "model_version": "v"}],
        [{"student_id": 1, "embedding": [float("inf")] * 128, "model_version": "v"}],
        [{"student_id": 1, "embedding": [1e100] * 128, "model_version": "v"}],
        [{"student_id": 1, "embedding": list(unit_vector()), "model_version": "other"}],
        [{"student_id": 1, "embedding": "abc", "model_version": "v"}],
        "not-a-list",
    ],
)
def test_invalid_candidates(payload):
    with pytest.raises(FaceEngineError) as excinfo:
        _validate_candidates(payload, "v", EngineConfig())
    assert excinfo.value.code == "INVALID_CANDIDATE"
