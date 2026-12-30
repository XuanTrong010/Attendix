"""Fail-closed production configuration for Railway and Google Cloud Run.

Never generates encryption keys automatically or imports laptop/other-environment data.
Preserves 100% backward compatibility with Railway while adding dedicated Google Cloud Run
persistent volume mount, dynamic domain binding, and single-instance GCS FUSE support.
"""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Mapping
from urllib.parse import urlparse


HOSTNAME_PATTERN = re.compile(
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?"
)
VALID_STORAGE_LOCK_MODES = frozenset({"posix", "cloud_run_single_instance"})


@dataclass(frozen=True)
class ProductionConfig:
    volume: Path
    database: Path
    frontend: Path
    hostname: str
    platform: str = "railway"
    storage_lock_mode: str = "posix"
    allow_assigned_run_app: bool = False


def _normalize_hostname(raw: str) -> str:
    value = (raw or "").strip().lower()
    if not value:
        return ""
    if value.startswith(("http://", "https://")):
        parsed = urlparse(value)
        if parsed.port is not None:
            return ""
        value = (parsed.hostname or "").strip().lower()
    return value.rstrip("/")


def validate_environment(env: Mapping[str, str]) -> ProductionConfig:
    is_cloud_run = bool((env.get("K_SERVICE") or "").strip())
    platform = "cloud_run" if is_cloud_run else "railway"

    volume_text = (
        env.get("DATA_VOLUME_MOUNT_PATH")
        or env.get("RAILWAY_VOLUME_MOUNT_PATH")
        or ""
    ).strip()
    if not volume_text or not Path(volume_text).is_absolute():
        raise RuntimeError(
            "Attach a persistent volume (DATA_VOLUME_MOUNT_PATH or RAILWAY_VOLUME_MOUNT_PATH) "
            "before starting production."
        )
    volume = Path(volume_text).resolve()
    if not volume.is_dir() or not os.path.ismount(volume):
        raise RuntimeError("The persistent volume is not mounted; refusing ephemeral storage.")

    database = Path((env.get("DATABASE_PATH") or "").strip())
    if not database.is_absolute() or not database.resolve().is_relative_to(volume) or database.resolve() == volume:
        raise RuntimeError("DATABASE_PATH must be a file inside the persistent volume.")
    if database.is_symlink():
        raise RuntimeError("A symlink cannot be used as the production database.")

    if not re.fullmatch(r"[0-9a-fA-F]{64}", (env.get("FACE_DATA_KEY") or "").strip()):
        raise RuntimeError("Configure the existing FACE_DATA_KEY securely; no key is generated automatically.")

    storage_lock_mode = (env.get("STORAGE_LOCK_MODE") or "").strip().lower()
    if not storage_lock_mode:
        storage_lock_mode = "cloud_run_single_instance" if is_cloud_run else "posix"
    if storage_lock_mode not in VALID_STORAGE_LOCK_MODES:
        raise RuntimeError("STORAGE_LOCK_MODE must be 'posix' or 'cloud_run_single_instance'.")
    if storage_lock_mode == "cloud_run_single_instance" and not is_cloud_run:
        raise RuntimeError("STORAGE_LOCK_MODE=cloud_run_single_instance is restricted to Cloud Run.")

    raw_hostname = (
        (env.get("PUBLIC_HOSTNAME") or "").strip()
        or (env.get("PUBLIC_URL") or "").strip()
        or (env.get("RAILWAY_PUBLIC_DOMAIN") or "").strip()
    )
    hostname = _normalize_hostname(raw_hostname)
    allow_assigned_run_app = is_cloud_run and (env.get("CLOUD_RUN_ALLOW_ASSIGNED_HOST", "").strip().lower() in {"1", "true", "yes"})

    if hostname:
        if len(hostname) > 253 or not HOSTNAME_PATTERN.fullmatch(hostname):
            raise RuntimeError("Configure one exact production hostname, without scheme, port or wildcard.")
    elif not allow_assigned_run_app:
        raise RuntimeError("Configure one exact production hostname, without scheme, port or wildcard.")

    frontend = Path((env.get("FRONTEND_DIST") or "/app/frontend/dist").strip()).resolve()
    if not (frontend / "index.html").is_file() or volume.is_relative_to(frontend) or frontend.is_relative_to(volume):
        raise RuntimeError("The production frontend must be built and separate from persistent/private data.")

    return ProductionConfig(
        volume=volume,
        database=database.resolve(),
        frontend=frontend,
        hostname=hostname,
        platform=platform,
        storage_lock_mode=storage_lock_mode,
        allow_assigned_run_app=allow_assigned_run_app,
    )


def apply_environment(config: ProductionConfig):
    os.environ["DATABASE_PATH"] = str(config.database)
    os.environ["ADMIN_COOKIE_SECURE"] = "1"
    if config.hostname:
        exact_origin = "https://" + config.hostname
        os.environ["CORS_ORIGINS"] = exact_origin
        os.environ["REMOTE_VISION_ALLOWED_ORIGINS"] = exact_origin
    else:
        # Initial Cloud Run bootstrap before PUBLIC_HOSTNAME is pinned: never inherit localhost or old origins.
        os.environ["CORS_ORIGINS"] = ""
        os.environ["REMOTE_VISION_ALLOWED_ORIGINS"] = ""
