from collections import deque
from dataclasses import dataclass
from hashlib import scrypt, sha256
import hmac
import re
from secrets import token_hex, token_urlsafe
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import Depends
from starlette.datastructures import MutableHeaders
from starlette.requests import Request

from sqlalchemy import select

from .errors import ApiError, error_response
from .account_guard import account_gate


COOKIE_NAME = "campuscheck_session"
SESSION_SECONDS = 8 * 60 * 60
AUTH_RESPONSE_HEADERS = {"Cache-Control": "private, no-store"}
IMAGE_PATH = re.compile(r"/api/students/[0-9]+/face-images(?:/[0-9]+)?/?")
IMPORT_PATHS = {"/api/students/import/preview", "/api/students/import/confirm"}
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_REQUEST_BYTES = MAX_IMPORT_BYTES + 16 * 1024
FRAME_PATH = re.compile(r"/api/classes/[0-9]+/face-recognition/test")
LIVE_FRAME_PATH = re.compile(r"/api/attendance/sessions/[0-9]+/frames")
MAX_LIVE_FRAME_BYTES = 2 * 1024 * 1024
MAX_FRAME_BYTES = 10 * 1024 * 1024
MAX_FRAME_REQUEST_BYTES = MAX_FRAME_BYTES + 16 * 1024
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def password_digest(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode("utf-8"), salt=salt, n=2**17, r=8, p=1,
                  maxmem=160 * 1024 * 1024, dklen=32)


def hash_password(password: str) -> str:
    salt = token_hex(16)
    return f"scrypt:{salt}:{password_digest(password, bytes.fromhex(salt)).hex()}"


@dataclass(frozen=True)
class Session:
    username: str
    role: str
    expires: float
    account_id: int | None = None
    credentials_version: int = 0
    legacy_roster: bool = False
    is_demo: bool = False


def login_key(value: str) -> str:
    return value.strip().casefold()


class AdminSecurity:
    def __init__(self):
        self.sessions: dict[bytes, Session] = {}
        self.windows: dict[str, deque[float]] = {}
        self.lock = Lock()
        self.password_lock = Lock()
        self.dummy_hash = (bytes.fromhex(token_hex(16)), bytes(32))

    @staticmethod
    def parse_hash(encoded_hash: str, role: str):
        if not re.fullmatch(r"scrypt:[0-9a-f]{32}:[0-9a-f]{64}", encoded_hash):
            raise RuntimeError(f"Invalid password hash for {role}. Run backend.app.setup_security.")
        _, salt, digest = encoded_hash.split(":")
        return bytes.fromhex(salt), bytes.fromhex(digest)

    def limit(self, group: str, maximum: int):
        now = monotonic()
        with self.lock:
            if len(self.windows) >= 2048 and group not in self.windows:
                self.windows = {key: times for key, times in self.windows.items() if times and times[-1] > now - 60}
                if len(self.windows) >= 2048:
                    raise ApiError(429, "rate_limited", "Quá nhiều yêu cầu. Hãy thử lại sau.")
            window = self.windows.setdefault(group, deque())
            while window and window[0] <= now - 60:
                window.popleft()
            if len(window) >= maximum:
                error = ApiError(429, "rate_limited", "Quá nhiều yêu cầu. Hãy thử lại sau.")
                error.headers = {"Retry-After": str(max(1, 60 - int(now - window[0])))}
                raise error
            window.append(now)

    def new_password_hash(self, password: str) -> str:
        with self.password_lock:
            return hash_password(password)

    def verify_password(self, password: str, salt: bytes, expected: bytes) -> bool:
        try:
            with self.password_lock:
                return hmac.compare_digest(password_digest(password, salt), expected)
        except UnicodeError:
            return False

    def login(self, db, username: str, password: str, previous: str | None) -> tuple[str, Session]:
        from .models import Account

        self.limit("login", 60)
        name = login_key(username)
        self.limit("login:" + name, 8)
        if db.scalar(
            select(Account.id)
            .where(Account.role == "admin", (Account.legacy_source.is_(None)) | (Account.legacy_source != "demo"))
            .limit(1)
        ) is None:
            raise ApiError(503, "admin_unconfigured", "Quản trị viên cần chạy lệnh khởi tạo tài khoản trên máy chủ.")
        account = db.scalar(select(Account).where(Account.login_key == name, Account.status != "rejected"))
        salt, expected = self.parse_hash(account.password_hash, account.role) if account else self.dummy_hash
        db.expunge_all()
        db.rollback()
        password_ok = self.verify_password(password, salt, expected)
        if not password_ok or account is None:
            raise ApiError(401, "invalid_credentials", "Tên đăng nhập hoặc mật khẩu không đúng.")
        current = db.get(Account, account.id)
        if current is None or current.credentials_version != account.credentials_version:
            raise ApiError(401, "invalid_credentials", "Tên đăng nhập hoặc mật khẩu không đúng.")
        if current.status in {"pending", "approved"}:
            raise ApiError(403, "account_pending", "Tài khoản đang chờ Admin xác minh và phê duyệt. Sau khi duyệt, bạn đăng nhập ngay; không cần mã kích hoạt.")
        if current.status != "active":
            raise ApiError(403, "account_disabled", "Tài khoản đã bị vô hiệu hóa.")

        token = token_urlsafe(32)
        now = monotonic()
        with self.lock:
            self.sessions = {key: value for key, value in self.sessions.items() if value.expires > now}
            if previous:
                self.sessions.pop(self.token_digest(previous), None)
            if len(self.sessions) >= 1024:
                del self.sessions[next(iter(self.sessions))]
            active = Session(current.username, current.role, now + SESSION_SECONDS, current.id,
                             current.credentials_version, current.legacy_roster,
                             current.legacy_source == "demo")
            self.sessions[self.token_digest(token)] = active
        return token, active

    @staticmethod
    def token_digest(token: str):
        return sha256(token.encode("utf-8")).digest()

    def logout(self, token: str | None):
        if token:
            active = self.session(token)
            with account_gate(active.account_id if active else None):
                with self.lock:
                    self.sessions.pop(self.token_digest(token), None)

    def session(self, token: str | None) -> Session | None:
        if token:
            digest = self.token_digest(token)
            with self.lock:
                active = self.sessions.get(digest)
                if active and active.expires <= monotonic():
                    del self.sessions[digest]
                    return None
                return active
        return None


