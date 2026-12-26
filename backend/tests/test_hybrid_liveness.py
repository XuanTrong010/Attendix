"""Comprehensive unit, anti-spoofing, MiniFASNet ONNX, anti-replay, fail-closed,
multi-face, active challenge, and API integration tests for Attendix Strict Liveness V2."""
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from ai_engine.detector import DetectedFace
from ai_engine.liveness import (
    LIVENESS_MODEL_VERSION,
    PAD_MODEL_VERSION,
    PassiveAntiSpoofModel,
    analyze_face_liveness,
    assess_face_quality,
    assess_passive_pad,
    compute_ear,
    estimate_head_pose,
)
from backend.app.config import liveness_settings
from backend.app.services.liveness import (
    LIVENESS_STATES,
    LIVENESS_VERIFIED_TTL_SECONDS,
    SPOOF_GUIDANCE,
    LivenessSessionStore,
    LivenessVerificationProof,
)


class _StubPadModel:
    """Deterministic MiniFASNet stub for testing state machine, spoof gates, and fail-closed paths."""

    model_version = PAD_MODEL_VERSION

    def __init__(self, *, ready=True, real_prob=0.92, error=None):
        self._ready = ready
        self._real_prob = real_prob
        self._error = error

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def loaded_models(self) -> list[str]:
        return ["MiniFASNetV2", "MiniFASNetV1SE"] if self._ready else []

    def predict(self, image: np.ndarray, face: DetectedFace) -> dict:
        if not self._ready or self._error:
            return {
                "ready": False,
                "error": self._error or "pad_model_unavailable",
                "real_prob": None,
                "spoof_prob": None,
                "models": [],
            }
        rp = float(self._real_prob)
        return {
            "ready": True,
            "error": None,
            "real_prob": rp,
            "spoof_prob": round(1.0 - rp, 4),
            "class_probs": [round((1.0 - rp) * 0.8, 4), rp, round((1.0 - rp) * 0.2, 4)],
            "per_model_real_prob": {"MiniFASNetV2": rp, "MiniFASNetV1SE": rp},
            "models": ["MiniFASNetV2", "MiniFASNetV1SE"],
        }


def _make_face(x=160, y=100, w=160, h=180, yaw_shift=0.0, pitch_shift=0.0) -> DetectedFace:
    re = [x + w * 0.30, y + h * 0.36]
    le = [x + w * 0.70, y + h * 0.36]
    nose = [x + w * (0.50 + yaw_shift), y + h * (0.55 + pitch_shift)]
    rm = [x + w * 0.35, y + h * 0.74]
    lm = [x + w * 0.65, y + h * 0.74]
    pts = np.array([re, le, nose, rm, lm], dtype=np.float32)
    raw = np.zeros(15, dtype=np.float32)
    raw[:4] = [x, y, w, h]
    raw[4:14] = pts.ravel()
    raw[14] = 0.95
    return DetectedFace(x=x, y=y, width=w, height=h, score=0.95, landmarks=pts, raw=raw)


def _natural_face_frame(seed=1, brightness=135) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = np.full((480, 640, 3), 120, dtype=np.uint8)
    yy, xx = np.mgrid[100:280, 160:320]
    b = np.clip(brightness - 28 + 18 * np.sin(xx / 22.0) + rng.normal(0, 7, xx.shape), 20, 235)
    g = np.clip(brightness - 10 + 16 * np.cos(yy / 24.0) + rng.normal(0, 7, xx.shape), 20, 235)
    r = np.clip(brightness + 18 + 20 * np.sin((xx + yy) / 28.0) + rng.normal(0, 7, xx.shape), 20, 235)
    img[100:280, 160:320, 0] = b.astype(np.uint8)
    img[100:280, 160:320, 1] = g.astype(np.uint8)
    img[100:280, 160:320, 2] = r.astype(np.uint8)
    return img


def _moire_screen_frame() -> np.ndarray:
    img = _natural_face_frame(seed=42)
    yy, xx = np.mgrid[100:280, 160:320]
    grid = (38 * np.sin(xx * 2.1) + 34 * np.cos(yy * 2.1)).astype(np.int16)
    roi = np.clip(img[100:280, 160:320].astype(np.int16) + grid[:, :, None], 0, 255).astype(np.uint8)
    img[100:280, 160:320] = roi
    return img


