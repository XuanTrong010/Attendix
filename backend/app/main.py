from contextlib import asynccontextmanager
from asyncio import Semaphore
import logging
import asyncio
from contextlib import suppress
from secrets import token_bytes

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from .config import PROJECT_ROOT, ENV_PATH, settings
from .storage_permissions import secure_storage
from .database import engine, init_db
from .errors import database_error, http_error, unexpected_error, validation_error
from .face_crypto import FaceCipher
from .routers.academic import router as academic_router
from .routers.accounts import router as accounts_router
from .routers.attendance import router as attendance_router
from .routers.auth import router as auth_router
from .routers.dashboard import router as dashboard_router
from .routers.face_ai import router as face_ai_router
from .routers.face_images import router as face_image_router
from .routers.face_images import admin_router as admin_face_image_router
from .routers.health import router as health_router
from .routers.management import classes, students
from .routers.student_import import router as student_import_router
from .security import AdminSecurity, ApiProtection, require_admin, require_roster_manager
from .services.accounts import migrate_legacy_accounts
from .services.demo import ensure_demo_environment
from .services.ai_runtime import FaceRuntime
from .services.face_images import prepare_storage
from .face_access import require_face_owner
from .routers.face_review import router as face_review_router
from .routers.remote_vision import router as remote_vision_router, ws_router as remote_vision_ws_router
from .services.face_retention import retention_worker
from .services.remote_vision_hub import RemoteVisionHub


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.getLogger("uvicorn.access").disabled = True
    app.state.admin_security = AdminSecurity()
    app.state.import_key = token_bytes(32)
    app.state.photo_slots = Semaphore(2)
    app.state.face_runtime = FaceRuntime()
    app.state.remote_vision_hub = RemoteVisionHub()
    cipher = FaceCipher(settings.face_data_key) if settings.face_data_key else None
    try:
        secure_storage(settings.database_path, env_path=ENV_PATH if settings.database_path.is_relative_to(PROJECT_ROOT / 'backend/data') else None)
        init_db()
        migrate_legacy_accounts()
        ensure_demo_environment()
        prepare_storage(cipher)
        app.state.face_cipher = cipher
        retention_task = asyncio.create_task(retention_worker())
        try:
            yield
        finally:
            await app.state.remote_vision_hub.close_all()
            retention_task.cancel()
            with suppress(asyncio.CancelledError):
                await retention_task
    finally:
        engine.dispose()


app = FastAPI(title="CampusCheck API", version="0.2.1", lifespan=lifespan)
app.add_middleware(ApiProtection, trusted_origins=settings.cors_origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-Remote-Vision-Credential"],
    allow_credentials=True,
)
app.add_exception_handler(HTTPException, http_error)
app.add_exception_handler(RequestValidationError, validation_error)
app.add_exception_handler(SQLAlchemyError, database_error)
app.add_exception_handler(Exception, unexpected_error)
for router in (health_router, auth_router, accounts_router, dashboard_router, face_review_router, remote_vision_router):
    app.include_router(router, prefix="/api")
for router in (student_import_router, students, classes, academic_router, attendance_router):
    app.include_router(router, prefix="/api", dependencies=[Depends(require_roster_manager)])
app.include_router(face_image_router, prefix="/api", dependencies=[Depends(require_face_owner)])
app.include_router(admin_face_image_router, prefix='/api')
app.include_router(face_ai_router, prefix="/api")
app.include_router(remote_vision_ws_router)
