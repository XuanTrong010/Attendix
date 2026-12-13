import base64
from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import re
from secrets import randbelow, token_urlsafe
from threading import Lock
from time import monotonic, time
import urllib.error
import urllib.request
import uuid

from sqlalchemy import and_, select

from ..config import remote_vision_settings
from ..database import begin_write
from ..errors import ApiError
from ..models import (
    AttendanceRun,
    AttendanceSession,
    Class,
    RemoteVisionAuditEvent,
    RemoteVisionPairing,
)
from ..security import validate_actor
from .attendance import allowed_classes, as_utc, get_session, utc_now


PAIRING_STATES = frozenset({
    "pending",
    "requested",
    "approved",
    "connecting",
    "connected",
    "reconnecting",
    "disconnected",
    "rejected",
    "expired",
    "revoked",
    "failed",
})

ACTIVE_DEVICE_STATES = frozenset({"approved", "connecting", "connected", "reconnecting"})
SIGNALING_ALLOWED_STATES = frozenset({"requested", "approved", "connecting", "connected", "reconnecting"})
MEDIA_ALLOWED_STATES = frozenset({"approved", "connecting", "connected", "reconnecting"})
TERMINAL_STATES = frozenset({"disconnected", "rejected", "expired", "revoked", "failed"})

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"requested", "expired", "rejected", "revoked"}),
    "requested": frozenset({"approved", "rejected", "expired", "revoked"}),
    "approved": frozenset({"connecting", "connected", "disconnected", "revoked", "failed", "expired"}),
    "connecting": frozenset({"connected", "reconnecting", "disconnected", "revoked", "failed"}),
    "connected": frozenset({"reconnecting", "disconnected", "revoked", "failed"}),
    "reconnecting": frozenset({"connecting", "connected", "disconnected", "revoked", "failed"}),
    "disconnected": frozenset(),
    "rejected": frozenset(),
    "expired": frozenset(),
    "revoked": frozenset(),
    "failed": frozenset(),
}

ICE_URL_RE = re.compile(
    r"^(?:stuns?|turns?):(?:\[[0-9a-fA-F:]+\]|[A-Za-z0-9.-]+)(?::[0-9]{1,5})?(?:\?transport=(?:udp|tcp))?$"
)
CF_TURN_KEY_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
CLOUDFLARE_TURN_API_TEMPLATE = (
    "https://rtc.live.cloudflare.com/v1/turn/keys/{key_id}/credentials/generate-ice-servers"
)
CLOUDFLARE_TURN_TIMEOUT_SECONDS = 6.0

CREDENTIAL_TTL_HOURS = 4
MAX_JOIN_FAILURES_BEFORE_LOCKOUT = 5
JOIN_LOCKOUT_SECONDS = 120
JOIN_FAILURE_WINDOW_SECONDS = 300


def hash_qr_token(token: str) -> bytes:
    return hashlib.sha256(b"attendix-rv-qr-v2:" + token.encode("utf-8")).digest()


def hash_short_code(code: str) -> bytes:
    return hashlib.sha256(b"attendix-rv-code-v2:" + code.encode("utf-8")).digest()


def hash_credential(credential: str, role: str) -> bytes:
    prefix = f"attendix-rv-cred-{role}-v2:".encode("ascii")
    return hashlib.sha256(prefix + credential.encode("utf-8")).digest()


def verify_hash(candidate: str, expected_digest: bytes | None, hasher) -> bool:
    if not candidate or not expected_digest:
        return False
    return hmac.compare_digest(hasher(candidate), expected_digest)


def generate_qr_token() -> str:
    # 32 random bytes = 256 bits of CSPRNG entropy (well above 128-bit requirement)
    return token_urlsafe(32)


def generate_short_code() -> str:
    return f"{randbelow(1_000_000):06d}"


def generate_connection_credential() -> str:
    return token_urlsafe(32)


def validate_state_transition(current: str, target: str) -> None:
    if current == target:
        return
    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ApiError(
            409,
            "invalid_pairing_transition",
            f"Không thể chuyển trạng thái ghép nối từ '{current}' sang '{target}'.",
        )


def ensure_enabled() -> dict:
    cfg = remote_vision_settings()
    if not cfg["enabled"]:
        raise ApiError(
            503,
            "remote_vision_disabled",
            "Tính năng Camera từ xa (Remote Vision) hiện đang tạm tắt trên hệ thống.",
        )
    return cfg