def test_default_liveness_mode_is_enforced_and_7_states_defined(monkeypatch):
    monkeypatch.delenv("LIVENESS_MODE", raising=False)
    monkeypatch.delenv("LIVENESS_ENABLED", raising=False)
    cfg = liveness_settings()
    assert cfg["enabled"] is True
    assert cfg["mode"] == "enforced"
    assert set(LIVENESS_STATES) == {
        "UNVERIFIED",
        "CHECKING",
        "CHALLENGE_REQUIRED",
        "LIVE_VERIFIED",
        "SUSPECTED_SPOOF",
        "INCONCLUSIVE",
        "EXPIRED",
    }


def test_real_minifasnet_onnx_weights_load_and_run_cpu():
    """Verify the real Apache-2.0 MiniFASNetV2 + MiniFASNetV1SE ONNX weights execute natively in OpenCV DNN."""
    pad = PassiveAntiSpoofModel()
    assert pad.ready is True
    assert "MiniFASNetV2" in pad.loaded_models
    assert "MiniFASNetV1SE" in pad.loaded_models
    res = pad.predict(_natural_face_frame(seed=7), _make_face())
    assert res["ready"] is True
    assert res["error"] is None
    assert 0.0 <= res["real_prob"] <= 1.0
    assert abs((res["real_prob"] + res["spoof_prob"]) - 1.0) < 1e-3


def test_fail_closed_when_pad_model_missing_or_errors(tmp_path):
    """If MiniFASNet weights are missing or inference fails, system MUST fail closed (never LIVE_VERIFIED)."""
    broken_pad = PassiveAntiSpoofModel(
        pad_v2_path=tmp_path / "missing_v2.onnx",
        pad_v1se_path=tmp_path / "missing_v1se.onnx",
    )
    assert broken_pad.ready is False

    store = LivenessSessionStore()
    face = _make_face()
    for fid in (1, 2, 3, 4):
        img = _natural_face_frame(seed=fid)
        sig, patch = analyze_face_liveness(img, face, passive_enabled=True, pad_model=broken_pad)
        assert sig["passive_pad"]["verdict"] == "model_unavailable"
        enriched, _, proof = store.evaluate_frame_strict(
            session_id=501,
            generation=1,
            frame_id=fid,
            camera_source="local",
            faces_payload=[{"bounding_box": {"x": 160, "y": 100, "width": 160, "height": 180}, "status": "matched", "student_id": 10, "_liveness_signals": sig}],
            patches=[patch],
            frame_digest=sha256(f"f-{fid}".encode()).digest()[:16],
        )
        assert enriched[0]["liveness"]["status"] == "INCONCLUSIVE"
        assert proof.verified_student_ids == frozenset()


def test_ear_formula_open_vs_closed():
    open_eye = [(0, 0), (1, 1.2), (3, 1.2), (4, 0), (3, -1.2), (1, -1.2)]
    closed_eye = [(0, 0), (1, 0.15), (3, 0.15), (4, 0), (3, -0.15), (1, -0.15)]
    assert compute_ear(open_eye) > 0.50
    assert compute_ear(closed_eye) < 0.10


def test_head_pose_directions_and_planar_translation_immunity():
    frontal = estimate_head_pose(_make_face(x=160, yaw_shift=0.0, pitch_shift=0.0), 640, 480)
    # Translating a flat photo left/right across the frame does NOT change internal yaw!
    shifted_flat_photo = estimate_head_pose(_make_face(x=40, yaw_shift=0.0, pitch_shift=0.0), 640, 480)
    assert abs(shifted_flat_photo["yaw"] - frontal["yaw"]) < 2.0
    assert shifted_flat_photo["direction"] == "frontal"

    left = estimate_head_pose(_make_face(yaw_shift=-0.16), 640, 480)
    right = estimate_head_pose(_make_face(yaw_shift=0.16), 640, 480)
    nod = estimate_head_pose(_make_face(pitch_shift=0.14), 640, 480)
    assert frontal["direction"] == "frontal"
    assert left["yaw"] <= -14.0 and left["direction"] == "turn_left"
    assert right["yaw"] >= 14.0 and right["direction"] == "turn_right"
    assert nod["pitch"] >= 11.0 and nod["direction"] == "nod_down"


