import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, WebSocket, WebSocketDisconnect

from ..config import remote_vision_settings
from ..database import SessionLocal
from ..errors import ApiError
from ..models import Account
from ..schemas.remote_vision import CreatePairingInput, DisconnectPairingInput, JoinPairingInput
from ..security import COOKIE_NAME, RosterManager
from ..services import remote_vision as service
from ..services.remote_vision_hub import (
    AUTH_TIMEOUT_SECONDS,
    MAX_WS_MESSAGE_BYTES,
    PeerConnection,
    RemoteVisionHub,
    is_origin_allowed,
)
from .management import Db, OptionalClassId


router = APIRouter(prefix="/remote-vision", tags=["remote-vision"])
ws_router = APIRouter(tags=["remote-vision-ws"])

CREDENTIAL_HEADER = "X-Remote-Vision-Credential"


def _client_key(request: Request) -> str:
    # Prefer socket peer address; fall back to X-Forwarded-For left-most entry behind Railway edge.
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _optional_session(request: Request):
    security = request.app.state.admin_security
    token = request.cookies.get(COOKIE_NAME)
    active = security.session(token)
    if not active:
        return None
    with SessionLocal() as db:
        account = db.get(Account, active.account_id)
        if (
            account
            and account.status == "active"
            and account.credentials_version == active.credentials_version
            and account.role == active.role
        ):
            return active
    return None


@router.get("/public-status")
def public_status():
    cfg = remote_vision_settings()
    return {"enabled": cfg["enabled"]}


@router.get("/config")
def feature_config(actor: RosterManager):
    cfg = remote_vision_settings()
    turn_configured, turn_provider = service.turn_provider_status(cfg)
    return {
        "enabled": cfg["enabled"],
        "turn_configured": turn_configured,
        "turn_provider": turn_provider,
        "pairing_ttl_seconds": cfg["pairing_ttl_seconds"],
        "reconnect_grace_seconds": cfg["reconnect_grace_seconds"],
    }


@router.post("/pairings", status_code=201)
async def create_pairing(body: CreatePairingInput, request: Request, db: Db, actor: RosterManager):
    request.app.state.admin_security.limit(f"rv_create:{actor.account_id}", 20)
    payload, revoked_ids = service.create_pairing(
        db,
        body.attendance_session_id,
        actor,
        replace_existing=body.replace_existing,
    )
    if revoked_ids:
        hub: RemoteVisionHub = request.app.state.remote_vision_hub
        await hub.revoke_many(revoked_ids, reason="replaced_by_new_pairing")
    return payload


@router.post("/pairings/join")
async def join_pairing(body: JoinPairingInput, request: Request, db: Db):
    sender_payload, receiver_notify = service.join_pairing(
        db,
        token=body.token,
        code=body.code,
        device_label=body.device_label,
        device_category=body.device_category,
        client_key=_client_key(request),
    )
    hub: RemoteVisionHub = request.app.state.remote_vision_hub
    await hub.notify_peer(
        sender_payload["pairing_id"],
        "receiver",
        {
            "type": "pairing.request",
            "pairing_id": sender_payload["pairing_id"],
            "payload": receiver_notify,
        },
    )
    return sender_payload


@router.post("/pairings/{pairing_id}/approve")
async def approve_pairing(pairing_id: str, request: Request, db: Db, actor: RosterManager):
    result = service.approve_pairing(db, pairing_id, actor)
    hub: RemoteVisionHub = request.app.state.remote_vision_hub
    await hub.notify_peer(
        pairing_id,
        "sender",
        {
            "type": "pairing.approved",
            "pairing_id": pairing_id,
            "payload": {
                "status": result["status"],
                "session_label": result["session_label"],
                "approved_at": result["approved_at"].isoformat() if result["approved_at"] else None,
            },
        },
    )
    return result


@router.post("/pairings/{pairing_id}/reject")
async def reject_pairing(pairing_id: str, request: Request, db: Db, actor: RosterManager):
    result = service.reject_pairing(db, pairing_id, actor)
    hub: RemoteVisionHub = request.app.state.remote_vision_hub
    await hub.revoke_pairing(pairing_id, event_type="pairing.rejected", reason="rejected_by_lecturer")
    return result