class JoinRateGuard:
    """Thread-safe rate limiter & temporary lockout for public pairing join endpoint."""

    def __init__(self):
        self._lock = Lock()
        self._requests: dict[str, deque[float]] = {}
        self._failures: dict[str, deque[float]] = {}
        self._lockouts: dict[str, float] = {}

    def reset(self):
        with self._lock:
            self._requests.clear()
            self._failures.clear()
            self._lockouts.clear()

    def check_allowed(self, client_key: str) -> None:
        now = monotonic()
        with self._lock:
            locked_until = self._lockouts.get(client_key, 0.0)
            if locked_until > now:
                retry_after = max(1, int(locked_until - now))
                err = ApiError(
                    429,
                    "pairing_locked_out",
                    f"Nhập sai quá nhiều lần. Vui lòng thử lại sau {retry_after} giây.",
                )
                err.headers = {"Retry-After": str(retry_after)}
                raise err

            # Prune buckets if map grows large
            if len(self._requests) >= 2048 and client_key not in self._requests:
                self._requests = {
                    k: dq for k, dq in self._requests.items() if dq and dq[-1] > now - 60
                }
            # Global limit: 60 / min
            global_bucket = self._requests.setdefault("__global__", deque())
            while global_bucket and global_bucket[0] <= now - 60:
                global_bucket.popleft()
            if len(global_bucket) >= 60:
                err = ApiError(429, "rate_limited", "Hệ thống đang bận. Vui lòng thử lại sau.")
                err.headers = {"Retry-After": "15"}
                raise err

            # Per-client limit: 15 / min
            bucket = self._requests.setdefault(client_key, deque())
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= 15:
                retry_after = max(1, int(60 - (now - bucket[0])))
                err = ApiError(429, "rate_limited", "Quá nhiều yêu cầu ghép nối. Hãy thử lại sau.")
                err.headers = {"Retry-After": str(retry_after)}
                raise err

            global_bucket.append(now)
            bucket.append(now)

    def record_failure(self, client_key: str) -> bool:
        """Record a failed redemption attempt; returns True if lockout was triggered."""
        now = monotonic()
        with self._lock:
            if len(self._failures) >= 2048 and client_key not in self._failures:
                self._failures = {
                    k: dq for k, dq in self._failures.items()
                    if dq and dq[-1] > now - JOIN_FAILURE_WINDOW_SECONDS
                }
            fails = self._failures.setdefault(client_key, deque())
            while fails and fails[0] <= now - JOIN_FAILURE_WINDOW_SECONDS:
                fails.popleft()
            fails.append(now)
            if len(fails) >= MAX_JOIN_FAILURES_BEFORE_LOCKOUT:
                self._lockouts[client_key] = now + JOIN_LOCKOUT_SECONDS
                fails.clear()
                return True
            return False

    def record_success(self, client_key: str) -> None:
        with self._lock:
            self._failures.pop(client_key, None)
            self._lockouts.pop(client_key, None)


join_guard = JoinRateGuard()


def record_audit_event(
    db,
    event_type: str,
    *,
    pairing_id: str | None = None,
    attendance_session_id: int | None = None,
    actor_account_id: int | None = None,
    actor_role: str | None = None,
    detail: str | None = None,
) -> None:
    safe_detail = detail[:250] if detail else None
    db.add(
        RemoteVisionAuditEvent(
            pairing_id=pairing_id,
            attendance_session_id=attendance_session_id,
            actor_account_id=actor_account_id,
            actor_role=actor_role,
            event_type=event_type,
            detail=safe_detail,
        )
    )


def _session_label(session: AttendanceSession) -> str:
    try:
        class_code = session.class_subject.classroom.class_code
        subject_name = session.class_subject.subject.name
        return f"{class_code} · {subject_name}"
    except Exception:
        return f"Buổi điểm danh #{session.id}"


def _require_open_attendance_session(db, session_id: int) -> tuple[AttendanceSession, AttendanceRun]:
    session = db.get(AttendanceSession, session_id)
    run = db.get(AttendanceRun, session_id)
    if session is None or run is None:
        raise ApiError(404, "attendance_not_found", "Không tìm thấy buổi điểm danh.")
    if session.status != "open" or run.state not in {"ready", "running", "paused"}:
        raise ApiError(409, "session_not_active", "Buổi điểm danh đã kết thúc hoặc chưa mở.")
    return session, run


def expire_stale_pairings(db, now: datetime | None = None) -> list[str]:
    """Mark expired pending/requested pairings and expired credentials."""
    now = now or utc_now()
    expired_ids: list[str] = []
    stale_pending = db.scalars(
        select(RemoteVisionPairing).where(
            RemoteVisionPairing.status.in_(("pending", "requested")),
            RemoteVisionPairing.expires_at <= now,
        )
    ).all()
    for row in stale_pending:
        row.status = "expired"
        row.short_code_hash = None
        row.sender_cred_hash = None
        expired_ids.append(row.id)
        record_audit_event(
            db,
            "pairing_expired",
            pairing_id=row.id,
            attendance_session_id=row.attendance_session_id,
            actor_role="system",
            detail="Pairing token expired before approval",
        )

    stale_creds = db.scalars(
        select(RemoteVisionPairing).where(
            RemoteVisionPairing.status.in_(tuple(ACTIVE_DEVICE_STATES)),
            RemoteVisionPairing.cred_expires_at.is_not(None),
            RemoteVisionPairing.cred_expires_at <= now,
        )
    ).all()
    for row in stale_creds:
        row.status = "expired"
        row.sender_cred_hash = None
        row.receiver_cred_hash = None
        expired_ids.append(row.id)
        record_audit_event(
            db,
            "pairing_expired",
            pairing_id=row.id,
            attendance_session_id=row.attendance_session_id,
            actor_role="system",
            detail="Connection credential expired",
        )
    return expired_ids


