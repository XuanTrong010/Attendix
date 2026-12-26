"""Fail-closed Railway configuration; never creates keys or imports laptop data."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Mapping


@dataclass(frozen=True)
class ProductionConfig:
    volume: Path
    database: Path
    frontend: Path
    hostname: str


def validate_environment(env: Mapping[str, str]) -> ProductionConfig:
    volume_text = env.get("RAILWAY_VOLUME_MOUNT_PATH", "")
    if not volume_text or not Path(volume_text).is_absolute():
        raise RuntimeError("Attach a persistent Railway volume before starting production.")
    volume = Path(volume_text).resolve()
    if not volume.is_dir() or not os.path.ismount(volume):
        raise RuntimeError("The persistent volume is not mounted; refusing ephemeral storage.")
    database = Path(env.get("DATABASE_PATH", ""))
    if not database.is_absolute() or not database.resolve().is_relative_to(volume) or database.resolve() == volume:
        raise RuntimeError("DATABASE_PATH must be a file inside the persistent volume.")
    if database.is_symlink():
        raise RuntimeError("A symlink cannot be used as the production database.")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", env.get("FACE_DATA_KEY", "")):
        raise RuntimeError("Configure the existing FACE_DATA_KEY securely; no key is generated automatically.")
    hostname = (env.get("PUBLIC_HOSTNAME") or env.get("RAILWAY_PUBLIC_DOMAIN") or "").strip().lower()
    if len(hostname) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", hostname):
        raise RuntimeError("Configure one exact production hostname, without scheme, port or wildcard.")
    frontend = Path(env.get("FRONTEND_DIST", "/app/frontend/dist")).resolve()
    if not (frontend / "index.html").is_file() or volume.is_relative_to(frontend) or frontend.is_relative_to(volume):
        raise RuntimeError("The production frontend must be built and separate from persistent/private data.")
    return ProductionConfig(volume, database.resolve(), frontend, hostname)


def apply_environment(config: ProductionConfig):
    os.environ["DATABASE_PATH"] = str(config.database)
    os.environ["ADMIN_COOKIE_SECURE"] = "1"
    exact_origin = "https://" + config.hostname
    os.environ["CORS_ORIGINS"] = exact_origin
    os.environ["REMOTE_VISION_ALLOWED_ORIGINS"] = exact_origin
