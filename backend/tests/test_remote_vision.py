import os
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


@pytest.fixture()
def rv_client(tmp_path, monkeypatch):
    db_path = tmp_path / "rv-test.sqlite3"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    monkeypatch.setenv("ADMIN_COOKIE_SECURE", "0")
    monkeypatch.setenv("REMOTE_VISION_ENABLED", "true")
    monkeypatch.setenv("REMOTE_VISION_PAIRING_TTL_SECONDS", "300")
    monkeypatch.setenv("REMOTE_VISION_STUN_URLS", "stun:stun.l.google.com:19302")
    monkeypatch.setenv("REMOTE_VISION_TURN_URLS", "turn:turn.example.test:3478?transport=udp,turns:turn.example.test:5349?transport=tcp")
    monkeypatch.setenv("REMOTE_VISION_TURN_SHARED_SECRET", "test-turn-hmac-secret-value-not-prod-0123456789")

    from backend.app import database as db_mod
    from backend.app.config import settings
    from backend.app.main import app
    from backend.app.security import hash_password
    from backend.app.services import remote_vision as rv_service
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL
    from sqlalchemy.orm import sessionmaker

    rv_service.join_guard.reset()

    # Point database engine to isolated tmp_path sqlite file
    test_engine = create_engine(URL.create("sqlite", database=str(db_path)), hide_parameters=True)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", sessionmaker(bind=test_engine))
    from backend.app import migrations
    migrations.migrate_academic_schema(test_engine, db_mod.Base.metadata)

    # Patch router/hub/storage SessionLocal & database_path references
    from dataclasses import replace
    from backend.app import main as main_mod
    from backend.app.routers import remote_vision as rv_router
    from backend.app.services import face_images as fi_service
    from backend.app.services import remote_vision_hub as rv_hub
    isolated_settings = replace(settings, database_path=db_path)
    monkeypatch.setattr(main_mod, "settings", isolated_settings)
    monkeypatch.setattr(fi_service, "settings", isolated_settings)
    monkeypatch.setattr(rv_router, "SessionLocal", db_mod.SessionLocal)
    monkeypatch.setattr(rv_hub, "SessionLocal", db_mod.SessionLocal)
    monkeypatch.setattr(fi_service, "SessionLocal", db_mod.SessionLocal)

    # Seed admin, two teachers, one student, two classes, subject, and an open attendance session
    from backend.app.models import Account, AttendanceRun, AttendanceSession, Class, ClassSubject, Cohort, Major, Student, Subject, TeacherClass

    with db_mod.SessionLocal() as db:
        admin = Account(
            username="rvadmin",
            login_key="rvadmin",
            role="admin",
            status="active",
            password_hash=hash_password("AdminTestPass!2026"),
            full_name="Quản trị Remote Vision",
        )
        t1 = Account(
            username="teacher1",
            login_key="teacher1",
            role="teacher",
            status="active",
            password_hash=hash_password("TeacherOnePass!2026"),
            full_name="Giảng viên 1",
        )
        t2 = Account(
            username="teacher2",
            login_key="teacher2",
            role="teacher",
            status="active",
            password_hash=hash_password("TeacherTwoPass!2026"),
            full_name="Giảng viên 2",
        )
        major = Major(code="CNTT", name="Công nghệ thông tin")
        cohort = Cohort(code="K24", name="Khóa 2024")
        subj = Subject(code="AI101", name="Thị giác máy tính")
        db.add_all([admin, t1, t2, major, cohort, subj])
        db.flush()

        cls1 = Class(class_code="RV24A", name="Lớp RV A", major_id=major.id, cohort_id=cohort.id)
        cls2 = Class(class_code="RV24B", name="Lớp RV B", major_id=major.id, cohort_id=cohort.id)
        db.add_all([cls1, cls2])
        db.flush()

        db.add_all([
            ClassSubject(class_id=cls1.id, subject_id=subj.id),
            ClassSubject(class_id=cls2.id, subject_id=subj.id),
            TeacherClass(teacher_id=t1.id, class_id=cls1.id),
            TeacherClass(teacher_id=t2.id, class_id=cls2.id),
        ])
        st = Student(student_code="RV001", full_name="Nguyễn Văn A", email="rv001@example.com", class_id=cls1.id)
        db.add(st)
        db.flush()

        stu_acc = Account(
            username="rv001@example.com",
            login_key="rv001@example.com",
            role="student",
            status="active",
            password_hash=hash_password("StudentPass!2026"),
            full_name="Nguyễn Văn A",
            student_code="RV001",
            student_id=st.id,
        )
        db.add(stu_acc)

        sess = AttendanceSession(
            class_id=cls1.id,
            subject_id=subj.id,
            starts_at=rv_service.utc_now(),
            status="open",
        )
        db.add(sess)
        db.flush()
        db.add(AttendanceRun(session_id=sess.id, state="ready", late_minutes=10, window_seconds=8))
        db.commit()
        session_id = sess.id

    # Override FastAPI get_db dependency to use our isolated SessionLocal
    def _override_db():
        with db_mod.SessionLocal() as s:
            yield s

    app.dependency_overrides[db_mod.get_db] = _override_db
    try:
        with TestClient(app) as client:
            yield {
                "client": client,
                "app": app,
                "session_id": session_id,
                "SessionLocal": db_mod.SessionLocal,
                "rv_service": rv_service,
            }
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