def serialize_pairing_for_receiver(pairing: RemoteVisionPairing, *, session_label: str = "") -> dict:
    return {
        "pairing_id": pairing.id,
        "attendance_session_id": pairing.attendance_session_id,
        "session_label": session_label,
        "status": pairing.status,
        "device_label": pairing.device_label,
        "device_category": pairing.device_category,
        "active_camera_facing": pairing.active_camera_facing,
        "created_at": as_utc(pairing.created_at),
        "expires_at": as_utc(pairing.expires_at),
        "requested_at": as_utc(pairing.requested_at),
        "approved_at": as_utc(pairing.approved_at),
        "connected_at": as_utc(pairing.connected_at),
        "last_heartbeat_at": as_utc(pairing.last_heartbeat_at),
        "revoked_at": as_utc(pairing.revoked_at),
    }


def serialize_pairing_for_sender(pairing: RemoteVisionPairing, *, session_label: str = "") -> dict:
    # Minimal info only — never expose student roster, owner account, or internal metadata.
    return {
        "pairing_id": pairing.id,
        "status": pairing.status,
        "session_label": session_label,
        "expires_at": as_utc(pairing.expires_at),
        "approved_at": as_utc(pairing.approved_at),
        "active_camera_facing": pairing.active_camera_facing,
    }


def _check_pairing_owner_or_admin(db, pairing: RemoteVisionPairing, actor) -> AttendanceSession:
    validate_actor(db, actor, ("admin", "teacher"))
    session = get_session(db, pairing.attendance_session_id, actor)
    if actor.role != "admin" and pairing.owner_account_id != actor.account_id:
        record_audit_event(
            db,
            "unauthorized_attempt",
            pairing_id=pairing.id,
            attendance_session_id=pairing.attendance_session_id,
            actor_account_id=actor.account_id,
            actor_role=actor.role,
            detail="Non-owner attempted to manage pairing",
        )
        db.commit()
        raise ApiError(403, "pairing_forbidden", "Bạn không có quyền điều khiển phiên ghép nối này.")
    return session


def create_pairing(db, attendance_session_id: int, actor, *, replace_existing: bool = False) -> tuple[dict, list[str]]:
    cfg = ensure_enabled()
    revoked_ids: list[str] = []
    begin_write(db)
    validate_actor(db, actor, ("admin", "teacher"))
    session = get_session(db, attendance_session_id, actor)
    _require_open_attendance_session(db, attendance_session_id)
    now = utc_now()
    expire_stale_pairings(db, now)

    active_devices = db.scalars(
        select(RemoteVisionPairing).where(
            RemoteVisionPairing.attendance_session_id == attendance_session_id,
            RemoteVisionPairing.status.in_(tuple(ACTIVE_DEVICE_STATES)),
        )
    ).all()
    if active_devices and not replace_existing:
        raise ApiError(
            409,
            "active_device_exists",
            "Phiên này đang có camera từ xa hoạt động. Hãy ngắt thiết bị hiện tại hoặc xác nhận thay thế thiết bị.",
        )

    # Revoke active devices (if explicitly replacing) and supersede any older pending/requested pairings.
    to_revoke = list(active_devices) if replace_existing else []
    pending_old = db.scalars(
        select(RemoteVisionPairing).where(
            RemoteVisionPairing.attendance_session_id == attendance_session_id,
            RemoteVisionPairing.status.in_(("pending", "requested")),
        )
    ).all()
    to_revoke.extend(pending_old)
    for old in to_revoke:
        old.status = "revoked"
        old.revoked_at = now
        old.short_code_hash = None
        old.sender_cred_hash = None
        old.receiver_cred_hash = None
        revoked_ids.append(old.id)
        record_audit_event(
            db,
            "device_revoked",
            pairing_id=old.id,
            attendance_session_id=attendance_session_id,
            actor_account_id=actor.account_id,
            actor_role=actor.role,
            detail="Superseded by new pairing request",
        )

    # Generate unique 6-digit code among active pending pairings
    short_code = None
    short_code_hash = None
    for _ in range(20):
        candidate = generate_short_code()
        candidate_hash = hash_short_code(candidate)
        collision = db.scalar(
            select(RemoteVisionPairing.id).where(
                RemoteVisionPairing.short_code_hash == candidate_hash,
                RemoteVisionPairing.status == "pending",
            )
        )
        if collision is None:
            short_code = candidate
            short_code_hash = candidate_hash
            break
    if short_code is None:
        raise ApiError(503, "pairing_code_exhausted", "Không thể tạo mã kết nối lúc này. Hãy thử lại.")

    pairing_id = str(uuid.uuid4())
    qr_token = generate_qr_token()
    receiver_credential = generate_connection_credential()
    ttl = cfg["pairing_ttl_seconds"]
    expires_at = now + timedelta(seconds=ttl)

    pairing = RemoteVisionPairing(
        id=pairing_id,
        attendance_session_id=attendance_session_id,
        owner_account_id=actor.account_id,
        token_hash=hash_qr_token(qr_token),
        short_code_hash=short_code_hash,
        status="pending",
        receiver_cred_hash=hash_credential(receiver_credential, "receiver"),
        cred_expires_at=now + timedelta(hours=CREDENTIAL_TTL_HOURS),
        expires_at=expires_at,
    )
    db.add(pairing)
    record_audit_event(
        db,
        "pairing_created",
        pairing_id=pairing_id,
        attendance_session_id=attendance_session_id,
        actor_account_id=actor.account_id,
        actor_role=actor.role,
        detail=f"ttl={ttl}s replace_existing={replace_existing}",
    )
    db.commit()
    db.refresh(pairing)

    payload = serialize_pairing_for_receiver(pairing, session_label=_session_label(session)) | {
        "qr_token": qr_token,
        "pairing_code": short_code,
        "receiver_credential": receiver_credential,
        "ttl_seconds": ttl,
    }
    return payload, revoked_ids


