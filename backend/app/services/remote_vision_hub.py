import asyncio
from collections import deque
from dataclasses import dataclass, field
import json
from time import monotonic
from typing import Any
from urllib.parse import urlparse

from fastapi import WebSocket

from ..config import remote_vision_settings
from ..database import SessionLocal
from ..models import RemoteVisionPairing
from . import remote_vision as rv_service


MAX_WS_MESSAGE_BYTES = 64 * 1024  # 64 KiB cap for SDP/ICE JSON
WS_RATE_WINDOW_SECONDS = 10.0
WS_MAX_MESSAGES_PER_WINDOW = 80
AUTH_TIMEOUT_SECONDS = 8.0

SENDER_ONLY_TYPES = frozenset({
    "webrtc.offer",
    "camera.switch.result",
    "stream.started",
    "stream.stopped",
})

RECEIVER_ONLY_TYPES = frozenset({
    "webrtc.answer",
    "camera.switch.request",
})

SHARED_SIGNAL_TYPES = frozenset({
    "peer.ready",
    "webrtc.ice-candidate",
    "webrtc.ice-restart",
    "connection.state",
    "connection.heartbeat",
    "connection.disconnect",
})

MEDIA_SIGNAL_TYPES = frozenset({
    "peer.ready",
    "webrtc.offer",
    "webrtc.answer",
    "webrtc.ice-candidate",
    "webrtc.ice-restart",
    "camera.switch.request",
    "camera.switch.result",
    "stream.started",
    "stream.stopped",
})

ALL_ALLOWED_CLIENT_TYPES = SENDER_ONLY_TYPES | RECEIVER_ONLY_TYPES | SHARED_SIGNAL_TYPES


@dataclass
class PeerConnection:
    websocket: WebSocket
    pairing_id: str
    role: str
    connection_id: str
    msg_times: deque[float] = field(default_factory=deque)
    seen_requests: deque[str] = field(default_factory=lambda: deque(maxlen=128))
    last_seen: float = field(default_factory=monotonic)


@dataclass
class PairingRoom:
    pairing_id: str
    sender: PeerConnection | None = None
    receiver: PeerConnection | None = None
    negotiation_generation: int = 0


def is_origin_allowed(origin: str | None, host: str | None, scheme: str) -> bool:
    """Validate WebSocket Origin header against same-origin and configured allowlist (anti-CSWSH)."""
    if not origin:
        # Non-browser tests or same-host clients without Origin are only allowed in non-production
        # if host is localhost/testserver; browser WebSockets always send Origin.
        if host and host.split(":", 1)[0].lower() in {"127.0.0.1", "localhost", "testserver"}:
            return True
        return False

    cfg = remote_vision_settings()
    allowed = set(cfg["allowed_origins"])
    if host:
        http_scheme = "https" if scheme in {"https", "wss"} else "http"
        allowed.add(f"{http_scheme}://{host}")
        allowed.add(f"https://{host}")
    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    normalized = f"{parsed.scheme}://{parsed.netloc}"
    return normalized in allowed