def _login(client: TestClient, username: str, password: str):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text


def test_feature_flag_disabled_blocks_remote_vision(rv_client, monkeypatch):
    client = rv_client["client"]
    monkeypatch.setenv("REMOTE_VISION_ENABLED", "false")
    assert client.get("/api/remote-vision/public-status").json() == {"enabled": False}
    _login(client, "teacher1", "TeacherOnePass!2026")
    cfg = client.get("/api/remote-vision/config")
    assert cfg.status_code == 200
    assert cfg.json()["enabled"] is False
    res = client.post("/api/remote-vision/pairings", json={"attendance_session_id": rv_client["session_id"]})
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "remote_vision_disabled"


def test_role_authorization_and_cross_teacher_isolation(rv_client):
    client = rv_client["client"]
    sid = rv_client["session_id"]

    # Unauthenticated rejected
    assert client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid}).status_code == 401
    assert client.get("/api/remote-vision/ice-config").status_code == 401

    # Student rejected
    _login(client, "rv001@example.com", "StudentPass!2026")
    assert client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid}).status_code == 403
    client.post("/api/auth/logout")

    # Teacher 1 (assigned RV24A) creates pairing
    _login(client, "teacher1", "TeacherOnePass!2026")
    created = client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid})
    assert created.status_code == 201, created.text
    pairing = created.json()
    assert len(pairing["pairing_code"]) == 6 and pairing["pairing_code"].isdigit()
    assert len(pairing["qr_token"]) >= 32
    client.post("/api/auth/logout")

    # Teacher 2 (assigned RV24B only) cannot view, approve, or disconnect Teacher 1's pairing
    _login(client, "teacher2", "TeacherTwoPass!2026")
    assert client.get(f"/api/remote-vision/pairings/{pairing['pairing_id']}").status_code in (403, 404)
    assert client.post(f"/api/remote-vision/pairings/{pairing['pairing_id']}/approve").status_code in (403, 404)
    assert client.post(f"/api/remote-vision/pairings/{pairing['pairing_id']}/disconnect").status_code in (403, 404)


def test_qr_token_one_time_replay_and_expiry_and_lockout(rv_client):
    client = rv_client["client"]
    sid = rv_client["session_id"]
    _login(client, "teacher1", "TeacherOnePass!2026")

    created = client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid}).json()
    qr_token = created["qr_token"]
    code = created["pairing_code"]

    # First join succeeds and consumes BOTH token and 6-digit code atomically
    joined = client.post(
        "/api/remote-vision/pairings/join",
        json={"token": qr_token, "device_label": "iPhone 15", "device_category": "phone"},
    )
    assert joined.status_code == 200, joined.text
    sender_data = joined.json()
    assert sender_data["status"] == "requested"
    assert "sender_credential" in sender_data
    assert "students" not in sender_data

    # Replay of same QR token is rejected (409)
    replay = client.post(
        "/api/remote-vision/pairings/join",
        json={"token": qr_token, "device_label": "Attacker", "device_category": "desktop"},
    )
    assert replay.status_code == 409
    assert replay.json()["error"]["code"] == "pairing_token_used"

    # Manual code for same already-consumed pairing is rejected (404)
    code_reuse = client.post(
        "/api/remote-vision/pairings/join",
        json={"code": code, "device_label": "Attacker", "device_category": "phone"},
    )
    assert code_reuse.status_code == 404

    # Expired pairing rejection
    created2 = client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid}).json()
    from backend.app.models import RemoteVisionPairing
    with rv_client["SessionLocal"]() as db:
        row = db.get(RemoteVisionPairing, created2["pairing_id"])
        row.expires_at = rv_client["rv_service"].utc_now() - timedelta(seconds=5)
        db.commit()
    exp = client.post(
        "/api/remote-vision/pairings/join",
        json={"token": created2["qr_token"], "device_category": "phone"},
    )
    assert exp.status_code == 410
    assert exp.json()["error"]["code"] == "pairing_expired"

    # Brute-force lockout after 5 invalid code attempts
    rv_client["rv_service"].join_guard.reset()
    statuses = []
    for _ in range(5):
        r = client.post("/api/remote-vision/pairings/join", json={"code": "999999", "device_category": "phone"})
        statuses.append(r.status_code)
    assert statuses[-1] == 429
    assert "Retry-After" in r.headers


