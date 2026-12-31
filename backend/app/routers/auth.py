from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from ..config import settings
from ..models import Account, Student
from ..schemas.management import Code, Name
from ..security import Authenticated, COOKIE_NAME, SESSION_SECONDS
from ..services import accounts
from ..services import demo as demo_service
from .management import Db


router = APIRouter(prefix="/auth", tags=["auth"])


def session_view(active):
    result = {"username": active.username, "role": active.role, "is_demo": bool(getattr(active, "is_demo", False))}
    if active.role == "teacher":
        result["legacy_roster"] = False
    return result


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=256)


class RegisterInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_code: Code
    full_name: Name
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(min_length=12, max_length=256)


class ActivationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    code: str = Field(min_length=32, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    password: SecretStr = Field(min_length=12, max_length=256)


class RegistrationStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=256)


class PasswordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr = Field(min_length=1, max_length=256)
    new_password: SecretStr = Field(min_length=12, max_length=256)


@router.get("/status")
def auth_status(db: Db):
    configured = accounts.admin_exists(db)
    return {
        "configured": configured,
        "demo_autofill": demo_service.demo_autofill_payload(db) if configured else {"enabled": False},
    }


@router.post("/login")
def login(body: LoginInput, request: Request, response: Response, db: Db):
    security = request.app.state.admin_security
    token, active = security.login(db, body.username, body.password.get_secret_value(),
                                   request.cookies.get(COOKIE_NAME))
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict",
        secure=settings.admin_cookie_secure, path="/api",
    )
    return session_view(active)


@router.get("/session")
def get_session(active: Authenticated):
    return session_view(active)


@router.get("/profile")
def profile(db: Db, active: Authenticated):
    account = db.get(Account, active.account_id)
    student = db.get(Student, account.student_id) if account.student_id else None
    return {**session_view(active), "full_name": (student.full_name if student else account.full_name) or active.username}


@router.put("/password", status_code=204)
def change_password(body: PasswordInput, request: Request, db: Db, active: Authenticated):
    security = request.app.state.admin_security
    security.limit(f"password_change:{active.account_id}", 5)
    accounts.change_password(db, active, body.current_password.get_secret_value(), body.new_password.get_secret_value(), security)
    return logout(request)


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.app.state.admin_security.logout(request.cookies.get(COOKIE_NAME))
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/api", httponly=True, samesite="strict",
                           secure=settings.admin_cookie_secure)
    return response


@router.post("/register", status_code=202)
def register(body: RegisterInput, request: Request, db: Db):
    security = request.app.state.admin_security
    security.limit("student_registration", 20)
    return accounts.register(db, body, security.new_password_hash)


@router.post("/activate", status_code=204)
def activate(body: ActivationInput, request: Request, db: Db):
    from ..errors import ApiError
    raise ApiError(410, "activation_retired", "Không còn dùng mã kích hoạt. Admin duyệt tài khoản; sau đó đăng nhập ngay bằng mật khẩu đã đăng ký.")


@router.post("/registration-status")
def registration_status(body: RegistrationStatusInput, request: Request, db: Db):
    return accounts.registration_status(db, body.email, body.password.get_secret_value(), request.app.state.admin_security)