class RemoteVisionHub:
    """In-process point-to-point WebSocket signaling hub for single-worker Attendix deployments."""

    def __init__(self):
        self._lock = asyncio.Lock()
        self._rooms: dict[str, PairingRoom] = {}

    async def register(self, peer: PeerConnection) -> PeerConnection | None:
        replaced: PeerConnection | None = None
        async with self._lock:
            room = self._rooms.setdefault(peer.pairing_id, PairingRoom(pairing_id=peer.pairing_id))
            if peer.role == "sender":
                replaced = room.sender
                room.sender = peer
            else:
                replaced = room.receiver
                room.receiver = peer
        if replaced is not None and replaced is not peer:
            await self._safe_send(replaced.websocket, {
                "type": "connection.disconnect",
                "pairing_id": peer.pairing_id,
                "payload": {"reason": "replaced_by_new_connection"},
            })
            await self._safe_close(replaced.websocket, code=4009, reason="Replaced by newer connection")
        return replaced

    async def unregister(self, peer: PeerConnection) -> PeerConnection | None:
        other: PeerConnection | None = None
        async with self._lock:
            room = self._rooms.get(peer.pairing_id)
            if room is None:
                return None
            if peer.role == "sender" and room.sender is peer:
                room.sender = None
                other = room.receiver
            elif peer.role == "receiver" and room.receiver is peer:
                room.receiver = None
                other = room.sender
            if room.sender is None and room.receiver is None:
                self._rooms.pop(peer.pairing_id, None)
        return other

    async def get_peer(self, pairing_id: str, role: str) -> PeerConnection | None:
        async with self._lock:
            room = self._rooms.get(pairing_id)
            if room is None:
                return None
            return room.sender if role == "sender" else room.receiver

    async def notify_peer(self, pairing_id: str, target_role: str, message: dict[str, Any]) -> bool:
        peer = await self.get_peer(pairing_id, target_role)
        if peer is None:
            return False
        return await self._safe_send(peer.websocket, message)

    async def revoke_pairing(self, pairing_id: str, *, event_type: str = "connection.revoked", reason: str = "revoked") -> None:
        async with self._lock:
            room = self._rooms.pop(pairing_id, None)
        if room is None:
            return
        payload = {
            "type": event_type,
            "pairing_id": pairing_id,
            "payload": {"reason": reason},
        }
        for peer in (room.sender, room.receiver):
            if peer is not None:
                await self._safe_send(peer.websocket, payload)
                await self._safe_close(peer.websocket, code=4401, reason=reason[:120])

    async def revoke_many(self, pairing_ids: list[str], *, reason: str = "revoked") -> None:
        for pid in pairing_ids:
            await self.revoke_pairing(pid, reason=reason)

    async def close_all(self) -> None:
        async with self._lock:
            rooms = list(self._rooms.values())
            self._rooms.clear()
        for room in rooms:
            for peer in (room.sender, room.receiver):
                if peer is not None:
                    await self._safe_close(peer.websocket, code=1001, reason="Server shutting down")

    def check_rate_limit(self, peer: PeerConnection) -> bool:
        now = monotonic()
        while peer.msg_times and peer.msg_times[0] <= now - WS_RATE_WINDOW_SECONDS:
            peer.msg_times.popleft()
        if len(peer.msg_times) >= WS_MAX_MESSAGES_PER_WINDOW:
            return False
        peer.msg_times.append(now)
        peer.last_seen = now
        return True

    async def route_message(self, peer: PeerConnection, raw_text: str) -> None:
        if len(raw_text.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
            await self._send_error(peer.websocket, peer.pairing_id, "payload_too_large", "Thông điệp vượt quá kích thước cho phép.")
            return

        if not self.check_rate_limit(peer):
            await self._send_error(peer.websocket, peer.pairing_id, "rate_limited", "Gửi tín hiệu quá nhanh. Hãy thử lại sau.")
            return

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError:
            await self._send_error(peer.websocket, peer.pairing_id, "invalid_json", "Dữ liệu tín hiệu không hợp lệ.")
            return

        if not isinstance(data, dict):
            await self._send_error(peer.websocket, peer.pairing_id, "invalid_envelope", "Cấu trúc thông điệp không hợp lệ.")
            return

        msg_type = data.get("type")
        if not isinstance(msg_type, str) or msg_type not in ALL_ALLOWED_CLIENT_TYPES:
            await self._send_error(peer.websocket, peer.pairing_id, "unsupported_message_type", "Loại thông điệp không được hỗ trợ.")
            return

        # Enforce pairing_id binding — never trust cross-pairing routing
        msg_pairing = data.get("pairing_id")
        if msg_pairing is not None and msg_pairing != peer.pairing_id:
            await self._send_error(peer.websocket, peer.pairing_id, "pairing_mismatch", "Không được phép gửi tín hiệu sang phiên khác.")
            return

        # Enforce sender/receiver role separation
        if peer.role == "sender" and msg_type in RECEIVER_ONLY_TYPES:
            await self._send_error(peer.websocket, peer.pairing_id, "role_forbidden", "Thiết bị gửi không có quyền gửi lệnh này.")
            return
        if peer.role == "receiver" and msg_type in SENDER_ONLY_TYPES:
            await self._send_error(peer.websocket, peer.pairing_id, "role_forbidden", "Thiết bị điều khiển không có quyền gửi lệnh này.")
            return

        # Deduplicate by request_id if supplied
        request_id = data.get("request_id")
        if isinstance(request_id, str) and request_id:
            if request_id in peer.seen_requests:
                return
            peer.seen_requests.append(request_id)

        payload = data.get("payload")
        if payload is not None and not isinstance(payload, dict):
            await self._send_error(peer.websocket, peer.pairing_id, "invalid_payload", "Nội dung thông điệp phải là đối tượng JSON.")
            return
        payload = payload or {}

        generation = data.get("generation")
        if generation is not None and (not isinstance(generation, int) or isinstance(generation, bool) or generation < 0 or generation > 100_000):
            await self._send_error(peer.websocket, peer.pairing_id, "invalid_generation", "Số thế hệ thương lượng không hợp lệ.")
            return

        # Check authoritative DB state before routing
        with SessionLocal() as db:
            pairing = db.get(RemoteVisionPairing, peer.pairing_id)
            if pairing is None or pairing.status in rv_service.TERMINAL_STATES:
                await self._safe_send(peer.websocket, {
                    "type": "connection.revoked",
                    "pairing_id": peer.pairing_id,
                    "payload": {"reason": pairing.status if pairing else "not_found"},
                })
                await self._safe_close(peer.websocket, code=4401, reason="Pairing ended")
                return
            current_status = pairing.status

        if msg_type == "connection.heartbeat":
            with SessionLocal() as db:
                rv_service.touch_heartbeat(db, peer.pairing_id)
            await self._safe_send(peer.websocket, {
                "type": "connection.heartbeat",
                "pairing_id": peer.pairing_id,
                "connection_id": peer.connection_id,
                "payload": {"ack": True},
            })
            return

        # Gate WebRTC media signaling strictly behind backend-approved state
        if msg_type in MEDIA_SIGNAL_TYPES and current_status not in rv_service.MEDIA_ALLOWED_STATES:
            await self._send_error(
                peer.websocket,
                peer.pairing_id,
                "pairing_not_approved",
                "Thiết bị chưa được giảng viên phê duyệt để truyền video.",
            )
            return

        # Track negotiation generation to reject stale SDP/ICE
        if generation is not None and msg_type in {"webrtc.offer", "webrtc.answer", "webrtc.ice-candidate", "webrtc.ice-restart"}:
            async with self._lock:
                room = self._rooms.get(peer.pairing_id)
                if room is not None:
                    if msg_type in {"webrtc.offer", "webrtc.ice-restart"}:
                        if generation < room.negotiation_generation:
                            return  # ignore stale offer
                        room.negotiation_generation = generation
                    elif generation < room.negotiation_generation:
                        return  # ignore stale answer/candidate from older generation

        # Validate specific payloads lightly without logging raw SDP/ICE
        if msg_type in {"webrtc.offer", "webrtc.answer"}:
            sdp = payload.get("sdp")
            sdp_type = payload.get("type")
            expected_type = "offer" if msg_type == "webrtc.offer" else "answer"
            if not isinstance(sdp, str) or not sdp.strip() or sdp_type != expected_type:
                await self._send_error(peer.websocket, peer.pairing_id, "invalid_sdp", "SDP không hợp lệ.")
                return
        elif msg_type == "webrtc.ice-candidate":
            candidate = payload.get("candidate")
            if candidate is not None and not isinstance(candidate, dict):
                await self._send_error(peer.websocket, peer.pairing_id, "invalid_ice", "ICE candidate không hợp lệ.")
                return

        # Update authoritative state transitions triggered by valid signaling/media events
        if msg_type == "webrtc.offer" and current_status in {"approved", "reconnecting"}:
            with SessionLocal() as db:
                rv_service.update_pairing_runtime_state(db, peer.pairing_id, "connecting", actor_role=peer.role)
        elif msg_type == "stream.started":
            facing = payload.get("facing") if isinstance(payload.get("facing"), str) else None
            with SessionLocal() as db:
                rv_service.update_pairing_runtime_state(
                    db, peer.pairing_id, "connecting", camera_facing=facing, actor_role="sender"
                )
        elif msg_type == "camera.switch.result" and payload.get("ok"):
            facing = payload.get("facing") if isinstance(payload.get("facing"), str) else None
            if facing:
                with SessionLocal() as db:
                    rv_service.update_pairing_runtime_state(
                        db, peer.pairing_id, current_status, camera_facing=facing, actor_role="sender"
                    )
        elif msg_type == "connection.state":
            reported = payload.get("state")
            # Only Receiver confirms actual remote media playback -> 'connected'.
            if peer.role == "receiver" and reported == "connected" and current_status in {"approved", "connecting", "reconnecting"}:
                with SessionLocal() as db:
                    rv_service.update_pairing_runtime_state(
                        db, peer.pairing_id, "connected", actor_role="receiver", detail="Remote media track active"
                    )
            elif reported == "reconnecting" and current_status in {"connecting", "connected"}:
                with SessionLocal() as db:
                    rv_service.update_pairing_runtime_state(
                        db, peer.pairing_id, "reconnecting", actor_role=peer.role, detail="ICE reconnecting"
                    )
        elif msg_type == "stream.stopped":
            with SessionLocal() as db:
                rv_service.update_pairing_runtime_state(
                    db, peer.pairing_id, "reconnecting", actor_role="sender", detail="Sender paused/stopped stream"
                )
        elif msg_type == "connection.disconnect":
            reason = payload.get("reason") if isinstance(payload.get("reason"), str) else "peer_disconnected"
            with SessionLocal() as db:
                rv_service.update_pairing_runtime_state(
                    db, peer.pairing_id, "disconnected", actor_role=peer.role, detail=reason[:120]
                )
            await self.revoke_pairing(peer.pairing_id, event_type="connection.disconnect", reason=reason)
            return

        # Route strictly to the single paired peer
        target_role = "receiver" if peer.role == "sender" else "sender"
        forwarded = {
            "type": msg_type,
            "pairing_id": peer.pairing_id,
            "connection_id": peer.connection_id,
            "from_role": peer.role,
            "generation": generation,
            "request_id": request_id,
            "payload": payload,
        }
        await self.notify_peer(peer.pairing_id, target_role, forwarded)

    async def _send_error(self, websocket: WebSocket, pairing_id: str, code: str, message: str) -> None:
        await self._safe_send(websocket, {
            "type": "error",
            "pairing_id": pairing_id,
            "payload": {"code": code, "message": message},
        })

    @staticmethod
    async def _safe_send(websocket: WebSocket, message: dict[str, Any]) -> bool:
        try:
            await websocket.send_json(message)
            return True
        except Exception:
            return False

    @staticmethod
    async def _safe_close(websocket: WebSocket, code: int = 1000, reason: str = "") -> None:
        try:
            await websocket.close(code=code, reason=reason)
        except Exception:
            pass
