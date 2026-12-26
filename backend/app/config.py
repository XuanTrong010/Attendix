from dataclasses import dataclass, field
from pathlib import Path
import os

from dotenv import dotenv_values, load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(ENV_PATH, encoding="utf-8-sig")

database_path = (PROJECT_ROOT / os.getenv(
    "DATABASE_PATH", "backend/data/attendance.sqlite3"
)).resolve()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int((value or "").strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


def _parse_csv(value: str | None, default: tuple[str, ...] = ()) -> tuple[str, ...]:
    if value is None:
        return default
    items = tuple(item.strip() for item in value.split(",") if item.strip())
    return items if items else default


DEFAULT_STUN_URLS = (
    "stun:stun.l.google.com:19302",
    "stun:stun1.l.google.com:19302",
)


@dataclass(frozen=True)
class Settings:
    database_path: Path
    cors_origins: tuple[str, ...]
    admin_username: str
    admin_password_hash: str = field(repr=False)
    lecturer_username: str
    lecturer_password_hash: str = field(repr=False)
    admin_cookie_secure: bool
    face_data_key: str = field(repr=False)
    face_detector_path: str
    face_recognizer_path: str
    face_threshold: str
    lecturer_attendance_classes: frozenset[str]
    attendance_offset_minutes: int
    remote_vision_enabled: bool = True
    remote_vision_pairing_ttl_seconds: int = 300
    remote_vision_reconnect_grace_seconds: int = 60
    remote_vision_allowed_origins: tuple[str, ...] = ()
    remote_vision_stun_urls: tuple[str, ...] = DEFAULT_STUN_URLS
    remote_vision_turn_urls: tuple[str, ...] = ()
    remote_vision_turn_shared_secret: str = field(default="", repr=False)
    remote_vision_turn_ttl_seconds: int = 600
    remote_vision_cf_turn_key_id: str = ""
    remote_vision_cf_turn_api_token: str = field(default="", repr=False)
    liveness_enabled: bool = True
    liveness_mode: str = "enforced"
    passive_liveness_enabled: bool = True
    active_liveness_enabled: bool = True

    @property
    def face_image_dir(self) -> Path:
        return self.database_path.with_name(f"{self.database_path.name}.face-images")


_cors_origins = tuple(
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
)

settings = Settings(
    database_path=database_path,
    cors_origins=_cors_origins,
    admin_username=os.getenv("ADMIN_USERNAME", "admin").strip(),
    admin_password_hash=os.getenv("ADMIN_PASSWORD_HASH", "").strip(),
    lecturer_username=os.getenv("LECTURER_USERNAME", "lecturer").strip(),
    lecturer_password_hash=os.getenv("LECTURER_PASSWORD_HASH", "").strip(),
    admin_cookie_secure=os.getenv("ADMIN_COOKIE_SECURE", "0") == "1",
    # An empty shell variable must not hide a key stored by the setup command.
    face_data_key=(os.getenv("FACE_DATA_KEY", "").strip()
                   or (dotenv_values(ENV_PATH, encoding="utf-8-sig").get("FACE_DATA_KEY") or "").strip()),
    face_detector_path=os.getenv("FACE_DETECTOR_PATH", "").strip(),
    face_recognizer_path=os.getenv("FACE_RECOGNIZER_PATH", "").strip(),
    face_threshold=os.getenv("FACE_RECOGNITION_THRESHOLD", "0.363").strip(),
    # Deprecated compatibility input; never grants teacher permissions.
    lecturer_attendance_classes=frozenset(
        code.strip().upper() for code in os.getenv("LECTURER_ATTENDANCE_CLASSES", "").split(",") if code.strip()
    ),
    attendance_offset_minutes=int(os.getenv("ATTENDANCE_UTC_OFFSET_MINUTES", "420")),
    remote_vision_enabled=_parse_bool(os.getenv("REMOTE_VISION_ENABLED"), default=True),
    remote_vision_pairing_ttl_seconds=_parse_int(os.getenv("REMOTE_VISION_PAIRING_TTL_SECONDS"), 300, 60, 900),
    remote_vision_reconnect_grace_seconds=_parse_int(os.getenv("REMOTE_VISION_RECONNECT_GRACE_SECONDS"), 60, 15, 300),
    remote_vision_allowed_origins=_parse_csv(os.getenv("REMOTE_VISION_ALLOWED_ORIGINS"), default=_cors_origins),
    remote_vision_stun_urls=_parse_csv(os.getenv("REMOTE_VISION_STUN_URLS"), default=DEFAULT_STUN_URLS),
    remote_vision_turn_urls=_parse_csv(os.getenv("REMOTE_VISION_TURN_URLS"), default=()),
    remote_vision_turn_shared_secret=os.getenv("REMOTE_VISION_TURN_SHARED_SECRET", "").strip(),
    remote_vision_turn_ttl_seconds=_parse_int(os.getenv("REMOTE_VISION_TURN_TTL_SECONDS"), 600, 60, 3600),
    remote_vision_cf_turn_key_id=(
        os.getenv("REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID")
        or os.getenv("CLOUDFLARE_TURN_KEY_ID")
        or ""
    ).strip(),
    remote_vision_cf_turn_api_token=(
        os.getenv("REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN")
        or os.getenv("CLOUDFLARE_TURN_API_TOKEN")
        or ""
    ).strip(),
    liveness_enabled=_parse_bool(os.getenv("LIVENESS_ENABLED"), default=True),
    liveness_mode=(
        os.getenv("LIVENESS_MODE", "enforced").strip().lower()
        if os.getenv("LIVENESS_MODE", "enforced").strip().lower() in {"off", "advisory", "enforced"}
        else "enforced"
    ),
    passive_liveness_enabled=_parse_bool(os.getenv("PASSIVE_LIVENESS_ENABLED"), default=True),
    active_liveness_enabled=_parse_bool(os.getenv("ACTIVE_LIVENESS_ENABLED"), default=True),
)


def liveness_settings() -> dict:
    """Resolve current Hybrid Liveness feature flags with runtime env override support."""
    enabled = _parse_bool(os.getenv("LIVENESS_ENABLED"), default=settings.liveness_enabled)
    raw_mode = os.getenv("LIVENESS_MODE", settings.liveness_mode).strip().lower()
    mode = raw_mode if raw_mode in {"off", "advisory", "enforced"} else "enforced"
    if not enabled:
        mode = "off"
    passive_enabled = _parse_bool(os.getenv("PASSIVE_LIVENESS_ENABLED"), default=settings.passive_liveness_enabled)
    active_enabled = _parse_bool(os.getenv("ACTIVE_LIVENESS_ENABLED"), default=settings.active_liveness_enabled)
    return {
        "enabled": enabled,
        "mode": mode,
        "passive_enabled": passive_enabled and enabled,
        "active_enabled": active_enabled and enabled,
    }


def remote_vision_settings() -> dict:
    """Resolve current Remote Vision settings, allowing controlled runtime env overrides in tests."""
    enabled = _parse_bool(os.getenv("REMOTE_VISION_ENABLED"), default=settings.remote_vision_enabled)
    pairing_ttl = _parse_int(
        os.getenv("REMOTE_VISION_PAIRING_TTL_SECONDS"),
        settings.remote_vision_pairing_ttl_seconds,
        60,
        900,
    )
    reconnect_grace = _parse_int(
        os.getenv("REMOTE_VISION_RECONNECT_GRACE_SECONDS"),
        settings.remote_vision_reconnect_grace_seconds,
        15,
        300,
    )
    allowed_origins = _parse_csv(
        os.getenv("REMOTE_VISION_ALLOWED_ORIGINS"),
        default=settings.remote_vision_allowed_origins or settings.cors_origins,
    )
    stun_raw = os.getenv("REMOTE_VISION_STUN_URLS")
    stun_urls = (
        tuple(item.strip() for item in stun_raw.split(",") if item.strip())
        if stun_raw is not None
        else settings.remote_vision_stun_urls
    )
    turn_raw = os.getenv("REMOTE_VISION_TURN_URLS")
    turn_urls = (
        tuple(item.strip() for item in turn_raw.split(",") if item.strip())
        if turn_raw is not None
        else settings.remote_vision_turn_urls
    )
    turn_secret = (
        os.getenv("REMOTE_VISION_TURN_SHARED_SECRET", "").strip()
        if "REMOTE_VISION_TURN_SHARED_SECRET" in os.environ
        else settings.remote_vision_turn_shared_secret
    )
    turn_ttl = _parse_int(
        os.getenv("REMOTE_VISION_TURN_TTL_SECONDS"),
        settings.remote_vision_turn_ttl_seconds,
        60,
        3600,
    )
    if "REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID" in os.environ or "CLOUDFLARE_TURN_KEY_ID" in os.environ:
        cf_turn_key_id = (
            os.getenv("REMOTE_VISION_CLOUDFLARE_TURN_KEY_ID")
            or os.getenv("CLOUDFLARE_TURN_KEY_ID")
            or ""
        ).strip()
    else:
        cf_turn_key_id = settings.remote_vision_cf_turn_key_id
    if "REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN" in os.environ or "CLOUDFLARE_TURN_API_TOKEN" in os.environ:
        cf_turn_api_token = (
            os.getenv("REMOTE_VISION_CLOUDFLARE_TURN_API_TOKEN")
            or os.getenv("CLOUDFLARE_TURN_API_TOKEN")
            or ""
        ).strip()
    else:
        cf_turn_api_token = settings.remote_vision_cf_turn_api_token
    return {
        "enabled": enabled,
        "pairing_ttl_seconds": pairing_ttl,
        "reconnect_grace_seconds": reconnect_grace,
        "allowed_origins": allowed_origins,
        "stun_urls": stun_urls,
        "turn_urls": turn_urls,
        "turn_shared_secret": turn_secret,
        "turn_ttl_seconds": turn_ttl,
        "cf_turn_key_id": cf_turn_key_id,
        "cf_turn_api_token": cf_turn_api_token,
    }
if not -840 <= settings.attendance_offset_minutes <= 840:
    raise ValueError("ATTENDANCE_UTC_OFFSET_MINUTES must be between -840 and 840.")

frontend_dir = (PROJECT_ROOT / "frontend").resolve()
if database_path.is_relative_to(frontend_dir) or settings.face_image_dir.resolve().is_relative_to(frontend_dir):
    raise ValueError("DATABASE_PATH and the photo storage directory must be outside frontend/")