def join_pairing(
    db,
    *,
    token: str | None,
    code: str | None,
    device_label: str | None,
    device_category: str,
    client_key: str,
) -> tuple[dict, dict]:
    ensure_enabled()
    try:
        join_guard.check_allowed(client_key)
    except ApiError as exc:
        begin_write(db)
        record_audit_event(
            db,
            "rate_limited",
            actor_role="sender",
            detail=f"Join rate limit or lockout ({exc.code})",
        )
        db.commit()
        raise

    begin_write(db)
    now = utc_now()
    expire_stale_pairings(db, now)

    pairing = None
    if token:
        pairing = db.scalar(
            select(RemoteVisionPairing).where(RemoteVisionPairing.token_hash == hash_qr_token(token))
        )
    elif code:
        pairing = db.scalar(
            select(RemoteVisionPairing).where(
                RemoteVisionPairing.short_code_hash == hash_short_code(code),
                RemoteVisionPairing.status == "pending",
            )
        )

    if pairing is None:
        locked = join_guard.record_failure(client_key)
        record_audit_event(
            db,
            "rate_limited" if locked else "unauthorized_attempt",
            actor_role="sender",
            detail="Invalid QR token or manual pairing code",
        )
        db.commit()
        if locked:
            err = ApiError(
                429,
                "pairing_locked_out",
                f"Nhập sai quá nhiều lần. Vui lòng thử lại sau {JOIN_LOCKOUT_SECONDS} giây.",
            )
            err.headers = {"Retry-After": str(JOIN_LOCKOUT_SECONDS)}
            raise err
        raise ApiError(
            404,
            "pairing_code_invalid",
            "Mã kết nối không đúng hoặc đã hết hạn.",
        )

    if pairing.status == "expired" or (pairing.status == "pending" and pairing.expires_at <= now):
        pairing.status = "expired"
        pairing.short_code_hash = None
        record_audit_event(
            db,
            "pairing_expired",
            pairing_id=pairing.id,
            attendance_session_id=pairing.attendance_session_id,
            actor_role="sender",
            detail="Attempted join with expired pairing",
        )
        db.commit()
        raise ApiError(410, "pairing_expired", "Mã ghép nối đã hết hạn. Hãy yêu cầu giảng viên tạo mã mới.")

    if pairing.token_consumed_at is not None or pairing.status != "pending":
        join_guard.record_failure(client_key)
        record_audit_event(
            db,
            "unauthorized_attempt",
            pairing_id=pairing.id,
            attendance_session_id=pairing.attendance_session_id,
            actor_role="sender",
            detail=f"Replay or reuse attempt on status={pairing.status}",
        )
        db.commit()
        raise ApiError(
            409,
            "pairing_token_used",
            "Mã ghép nối này đã được sử dụng hoặc đã bị hủy. Hãy yêu cầu mã mới.",
        )

    # Check attendance session still open
    try:
        session, _ = _require_open_attendance_session(db, pairing.attendance_session_id)
    except ApiError:
        pairing.status = "expired"
        pairing.short_code_hash = None
        db.commit()
        raise ApiError(409, "session_ended", "Buổi điểm danh đã kết thúc.")

    # Atomic consumption of one-time QR token and 6-digit code
    validate_state_transition(pairing.status, "requested")
    sender_credential = generate_connection_credential()
    pairing.status = "requested"
    pairing.token_consumed_at = now
    pairing.short_code_hash = None
    pairing.requested_at = now
    pairing.device_label = device_label or "Thiết bị camera"
    pairing.device_category = device_category or "unknown"
    pairing.sender_cred_hash = hash_credential(sender_credential, "sender")
    pairing.cred_expires_at = now + timedelta(hours=CREDENTIAL_TTL_HOURS)
    # Give lecturer up to remaining TTL (at least 120s) to approve
    pairing.expires_at = max(pairing.expires_at, now + timedelta(seconds=120))

    record_audit_event(
        db,
        "pairing_requested",
        pairing_id=pairing.id,
        attendance_session_id=pairing.attendance_session_id,
        actor_role="sender",
        detail=f"category={pairing.device_category}",
    )
    db.commit()
    db.refresh(pairing)
    join_guard.record_success(client_key)

    label = _session_label(session)
    sender_payload = serialize_pairing_for_sender(pairing, session_label=label) | {
        "sender_credential": sender_credential,
    }
    receiver_notify = serialize_pairing_for_receiver(pairing, session_label=label)
    return sender_payload, receiver_notify


