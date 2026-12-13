"""Deliver AI results under the same short gate used by account revocation."""
import anyio
from fastapi.encoders import jsonable_encoder
from starlette.requests import Request
from starlette.responses import JSONResponse

from .account_guard import account_gate
from .biometric_guard import biometric_gate
from .database import SessionLocal
from .errors import ApiError, error_response
from .security import COOKIE_NAME, validate_actor

DELIVERY_TIMEOUT_SECONDS = 2


class GuardedJSONResponse(JSONResponse):
    def __init__(self, content, actor, authorize, *, biometric=False):
        super().__init__(jsonable_encoder(content))
        self.actor, self.authorize = actor, authorize
        self.biometric = biometric

    def check(self, scope):
        request = Request(scope)
        if request.app.state.admin_security.session(request.cookies.get(COOKIE_NAME)) != self.actor:
            raise ApiError(401, 'authentication_required', 'Phiên đã bị thu hồi. Hãy đăng nhập lại.')
        with SessionLocal() as db:
            validate_actor(db, self.actor)
            self.authorize(db)

    async def __call__(self, scope, receive, send):
        gate = account_gate(self.actor.account_id)
        await anyio.to_thread.run_sync(gate.acquire)
        acquired = False
        try:
            if self.biometric:
                await anyio.to_thread.run_sync(biometric_gate.acquire)
                acquired = True
            try:
                await anyio.to_thread.run_sync(self.check, scope)
            except ApiError as error:
                with anyio.fail_after(DELIVERY_TIMEOUT_SECONDS):
                    await error_response(error.status_code, error.code, error.detail,
                                         headers={'Cache-Control': 'private, no-store'})(scope, receive, send)
                return
            # Revocation that commits before this point blocks delivery. No AI work
            # runs under gate; already sent network bytes cannot be recalled.
            with anyio.fail_after(DELIVERY_TIMEOUT_SECONDS):
                await super().__call__(scope, receive, send)
        finally:
            if acquired:
                biometric_gate.release()
            gate.release()
