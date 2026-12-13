from threading import Lock
from typing import Annotated

import anyio
from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from ..database import SessionLocal
from ..errors import ApiError
from ..response_guard import GuardedJSONResponse
from ..account_guard import account_gate
from ..schemas.attendance import ResultsInput, SessionAction, SettingsInput
from ..security import MAX_LIVE_FRAME_BYTES, RosterManager, COOKIE_NAME, validate_actor
from ..services import attendance as service
from ..services.face_ai import recognize, verify_frame_registrations
from ..biometric_guard import biometric_gate
from .face_ai import receive_jpeg
from .face_images import Cipher
from .management import Db, OptionalClassId, PageNumber, PositiveId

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
        with SessionLocal() as db:
            with account_gate(actor.account_id):
                if security.session(token) != actor:
                    raise ApiError(401,'authentication_required','Phiên đã bị thu hồi.')
                class_id, roster = service.reserve_frame(db, session_id, generation, frame_id, actor)
            return recognize(db, class_id, jpeg, cipher, runtime, frame_id=frame_id, roster=roster)
    finally:
        frame_worker.release()


def record_inference(session_id, generation, frame_id, actor, result, security, token):
    matches = {face.student_id for face in result.faces if face.status == "matched"}
    with account_gate(actor.account_id):
        if security.session(token) != actor:
            raise ApiError(401,'authentication_required','Phiên đã bị thu hồi.')
        with biometric_gate, SessionLocal() as db:
            verify_frame_registrations(db, result)
            db.rollback()
            stable, eligible = service.apply_frame(db, session_id, generation, frame_id, matches, actor)
    response = result.model_dump()
    for face in response["faces"]:
        if face["status"] == "matched" and face["student_id"] not in eligible:
            face.update(status="unknown", student_id=None, student_code=None, full_name=None, similarity=None)
    return response | {"stable": stable, "generation": generation}


@router.post("/sessions/{session_id}/frames")
async def frames(session_id: PositiveId, generation: Annotated[int, Query(gt=0, le=2**31-1)],
                 frame_id: Annotated[int, Query(gt=0, le=2**31-1)],
                 request: Request, cipher: Cipher, actor: RosterManager):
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
    payload = await anyio.to_thread.run_sync(record_inference, session_id, generation, frame_id, actor, result,
                                           request.app.state.admin_security,request.cookies.get(COOKIE_NAME))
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