def approve_pairing(db, pairing_id: str, actor) -> dict:
    ensure_enabled()
    begin_write(db)
    now = utc_now()
    expire_stale_pairings(db, now)

    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is None:
        raise ApiError(404, "pairing_not_found", "Không tìm thấy yêu cầu ghép nối.")
    session = _check_pairing_owner_or_admin(db, pairing, actor)
    _require_open_attendance_session(db, pairing.attendance_session_id)

    if pairing.status == "expired" or pairing.expires_at <= now:
        pairing.status = "expired"
        pairing.sender_cred_hash = None
        db.commit()
        raise ApiError(410, "pairing_expired", "Yêu cầu ghép nối đã hết hạn.")

    if pairing.status != "requested":
        raise ApiError(
            409,
            "invalid_pairing_state",
            "Chỉ có thể phê duyệt thiết bị đang ở trạng thái chờ phê duyệt.",
        )

    other_active = db.scalar(
        select(RemoteVisionPairing.id).where(
            RemoteVisionPairing.attendance_session_id == pairing.attendance_session_id,
            RemoteVisionPairing.id != pairing.id,
            RemoteVisionPairing.status.in_(tuple(ACTIVE_DEVICE_STATES)),
        )
    )
    if other_active is not None:
        raise ApiError(
            409,
            "active_device_exists",
            "Mỗi phiên điểm danh chỉ hỗ trợ một camera từ xa đang hoạt động.",
        )

    validate_state_transition(pairing.status, "approved")
    pairing.status = "approved"
    pairing.approved_at = now
    pairing.cred_expires_at = now + timedelta(hours=CREDENTIAL_TTL_HOURS)
    record_audit_event(
        db,
        "device_approved",
        pairing_id=pairing.id,
        attendance_session_id=pairing.attendance_session_id,
        actor_account_id=actor.account_id,
        actor_role=actor.role,
        detail=f"category={pairing.device_category}",
    )
    db.commit()
    db.refresh(pairing)
    return serialize_pairing_for_receiver(pairing, session_label=_session_label(session))


def reject_pairing(db, pairing_id: str, actor) -> dict:
    ensure_enabled()
    begin_write(db)
    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is None:
        raise ApiError(404, "pairing_not_found", "Không tìm thấy yêu cầu ghép nối.")
    session = _check_pairing_owner_or_admin(db, pairing, actor)

    if pairing.status in TERMINAL_STATES:
        return serialize_pairing_for_receiver(pairing, session_label=_session_label(session))

    if pairing.status not in {"pending", "requested"}:
        raise ApiError(409, "invalid_pairing_state", "Thiết bị đã được phê duyệt. Hãy dùng thao tác ngắt kết nối.")

    validate_state_transition(pairing.status, "rejected")
    pairing.status = "rejected"
    pairing.short_code_hash = None
    pairing.sender_cred_hash = None
    pairing.revoked_at = utc_now()
    record_audit_event(
        db,
        "device_rejected",
        pairing_id=pairing.id,
        attendance_session_id=pairing.attendance_session_id,
        actor_account_id=actor.account_id,
        actor_role=actor.role,
    )
    db.commit()
    db.refresh(pairing)
    return serialize_pairing_for_receiver(pairing, session_label=_session_label(session))


def disconnect_pairing_by_receiver(db, pairing_id: str, actor, reason: str | None = None) -> dict:
    begin_write(db)
    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is None:
        raise ApiError(404, "pairing_not_found", "Không tìm thấy phiên camera từ xa.")
    session = _check_pairing_owner_or_admin(db, pairing, actor)

    now = utc_now()
    if pairing.status not in TERMINAL_STATES:
        validate_state_transition(pairing.status, "revoked")
        pairing.status = "revoked"
        pairing.revoked_at = now
        pairing.short_code_hash = None
        pairing.sender_cred_hash = None
        pairing.receiver_cred_hash = None
        record_audit_event(
            db,
            "device_revoked",
            pairing_id=pairing.id,
            attendance_session_id=pairing.attendance_session_id,
            actor_account_id=actor.account_id,
            actor_role=actor.role,
            detail=reason or "Disconnected by lecturer",
        )
        db.commit()
        db.refresh(pairing)
    return serialize_pairing_for_receiver(pairing, session_label=_session_label(session))


def disconnect_pairing_by_sender(db, pairing_id: str, sender_credential: str, reason: str | None = None) -> dict:
    begin_write(db)
    pairing = _verify_sender_credential(db, pairing_id, sender_credential)
    session = db.get(AttendanceSession, pairing.attendance_session_id)
    now = utc_now()
    if pairing.status not in TERMINAL_STATES:
        validate_state_transition(pairing.status, "disconnected")
        pairing.status = "disconnected"
        pairing.revoked_at = now
        pairing.sender_cred_hash = None
        record_audit_event(
            db,
            "device_disconnected",
            pairing_id=pairing.id,
            attendance_session_id=pairing.attendance_session_id,
            actor_role="sender",
            detail=reason or "Stopped by camera sender",
        )
        db.commit()
        db.refresh(pairing)
    return serialize_pairing_for_sender(pairing, session_label=_session_label(session) if session else "")


def _verify_sender_credential(db, pairing_id: str, sender_credential: str) -> RemoteVisionPairing:
    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is None or not verify_hash(
        sender_credential, pairing.sender_cred_hash, lambda c: hash_credential(c, "sender")
    ):
        raise ApiError(401, "invalid_remote_credential", "Phiên kết nối camera không hợp lệ hoặc đã bị thu hồi.")
    now = utc_now()
    if pairing.cred_expires_at and pairing.cred_expires_at <= now:
        raise ApiError(401, "credential_expired", "Phiên kết nối camera đã hết hạn.")
    return pairing