def test_turn_ephemeral_credentials_and_approval_gating(rv_client):
    client = rv_client["client"]
    sid = rv_client["session_id"]
    _login(client, "teacher1", "TeacherOnePass!2026")

    created = client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid}).json()
    pid = created["pairing_id"]
    joined = client.post(
        "/api/remote-vision/pairings/join",
        json={"code": created["pairing_code"], "device_label": "Pixel 9", "device_category": "phone"},
    ).json()
    sender_cred = joined["sender_credential"]

    # Unapproved sender CANNOT fetch ICE/TURN credentials
    ice_before = client.get(
        f"/api/remote-vision/ice-config?pairing_id={pid}",
        headers={"X-Remote-Vision-Credential": sender_cred},
    )
    assert ice_before.status_code == 403

    # Approve device -> sender can now fetch ephemeral TURN credentials (shared secret never leaked)
    approved = client.post(f"/api/remote-vision/pairings/{pid}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    ice_after = client.get(
        f"/api/remote-vision/ice-config?pairing_id={pid}",
        headers={"X-Remote-Vision-Credential": sender_cred},
    )
    assert ice_after.status_code == 200
    ice_body = ice_after.json()
    assert ice_body["turn_configured"] is True
    assert "test-turn-hmac-secret" not in str(ice_body)
    turn_entries = [item for item in ice_body["ice_servers"] if "username" in item]
    assert len(turn_entries) == 1
    assert ":" in turn_entries[0]["username"]
    assert turn_entries[0]["credential"]

    # Single active remote camera rule: creating second pairing without replace_existing returns 409
    dup = client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid})
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "active_device_exists"


