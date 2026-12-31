from hashlib import sha256
from threading import Lock
from typing import Annotated, Literal

import anyio
from fastapi import APIRouter, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict

from ..database import SessionLocal, begin_write
from ..errors import ApiError
from ..response_guard import GuardedJSONResponse
from ..account_guard import account_gate
from ..schemas.attendance import ResultsInput, SessionAction, SettingsInput
from ..security import MAX_LIVE_FRAME_BYTES, RosterManager, COOKIE_NAME, validate_actor
from ..services import attendance as service
from ..services.attendance_excel import EXCEL_MEDIA_TYPE, content_disposition_header, export_excel as build_attendance_excel
from ..services.face_ai import recognize, verify_frame_registrations
from ..services.liveness import liveness_store, record_audit_events
from ..biometric_guard import biometric_gate
from .face_ai import receive_jpeg
from .face_images import Cipher
from .management import Db, OptionalClassId, PageNumber, PositiveId


class LivenessModeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["off", "advisory", "enforced"]


class LivenessChallengeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation: int
    camera_source: Literal["local", "remote"] = "local"
    student_id: int | None = None
    track_id: str | None = None
    action: Literal["blink", "turn_left", "turn_right", "nod"] | None = None


class LivenessManualVerifyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int
    camera_source: Literal["local", "remote"] = "local"
    note: str | None = None

router = APIRouter(prefix="/attendance", tags=["attendance"])
FRAME_TIMEOUT_SECONDS = 8
frame_worker = Lock()


@router.get("/catalog")
def catalog(db: Db, actor: RosterManager):
    return service.catalog(db, actor)


@router.get("/classes/{class_id}/subjects")
def subjects(class_id: PositiveId, db: Db, actor: RosterManager):
    return service.subjects(db, class_id, actor)


@router.get("/sessions")
def sessions(db: Db, actor: RosterManager, class_id: OptionalClassId = None,
             subject_id: OptionalClassId = None, history: bool = False, page: PageNumber = 1):
    return service.list_sessions(db, actor, class_id, subject_id, history, page)


@router.post("/classes/{class_id}/subjects/{subject_id}/sessions", status_code=201)
def create(class_id: PositiveId, subject_id: PositiveId, body: SettingsInput, db: Db, actor: RosterManager):
    return service.create(db, class_id, subject_id, body, actor)


@router.post("/sessions/{session_id}/initialize")
def initialize(session_id: PositiveId, db: Db, actor: RosterManager):
    return service.initialize(db, session_id, actor)


@router.get("/sessions/{session_id}")
def detail(session_id: PositiveId, db: Db, actor: RosterManager):
    return service.detail(db, session_id, actor)


@router.put("/sessions/{session_id}/settings")
def configure(session_id: PositiveId, body: SettingsInput, db: Db, actor: RosterManager):
    return service.configure(db, session_id, body, actor)


@router.post("/sessions/{session_id}/actions")
async def transition(session_id: PositiveId, body: SessionAction, request: Request, db: Db, actor: RosterManager):
    active_pairing_ids: list[str] = []
    if body.action == "finish":
        from sqlalchemy import select
        from ..models import RemoteVisionPairing
        from ..services.remote_vision import TERMINAL_STATES
        active_pairing_ids = list(
            db.scalars(
                select(RemoteVisionPairing.id).where(
                    RemoteVisionPairing.attendance_session_id == session_id,
                    RemoteVisionPairing.status.notin_(tuple(TERMINAL_STATES)),
                )
            )
        )
    result = service.transition(db, session_id, body, actor)
    if active_pairing_ids and hasattr(request.app.state, "remote_vision_hub"):
        await request.app.state.remote_vision_hub.revoke_many(active_pairing_ids, reason="session_ended")
    return result


def scope_for_frame(session_id, generation, actor):
    with SessionLocal() as db:
        validate_actor(db, actor, ('admin', 'teacher'))
        service.get_session(db, session_id, actor)
        run = service.get_run(db, session_id)
        if run.state != "running" or run.generation != generation:
            raise ApiError(409, "stale_attendance_frame", "Buổi hoặc lượt camera đã thay đổi.")