@router.post("/pairings/{pairing_id}/disconnect")
async def disconnect_pairing(
    pairing_id: str,
    request: Request,
    db: Db,
    body: DisconnectPairingInput | None = None,
    remote_credential: str | None = Header(default=None, alias=CREDENTIAL_HEADER),
):
    reason = body.reason if body else None
    hub: RemoteVisionHub = request.app.state.remote_vision_hub
    actor = _optional_session(request)
    if actor is not None and actor.role in {"admin", "teacher"}:
        result = service.disconnect_pairing_by_receiver(db, pairing_id, actor, reason=reason)
        await hub.revoke_pairing(pairing_id, event_type="connection.revoked", reason=reason or "disconnected_by_lecturer")
        return result
    if remote_credential:
        result = service.disconnect_pairing_by_sender(db, pairing_id, remote_credential, reason=reason)
        await hub.revoke_pairing(pairing_id, event_type="connection.disconnect", reason=reason or "stopped_by_sender")
        return result
    raise ApiError(401, "authentication_required", "Cần xác thực để ngắt kết nối camera từ xa.")


@router.get("/pairings/{pairing_id}")
def get_pairing_status(
    pairing_id: str,
    request: Request,
    db: Db,
    remote_credential: str | None = Header(default=None, alias=CREDENTIAL_HEADER),
):
    actor = _optional_session(request)
    if actor is not None and actor.role in {"admin", "teacher"}:
        return service.get_pairing_for_receiver(db, pairing_id, actor)
    if remote_credential:
        return service.get_pairing_for_sender(db, pairing_id, remote_credential)
    raise ApiError(401, "authentication_required", "Cần xác thực để xem trạng thái ghép nối.")


@router.get("/sessions/{session_id}/active")
def get_active_pairing(session_id: int, db: Db, actor: RosterManager):
    if session_id <= 0:
        raise ApiError(400, "invalid_session", "Mã buổi điểm danh không hợp lệ.")
    return {"pairing": service.get_active_pairing_for_session(db, session_id, actor)}


@router.get("/ice-config")
def get_ice_config(
    request: Request,
    db: Db,
    pairing_id: str | None = Query(default=None, max_length=64),
    remote_credential: str | None = Header(default=None, alias=CREDENTIAL_HEADER),
):
    if remote_credential:
        return service.get_ice_configuration(
            db,
            pairing_id=pairing_id,
            sender_credential=remote_credential,
        )
    actor = _optional_session(request)
    if actor is not None and actor.role in {"admin", "teacher"}:
        return service.get_ice_configuration(db, pairing_id=pairing_id, actor=actor)
    raise ApiError(401, "authentication_required", "Cần xác thực để lấy cấu hình ICE/TURN.")


@router.get("/audit")
def list_audit(
    db: Db,
    actor: RosterManager,
    attendance_session_id: OptionalClassId = None,
    limit: int = Query(default=50, ge=1, le=100),
):
    return {"items": service.list_audit_events(db, actor, attendance_session_id=attendance_session_id, limit=limit)}


def _ws_session_actor(websocket: WebSocket):
    security = websocket.app.state.admin_security
    token = websocket.cookies.get(COOKIE_NAME)
    active = security.session(token)
    if not active:
        return None
    with SessionLocal() as db:
        account = db.get(Account, active.account_id)
        if (
            account
            and account.status == "active"
            and account.credentials_version == active.credentials_version
            and account.role == active.role
        ):
            return active
    return None