def verify_ws_credential(
    db,
    *,
    pairing_id: str,
    role: str,
    credential: str,
    actor=None,
) -> tuple[RemoteVisionPairing, str]:
    """Authenticate a WebSocket peer and return (pairing, session_label)."""
    ensure_enabled()
    now = utc_now()
    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is None:
        raise ApiError(401, "invalid_remote_credential", "Phiên ghép nối không tồn tại.")

    if pairing.status in ("pending", "requested") and pairing.expires_at <= now:
        begin_write(db)
        pairing = db.get(RemoteVisionPairing, pairing_id)
        if pairing and pairing.status in ("pending", "requested"):
            pairing.status = "expired"
            pairing.short_code_hash = None
            pairing.sender_cred_hash = None
            db.commit()
        raise ApiError(401, "pairing_expired", "Mã ghép nối đã hết hạn.")

    if pairing.status in TERMINAL_STATES:
        raise ApiError(401, "pairing_revoked", "Kết nối camera đã bị thu hồi hoặc đã kết thúc.")

    if pairing.cred_expires_at and pairing.cred_expires_at <= now:
        raise ApiError(401, "credential_expired", "Chứng chỉ kết nối đã hết hạn.")

    session, _ = _require_open_attendance_session(db, pairing.attendance_session_id)

    if role == "receiver":
        if actor is None:
            raise ApiError(401, "authentication_required", "Cần đăng nhập giảng viên để nhận camera từ xa.")
        _check_pairing_owner_or_admin(db, pairing, actor)
        if not verify_hash(
            credential, pairing.receiver_cred_hash, lambda c: hash_credential(c, "receiver")
        ):
            raise ApiError(401, "invalid_remote_credential", "Chứng chỉ kết nối không hợp lệ.")
    elif role == "sender":
        if pairing.status not in SIGNALING_ALLOWED_STATES:
            raise ApiError(403, "pairing_not_ready", "Thiết bị chưa được phép kết nối.")
        if not verify_hash(
            credential, pairing.sender_cred_hash, lambda c: hash_credential(c, "sender")
        ):
            raise ApiError(401, "invalid_remote_credential", "Chứng chỉ thiết bị camera không hợp lệ hoặc đã bị thu hồi.")
    else:
        raise ApiError(400, "invalid_role", "Vai trò kết nối không hợp lệ.")

    return pairing, _session_label(session)


def update_pairing_runtime_state(
    db,
    pairing_id: str,
    target_state: str,
    *,
    camera_facing: str | None = None,
    detail: str | None = None,
    actor_role: str = "system",
) -> RemoteVisionPairing | None:
    begin_write(db)
    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is None or pairing.status in TERMINAL_STATES:
        db.rollback()
        return pairing

    now = utc_now()
    if camera_facing is not None:
        pairing.active_camera_facing = camera_facing[:24]

    if target_state != pairing.status:
        if target_state not in ALLOWED_TRANSITIONS.get(pairing.status, frozenset()):
            db.rollback()
            return pairing
        pairing.status = target_state
        if target_state == "connected" and pairing.connected_at is None:
            pairing.connected_at = now
        if target_state == "connected":
            record_audit_event(
                db,
                "connection_established",
                pairing_id=pairing.id,
                attendance_session_id=pairing.attendance_session_id,
                actor_role=actor_role,
                detail=detail,
            )
        elif target_state in {"reconnecting", "failed"}:
            record_audit_event(
                db,
                "connection_lost",
                pairing_id=pairing.id,
                attendance_session_id=pairing.attendance_session_id,
                actor_role=actor_role,
                detail=detail or f"state={target_state}",
            )
        elif target_state == "disconnected":
            pairing.revoked_at = now
            pairing.sender_cred_hash = None
            record_audit_event(
                db,
                "device_disconnected",
                pairing_id=pairing.id,
                attendance_session_id=pairing.attendance_session_id,
                actor_role=actor_role,
                detail=detail,
            )

    pairing.last_heartbeat_at = now
    db.commit()
    db.refresh(pairing)
    return pairing


def touch_heartbeat(db, pairing_id: str) -> None:
    begin_write(db)
    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is not None and pairing.status not in TERMINAL_STATES:
        pairing.last_heartbeat_at = utc_now()
        db.commit()
    else:
        db.rollback()


def get_pairing_for_receiver(db, pairing_id: str, actor) -> dict:
    begin_write(db)
    expire_stale_pairings(db)
    db.commit()
    pairing = db.get(RemoteVisionPairing, pairing_id)
    if pairing is None:
        raise ApiError(404, "pairing_not_found", "Không tìm thấy phiên ghép nối.")
    session = _check_pairing_owner_or_admin(db, pairing, actor)
    return serialize_pairing_for_receiver(pairing, session_label=_session_label(session))


def get_pairing_for_sender(db, pairing_id: str, sender_credential: str) -> dict:
    begin_write(db)
    expire_stale_pairings(db)
    db.commit()
    pairing = _verify_sender_credential(db, pairing_id, sender_credential)
    session = db.get(AttendanceSession, pairing.attendance_session_id)
    return serialize_pairing_for_sender(pairing, session_label=_session_label(session) if session else "")


