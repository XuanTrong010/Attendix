"""Railway-only entrypoint. Localhost continues to use backend.app.main unchanged."""
from contextlib import asynccontextmanager
import logging
import os

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, RedirectResponse
from sqlalchemy import select

from .production_config import apply_environment, validate_environment


config = validate_environment(os.environ)
apply_environment(config)

# Import settings only after the volume, key and exact HTTPS origin were validated.
from .main import app  # noqa: E402
from .face_crypto import FaceCipher  # noqa: E402
from .database import SessionLocal  # noqa: E402
from .production_static import ProductionStaticFiles  # noqa: E402
from .models import Account  # noqa: E402
from .setup_security import inspect_face_storage  # noqa: E402
from .storage_backup import create_snapshot, volume_lock  # noqa: E402
from .restore_backup import assert_restoration_ready  # noqa: E402


base_lifespan = app.router.lifespan_context


@asynccontextmanager
async def production_lifespan(application):
    with volume_lock(config.volume):
        assert_restoration_ready(config.database)
        inspect_face_storage(FaceCipher(os.environ["FACE_DATA_KEY"]))
        create_snapshot(config.database, config.volume)
        async with base_lifespan(application):
            with SessionLocal() as session:
                if session.scalar(select(Account.id).where(Account.role == "admin", Account.status == "active").limit(1)) is None:
                    raise RuntimeError("Provision the first admin securely before enabling production.")
            import cv2
            cv2.setNumThreads(max(1, min(4, int(os.getenv("AI_CPU_THREADS", "1")))))
            face_engine = application.state.face_runtime.get()
            try:
                yield
            finally:
                face_engine.close()


class ProductionBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            headers = Headers(scope=scope)
            host = headers.get("host", "").split(":", 1)[0].lower()
            if host == "healthcheck.railway.app":
                await send({"type": "websocket.close", "code": 4404})
                return
            secure = scope["scheme"] == "wss" or headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"
            if not secure:
                await send({"type": "websocket.close", "code": 4403})
                return
            scope = dict(scope, scheme="wss")
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host = headers.get("host", "").split(":", 1)[0].lower()
        if host == "healthcheck.railway.app":
            if scope["path"] != "/api/health" or scope["method"] != "GET":
                await JSONResponse({"error": {"code": "not_found"}}, status_code=404)(scope, receive, send)
                return
        else:
            # Railway terminates TLS at its edge and overwrites X-Forwarded-Proto.
            # This entrypoint must not be exposed directly outside that edge.
            secure = scope["scheme"] == "https" or headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"
            if not secure:
                url = "https://" + config.hostname + scope["path"]
                if scope.get("query_string"):
                    url += "?" + scope["query_string"].decode("ascii", errors="ignore")
                await RedirectResponse(url, status_code=307)(scope, receive, send)
                return
            scope = dict(scope, scheme="https")

        async def private_send(message):
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Content-Type-Options"] = "nosniff"
                response_headers["X-Frame-Options"] = "DENY"
                response_headers["Referrer-Policy"] = "same-origin"
                response_headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
                response_headers["Strict-Transport-Security"] = "max-age=31536000"
                response_headers["Cache-Control"] = "private, no-store" if scope["path"].startswith("/api/") else "no-cache"
                if not scope["path"].startswith("/api/"):
                    response_headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self'; connect-src 'self' wss:; media-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
            await send(message)

        await self.app(scope, receive, private_send)


app.router.lifespan_context = production_lifespan
# Do not publish interactive schema endpoints in production.
app.router.routes = [route for route in app.router.routes if getattr(route, "path", "") not in {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}]
app.mount("/", ProductionStaticFiles(directory=str(config.frontend), html=True), name="frontend")
app.add_middleware(ProductionBoundary)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[config.hostname, "healthcheck.railway.app"], www_redirect=False)


if __name__ == "__main__":
    import uvicorn
    logging.getLogger("uvicorn.access").disabled = True
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), workers=1,
                access_log=False, proxy_headers=False, timeout_graceful_shutdown=60)