def test_websocket_signaling_security_and_session_end_revocation(rv_client):
    client = rv_client["client"]
    sid = rv_client["session_id"]
    _login(client, "teacher1", "TeacherOnePass!2026")

    created = client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid}).json()
    pid = created["pairing_id"]
    recv_cred = created["receiver_credential"]

    joined = client.post(
        "/api/remote-vision/pairings/join",
        json={"token": created["qr_token"], "device_label": "Android Phone", "device_category": "phone"},
    ).json()
    sender_cred = joined["sender_credential"]

    # Foreign WebSocket Origin is rejected (anti-CSWSH)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/remote-vision", headers={"origin": "https://evil.example"}):
            pass
    assert exc_info.value.code == 4403

    # Connect both Receiver and Sender on signaling WS
    session_cookie = client.cookies.get("campuscheck_session")
    assert session_cookie
    with client.websocket_connect(
        "/ws/remote-vision",
        headers={"origin": "http://localhost:5173", "cookie": f"campuscheck_session={session_cookie}"},
    ) as ws_recv:
        ws_recv.send_json({
            "type": "connection.auth",
            "pairing_id": pid,
            "role": "receiver",
            "payload": {"credential": recv_cred},
        })
        auth_recv = ws_recv.receive_json()
        assert auth_recv["type"] == "connection.auth" and auth_recv["payload"]["ok"] is True, auth_recv

        with client.websocket_connect("/ws/remote-vision", headers={"origin": "http://localhost:5173"}) as ws_send:
            ws_send.send_json({
                "type": "connection.auth",
                "pairing_id": pid,
                "role": "sender",
                "payload": {"credential": sender_cred},
            })
            auth_send = ws_send.receive_json()
            assert auth_send["type"] == "connection.auth" and auth_send["payload"]["ok"] is True

            # Receiver gets peer.ready
            ready_msg = ws_recv.receive_json()
            assert ready_msg["type"] == "peer.ready"

            # Unapproved sender CANNOT send webrtc.offer
            ws_send.send_json({
                "type": "webrtc.offer",
                "pairing_id": pid,
                "generation": 1,
                "payload": {"type": "offer", "sdp": "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"},
            })
            denied = ws_send.receive_json()
            assert denied["type"] == "error" and denied["payload"]["code"] == "pairing_not_approved"

            # Approve pairing -> Sender gets pairing.approved
            assert client.post(f"/api/remote-vision/pairings/{pid}/approve").status_code == 200
            approved_evt = ws_send.receive_json()
            assert approved_evt["type"] == "pairing.approved"

            # Sender cannot send receiver-only command (role separation)
            ws_send.send_json({
                "type": "camera.switch.request",
                "pairing_id": pid,
                "payload": {"facing": "user"},
            })
            role_err = ws_send.receive_json()
            assert role_err["type"] == "error" and role_err["payload"]["code"] == "role_forbidden"

            # Cross-pairing routing blocked
            ws_send.send_json({
                "type": "webrtc.offer",
                "pairing_id": "other-pairing-id",
                "generation": 1,
                "payload": {"type": "offer", "sdp": "v=0"},
            })
            mismatch_err = ws_send.receive_json()
            assert mismatch_err["type"] == "error" and mismatch_err["payload"]["code"] == "pairing_mismatch"

            # Valid SDP offer -> routed to Receiver -> Answer routed back to Sender
            ws_send.send_json({
                "type": "webrtc.offer",
                "pairing_id": pid,
                "generation": 1,
                "request_id": "req-offer-1",
                "payload": {"type": "offer", "sdp": "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"},
            })
            forwarded_offer = ws_recv.receive_json()
            assert forwarded_offer["type"] == "webrtc.offer"
            assert forwarded_offer["from_role"] == "sender"

            ws_recv.send_json({
                "type": "webrtc.answer",
                "pairing_id": pid,
                "generation": 1,
                "request_id": "req-answer-1",
                "payload": {"type": "answer", "sdp": "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"},
            })
            forwarded_answer = ws_send.receive_json()
            assert forwarded_answer["type"] == "webrtc.answer"

            # Receiver confirms media active -> DB transitions to 'connected'
            ws_recv.send_json({
                "type": "connection.state",
                "pairing_id": pid,
                "payload": {"state": "connected"},
            })
            state_fwd = ws_send.receive_json()
            assert state_fwd["type"] == "connection.state"
            status_now = client.get(f"/api/remote-vision/pairings/{pid}").json()
            assert status_now["status"] == "connected"

            # Heartbeat ack
            ws_send.send_json({"type": "connection.heartbeat", "pairing_id": pid, "payload": {}})
            hb = ws_send.receive_json()
            assert hb["type"] == "connection.heartbeat" and hb["payload"]["ack"] is True

            # Ending the attendance session MUST immediately revoke pairing & push connection.revoked
            fin = client.post(f"/api/attendance/sessions/{sid}/actions", json={"action": "finish"})
            assert fin.status_code == 200
            revoked_send = ws_send.receive_json()
            assert revoked_send["type"] == "connection.revoked"
            assert revoked_send["payload"]["reason"] == "session_ended"

    # Revoked sender credential cannot reconnect
    with client.websocket_connect("/ws/remote-vision", headers={"origin": "http://localhost:5173"}) as ws_bad:
        ws_bad.send_json({
            "type": "connection.auth",
            "pairing_id": pid,
            "role": "sender",
            "payload": {"credential": sender_cred},
        })
        err = ws_bad.receive_json()
        assert err["type"] == "error" and err["payload"]["code"] == "pairing_revoked"

    # Audit log contains lifecycle events and never leaks raw tokens
    audit = client.get(f"/api/remote-vision/audit?attendance_session_id={sid}")
    assert audit.status_code == 200
    events = [item["event_type"] for item in audit.json()["items"]]
    assert "pairing_created" in events
    assert "pairing_requested" in events
    assert "device_approved" in events
    assert "connection_established" in events
    assert "session_ended" in events
    assert created["qr_token"] not in audit.text
    assert sender_cred not in audit.text