def get_active_pairing_for_session(db, attendance_session_id: int, actor) -> dict | None:
    begin_write(db)
    expire_stale_pairings(db)
    db.commit()
    validate_actor(db, actor, ("admin", "teacher"))
    session = get_session(db, attendance_session_id, actor)
    pairing = db.scalar(
        select(RemoteVisionPairing)
        .where(
            RemoteVisionPairing.attendance_session_id == attendance_session_id,
            RemoteVisionPairing.status.in_(("pending", "requested", *ACTIVE_DEVICE_STATES)),
        )
        .order_by(RemoteVisionPairing.created_at.desc())
        .limit(1)
    )
    if pairing is None:
        return None
    if actor.role != "admin" and pairing.owner_account_id != actor.account_id:
        return None
    return serialize_pairing_for_receiver(pairing, session_label=_session_label(session))


def revoke_session_pairings(
    db,
    attendance_session_id: int,
    *,
    actor_account_id: int | None = None,
    actor_role: str = "system",
    reason: str = "session_ended",
) -> list[str]:
    """Revoke all non-terminal pairings for an attendance session inside caller's transaction."""
    now = utc_now()
    rows = db.scalars(
        select(RemoteVisionPairing).where(
            RemoteVisionPairing.attendance_session_id == attendance_session_id,
            RemoteVisionPairing.status.notin_(tuple(TERMINAL_STATES)),
        )
    ).all()
    revoked_ids: list[str] = []
    for row in rows:
        row.status = "revoked"
        row.revoked_at = now
        row.short_code_hash = None
        row.sender_cred_hash = None
        row.receiver_cred_hash = None
        revoked_ids.append(row.id)
        record_audit_event(
            db,
            "session_ended" if reason == "session_ended" else "device_revoked",
            pairing_id=row.id,
            attendance_session_id=attendance_session_id,
            actor_account_id=actor_account_id,
            actor_role=actor_role,
            detail=reason,
        )
    return revoked_ids


def validate_ice_urls(urls: tuple[str, ...] | list[str]) -> list[str]:
    valid: list[str] = []
    for raw in urls:
        if not isinstance(raw, str):
            continue
        cleaned = raw.strip()
        if cleaned and ICE_URL_RE.fullmatch(cleaned):
            valid.append(cleaned)
    return valid


def turn_provider_status(cfg: dict) -> tuple[bool, str]:
    """Determine active TURN provider without exposing secrets."""
    cf_key_id = (cfg.get("cf_turn_key_id") or "").strip()
    cf_api_token = (cfg.get("cf_turn_api_token") or "").strip()
    if cf_key_id and cf_api_token and CF_TURN_KEY_ID_RE.fullmatch(cf_key_id):
        return True, "cloudflare"
    if validate_ice_urls(cfg.get("turn_urls") or ()) and (cfg.get("turn_shared_secret") or "").strip():
        return True, "coturn"
    return False, "none"


def fetch_cloudflare_turn_ice_servers(
    key_id: str,
    api_token: str,
    *,
    ttl_seconds: int,
    custom_identifier: str = "",
) -> list[dict]:
    """Request ephemeral ICE/TURN credentials from Cloudflare Realtime TURN API (free tier supported)."""
    cleaned_key = key_id.strip()
    if not CF_TURN_KEY_ID_RE.fullmatch(cleaned_key):
        raise ValueError("Invalid Cloudflare TURN key identifier format.")
    url = CLOUDFLARE_TURN_API_TEMPLATE.format(key_id=cleaned_key)
    payload: dict = {"ttl": max(60, min(86400, int(ttl_seconds)))}
    if custom_identifier:
        payload["customIdentifier"] = re.sub(r"[^A-Za-z0-9._:-]", "_", custom_identifier)[:64]

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_token.strip()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Attendix-RemoteVision/2.6",
        },
    )
    with urllib.request.urlopen(req, timeout=CLOUDFLARE_TURN_TIMEOUT_SECONDS) as response:
        raw_body = response.read(32768).decode("utf-8", errors="replace")
    parsed = json.loads(raw_body)
    raw_servers = parsed.get("iceServers")
    if isinstance(raw_servers, dict):
        raw_servers = [raw_servers]
    if not isinstance(raw_servers, list):
        raise ValueError("Cloudflare TURN response missing iceServers list.")

    sanitized: list[dict] = []
    for entry in raw_servers:
        if not isinstance(entry, dict):
            continue
        raw_urls = entry.get("urls")
        if isinstance(raw_urls, str):
            raw_urls = [raw_urls]
        if not isinstance(raw_urls, list):
            continue
        valid_urls = validate_ice_urls(raw_urls)
        if not valid_urls:
            continue
        item: dict = {"urls": valid_urls}
        username = entry.get("username")
        credential = entry.get("credential")
        if isinstance(username, str) and username and isinstance(credential, str) and credential:
            item["username"] = username
            item["credential"] = credential
        sanitized.append(item)
    return sanitized