def test_quality_gate_never_marks_dim_or_blurry_as_spoof():
    face = _make_face()
    pose = estimate_head_pose(face, 640, 480)
    real_stub = _StubPadModel(real_prob=0.55)

    dark_img = np.full((480, 640, 3), 18, dtype=np.uint8)
    q_dark = assess_face_quality(dark_img, face, pose)
    assert q_dark["passed"] is False and q_dark["code"] == "low_light"
    pad_dark, _ = assess_passive_pad(dark_img, face, q_dark, pad_model=real_stub)
    assert pad_dark["verdict"] == "inconclusive"

    blur_img = cv2.GaussianBlur(_natural_face_frame(seed=3), (31, 31), 9.0)
    q_blur = assess_face_quality(blur_img, face, pose)
    assert q_blur["passed"] is False and q_blur["code"] == "blurry"
    pad_blur, _ = assess_passive_pad(blur_img, face, q_blur, pad_model=real_stub)
    assert pad_blur["verdict"] == "inconclusive"


def test_handheld_photo_with_tremor_is_blocked_and_never_verified():
    """Reproduces the exact real-world bug: a printed/phone photo held in hand has hand tremor
    (high temporal_mad), yet MiniFASNet spoof score MUST block it immediately with exact spoof guidance."""
    store = LivenessSessionStore()
    photo_pad = _StubPadModel(real_prob=0.18)  # Spoof photo/phone screen
    for fid in (1, 2, 3, 4):
        # Simulate hand tremor moving the photo slightly each frame (high pixel MAD!)
        face = _make_face(x=160 + fid * 3, y=100 + (fid % 2) * 2)
        img = _natural_face_frame(seed=100 + fid)
        sig, patch = analyze_face_liveness(img, face, passive_enabled=True, pad_model=photo_pad)
        enriched, _, proof = store.evaluate_frame_strict(
            session_id=701,
            generation=1,
            frame_id=fid,
            camera_source="local",
            faces_payload=[
                {
                    "bounding_box": {"x": face.x, "y": face.y, "width": face.width, "height": face.height},
                    "status": "matched",
                    "student_id": 55,
                    "_liveness_signals": sig,
                }
            ],
            patches=[patch],
            frame_digest=sha256(f"handheld-{fid}".encode()).digest()[:16],
        )
        assert enriched[0]["liveness"]["status"] == "SUSPECTED_SPOOF"
        assert enriched[0]["liveness"]["guidance"] == SPOOF_GUIDANCE
        assert 55 not in proof.verified_student_ids
        assert 55 in proof.spoof_student_ids


def test_duplicate_frame_and_stale_frame_anti_replay():
    """Replaying identical JPEG bytes or stale frame_id MUST fail closed."""
    store = LivenessSessionStore()
    real_pad = _StubPadModel(real_prob=0.93)
    face = _make_face()
    img = _natural_face_frame(seed=77)
    same_digest = sha256(b"identical-replay-jpeg").digest()[:16]

    for fid in (1, 2, 3):
        sig, patch = analyze_face_liveness(img, face, passive_enabled=True, pad_model=real_pad)
        enriched, _, proof = store.evaluate_frame_strict(
            session_id=702,
            generation=1,
            frame_id=fid,
            camera_source="local",
            faces_payload=[{"bounding_box": {"x": 160, "y": 100, "width": 160, "height": 180}, "status": "matched", "student_id": 71, "_liveness_signals": sig}],
            patches=[patch],
            frame_digest=same_digest,
        )
        assert 71 not in proof.verified_student_ids

    assert enriched[0]["liveness"]["status"] == "SUSPECTED_SPOOF"
    assert "duplicate_frame_replay" in enriched[0]["liveness"]["reason_codes"]

    # Out-of-order / stale frame_id <= last_frame_id MUST be rejected as EXPIRED
    sig_stale, patch_stale = analyze_face_liveness(img, face, passive_enabled=True, pad_model=real_pad)
    stale_en, _, stale_proof = store.evaluate_frame_strict(
        session_id=702,
        generation=1,
        frame_id=2,  # stale!
        camera_source="local",
        faces_payload=[{"bounding_box": {"x": 160, "y": 100, "width": 160, "height": 180}, "status": "matched", "student_id": 71, "_liveness_signals": sig_stale}],
        patches=[patch_stale],
        frame_digest=sha256(b"other").digest()[:16],
    )
    assert stale_en[0]["liveness"]["status"] == "EXPIRED"
    assert stale_proof.verified_student_ids == frozenset()


