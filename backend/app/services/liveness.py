"""Strict Backend Liveness V2 State Machine, Multi-Face Tracker, Active Challenges & Anti-Replay.

All runtime state is ephemeral in-memory (bounded sessions/tracks/frames) and reset on camera
source switch, remote camera reconnect, generation bump, pause, or session finish.
Raw video, frames, and landmarks are NEVER persisted to SQLite. Only minimal security audit
events are written to ``liveness_audit_events``.

STRICT FAIL-CLOSED ENFORCEMENT:
- Never trusts any ``liveness_verified`` or ``is_live`` claim from the frontend.
- Produces an immutable backend-only ``LivenessVerificationProof`` per evaluated frame.
- Only ``LIVE_VERIFIED`` tracks with non-expired TTL, matching identity/session/camera, and
  passed face quality are admitted to ``proof.verified_student_ids``.
- Missing PAD models, inference errors, timeouts, duplicate/frozen frames, or borderline
  evidence NEVER default to ``LIVE_VERIFIED``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import secrets
import threading
import time
from typing import Any

import numpy as np

from ai_engine.liveness import LIVENESS_MODEL_VERSION, PAD_MODEL_VERSION
from ..config import liveness_settings
from ..errors import ApiError
from ..models import LivenessAuditEvent


LIVENESS_STATES = (
    "UNVERIFIED",
    "CHECKING",
    "CHALLENGE_REQUIRED",
    "LIVE_VERIFIED",
    "SUSPECTED_SPOOF",
    "INCONCLUSIVE",
    "EXPIRED",
)
LIVENESS_MODES = ("off", "advisory", "enforced")

SPOOF_GUIDANCE = "Nghi ngờ giả mạo khuôn mặt — cần xác minh trực tiếp."
MODEL_UNAVAILABLE_GUIDANCE = "Mô hình chống giả mạo chưa sẵn sàng — cần xác minh trực tiếp."

CHALLENGE_ACTIONS = (
    ("blink", "Chớp mắt tự nhiên"),
    ("turn_left", "Quay đầu nhẹ sang trái"),
    ("turn_right", "Quay đầu nhẹ sang phải"),
    ("nod", "Gật đầu nhẹ"),
)
CHALLENGE_LABEL = dict(CHALLENGE_ACTIONS)
CHALLENGE_TTL_SECONDS = 25.0
LIVENESS_VERIFIED_TTL_SECONDS = 12.0
MAX_TRACKED_SESSIONS = 32
MAX_TRACKED_FACES = 8
SESSION_IDLE_TTL_SECONDS = 180.0
TRACK_IDLE_TTL_SECONDS = 6.0

# Strict neural consensus requirements for Path A (Passive + Non-Rigid Micro-Dynamics)
STRICT_PASSIVE_STREAK_REQUIRED = 3
STRICT_PASSIVE_MEAN_REAL_PROB = 0.75
ACTIVE_CHALLENGE_MIN_REAL_PROB = 0.50
INSTANT_SPOOF_REAL_PROB = 0.30


def _bbox_iou(a: dict[str, int], b: dict[str, int]) -> float:
    ax0, ay0 = a["x"], a["y"]
    ax1, ay1 = ax0 + a["width"], ay0 + a["height"]
    bx0, by0 = b["x"], b["y"]
    bx1, by1 = bx0 + b["width"], by0 + b["height"]
    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    if inter <= 0:
        return 0.0
    area_a = max(1, a["width"] * a["height"])
    area_b = max(1, b["width"] * b["height"])
    return inter / float(area_a + area_b - inter)


@dataclass(frozen=True)
class LivenessVerificationProof:
    """Backend-only verification token passed from Liveness evaluation into attendance writes."""

    session_id: int
    generation: int
    frame_id: int
    camera_source: str
    mode: str
    verified_student_ids: frozenset[int]
    spoof_student_ids: frozenset[int]
    issued_at: float


@dataclass
class FaceTrack:
    track_id: str
    bbox: dict[str, int]
    last_seen: float
    last_frame_id: int
    student_id: int | None = None
    status: str = "UNVERIFIED"
    verified_at: float | None = None
    frames_seen: int = 0
    passive_pass_streak: int = 0
    recent_real_probs: list[float] = field(default_factory=list)
    spoof_hits: int = 0
    static_hits: int = 0
    # Temporal blink tracking (relative adaptive baseline so glasses work cleanly)
    eye_baseline: float | None = None
    eye_min: float = 1.0
    eye_max: float = 0.0
    eye_closed_seen: bool = False
    blink_count: int = 0
    # Temporal head-pose & internal landmark-ratio tracking (distinguishes 3D motion from planar photo shift)
    yaw_min: float = 0.0
    yaw_max: float = 0.0
    pitch_min: float = 0.0
    pitch_max: float = 0.0
    nose_x_min: float = 0.0
    nose_x_max: float = 0.0
    nose_y_min: float = 0.0
    nose_y_max: float = 0.0
    pose_initialized: bool = False
    # Ephemeral 64x64 grayscale patch for consecutive-frame static-replay detection (RAM only)
    prev_patch: np.ndarray | None = None
    # Active challenge bound to this track + identity
    active_challenge: dict[str, Any] | None = None
    last_guidance: str = "Đang xác minh."
    last_reason_codes: list[str] = field(default_factory=list)
    audited_status: str | None = None


@dataclass
class SessionLivenessState:
    session_id: int
    generation: int
    camera_source: str = "local"
    mode_override: str | None = None
    updated_at: float = field(default_factory=time.monotonic)
    last_frame_id: int = 0
    last_frame_digest: bytes | None = None
    next_track_seq: int = 1
    tracks: dict[str, FaceTrack] = field(default_factory=dict)


def _reset_track(tr: FaceTrack, *, status: str = "UNVERIFIED", guidance: str = "Đang xác minh.") -> None:
    tr.status = status
    tr.verified_at = None
    tr.frames_seen = 0
    tr.passive_pass_streak = 0
    tr.recent_real_probs.clear()
    tr.spoof_hits = 0
    tr.static_hits = 0
    tr.eye_baseline = None
    tr.eye_min = 1.0
    tr.eye_max = 0.0
    tr.eye_closed_seen = False
    tr.blink_count = 0
    tr.pose_initialized = False
    tr.prev_patch = None
    tr.active_challenge = None
    tr.last_guidance = guidance
    tr.last_reason_codes = []
    tr.audited_status = None


class LivenessSessionStore:
    """Thread-safe bounded in-memory Strict Hybrid Liveness state store."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[int, SessionLivenessState] = {}

    def _evict_stale(self, now: float) -> None:
        stale = [sid for sid, st in self._sessions.items() if now - st.updated_at > SESSION_IDLE_TTL_SECONDS]
        for sid in stale:
            self._sessions.pop(sid, None)
        while len(self._sessions) > MAX_TRACKED_SESSIONS:
            oldest = min(self._sessions, key=lambda sid: self._sessions[sid].updated_at)
            self._sessions.pop(oldest, None)

    def _get_or_reset(self, session_id: int, generation: int, camera_source: str, now: float) -> SessionLivenessState:
        self._evict_stale(now)
        state = self._sessions.get(session_id)
        if state is None:
            state = SessionLivenessState(
                session_id=session_id,
                generation=generation,
                camera_source=camera_source,
                updated_at=now,
            )
            self._sessions[session_id] = state
            return state
        # Reset ALL tracks & challenges whenever generation or camera source changes!
        if state.generation != generation or state.camera_source != camera_source:
            mode_keep = state.mode_override
            state = SessionLivenessState(
                session_id=session_id,
                generation=generation,
                camera_source=camera_source,
                mode_override=mode_keep,
                updated_at=now,
            )
            self._sessions[session_id] = state
        else:
            state.updated_at = now
        return state

    def reset_session(self, session_id: int) -> None:
        """Clear all tracks, challenges, and anti-replay hashes (e.g. pause, finish, remote reconnect)."""
        with self._lock:
            state = self._sessions.get(session_id)
            if state is not None:
                state.tracks.clear()
                state.last_frame_digest = None
                state.updated_at = time.monotonic()

    def get_mode(self, session_id: int | None = None) -> dict[str, Any]:
        cfg = liveness_settings()
        with self._lock:
            override = self._sessions.get(session_id).mode_override if session_id in self._sessions else None
        effective_mode = override if (override in LIVENESS_MODES and cfg["enabled"]) else cfg["mode"]
        return {
            "enabled": cfg["enabled"],
            "mode": effective_mode,
            "default_mode": cfg["mode"],
            "passive_enabled": cfg["passive_enabled"] and effective_mode != "off",
            "active_enabled": cfg["active_enabled"] and effective_mode != "off",
            "model_version": LIVENESS_MODEL_VERSION,
            "pad_model_version": PAD_MODEL_VERSION,
            "verified_ttl_seconds": int(LIVENESS_VERIFIED_TTL_SECONDS),
        }

    def set_session_mode(self, session_id: int, mode: str) -> dict[str, Any]:
        if mode not in LIVENESS_MODES:
            raise ApiError(422, "invalid_liveness_mode", "Chế độ Liveness phải là off, advisory hoặc enforced.")
        cfg = liveness_settings()
        if not cfg["enabled"] and mode != "off":
            raise ApiError(409, "liveness_disabled", "Tính năng Liveness đang tắt trong cấu hình hệ thống.")
        now = time.monotonic()
        with self._lock:
            state = self._sessions.get(session_id)
            if state is None:
                state = SessionLivenessState(session_id=session_id, generation=0, mode_override=mode, updated_at=now)
                self._sessions[session_id] = state
            else:
                state.mode_override = mode
                state.tracks.clear()
                state.last_frame_digest = None
                state.updated_at = now
        return self.get_mode(session_id)

    def _build_challenge_dict(
        self,
        *,
        action: str,
        session_id: int,
        generation: int,
        camera_source: str,
        student_id: int | None,
        track: FaceTrack | None,
        fallback_track_id: str | None,
        now: float,
        current_yaw: float = 0.0,
        current_pitch: float = 0.0,
        issued_frame_id: int = 0,
    ) -> dict[str, Any]:
        return {
            "challenge_id": secrets.token_urlsafe(12),
            "action": action,
            "prompt": CHALLENGE_LABEL[action],
            "session_id": session_id,
            "generation": generation,
            "camera_source": camera_source,
            "student_id": student_id or (track.student_id if track else None),
            "track_id": track.track_id if track else fallback_track_id,
            "issued_frame_id": issued_frame_id if issued_frame_id > 0 else (track.last_frame_id if track else 0),
            "issued_at": now,
            "expires_at": now + CHALLENGE_TTL_SECONDS,
            "status": "pending",
            "baseline_blinks": track.blink_count if track else 0,
            "baseline_yaw": current_yaw,
            "baseline_pitch": current_pitch,
            "used": False,
        }

    def issue_challenge(
        self,
        *,
        session_id: int,
        generation: int,
        camera_source: str,
        student_id: int | None = None,
        track_id: str | None = None,
        action: str | None = None,
    ) -> dict[str, Any]:
        mode_info = self.get_mode(session_id)
        if not mode_info["active_enabled"]:
            raise ApiError(409, "active_liveness_disabled", "Active Liveness hiện đang tắt.")
        if action is not None and action not in CHALLENGE_LABEL:
            raise ApiError(422, "invalid_challenge_action", "Hành động xác minh không hợp lệ.")
        chosen_action = action or secrets.choice([item[0] for item in CHALLENGE_ACTIONS])
        now = time.monotonic()
        with self._lock:
            state = self._get_or_reset(session_id, generation, camera_source, now)
            target_track: FaceTrack | None = None
            if track_id and track_id in state.tracks:
                target_track = state.tracks[track_id]
            elif student_id is not None:
                for tr in state.tracks.values():
                    if tr.student_id == student_id:
                        target_track = tr
                        break
            elif len(state.tracks) == 1:
                target_track = next(iter(state.tracks.values()))

            challenge = self._build_challenge_dict(
                action=chosen_action,
                session_id=session_id,
                generation=generation,
                camera_source=camera_source,
                student_id=student_id,
                track=target_track,
                fallback_track_id=track_id,
                now=now,
                issued_frame_id=max(state.last_frame_id, target_track.last_frame_id if target_track else 0),
            )
            if target_track is not None:
                target_track.active_challenge = challenge
                target_track.verified_at = None
                target_track.status = "CHALLENGE_REQUIRED"
                target_track.last_guidance = f"Yêu cầu xác minh: {challenge['prompt']}."
            else:
                placeholder = FaceTrack(
                    track_id=track_id or f"pending-{challenge['challenge_id'][:6]}",
                    bbox={"x": 0, "y": 0, "width": 0, "height": 0},
                    last_seen=now,
                    last_frame_id=challenge["issued_frame_id"],
                    student_id=student_id,
                    status="CHALLENGE_REQUIRED",
                    active_challenge=challenge,
                    last_guidance=f"Yêu cầu xác minh: {challenge['prompt']}.",
                )
                state.tracks[placeholder.track_id] = placeholder

        return {
            "challenge_id": challenge["challenge_id"],
            "action": challenge["action"],
            "prompt": challenge["prompt"],
            "student_id": challenge["student_id"],
            "track_id": challenge["track_id"],
            "expires_in_seconds": int(CHALLENGE_TTL_SECONDS),
            "status": "pending",
        }

    def evaluate_frame(
        self,
        *,
        session_id: int,
        generation: int,
        frame_id: int,
        camera_source: str,
        faces_payload: list[dict[str, Any]],
        patches: list[np.ndarray | None],
        frame_digest: bytes | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        enriched, audit_events, _ = self.evaluate_frame_strict(
            session_id=session_id,
            generation=generation,
            frame_id=frame_id,
            camera_source=camera_source,
            faces_payload=faces_payload,
            patches=patches,
            frame_digest=frame_digest,
        )
        return enriched, audit_events

    def evaluate_frame_strict(
        self,
        *,
        session_id: int,
        generation: int,
        frame_id: int,
        camera_source: str,
        faces_payload: list[dict[str, Any]],
        patches: list[np.ndarray | None],
        frame_digest: bytes | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], LivenessVerificationProof]:
        """Evaluate all detected faces in one frame and return ``(enriched_faces, audit_events, proof)``.

        Strictly maintains per-face Track IDs, enforces anti-replay frame ordering & duplicate-byte
        detection, resets ambiguous crossing/identity-swapped tracks, checks TTL expiry, and builds
        an authoritative backend-only ``LivenessVerificationProof``.
        """
        mode_info = self.get_mode(session_id)
        mode = mode_info["mode"]
        now = time.monotonic()
        if mode == "off":
            clean = [{k: v for k, v in face.items() if not k.startswith("_")} for face in faces_payload]
            proof = LivenessVerificationProof(
                session_id=session_id,
                generation=generation,
                frame_id=frame_id,
                camera_source=camera_source,
                mode="off",
                verified_student_ids=frozenset(),
                spoof_student_ids=frozenset(),
                issued_at=now,
            )
            return clean, [], proof

        audit_events: list[dict[str, Any]] = []
        verified_ids: set[int] = set()
        spoof_ids: set[int] = set()

        with self._lock:
            state = self._get_or_reset(session_id, generation, camera_source, now)

            # Anti-replay: reject stale or replayed frame_id (fail-closed)
            if frame_id <= state.last_frame_id:
                enriched_stale: list[dict[str, Any]] = []
                for face_dict in faces_payload:
                    clean_face = {k: v for k, v in face_dict.items() if not k.startswith("_")}
                    clean_face["liveness"] = {
                        "track_id": None,
                        "status": "EXPIRED",
                        "mode": mode,
                        "guidance": "Khung hình cũ hoặc bị lặp — không được phép xác minh.",
                        "needs_review": True,
                        "quality": None,
                        "pose": None,
                        "passive_verdict": "inconclusive",
                        "real_prob": None,
                        "spoof_prob": None,
                        "blink_count": 0,
                        "reason_codes": ["stale_replayed_frame"],
                        "challenge": None,
                        "model_version": LIVENESS_MODEL_VERSION,
                        "pad_model_version": PAD_MODEL_VERSION,
                        "latency_ms": None,
                    }
                    enriched_stale.append(clean_face)
                proof = LivenessVerificationProof(
                    session_id=session_id,
                    generation=generation,
                    frame_id=frame_id,
                    camera_source=camera_source,
                    mode=mode,
                    verified_student_ids=frozenset(),
                    spoof_student_ids=frozenset(),
                    issued_at=now,
                )
                return enriched_stale, [], proof

            duplicate_frame = bool(frame_digest is not None and state.last_frame_digest == frame_digest)
            state.last_frame_id = frame_id
            if frame_digest is not None:
                state.last_frame_digest = frame_digest

            # Evict expired tracks (except brand-new pending challenge placeholders within TTL)
            expired_ids = [
                tid
                for tid, tr in state.tracks.items()
                if (now - tr.last_seen > TRACK_IDLE_TTL_SECONDS)
                and not (tr.active_challenge and tr.active_challenge["status"] == "pending" and now < tr.active_challenge["expires_at"])
            ]
            for tid in expired_ids:
                state.tracks.pop(tid, None)

            # Match detected boxes to existing tracks greedily by IoU, detecting crossing ambiguity
            active_tracks = [tr for tr in state.tracks.values() if tr.bbox["width"] > 0]
            pending_placeholders = [tr for tr in state.tracks.values() if tr.bbox["width"] == 0]
            used_tracks: set[str] = set()
            assigned_tracks: list[FaceTrack] = []

            for face_dict in faces_payload[:MAX_TRACKED_FACES]:
                box = face_dict["bounding_box"]
                cand_sid = face_dict.get("student_id") if face_dict.get("status") == "matched" else None

                scored = [
                    (_bbox_iou(box, tr.bbox), tr)
                    for tr in active_tracks
                    if tr.track_id not in used_tracks
                ]
                scored.sort(key=lambda pair: pair[0], reverse=True)

                chosen: FaceTrack | None = None
                ambiguous_crossing = False
                if scored and scored[0][0] >= 0.30:
                    chosen = scored[0][1]
                    if len(scored) > 1 and scored[1][0] >= 0.22:
                        ambiguous_crossing = True
                    used_tracks.add(chosen.track_id)
                else:
                    for ph in pending_placeholders:
                        if ph.track_id in used_tracks:
                            continue
                        if ph.student_id is None or (cand_sid is not None and ph.student_id == cand_sid):
                            chosen = ph
                            used_tracks.add(ph.track_id)
                            break

                if chosen is None:
                    tid = f"t{state.next_track_seq}"
                    state.next_track_seq += 1
                    chosen = FaceTrack(track_id=tid, bbox=dict(box), last_seen=now, last_frame_id=frame_id)
                    state.tracks[tid] = chosen

                # Identity swap or crossing ambiguity guard: NEVER transfer liveness across identities!
                if ambiguous_crossing or (
                    chosen.student_id is not None and cand_sid is not None and chosen.student_id != cand_sid
                ):
                    _reset_track(chosen, status="UNVERIFIED", guidance="Đang xác minh lại danh tính.")
                    if ambiguous_crossing and len(scored) > 1:
                        _reset_track(scored[1][1], status="UNVERIFIED", guidance="Đang xác minh lại danh tính.")

                if cand_sid is not None:
                    chosen.student_id = cand_sid
                prev_bbox = dict(chosen.bbox)
                chosen.bbox = dict(box)
                chosen.last_seen = now
                assigned_tracks.append((chosen, prev_bbox))

            # Evaluate each face independently
            enriched: list[dict[str, Any]] = []
            for idx, face_dict in enumerate(faces_payload):
                if idx >= len(assigned_tracks):
                    clean_face = {k: v for k, v in face_dict.items() if not k.startswith("_")}
                    clean_face["liveness"] = {
                        "status": "UNVERIFIED",
                        "track_id": None,
                        "guidance": "Vượt giới hạn số khuôn mặt xử lý đồng thời.",
                        "needs_review": True,
                        "mode": mode,
                        "reason_codes": ["max_faces_exceeded"],
                        "model_version": LIVENESS_MODEL_VERSION,
                        "pad_model_version": PAD_MODEL_VERSION,
                    }
                    enriched.append(clean_face)
                    continue

                tr, prev_bbox = assigned_tracks[idx]
                signals = face_dict.get("_liveness_signals")
                patch_64 = patches[idx] if idx < len(patches) else None

                if not signals:
                    tr.status = "INCONCLUSIVE"
                    tr.verified_at = None
                    tr.passive_pass_streak = 0
                    tr.last_guidance = MODEL_UNAVAILABLE_GUIDANCE
                    tr.last_reason_codes = ["missing_signals"]
                else:
                    self._update_track_from_signals(
                        tr,
                        state=state,
                        prev_bbox=prev_bbox,
                        signals=signals,
                        patch_64=patch_64,
                        frame_id=frame_id,
                        duplicate_frame=duplicate_frame,
                        now=now,
                        mode_info=mode_info,
                        audit_events=audit_events,
                        session_id=session_id,
                        generation=generation,
                        camera_source=camera_source,
                    )

                tr.last_frame_id = frame_id
                clean_face = {k: v for k, v in face_dict.items() if not k.startswith("_")}
                challenge_view = None
                if tr.active_challenge is not None:
                    remaining = max(0, int(round(tr.active_challenge["expires_at"] - now)))
                    challenge_view = {
                        "challenge_id": tr.active_challenge["challenge_id"],
                        "action": tr.active_challenge["action"],
                        "prompt": tr.active_challenge["prompt"],
                        "status": tr.active_challenge["status"],
                        "remaining_seconds": remaining,
                    }
                pad_info = signals.get("passive_pad", {}) if signals else {}
                qual_info = signals.get("quality", {}) if signals else {}
                clean_face["liveness"] = {
                    "track_id": tr.track_id,
                    "status": tr.status,
                    "mode": mode,
                    "guidance": tr.last_guidance,
                    "needs_review": tr.status in {"SUSPECTED_SPOOF", "INCONCLUSIVE", "EXPIRED", "CHALLENGE_REQUIRED"},
                    "quality": qual_info if signals else None,
                    "pose": signals.get("pose") if signals else None,
                    "passive_verdict": pad_info.get("verdict") if signals else "model_unavailable",
                    "neural_ready": pad_info.get("neural_ready", False) if signals else False,
                    "real_prob": pad_info.get("real_prob") if signals else None,
                    "spoof_prob": pad_info.get("spoof_prob") if signals else None,
                    "blink_count": tr.blink_count,
                    "reason_codes": list(tr.last_reason_codes),
                    "challenge": challenge_view,
                    "model_version": signals.get("model_version") if signals else LIVENESS_MODEL_VERSION,
                    "pad_model_version": pad_info.get("model_version", PAD_MODEL_VERSION) if signals else PAD_MODEL_VERSION,
                    "latency_ms": signals.get("latency_ms") if signals else None,
                }
                enriched.append(clean_face)

                # Build authoritative backend-only verification sets for this frame
                sid = clean_face.get("student_id")
                if clean_face.get("status") == "matched" and isinstance(sid, int):
                    if tr.status == "SUSPECTED_SPOOF":
                        spoof_ids.add(sid)
                    elif (
                        tr.status == "LIVE_VERIFIED"
                        and tr.verified_at is not None
                        and (now - tr.verified_at) <= LIVENESS_VERIFIED_TTL_SECONDS
                        and tr.student_id == sid
                        and not duplicate_frame
                        and bool(qual_info.get("passed", False))
                    ):
                        verified_ids.add(sid)

            proof = LivenessVerificationProof(
                session_id=session_id,
                generation=generation,
                frame_id=frame_id,
                camera_source=camera_source,
                mode=mode,
                verified_student_ids=frozenset(verified_ids),
                spoof_student_ids=frozenset(spoof_ids),
                issued_at=now,
            )
            return enriched, audit_events, proof

    def _mark_spoof(
        self,
        tr: FaceTrack,
        *,
        reasons: list[str],
        audit_events: list[dict[str, Any]],
        session_id: int,
        mode: str,
        camera_source: str,
    ) -> None:
        tr.status = "SUSPECTED_SPOOF"
        tr.verified_at = None
        tr.passive_pass_streak = 0
        tr.recent_real_probs.clear()
        if tr.active_challenge and tr.active_challenge.get("status") == "pending":
            tr.active_challenge["status"] = "failed"
            tr.active_challenge["used"] = True
        tr.last_guidance = SPOOF_GUIDANCE
        tr.last_reason_codes = reasons or ["passive_pad_alert"]
        if tr.audited_status != "SUSPECTED_SPOOF":
            tr.audited_status = "SUSPECTED_SPOOF"
            audit_events.append(
                {
                    "session_id": session_id,
                    "student_id": tr.student_id,
                    "event_type": "suspected_spoof",
                    "liveness_status": "SUSPECTED_SPOOF",
                    "mode": mode,
                    "camera_source": camera_source,
                    "reason_code": ",".join(tr.last_reason_codes[:3])[:120],
                }
            )

    def _update_track_from_signals(
        self,
        tr: FaceTrack,
        *,
        state: SessionLivenessState,
        prev_bbox: dict[str, int],
        signals: dict[str, Any],
        patch_64: np.ndarray | None,
        frame_id: int,
        duplicate_frame: bool,
        now: float,
        mode_info: dict[str, Any],
        audit_events: list[dict[str, Any]],
        session_id: int,
        generation: int,
        camera_source: str,
    ) -> None:
        tr.frames_seen += 1
        quality = signals.get("quality") or {}
        pose = signals.get("pose") or {}
        eyes = signals.get("eyes") or {}
        pad = signals.get("passive_pad") or {}
        reasons = list(pad.get("reason_codes") or [])
        pad_verdict = pad.get("verdict", "inconclusive")
        neural_ready = bool(pad.get("neural_ready", False))
        real_prob = pad.get("real_prob")

        # 1. Fail-closed if PAD model failed to load or crashed during inference
        if pad_verdict == "model_unavailable":
            tr.status = "INCONCLUSIVE"
            tr.verified_at = None
            tr.passive_pass_streak = 0
            tr.recent_real_probs.clear()
            tr.last_guidance = MODEL_UNAVAILABLE_GUIDANCE
            tr.last_reason_codes = reasons or ["pad_model_unavailable"]
            return

        # 2. Check existing LIVE_VERIFIED expiry TTL
        if tr.status == "LIVE_VERIFIED" and (
            tr.verified_at is None or (now - tr.verified_at) > LIVENESS_VERIFIED_TTL_SECONDS
        ):
            tr.status = "EXPIRED"
            tr.verified_at = None
            tr.passive_pass_streak = 0
            tr.recent_real_probs.clear()
            tr.last_guidance = "Kết quả Liveness đã hết hạn — vui lòng xác minh lại."
            tr.last_reason_codes = ["liveness_expired"]

        # 3. Anti-replay: identical JPEG bytes or frozen face patch across frames
        temporal_mad: float | None = None
        if duplicate_frame:
            tr.static_hits += 1
            if "duplicate_frame_replay" not in reasons:
                reasons.append("duplicate_frame_replay")
        elif patch_64 is not None and tr.prev_patch is not None and tr.prev_patch.shape == patch_64.shape:
            temporal_mad = float(np.mean(np.abs(patch_64.astype(np.float32) - tr.prev_patch.astype(np.float32))))
            if temporal_mad < 0.85:
                tr.static_hits += 1
                if "static_replay_frame" not in reasons:
                    reasons.append("static_replay_frame")
            else:
                tr.static_hits = 0
        if patch_64 is not None:
            tr.prev_patch = patch_64

        # 4. Temporal Eye-Openness & Blink sequence (adaptive per-track baseline -> glasses friendly)
        openness = eyes.get("openness")
        if isinstance(openness, (int, float)):
            val = float(openness)
            tr.eye_min = min(tr.eye_min, val)
            tr.eye_max = max(tr.eye_max, val)
            if tr.eye_baseline is None:
                tr.eye_baseline = val
            else:
                if val >= tr.eye_baseline * 0.85:
                    tr.eye_baseline = 0.85 * tr.eye_baseline + 0.15 * val
            dip_threshold = max(0.08, tr.eye_baseline * 0.74)
            if val < dip_threshold:
                tr.eye_closed_seen = True
            elif tr.eye_closed_seen and val >= tr.eye_baseline * 0.86:
                tr.blink_count += 1
                tr.eye_closed_seen = False

        # 5. Temporal Head Pose & internal nose-landmark ratios
        yaw = float(pose.get("yaw", 0.0))
        pitch = float(pose.get("pitch", 0.0))
        nose_rx = float(pose.get("nose_ratio_x", 0.0))
        nose_ry = float(pose.get("nose_ratio_y", 0.52))
        if not tr.pose_initialized:
            tr.yaw_min = tr.yaw_max = yaw
            tr.pitch_min = tr.pitch_max = pitch
            tr.nose_x_min = tr.nose_x_max = nose_rx
            tr.nose_y_min = tr.nose_y_max = nose_ry
            tr.pose_initialized = True
        else:
            tr.yaw_min = min(tr.yaw_min, yaw)
            tr.yaw_max = max(tr.yaw_max, yaw)
            tr.pitch_min = min(tr.pitch_min, pitch)
            tr.pitch_max = max(tr.pitch_max, pitch)
            tr.nose_x_min = min(tr.nose_x_min, nose_rx)
            tr.nose_x_max = max(tr.nose_x_max, nose_rx)
            tr.nose_y_min = min(tr.nose_y_min, nose_ry)
            tr.nose_y_max = max(tr.nose_y_max, nose_ry)

        # 6. Immediate spoof check (runs BEFORE active challenge so waving a photo cannot pass a challenge!)
        strong_instant_spoof = (
            neural_ready and isinstance(real_prob, (int, float)) and float(real_prob) < INSTANT_SPOOF_REAL_PROB
        )
        if tr.static_hits >= 2 or pad_verdict == "suspected_spoof":
            tr.spoof_hits += 1
            tr.passive_pass_streak = 0
            tr.verified_at = None
        elif pad_verdict == "pass":
            tr.spoof_hits = max(0, tr.spoof_hits - 1)

        if strong_instant_spoof or tr.spoof_hits >= 2 or tr.static_hits >= 2:
            self._mark_spoof(
                tr,
                reasons=reasons,
                audit_events=audit_events,
                session_id=session_id,
                mode=mode_info["mode"],
                camera_source=camera_source,
            )
            return

        # 7. Active Challenge-Response server verification (bound to fresh non-duplicate frames & same identity)
        ch = tr.active_challenge
        if ch is not None and ch["status"] == "pending" and not ch.get("used"):
            if now > ch["expires_at"]:
                ch["status"] = "expired"
                ch["used"] = True
                tr.status = "EXPIRED"
                tr.verified_at = None
                tr.last_guidance = "Hết thời gian xác minh chủ động. Có thể tạo lại thử thách hoặc xác minh trực tiếp."
                tr.last_reason_codes = ["challenge_expired"]
                audit_events.append(
                    {
                        "session_id": session_id,
                        "student_id": tr.student_id,
                        "event_type": "challenge_expired",
                        "liveness_status": "EXPIRED",
                        "mode": mode_info["mode"],
                        "camera_source": camera_source,
                        "reason_code": ch["action"],
                    }
                )
                return

            # Enforce identity consistency throughout the entire challenge
            if ch.get("student_id") is not None and tr.student_id is not None and tr.student_id != ch["student_id"]:
                ch["status"] = "failed"
                ch["used"] = True
                _reset_track(tr, status="UNVERIFIED", guidance="Danh tính thay đổi trong lúc xác minh.")
                return

            if frame_id > ch["issued_frame_id"] and not duplicate_frame:
                # Never allow a low-real-probability photo/screen to pass an active challenge by tilting/waving!
                pad_ok_for_challenge = (
                    pad_verdict != "suspected_spoof"
                    and (not neural_ready or (isinstance(real_prob, (int, float)) and float(real_prob) >= ACTIVE_CHALLENGE_MIN_REAL_PROB))
                )
                act = ch["action"]
                base_yaw = float(ch.get("baseline_yaw", 0.0))
                base_pitch = float(ch.get("baseline_pitch", 0.0))
                passed_action = pad_ok_for_challenge and (
                    (act == "blink" and tr.blink_count > ch["baseline_blinks"])
                    or (act == "turn_left" and yaw <= -12.0 and (yaw - base_yaw) <= -11.0)
                    or (act == "turn_right" and yaw >= 12.0 and (yaw - base_yaw) >= 11.0)
                    or (act == "nod" and ((pitch - base_pitch) >= 9.0 or (tr.pitch_max - tr.pitch_min) >= 12.0))
                )
                if passed_action:
                    ch["status"] = "passed"
                    ch["used"] = True
                    tr.status = "LIVE_VERIFIED"
                    tr.verified_at = now
                    tr.last_guidance = "Đã xác minh Liveness chủ động thành công."
                    tr.last_reason_codes = [f"challenge_passed:{act}"]
                    audit_events.append(
                        {
                            "session_id": session_id,
                            "student_id": tr.student_id,
                            "event_type": "challenge_passed",
                            "liveness_status": "LIVE_VERIFIED",
                            "mode": mode_info["mode"],
                            "camera_source": camera_source,
                            "reason_code": act,
                        }
                    )
                    return

            tr.status = "CHALLENGE_REQUIRED"
            tr.last_guidance = f"Yêu cầu xác minh: {ch['prompt']}."
            tr.last_reason_codes = [f"awaiting_{ch['action']}"]
            return

        # 8. Quality gate: degraded image -> actionable guidance, NEVER auto-pass and NEVER accuse of spoof!
        if not quality.get("passed", True):
            tr.passive_pass_streak = 0
            tr.last_guidance = quality.get("guidance") or "Khuôn mặt chưa đạt chất lượng."
            tr.last_reason_codes = [f"quality_{quality.get('code', 'unknown')}"]
            if tr.status != "LIVE_VERIFIED":
                tr.status = "INCONCLUSIVE" if tr.frames_seen >= 3 else "CHECKING"
            return

        # 9. Path A: Strong Neural MiniFASNet multi-frame consensus + non-rigid facial dynamics
        # NOTE: Hand-held photo tremor easily causes raw pixel temporal_mad >= 0.9, so raw MAD alone
        # is NEVER sufficient! We require neural MiniFASNet real_prob >= 0.70 on 3 consecutive frames
        # (mean >= 0.75) AND non-rigid facial landmark/eye dynamics (not pure planar bbox sliding).
        if neural_ready and pad_verdict == "pass" and isinstance(real_prob, (int, float)):
            tr.passive_pass_streak += 1
            tr.recent_real_probs.append(float(real_prob))
            if len(tr.recent_real_probs) > 5:
                tr.recent_real_probs = tr.recent_real_probs[-5:]
        else:
            tr.passive_pass_streak = 0

        bbox_shift = (
            abs(tr.bbox["x"] - prev_bbox.get("x", tr.bbox["x"]))
            + abs(tr.bbox["y"] - prev_bbox.get("y", tr.bbox["y"]))
            if prev_bbox.get("width", 0) > 0
            else 0
        )
        internal_landmark_span = max(tr.nose_x_max - tr.nose_x_min, tr.nose_y_max - tr.nose_y_min)
        eye_span = max(0.0, tr.eye_max - tr.eye_min) if tr.eye_max >= tr.eye_min else 0.0
        rigid_planar_only = bbox_shift >= 14 and internal_landmark_span < 0.008 and eye_span < 0.02

        has_natural_dynamics = (
            tr.blink_count >= 1
            or internal_landmark_span >= 0.012
            or eye_span >= 0.035
            or (temporal_mad is not None and temporal_mad >= 1.2 and not rigid_planar_only)
        )
        mean_real = (
            sum(tr.recent_real_probs[-STRICT_PASSIVE_STREAK_REQUIRED:]) / float(STRICT_PASSIVE_STREAK_REQUIRED)
            if len(tr.recent_real_probs) >= STRICT_PASSIVE_STREAK_REQUIRED
            else 0.0
        )

        if (
            neural_ready
            and tr.passive_pass_streak >= STRICT_PASSIVE_STREAK_REQUIRED
            and mean_real >= STRICT_PASSIVE_MEAN_REAL_PROB
            and has_natural_dynamics
        ):
            tr.status = "LIVE_VERIFIED"
            tr.verified_at = now
            tr.last_guidance = "Đã xác minh Liveness."
            tr.last_reason_codes = ["minifasnet_hybrid_verified"]
            if tr.audited_status != "LIVE_VERIFIED":
                tr.audited_status = "LIVE_VERIFIED"
                audit_events.append(
                    {
                        "session_id": session_id,
                        "student_id": tr.student_id,
                        "event_type": "liveness_verified",
                        "liveness_status": "LIVE_VERIFIED",
                        "mode": mode_info["mode"],
                        "camera_source": camera_source,
                        "reason_code": f"minifasnet_p{int(round(mean_real * 100))}",
                    }
                )
            return

        # Keep valid LIVE_VERIFIED alive while within TTL and MiniFASNet stays positive
        if (
            tr.status == "LIVE_VERIFIED"
            and tr.verified_at is not None
            and (now - tr.verified_at) <= LIVENESS_VERIFIED_TTL_SECONDS
            and pad_verdict == "pass"
        ):
            tr.last_guidance = "Đã xác minh Liveness."
            return

        # 10. Borderline neural score or insufficient passive evidence -> require Active Challenge (per-face!)
        needs_challenge = (
            pad_verdict == "inconclusive"
            or (tr.frames_seen >= 3 and (not neural_ready or tr.passive_pass_streak < STRICT_PASSIVE_STREAK_REQUIRED))
        )
        if needs_challenge:
            if (
                mode_info["active_enabled"]
                and tr.active_challenge is None
                and tr.student_id is not None
                and tr.frames_seen >= 2
            ):
                chosen_action = secrets.choice([item[0] for item in CHALLENGE_ACTIONS])
                tr.active_challenge = self._build_challenge_dict(
                    action=chosen_action,
                    session_id=session_id,
                    generation=generation,
                    camera_source=camera_source,
                    student_id=tr.student_id,
                    track=tr,
                    fallback_track_id=tr.track_id,
                    now=now,
                    current_yaw=yaw,
                    current_pitch=pitch,
                    issued_frame_id=frame_id,
                )
                tr.status = "CHALLENGE_REQUIRED"
                tr.last_guidance = f"Yêu cầu xác minh: {tr.active_challenge['prompt']}."
                tr.last_reason_codes = reasons or ["challenge_required"]
                audit_events.append(
                    {
                        "session_id": session_id,
                        "student_id": tr.student_id,
                        "event_type": "challenge_auto_issued",
                        "liveness_status": "CHALLENGE_REQUIRED",
                        "mode": mode_info["mode"],
                        "camera_source": camera_source,
                        "reason_code": chosen_action,
                    }
                )
                return

            tr.status = "CHALLENGE_REQUIRED" if mode_info["active_enabled"] else "INCONCLUSIVE"
            tr.last_guidance = (
                "Cần thực hiện thử thách xác minh người thật hoặc giảng viên xác minh trực tiếp."
                if mode_info["active_enabled"]
                else "Chưa đủ bằng chứng Liveness — cần giảng viên xác minh trực tiếp."
            )
            tr.last_reason_codes = reasons or ["insufficient_evidence"]
            return

        tr.status = "CHECKING"
        tr.last_guidance = "Đang xác minh Liveness..."
        tr.last_reason_codes = reasons


# Process-wide singleton bound to attendance runtime lifecycle
liveness_store = LivenessSessionStore()


def record_audit_events(db, events: list[dict[str, Any]], actor=None) -> None:
    if not events:
        return
    for item in events:
        db.add(
            LivenessAuditEvent(
                session_id=item.get("session_id"),
                student_id=item.get("student_id"),
                actor_id=getattr(actor, "account_id", None) if actor else None,
                actor_username=getattr(actor, "username", None) if actor else None,
                event_type=str(item.get("event_type") or "liveness_event")[:40],
                liveness_status=item.get("liveness_status"),
                mode=item.get("mode"),
                camera_source=item.get("camera_source"),
                reason_code=(str(item.get("reason_code"))[:120] if item.get("reason_code") else None),
            )
        )