def build_ephemeral_turn_credentials(
    shared_secret: str,
    *,
    pairing_id: str,
    role: str,
    ttl_seconds: int,
    now_unix: int | None = None,
) -> tuple[str, str, int]:
    """Generate RFC 5766 / coturn time-limited HMAC-SHA1 ephemeral TURN credentials."""
    expires_at = (now_unix if now_unix is not None else int(time())) + ttl_seconds
    username = f"{expires_at}:{pairing_id[:16]}:{role}"
    digest = hmac.new(
        shared_secret.encode("utf-8"),
        username.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    credential = base64.b64encode(digest).decode("ascii")
    return username, credential, expires_at


def get_ice_configuration(
    db,
    *,
    pairing_id: str | None = None,
    actor=None,
    sender_credential: str | None = None,
) -> dict:
    cfg = ensure_enabled()
    role = "receiver"
    scope_id = "session"

    if sender_credential:
        if not pairing_id:
            raise ApiError(400, "pairing_required", "Thiếu mã phiên ghép nối.")
        pairing = _verify_sender_credential(db, pairing_id, sender_credential)
        if pairing.status not in MEDIA_ALLOWED_STATES:
            raise ApiError(403, "pairing_not_approved", "Thiết bị chưa được giảng viên phê duyệt.")
        _require_open_attendance_session(db, pairing.attendance_session_id)
        role = "sender"
        scope_id = pairing.id
    elif actor is not None:
        validate_actor(db, actor, ("admin", "teacher"))
        if pairing_id:
            pairing = db.get(RemoteVisionPairing, pairing_id)
            if pairing is None:
                raise ApiError(404, "pairing_not_found", "Không tìm thấy phiên ghép nối.")
            _check_pairing_owner_or_admin(db, pairing, actor)
            if pairing.status in TERMINAL_STATES:
                raise ApiError(409, "pairing_revoked", "Phiên ghép nối đã kết thúc.")
            scope_id = pairing.id
    else:
        raise ApiError(401, "authentication_required", "Cần xác thực để lấy cấu hình kết nối WebRTC.")

    ice_servers: list[dict] = []
    valid_stun = validate_ice_urls(cfg["stun_urls"])
    turn_configured, turn_provider = turn_provider_status(cfg)
    expires_unix = None

    if turn_provider == "cloudflare":
        try:
            cf_servers = fetch_cloudflare_turn_ice_servers(
                cfg["cf_turn_key_id"],
                cfg["cf_turn_api_token"],
                ttl_seconds=cfg["turn_ttl_seconds"],
                custom_identifier=f"attendix:{scope_id[:16]}:{role}",
            )
            has_cf_turn = any(
                "username" in srv and any(u.startswith(("turn:", "turns:")) for u in srv["urls"])
                for srv in cf_servers
            )
            if has_cf_turn:
                ice_servers.extend(cf_servers)
                if valid_stun and not any(
                    any(u.startswith(("stun:", "stuns:")) for u in srv["urls"]) for srv in cf_servers
                ):
                    ice_servers.insert(0, {"urls": valid_stun})
                expires_unix = int(time()) + cfg["turn_ttl_seconds"]
            else:
                turn_configured = False
                turn_provider = "cloudflare_fallback"
                if valid_stun:
                    ice_servers.append({"urls": valid_stun})
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            # Never leak Cloudflare API token or crash signaling; degrade cleanly to STUN.
            turn_configured = False
            turn_provider = "cloudflare_fallback"
            if valid_stun:
                ice_servers.append({"urls": valid_stun})
    else:
        if valid_stun:
            ice_servers.append({"urls": valid_stun})
        if turn_provider == "coturn":
            valid_turn = validate_ice_urls(cfg["turn_urls"])
            username, credential, expires_unix = build_ephemeral_turn_credentials(
                cfg["turn_shared_secret"],
                pairing_id=scope_id,
                role=role,
                ttl_seconds=cfg["turn_ttl_seconds"],
            )
            ice_servers.append({
                "urls": valid_turn,
                "username": username,
                "credential": credential,
            })

    return {
        "ice_servers": ice_servers,
        "turn_configured": turn_configured,
        "turn_provider": turn_provider,
        "ttl_seconds": cfg["turn_ttl_seconds"] if turn_configured else cfg["pairing_ttl_seconds"],
        "expires_unix": expires_unix,
    }


def list_audit_events(db, actor, attendance_session_id: int | None = None, limit: int = 50) -> list[dict]:
    validate_actor(db, actor, ("admin", "teacher"))
    safe_limit = max(1, min(100, limit))
    query = select(RemoteVisionAuditEvent).order_by(RemoteVisionAuditEvent.id.desc()).limit(safe_limit)
    if attendance_session_id is not None:
        get_session(db, attendance_session_id, actor)
        query = query.where(RemoteVisionAuditEvent.attendance_session_id == attendance_session_id)
    elif actor.role != "admin":
        allowed_session_ids = select(AttendanceSession.id).join(
            Class, Class.id == AttendanceSession.class_id
        ).where(allowed_classes(actor))
        query = query.where(RemoteVisionAuditEvent.attendance_session_id.in_(allowed_session_ids))
    rows = db.scalars(query).all()
    return [
        {
            "id": row.id,
            "pairing_id": row.pairing_id,
            "attendance_session_id": row.attendance_session_id,
            "actor_role": row.actor_role,
            "event_type": row.event_type,
            "detail": row.detail,
            "created_at": as_utc(row.created_at),
        }
        for row in rows
    ]