def test_multiface_isolation_borderline_challenge_and_camera_switch():
    """Student 1 bona-fide real (3 consecutive neural passes) vs Student 2 spoof photo,
    plus camera_source switch reset and TTL expiration."""
    store = LivenessSessionStore()
    real_pad = _StubPadModel(real_prob=0.92)
    spoof_pad = _StubPadModel(real_prob=0.22)

    for fid in (1, 2, 3, 4):
        face_a = _make_face(x=80, y=100, w=150, h=170, yaw_shift=0.015 * (fid % 2))
        face_b = _make_face(x=360, y=100, w=150, h=170)
        cur = _natural_face_frame(seed=10 + fid)
        cur[100:270, 80:230] = cur[100:270, 160:310]
        cur[100:270, 360:510] = cur[100:270, 160:310]
        sig_a, patch_a = analyze_face_liveness(cur, face_a, passive_enabled=True, pad_model=real_pad)
        sig_b, patch_b = analyze_face_liveness(cur, face_b, passive_enabled=True, pad_model=spoof_pad)
        enriched, _, proof = store.evaluate_frame_strict(
            session_id=77,
            generation=1,
            frame_id=fid,
            camera_source="local",
            faces_payload=[
                {"bounding_box": {"x": 80, "y": 100, "width": 150, "height": 170}, "status": "matched", "student_id": 101, "_liveness_signals": sig_a},
                {"bounding_box": {"x": 360, "y": 100, "width": 150, "height": 170}, "status": "matched", "student_id": 202, "_liveness_signals": sig_b},
            ],
            patches=[patch_a, patch_b],
            frame_digest=sha256(f"mf-{fid}".encode()).digest()[:16],
        )

    assert enriched[0]["liveness"]["status"] == "LIVE_VERIFIED"
    assert enriched[1]["liveness"]["status"] == "SUSPECTED_SPOOF"
    assert 101 in proof.verified_student_ids
    assert 202 not in proof.verified_student_ids
    assert 202 in proof.spoof_student_ids

    # Force TTL expiration on Student 1 -> must NOT stay verified!
    with store._lock:
        for tr in store._sessions[77].tracks.values():
            if tr.student_id == 101:
                tr.verified_at -= (LIVENESS_VERIFIED_TTL_SECONDS + 2.0)

    face_a = _make_face(x=80, y=100, w=150, h=170)
    cur = _natural_face_frame(seed=99)
    cur[100:270, 80:230] = cur[100:270, 160:310]
    sig_exp, patch_exp = analyze_face_liveness(cur, face_a, passive_enabled=True, pad_model=_StubPadModel(real_prob=0.58))
    exp_en, _, exp_proof = store.evaluate_frame_strict(
        session_id=77,
        generation=1,
        frame_id=5,
        camera_source="local",
        faces_payload=[{"bounding_box": {"x": 80, "y": 100, "width": 150, "height": 170}, "status": "matched", "student_id": 101, "_liveness_signals": sig_exp}],
        patches=[patch_exp],
        frame_digest=sha256(b"mf-5").digest()[:16],
    )
    assert exp_en[0]["liveness"]["status"] in {"EXPIRED", "CHALLENGE_REQUIRED"}
    assert 101 not in exp_proof.verified_student_ids

    # Switching camera_source from 'local' to 'remote' MUST immediately reset all tracks!
    sig_rem, patch_rem = analyze_face_liveness(cur, face_a, passive_enabled=True, pad_model=real_pad)
    reset_en, _, reset_proof = store.evaluate_frame_strict(
        session_id=77,
        generation=1,
        frame_id=6,
        camera_source="remote",
        faces_payload=[{"bounding_box": {"x": 80, "y": 100, "width": 150, "height": 170}, "status": "matched", "student_id": 101, "_liveness_signals": sig_rem}],
        patches=[patch_rem],
        frame_digest=sha256(b"mf-6").digest()[:16],
    )
    assert reset_en[0]["liveness"]["status"] == "CHECKING"
    assert reset_proof.verified_student_ids == frozenset()