def infer(session_id, generation, frame_id, actor, jpeg, cipher, runtime, security, token):
    if not frame_worker.acquire(blocking=False):
        raise ApiError(429, "attendance_ai_busy", "AI đang xử lý frame trước. Hãy thử lại.")
    try:
        mode_info = liveness_store.get_mode(session_id)
        with SessionLocal() as db:
            with account_gate(actor.account_id):
                if security.session(token) != actor:
                    raise ApiError(401,'authentication_required','Phiên đã bị thu hồi.')
                class_id, roster = service.reserve_frame(db, session_id, generation, frame_id, actor)
            return recognize(
                db,
                class_id,
                jpeg,
                cipher,
                runtime,
                frame_id=frame_id,
                roster=roster,
                include_liveness=mode_info["mode"] != "off",
                passive_liveness=mode_info["passive_enabled"],
            )
    finally:
        frame_worker.release()


def record_inference(session_id, generation, frame_id, camera_source, actor, result, security, token, frame_digest=None):
    mode_info = liveness_store.get_mode(session_id)
    raw_dump = result.model_dump()
    faces_with_signals = []
    for idx, face in enumerate(raw_dump["faces"]):
        sig = result._liveness_signals[idx] if idx < len(result._liveness_signals) else None
        faces_with_signals.append(face | {"_liveness_signals": sig})

    enriched_faces, audit_events, proof = liveness_store.evaluate_frame_strict(
        session_id=session_id,
        generation=generation,
        frame_id=frame_id,
        camera_source=camera_source,
        faces_payload=faces_with_signals,
        patches=list(result._liveness_patches),
        frame_digest=frame_digest,
    )

    matched_ids = {
        face["student_id"]
        for face in enriched_faces
        if face["status"] == "matched" and isinstance(face.get("student_id"), int)
    }

    with account_gate(actor.account_id):
        if security.session(token) != actor:
            raise ApiError(401,'authentication_required','Phiên đã bị thu hồi.')
        with biometric_gate, SessionLocal() as db:
            verify_frame_registrations(db, result)
            db.rollback()
            stable, eligible = service.apply_frame(
                db,
                session_id,
                generation,
                frame_id,
                matched_ids,
                actor,
                liveness_proof=proof,
            )
            if audit_events:
                begin_write(db)
                record_audit_events(db, audit_events, actor=actor)
                db.commit()
    for face in enriched_faces:
        if face["status"] == "matched" and face["student_id"] not in eligible:
            face.update(status="unknown", student_id=None, student_code=None, full_name=None, similarity=None)
    raw_dump["faces"] = enriched_faces
    return raw_dump | {"stable": stable, "generation": generation, "liveness": mode_info}


@router.put("/sessions/{session_id}/liveness-mode")
def update_liveness_mode(session_id: PositiveId, body: LivenessModeInput, db: Db, actor: RosterManager):
    begin_write(db)
    service.get_session(db, session_id, actor)
    updated = liveness_store.set_session_mode(session_id, body.mode)
    record_audit_events(
        db,
        [
            {
                "session_id": session_id,
                "student_id": None,
                "event_type": "mode_changed",
                "liveness_status": None,
                "mode": updated["mode"],
                "camera_source": None,
                "reason_code": f"mode:{updated['mode']}",
            }
        ],
        actor=actor,
    )
    db.commit()
    return updated


@router.post("/sessions/{session_id}/liveness-challenge")
def issue_liveness_challenge(session_id: PositiveId, body: LivenessChallengeInput, db: Db, actor: RosterManager):
    begin_write(db)
    service.get_session(db, session_id, actor)
    run = service.get_run(db, session_id)
    if run.state != "running" or run.generation != body.generation:
        raise ApiError(409, "stale_attendance_frame", "Phiên điểm danh chưa chạy hoặc lượt camera đã thay đổi.")
    challenge = liveness_store.issue_challenge(
        session_id=session_id,
        generation=body.generation,
        camera_source=body.camera_source,
        student_id=body.student_id,
        track_id=body.track_id,
        action=body.action,
    )
    record_audit_events(
        db,
        [
            {
                "session_id": session_id,
                "student_id": challenge.get("student_id"),
                "event_type": "challenge_issued",
                "liveness_status": "CHECKING",
                "mode": liveness_store.get_mode(session_id)["mode"],
                "camera_source": body.camera_source,
                "reason_code": challenge["action"],
            }
        ],
        actor=actor,
    )
    db.commit()
    return challenge