@router.websocket("/ws")
@ws_router.websocket("/ws/remote-vision")
async def remote_vision_ws(websocket: WebSocket):
    cfg = remote_vision_settings()
    if not cfg["enabled"]:
        await websocket.close(code=4403, reason="Remote Vision disabled")
        return

    origin = websocket.headers.get("origin")
    host = websocket.headers.get("host")
    scheme = websocket.headers.get("x-forwarded-proto", websocket.url.scheme).split(",")[0].strip()
    if not is_origin_allowed(origin, host, scheme):
        await websocket.close(code=4403, reason="Origin denied")
        return

    # Rate limit new WebSocket handshakes
    ws_client = (
        websocket.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or (websocket.client.host if websocket.client else "unknown")
    )
    try:
        websocket.app.state.admin_security.limit(f"rv_ws:{ws_client}", 60)
    except ApiError:
        await websocket.close(code=4429, reason="Rate limited")
        return

    await websocket.accept()

    # First frame MUST be connection.auth (credentials never go in URL query string)
    try:
        raw_auth = await asyncio.wait_for(websocket.receive_text(), timeout=AUTH_TIMEOUT_SECONDS)
    except (asyncio.TimeoutError, WebSocketDisconnect):
        await RemoteVisionHub._safe_close(websocket, code=4401, reason="Authentication timeout")
        return

    if len(raw_auth.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
        await RemoteVisionHub._safe_close(websocket, code=4400, reason="Auth payload too large")
        return

    try:
        auth_msg = json.loads(raw_auth)
    except json.JSONDecodeError:
        await RemoteVisionHub._safe_close(websocket, code=4400, reason="Invalid auth JSON")
        return

    if not isinstance(auth_msg, dict) or auth_msg.get("type") != "connection.auth":
        await RemoteVisionHub._safe_close(websocket, code=4401, reason="First message must be connection.auth")
        return

    pairing_id = auth_msg.get("pairing_id")
    role = auth_msg.get("role")
    payload = auth_msg.get("payload") if isinstance(auth_msg.get("payload"), dict) else {}
    credential = payload.get("credential") or auth_msg.get("credential")
    if not isinstance(pairing_id, str) or not isinstance(role, str) or not isinstance(credential, str):
        await RemoteVisionHub._safe_close(websocket, code=4401, reason="Missing auth credentials")
        return

    actor = _ws_session_actor(websocket) if role == "receiver" else None
    try:
        with SessionLocal() as db:
            pairing, session_label = service.verify_ws_credential(
                db,
                pairing_id=pairing_id,
                role=role,
                credential=credential,
                actor=actor,
            )
            pairing_status = pairing.status
            attendance_session_id = pairing.attendance_session_id
            device_label = pairing.device_label
            device_category = pairing.device_category
            active_facing = pairing.active_camera_facing
    except ApiError as exc:
        await RemoteVisionHub._safe_send(websocket, {
            "type": "error",
            "pairing_id": pairing_id,
            "payload": {"code": exc.code, "message": str(exc.detail)},
        })
        await RemoteVisionHub._safe_close(websocket, code=4401, reason=exc.code)
        return

    # Reset server Liveness tracks whenever a Remote Camera sender connects/reconnects
    if role == "sender":
        from ..services.liveness import liveness_store
        liveness_store.reset_session(attendance_session_id)

    hub: RemoteVisionHub = websocket.app.state.remote_vision_hub
    peer = PeerConnection(
        websocket=websocket,
        pairing_id=pairing_id,
        role=role,
        connection_id=str(uuid.uuid4()),
    )
    await hub.register(peer)

    # Confirm authenticated connection
    await RemoteVisionHub._safe_send(websocket, {
        "type": "connection.auth",
        "pairing_id": pairing_id,
        "connection_id": peer.connection_id,
        "payload": {
            "ok": True,
            "role": role,
            "status": pairing_status,
            "session_label": session_label,
            "device_label": device_label if role == "receiver" else None,
            "device_category": device_category if role == "receiver" else None,
            "active_camera_facing": active_facing,
            "reconnect_grace_seconds": cfg["reconnect_grace_seconds"],
        },
    })

    # Inform paired peer that this side is online/ready on signaling
    other_role = "receiver" if role == "sender" else "sender"
    if await hub.get_peer(pairing_id, other_role) is not None:
        await hub.notify_peer(
            pairing_id,
            other_role,
            {
                "type": "peer.ready",
                "pairing_id": pairing_id,
                "from_role": role,
                "payload": {
                    "role": role,
                    "status": pairing_status,
                    "device_label": device_label if other_role == "receiver" else None,
                    "device_category": device_category if other_role == "receiver" else None,
                },
            },
        )

    try:
        while True:
            raw_text = await websocket.receive_text()
            await hub.route_message(peer, raw_text)
    except WebSocketDisconnect:
        pass
    finally:
        if role == "sender":
            from ..services.liveness import liveness_store
            liveness_store.reset_session(attendance_session_id)
        other = await hub.unregister(peer)
        # If the pairing is still active (not terminal), transition to reconnecting and notify peer
        with SessionLocal() as db:
            current = service.update_pairing_runtime_state(
                db,
                pairing_id,
                "reconnecting",
                actor_role=role,
                detail=f"{role} signaling socket closed",
            )
            still_reconnecting = current is not None and current.status == "reconnecting"
        if other is not None and still_reconnecting:
            await RemoteVisionHub._safe_send(other.websocket, {
                "type": "connection.state",
                "pairing_id": pairing_id,
                "from_role": role,
                "payload": {"state": "reconnecting", "reason": f"{role}_signaling_disconnected"},
            })