def test_active_challenge_rejects_spoof_photo_and_verifies_real_head_turn():
    store = LivenessSessionStore()
    face_front = _make_face(yaw_shift=0.0)
    face_left = _make_face(yaw_shift=-0.18)
    real_pad = _StubPadModel(real_prob=0.62)  # Borderline passive -> needs active challenge
    spoof_pad = _StubPadModel(real_prob=0.20)  # Spoof photo cannot cheat challenge!

    sig0, p0 = analyze_face_liveness(_natural_face_frame(seed=20), face_front, pad_model=real_pad)
    en0, _, _ = store.evaluate_frame_strict(
        session_id=88,
        generation=1,
        frame_id=10,
        camera_source="local",
        faces_payload=[{"bounding_box": {"x": 160, "y": 100, "width": 160, "height": 180}, "status": "matched", "student_id": 301, "_liveness_signals": sig0}],
        patches=[p0],
        frame_digest=sha256(b"ch-10").digest()[:16],
    )
    track_id = en0[0]["liveness"]["track_id"]

    ch = store.issue_challenge(session_id=88, generation=1, camera_source="local", student_id=301, track_id=track_id, action="turn_left")
    assert ch["action"] == "turn_left" and ch["status"] == "pending"

    # Frontal frame still requires challenge
    sig1, p1 = analyze_face_liveness(_natural_face_frame(seed=21), face_front, pad_model=real_pad)
    en1, _, p_wait = store.evaluate_frame_strict(
        session_id=88,
        generation=1,
        frame_id=11,
        camera_source="local",
        faces_payload=[{"bounding_box": {"x": 160, "y": 100, "width": 160, "height": 180}, "status": "matched", "student_id": 301, "_liveness_signals": sig1}],
        patches=[p1],
        frame_digest=sha256(b"ch-11").digest()[:16],
    )
    assert en1[0]["liveness"]["status"] == "CHALLENGE_REQUIRED"
    assert p_wait.verified_student_ids == frozenset()

    # Genuine turn_left frame with valid PAD passes server-side!
    sig2, p2 = analyze_face_liveness(_natural_face_frame(seed=22), face_left, pad_model=real_pad)
    en2, audits, p_ok = store.evaluate_frame_strict(
        session_id=88,
        generation=1,
        frame_id=12,
        camera_source="local",
        faces_payload=[{"bounding_box": {"x": 160, "y": 100, "width": 160, "height": 180}, "status": "matched", "student_id": 301, "_liveness_signals": sig2}],
        patches=[p2],
        frame_digest=sha256(b"ch-12").digest()[:16],
    )
    assert en2[0]["liveness"]["status"] == "LIVE_VERIFIED"
    assert any(ev["event_type"] == "challenge_passed" for ev in audits)

    # Now test that a spoof photo waving left CANNOT pass a challenge!
    store.reset_session(88)
    ch_spoof = store.issue_challenge(session_id=88, generation=1, camera_source="local", student_id=301, action="turn_left")
    assert ch_spoof["status"] == "pending"
    sig_sp, p_sp = analyze_face_liveness(_natural_face_frame(seed=23), face_left, pad_model=spoof_pad)
    en_sp, _, proof_sp = store.evaluate_frame_strict(
        session_id=88,
        generation=1,
        frame_id=13,
        camera_source="local",
        faces_payload=[{"bounding_box": {"x": 160, "y": 100, "width": 160, "height": 180}, "status": "matched", "student_id": 301, "_liveness_signals": sig_sp}],
        patches=[p_sp],
        frame_digest=sha256(b"ch-13").digest()[:16],
    )
    assert en_sp[0]["liveness"]["status"] == "SUSPECTED_SPOOF"
    assert proof_sp.verified_student_ids == frozenset()


def test_moire_screen_detected():
    face = _make_face()
    img = _moire_screen_frame()
    sig, _ = analyze_face_liveness(img, face, passive_enabled=True)
    assert "screen_moire_detected" in sig["passive_pad"]["reason_codes"]


