import logging

from fastapi import APIRouter, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from ..schemas.health import HealthResponse
from ..errors import ApiError
from ..security import RosterManager
from ..services.health import check_database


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


@router.get("/health/ai")
def get_ai_health(request: Request, _actor: RosterManager):
    try:
        runtime = request.app.state.face_runtime.get()
    except ApiError as failure:
        return {"status": "unavailable", "code": failure.code}
    return {"status": "ready", "model_version": runtime.model_version}