@router.post("/sessions/{session_id}/liveness-manual-verify")
def manual_verify_liveness(session_id: PositiveId, body: LivenessManualVerifyInput, db: Db, actor: RosterManager):
    """Explicit lecturer manual verification fallback; never falsifies AI Liveness status."""
    from datetime import timedelta
    from ..models import AttendanceParticipant
    begin_write(db)
    session = service.get_session(db, session_id, actor)
    run = service.get_run(db, session_id)
    participant = db.get(AttendanceParticipant, (session_id, body.student_id))
    if participant is None:
        raise ApiError(404, "participant_not_found", "Không tìm thấy sinh viên trong buổi điểm danh.")
    now = service.utc_now()
    deadline = session.starts_at + timedelta(minutes=run.late_minutes)
    if participant.stable_at is None:
        participant.stable_at = now
        participant.proposal = "late" if now > deadline else "present"
        participant.hits = []
    record_audit_events(
        db,
        [
            {
                "session_id": session_id,
                "student_id": body.student_id,
                "event_type": "manual_verification",
                "liveness_status": "UNVERIFIED",
                "mode": liveness_store.get_mode(session_id)["mode"],
                "camera_source": body.camera_source,
                "reason_code": (body.note or "lecturer_manual_override")[:120],
            }
        ],
        actor=actor,
    )
    db.commit()
    return service.detail(db, session_id, actor)


@router.post("/sessions/{session_id}/frames")
async def frames(session_id: PositiveId, generation: Annotated[int, Query(gt=0, le=2**31-1)],
                 frame_id: Annotated[int, Query(gt=0, le=2**31-1)],
                 request: Request, cipher: Cipher, actor: RosterManager,
                 camera_source: Annotated[Literal["local", "remote"], Query()] = "local"):
    await anyio.to_thread.run_sync(scope_for_frame, session_id, generation, actor)
    try:
        with anyio.fail_after(FRAME_TIMEOUT_SECONDS):
            jpeg = await receive_jpeg(request, MAX_LIVE_FRAME_BYTES, 1920 * 1080)
            result = await anyio.to_thread.run_sync(
                infer, session_id, generation, frame_id, actor, jpeg, cipher,
                request.app.state.face_runtime, request.app.state.admin_security,
                request.cookies.get(COOKIE_NAME), abandon_on_cancel=True,
            )
    except TimeoutError:
        raise ApiError(504, "attendance_ai_timeout", "AI xử lý quá lâu. Frame này đã được bỏ qua.") from None
    frame_digest = sha256(jpeg).digest()[:16]
    payload = await anyio.to_thread.run_sync(
        record_inference,
        session_id,
        generation,
        frame_id,
        camera_source,
        actor,
        result,
        request.app.state.admin_security,
        request.cookies.get(COOKIE_NAME),
        frame_digest,
    )
    def authorize(db):
        service.get_session(db, session_id, actor)
        verify_frame_registrations(db, result)
    return GuardedJSONResponse(payload, actor, authorize, biometric=True)


@router.put("/sessions/{session_id}/results")
def save_results(session_id: PositiveId, body: ResultsInput, db: Db, actor: RosterManager):
    return service.save_results(db, session_id, body, actor)


@router.get("/sessions/{session_id}/csv")
def export_csv(session_id: PositiveId, db: Db, actor: RosterManager):
    return Response(service.export_csv(db, session_id, actor), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="attendance-{session_id}.csv"'})


@router.get("/sessions/{session_id}/excel")
def export_excel(session_id: PositiveId, db: Db, actor: RosterManager):
    content, filename = build_attendance_excel(db, session_id, actor)
    return Response(
        content,
        media_type=EXCEL_MEDIA_TYPE,
        headers={
            "Content-Disposition": content_disposition_header(filename),
            "Cache-Control": "no-store",
        },
    )