def test_cloudflare_turn_ephemeral_and_fallback(rv_client, monkeypatch):
    """Cloudflare Realtime TURN free-tier API: config detection, sanitized ICE servers, no token leak, STUN fallback."""
    import io
    import json
    import urllib.error
    import urllib.request

    client = rv_client["client"]
    sid = rv_client["session_id"]
    _login(client, "teacher1", "TeacherOnePass!2026")

    cf_key_id = "cf_turn_key_1234567890"
    cf_secret_token = "cf-secret-bearer-token-do-not-leak-999"
    monkeypatch.setenv("REMOTE_VISION_ENABLED", "true")
    monkeypatch.setenv("REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID", cf_key_id)
    monkeypatch.setenv("REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN", cf_secret_token)
    monkeypatch.setenv("REMOTE_VISION_TURN_TTL_SECONDS", "900")
    monkeypatch.delenv("REMOTE_VISION_TURN_URLS", raising=False)
    monkeypatch.delenv("REMOTE_VISION_TURN_SHARED_SECRET", raising=False)

    # /config reports cloudflare provider without exposing token
    cfg_resp = client.get("/api/remote-vision/config")
    assert cfg_resp.status_code == 200
    cfg_data = cfg_resp.json()
    assert cfg_data["turn_configured"] is True
    assert cfg_data["turn_provider"] == "cloudflare"
    assert cf_secret_token not in cfg_resp.text

    # Mock Cloudflare generate-ice-servers returning valid STUN/TURN + one invalid URL to verify sanitization
    captured_requests = []

    class _FakeResponse:
        def __init__(self, body_bytes: bytes):
            self._buf = io.BytesIO(body_bytes)

        def read(self, n: int = -1) -> bytes:
            return self._buf.read(n)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _fake_urlopen(req, timeout=None):
        captured_requests.append((req, timeout))
        return _FakeResponse(
            json.dumps({
                "iceServers": [
                    {"urls": ["stun:stun.cloudflare.com:3478"]},
                    {
                        "urls": [
                            "turn:turn.cloudflare.com:3478?transport=udp",
                            "turns:turn.cloudflare.com:443?transport=tcp",
                            "javascript:alert(1)",
                        ],
                        "username": "cf-ephemeral-user",
                        "credential": "cf-ephemeral-cred",
                    },
                ]
            }).encode("utf-8")
        )

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    created = client.post("/api/remote-vision/pairings", json={"attendance_session_id": sid}).json()
    pid = created["pairing_id"]
    ice_resp = client.get(f"/api/remote-vision/ice-config?pairing_id={pid}")
    assert ice_resp.status_code == 200, ice_resp.text
    ice_data = ice_resp.json()
    assert ice_data["turn_configured"] is True
    assert ice_data["turn_provider"] == "cloudflare"
    assert cf_secret_token not in ice_resp.text
    assert len(captured_requests) == 1

    req_obj, req_timeout = captured_requests[0]
    assert req_obj.full_url == f"https://rtc.live.cloudflare.com/v1/turn/keys/{cf_key_id}/credentials/generate-ice-servers"
    assert req_obj.headers.get("Authorization") == f"Bearer {cf_secret_token}"
    assert req_timeout == 6.0
    sent_body = json.loads(req_obj.data.decode("utf-8"))
    assert sent_body["ttl"] == 900
    assert sent_body["customIdentifier"].startswith("attendix:")

    turn_entries = [s for s in ice_data["ice_servers"] if "username" in s]
    assert len(turn_entries) == 1
    assert "turns:turn.cloudflare.com:443?transport=tcp" in turn_entries[0]["urls"]
    assert "javascript:alert(1)" not in turn_entries[0]["urls"]

    # Network failure degrades gracefully to STUN-only without 500 or leaking token
    def _failing_urlopen(req, timeout=None):
        raise urllib.error.URLError("simulated timeout")

    monkeypatch.setattr(urllib.request, "urlopen", _failing_urlopen)
    fb_resp = client.get(f"/api/remote-vision/ice-config?pairing_id={pid}")
    assert fb_resp.status_code == 200
    fb_data = fb_resp.json()
    assert fb_data["turn_configured"] is False
    assert fb_data["turn_provider"] == "cloudflare_fallback"
    assert any(
        any(u.startswith("stun:") for u in srv.get("urls", []))
        for srv in fb_data["ice_servers"]
    )
    assert cf_secret_token not in fb_resp.text