def validate_actor(db, active: Session, roles=None):
    from .models import Account
    account = db.get(Account, active.account_id, populate_existing=True)
    if (not account or account.status != 'active' or account.role != active.role
            or account.credentials_version != active.credentials_version):
        raise ApiError(401, 'authentication_required', 'Quyền truy cập đã thay đổi. Hãy đăng nhập lại.')
    if roles and account.role not in roles:
        raise ApiError(403, 'role_required', 'Tài khoản không có quyền thực hiện thao tác này.')
    return account


def require_session(request: Request) -> Session:
    from .database import SessionLocal
    from .models import Account
    from .services.demo import is_demo_write_allowed

    security: AdminSecurity = request.app.state.admin_security
    token = request.cookies.get(COOKIE_NAME)
    active = security.session(token)
    if active:
        with SessionLocal() as db:
            account = db.get(Account, active.account_id)
            is_demo_account = bool(account and account.legacy_source == "demo")
            if (account and account.status == "active" and account.credentials_version == active.credentials_version
                    and account.role == active.role and is_demo_account == active.is_demo):
                if active.is_demo and request.method in WRITE_METHODS and not is_demo_write_allowed(request.method, request.url.path):
                    raise ApiError(
                        403,
                        "demo_account_restricted",
                        "Tài khoản Demo chỉ có quyền xem dữ liệu minh họa và trải nghiệm điểm danh thử; không thể thay đổi hoặc xóa dữ liệu hệ thống.",
                    )
                return active
        security.logout(token)
    raise ApiError(401, "authentication_required", "Hãy đăng nhập để tiếp tục.")


Authenticated = Annotated[Session, Depends(require_session)]


def require_roster_manager(request: Request, active: Authenticated) -> Session:
    if active.role not in {"admin", "teacher"}:
        raise ApiError(403, "roster_access_required", "Tài khoản cần quyền quản lý sinh viên.")
    request.app.state.admin_security.limit("admin_api", 300)
    return active


RosterManager = Annotated[Session, Depends(require_roster_manager)]


def require_admin(active: RosterManager) -> Session:
    if active.role != "admin":
        raise ApiError(403, "admin_required", "Tài khoản cần quyền quản trị.")
    return active


class ApiProtection:
    def __init__(self, app, trusted_origins: tuple[str, ...]):
        self.app = app
        self.trusted_origins = trusted_origins

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        body_limit = None
        if request.method in WRITE_METHODS:
            origin = request.headers.get("origin")
            same_origin = f"{request.url.scheme}://{request.url.netloc}"
            if request.headers.get("sec-fetch-site") == "cross-site" or (
                origin and origin != same_origin and origin not in self.trusted_origins
            ):
                response = error_response(403, "origin_denied", "Nguồn yêu cầu không được phép.",
                                          headers=AUTH_RESPONSE_HEADERS)
                await response(scope, receive, send)
                return
            if not IMAGE_PATH.fullmatch(scope["path"]):
                path = scope["path"].rstrip("/")
                if path in IMPORT_PATHS:
                    body_limit = MAX_IMPORT_REQUEST_BYTES
                elif FRAME_PATH.fullmatch(path):
                    body_limit = MAX_FRAME_REQUEST_BYTES
                elif LIVE_FRAME_PATH.fullmatch(path):
                    body_limit = MAX_LIVE_FRAME_BYTES + 16 * 1024
                else:
                    body_limit = 4096 if path.startswith("/api/auth/") else 65536
                length = request.headers.get("content-length", "")
                if length.isdecimal() and (len(length) > 10 or int(length) > body_limit):
                    response = error_response(413, "request_too_large", "Yêu cầu vượt quá dung lượng.",
                                              headers=AUTH_RESPONSE_HEADERS)
                    await response(scope, receive, send)
                    return

        total = 0

        async def bounded_receive():
            nonlocal total
            message = await receive()
            if body_limit is not None:
                total += len(message.get("body", b""))
                if total > body_limit:
                    raise ApiError(413, "request_too_large", "Yêu cầu vượt quá dung lượng.")
            return message

        async def private_send(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "private, no-store"
            await send(message)

        await self.app(scope, bounded_receive, private_send)
