import logging

from fastapi import APIRouter, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from ..config import liveness_settings
from ..schemas.health import HealthResponse
from ..errors import ApiError
from ..security import RosterManager
from ..services.health import check_database
from ..services.liveness import liveness_store


router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
def get_health(response: Response) -> HealthResponse:
    try:
        check_database()
    except SQLAlchemyError:
        logger.exception("Database health check failed")
        response.status_code = 503
        return HealthResponse(status="unavailable", database="unavailable")
    return HealthResponse(status="ok", database="ok")


@router.get("/liveness/public-status")
def get_liveness_public_status(request: Request):
    cfg = liveness_settings()
    info = liveness_store.get_mode()
    pad_ready = False
    try:
        runtime = request.app.state.face_runtime.get()
        pad_ready = bool(getattr(runtime, "pad_model_ready", False))
    except ApiError:
        pad_ready = False
    return {
        "enabled": cfg["enabled"],
        "mode": cfg["mode"],
        "model_version": info["model_version"],
        "pad_model_version": info["pad_model_version"],
        "pad_model_ready": pad_ready,
    }


@router.get("/health/ai")
def get_ai_health(request: Request, _actor: RosterManager):
    try:
        runtime = request.app.state.face_runtime.get()
    except ApiError as failure:
        return {"status": "unavailable", "code": failure.code}
    info = liveness_store.get_mode()
    return {
        "status": "ready",
        "model_version": runtime.model_version,
        "liveness_mode": info["mode"],
        "liveness_model_version": info["model_version"],
        "pad_model_version": getattr(runtime, "pad_model_version", info["pad_model_version"]),
        "pad_model_ready": bool(getattr(runtime, "pad_model_ready", False)),
        "pad_loaded_models": list(getattr(runtime, "pad_loaded_models", [])),
    }