@pytest.fixture()
def lv_api_env(tmp_path, monkeypatch):
    db_path = tmp_path / "liveness-api-test.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "0")
    monkeypatch.setenv("FACE_DATA_KEY", "d4" * 32)
    monkeypatch.delenv("LIVENESS_MODE", raising=False)

    from backend.app import database as db_mod
    from backend.app import main as main_mod
    from backend.app import migrations
    from backend.app.config import settings
    from backend.app.models import (
        Account,
        AttendanceParticipant,
        AttendanceRun,
        AttendanceSession,
        Class,
        ClassSubject,
        Cohort,
        LivenessAuditEvent,
        Major,
        Student,
        Subject,
    )
    from backend.app.security import hash_password
    from backend.app.services import face_images as fi_service

    test_engine = create_engine(URL.create("sqlite", database=str(db_path)), hide_parameters=True)
    SessionLocal = sessionmaker(bind=test_engine)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", SessionLocal)
    monkeypatch.setattr(fi_service, "SessionLocal", SessionLocal)
    isolated = replace(settings, database_path=db_path, face_data_key="d4" * 32)
    monkeypatch.setattr(main_mod, "settings", isolated)
    monkeypatch.setattr(fi_service, "settings", isolated)

    migrations.migrate_academic_schema(test_engine, db_mod.Base.metadata)

    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    with SessionLocal() as db:
        admin = Account(username="lv_admin", login_key="lv_admin", password_hash=hash_password("AdminPass!123"), role="admin", status="active")
        student_acc = Account(username="lv_student", login_key="lv_student", password_hash=hash_password("StudPass!123"), role="student", status="active")
        cohort = Cohort(code="K26", name="Khóa 2026")
        major = Major(code="CNTT", name="CNTT")
        db.add_all([admin, student_acc, cohort, major])
        db.flush()

        cls = Class(class_code="LV-01", name="Lớp Liveness", cohort_id=cohort.id, major_id=major.id)
        subj = Subject(code="AI101", name="Trí tuệ nhân tạo")
        db.add_all([cls, subj])
        db.flush()
        db.add(ClassSubject(class_id=cls.id, subject_id=subj.id))
        st = Student(student_code="SVLV01", full_name="Sinh viên Kiểm thử", class_id=cls.id)
        db.add(st)
        db.flush()

        sess = AttendanceSession(class_id=cls.id, subject_id=subj.id, starts_at=now, status="open")
        db.add(sess)
        db.flush()
        db.add(AttendanceRun(session_id=sess.id, state="running", generation=1, last_frame=10))
        db.flush()
        db.add(AttendanceParticipant(session_id=sess.id, student_id=st.id))
        db.commit()
        sess_id, st_id, admin_id = sess.id, st.id, admin.id

    with TestClient(main_mod.app) as client:
        yield {
            "client": client,
            "session_id": sess_id,
            "student_id": st_id,
            "admin_id": admin_id,
            "SessionLocal": SessionLocal,
            "LivenessAuditEvent": LivenessAuditEvent,
            "AttendanceParticipant": AttendanceParticipant,
            "AttendanceRun": AttendanceRun,
        }


def test_apply_frame_strict_fail_closed_blocks_spoof_and_missing_proof(lv_api_env):
    """Core backend gate test: apply_frame MUST refuse automatic attendance when proof is missing,
    mismatched, or spoofed, and ONLY propose attendance after 3 backend-verified LIVE_VERIFIED frames."""
    from backend.app.security import Session
    from backend.app.services import attendance as att_service
    from backend.app.services.liveness import liveness_store

    sid = lv_api_env["session_id"]
    st_id = lv_api_env["student_id"]
    actor = Session(username="lv_admin", role="admin", expires=9999999999.0, account_id=lv_api_env["admin_id"], credentials_version=0)
    liveness_store.set_session_mode(sid, "enforced")

    # 1. Missing liveness_proof -> fail-closed (0 hits, never marked present!)
    with lv_api_env["SessionLocal"]() as db:
        for fid in (11, 12, 13):
            run = db.get(lv_api_env["AttendanceRun"], sid)
            run.last_frame = fid
            db.commit()
            stable, _ = att_service.apply_frame(db, sid, 1, fid, {st_id}, actor, liveness_proof=None)
            assert stable == []
        part = db.get(lv_api_env["AttendanceParticipant"], (sid, st_id))
        assert part.stable_at is None and part.proposal is None and part.hits == []

    # 2. Spoof proof -> wipes hits and NEVER proposes attendance!
    with lv_api_env["SessionLocal"]() as db:
        for fid in (14, 15, 16):
            run = db.get(lv_api_env["AttendanceRun"], sid)
            run.last_frame = fid
            db.commit()
            spoof_proof = LivenessVerificationProof(
                session_id=sid,
                generation=1,
                frame_id=fid,
                camera_source="local",
                mode="enforced",
                verified_student_ids=frozenset(),
                spoof_student_ids=frozenset({st_id}),
                issued_at=1.0,
            )
            stable, _ = att_service.apply_frame(db, sid, 1, fid, {st_id}, actor, liveness_proof=spoof_proof)
            assert stable == []
        part = db.get(lv_api_env["AttendanceParticipant"], (sid, st_id))
        assert part.stable_at is None and part.proposal is None

    # 3. 3 valid backend-verified LIVE_VERIFIED frames -> proposes attendance!
    with lv_api_env["SessionLocal"]() as db:
        all_stable = []
        for fid in (17, 18, 19):
            run = db.get(lv_api_env["AttendanceRun"], sid)
            run.last_frame = fid
            db.commit()
            ok_proof = LivenessVerificationProof(
                session_id=sid,
                generation=1,
                frame_id=fid,
                camera_source="local",
                mode="enforced",
                verified_student_ids=frozenset({st_id}),
                spoof_student_ids=frozenset(),
                issued_at=1.0,
            )
            stable, _ = att_service.apply_frame(db, sid, 1, fid, {st_id}, actor, liveness_proof=ok_proof)
            all_stable.extend(stable)
        assert len(all_stable) == 1 and all_stable[0]["student_id"] == st_id
        part = db.get(lv_api_env["AttendanceParticipant"], (sid, st_id))
        assert part.stable_at is not None and part.proposal in {"present", "late"}


def test_liveness_api_endpoints_public_status_and_audit_log(lv_api_env):
    client = lv_api_env["client"]
    sid = lv_api_env["session_id"]
    st_id = lv_api_env["student_id"]

    # Public status reports enforced mode and MiniFASNet model version
    r_pub = client.get("/api/liveness/public-status")
    assert r_pub.status_code == 200
    pub_json = r_pub.json()
    assert pub_json["enabled"] is True
    assert pub_json["mode"] == "enforced"
    assert pub_json["model_version"] == LIVENESS_MODEL_VERSION
    assert pub_json["pad_model_version"] == PAD_MODEL_VERSION

    # Student cannot change liveness mode or issue test challenge
    assert client.post("/api/auth/login", json={"username": "lv_student", "password": "StudPass!123"}).status_code == 200
    assert client.put(f"/api/attendance/sessions/{sid}/liveness-mode", json={"mode": "off"}).status_code == 403
    assert client.post("/api/liveness/test-challenge", json={"action": "blink"}).status_code == 403

    # Admin manages session mode, issues challenge, and performs audited manual verification
    assert client.post("/api/auth/login", json={"username": "lv_admin", "password": "AdminPass!123"}).status_code == 200
    r_mode = client.put(f"/api/attendance/sessions/{sid}/liveness-mode", json={"mode": "enforced"})
    assert r_mode.status_code == 200 and r_mode.json()["mode"] == "enforced"

    r_ch = client.post(
        f"/api/attendance/sessions/{sid}/liveness-challenge",
        json={"generation": 1, "camera_source": "local", "student_id": st_id, "action": "nod"},
    )
    assert r_ch.status_code == 200 and r_ch.json()["action"] == "nod"

    r_man = client.post(
        f"/api/attendance/sessions/{sid}/liveness-manual-verify",
        json={"student_id": st_id, "camera_source": "local", "note": "Giảng viên đối chiếu trực tiếp"},
    )
    assert r_man.status_code == 200
    assert r_man.json()["participants"][0]["proposal"] in {"present", "late"}

    r_tc = client.post("/api/liveness/test-challenge", json={"action": "turn_right", "reset": True})
    assert r_tc.status_code == 200 and r_tc.json()["action"] == "turn_right"

    with lv_api_env["SessionLocal"]() as db:
        events = list(db.scalars(select(lv_api_env["LivenessAuditEvent"]).order_by(lv_api_env["LivenessAuditEvent"].id)))
        types = [e.event_type for e in events]
        assert "mode_changed" in types
        assert "challenge_issued" in types
        assert "manual_verification" in types
        man_ev = next(e for e in events if e.event_type == "manual_verification")
        assert man_ev.liveness_status == "UNVERIFIED"
