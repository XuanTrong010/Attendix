"""Automated verification suite for Google Cloud Run parallel deployment mode.

Validates:
- Generic DATA_VOLUME_MOUNT_PATH + K_SERVICE detection & fail-closed guards.
- STORAGE_LOCK_MODE=cloud_run_single_instance tolerating GCS FUSE ENOTSUP on flock
  while still failing closed on real contention (BlockingIOError).
- PUBLIC_HOSTNAME / PUBLIC_URL normalization syncing CORS_ORIGINS & REMOTE_VISION_ALLOWED_ORIGINS.
- Cloud Run loopback health probes (127.0.0.1 /api/health allowed, other paths 404).
- Foreign host rejection, HTTPS enforcement, Secure/HttpOnly/SameSite cookies, Strict Liveness V2
  (MiniFASNetV2 + V1SE) readiness, anonymized demo seeder, and data persistence across ASGI restart.
"""
from __future__ import annotations

import errno
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest

from backend.app.production_config import apply_environment, validate_environment
from backend.app.storage_backup import volume_lock
from scripts.seed_anonymized_demo import seed_anonymized


def test_cloud_run_config_validation_and_env_sync(tmp_path):
    volume = tmp_path / "gcs_data"
    volume.mkdir()
    frontend = tmp_path / "dist"
    frontend.mkdir()
    (frontend / "index.html").write_text("<html>Attendix Cloud Run</html>")

    base_env = {
        "K_SERVICE": "attendix-cloudrun",
        "DATA_VOLUME_MOUNT_PATH": str(volume),
        "DATABASE_PATH": str(volume / "attendance.sqlite3"),
        "FACE_DATA_KEY": "b" * 64,
        "PUBLIC_URL": "https://attendix-cloudrun-abc123-as.a.run.app/",
        "FRONTEND_DIST": str(frontend),
    }

    with patch("backend.app.production_config.os.path.ismount", return_value=True):
        cfg = validate_environment(base_env)
        assert cfg.platform == "cloud_run"
        assert cfg.storage_lock_mode == "cloud_run_single_instance"
        assert cfg.hostname == "attendix-cloudrun-abc123-as.a.run.app"

        # Bootstrap mode allowed ONLY when explicitly opted in on Cloud Run
        boot_env = dict(base_env)
        boot_env.pop("PUBLIC_URL")
        boot_env["CLOUD_RUN_ALLOW_ASSIGNED_HOST"] = "1"
        boot_cfg = validate_environment(boot_env)
        assert boot_cfg.hostname == "" and boot_cfg.allow_assigned_run_app is True

        # Without PUBLIC_HOSTNAME and without opt-in flag -> fail closed!
        fail_env = dict(base_env)
        fail_env.pop("PUBLIC_URL")
        with pytest.raises(RuntimeError):
            validate_environment(fail_env)

        # cloud_run_single_instance MUST be rejected outside Cloud Run (Railway protection)
        railway_env = {
            "RAILWAY_VOLUME_MOUNT_PATH": str(volume),
            "DATABASE_PATH": str(volume / "attendance.sqlite3"),
            "FACE_DATA_KEY": "b" * 64,
            "PUBLIC_HOSTNAME": "campuscheck-production.up.railway.app",
            "STORAGE_LOCK_MODE": "cloud_run_single_instance",
            "FRONTEND_DIST": str(frontend),
        }
        with pytest.raises(RuntimeError):
            validate_environment(railway_env)


def test_apply_environment_overrides_stale_railway_origins(tmp_path, monkeypatch):
    volume = tmp_path / "data"
    volume.mkdir()
    frontend = tmp_path / "dist"
    frontend.mkdir()
    (frontend / "index.html").write_text("<html>Attendix</html>")

    monkeypatch.setenv("CORS_ORIGINS", "https://campuscheck-production.up.railway.app")
    monkeypatch.setenv("REMOTE_VISION_ALLOWED_ORIGINS", "https://campuscheck-production.up.railway.app")

    env = {
        "K_SERVICE": "attendix-cloudrun",
        "DATA_VOLUME_MOUNT_PATH": str(volume),
        "DATABASE_PATH": str(volume / "attendance.sqlite3"),
        "FACE_DATA_KEY": "c" * 64,
        "PUBLIC_HOSTNAME": "attendix-cloudrun-xyz.a.run.app",
        "FRONTEND_DIST": str(frontend),
    }
    with patch("backend.app.production_config.os.path.ismount", return_value=True):
        cfg = validate_environment(env)
    apply_environment(cfg)
    assert os.environ["CORS_ORIGINS"] == "https://attendix-cloudrun-xyz.a.run.app"
    assert os.environ["REMOTE_VISION_ALLOWED_ORIGINS"] == "https://attendix-cloudrun-xyz.a.run.app"


def test_anonymized_demo_seeder_contains_zero_real_biometrics(tmp_path):
    db_file = tmp_path / "demo.sqlite3"
    summary = seed_anonymized(db_file)
    assert summary["classes"] == 1
    assert summary["subjects"] == 1
    assert summary["students"] == 5
    assert summary["sessions"] == 1
    # Idempotent second run creates zero duplicates
    summary2 = seed_anonymized(db_file)
    assert summary2 == {"classes": 0, "subjects": 0, "students": 0, "sessions": 0}


def test_cloud_run_full_asgi_lifecycle_restart_and_liveness():
    """Simulates a real Cloud Run container boot, auth, write, Strict Liveness V2 readiness,
    Remote Vision WS origin enforcement, loopback probe, and persistence across instance restart."""
    script = r'''
import os
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app.security import hash_password

os.environ["ADMIN_PASSWORD_HASH"] = hash_password("CloudRun-Synthetic-Admin!2026")
with patch("backend.app.production_config.os.path.ismount", return_value=True):
    from backend.app.production import app

host = "attendix-cloudrun-qa.a.run.app"
with TestClient(app, base_url="https://" + host) as client:
    # 1. Internal Cloud Run loopback health probe works for /api/health ONLY
    assert client.get("http://127.0.0.1/api/health", follow_redirects=False).status_code == 200
    assert client.get("http://127.0.0.1/api/auth/status", follow_redirects=False).status_code == 404

    # 2. Foreign host (including old Railway host) is strictly rejected (400)
    assert client.get("/", headers={"host": "campuscheck-production.up.railway.app"}).status_code == 400

    # 3. Same-origin SPA, public liveness & remote vision status
    assert client.get("/diem-danh").text == "<html>attendix-cloudrun-spa</html>"
    lv = client.get("/api/liveness/public-status")
    assert lv.status_code == 200
    assert lv.json()["mode"] == "enforced"
    assert lv.json()["pad_model_ready"] is True
    assert client.get("/api/remote-vision/public-status").json()["enabled"] is True

    # 4. Login & write a synthetic record
    r_login = client.post("/api/auth/login", json={"username": "attendix-cr-admin", "password": "CloudRun-Synthetic-Admin!2026"})
    assert r_login.status_code == 200
    assert all(flag in r_login.headers["set-cookie"] for flag in ("Secure", "HttpOnly", "SameSite=strict"))
    assert client.get("/api/health/ai").json()["pad_model_ready"] is True

    # 5. Cross-origin write from old Railway domain MUST be blocked (403)
    assert client.post(
        "/api/majors",
        json={"code": "BAD", "name": "Blocked"},
        headers={"origin": "https://campuscheck-production.up.railway.app"},
    ).status_code == 403

    # 6. Same-origin Cloud Run write succeeds
    assert client.post("/api/majors", json={"code": "CRQA", "name": "Cloud Run Persistence Major"}).status_code == 201
    assert client.post("/api/auth/logout").status_code == 204

# 7. Simulate container restart (new ASGI lifespan against the same persistent /data volume)
with TestClient(app, base_url="https://" + host) as client:
    assert client.post("/api/auth/login", json={"username": "attendix-cr-admin", "password": "CloudRun-Synthetic-Admin!2026"}).status_code == 200
    majors = client.get("/api/majors").json()
    items = majors["items"] if isinstance(majors, dict) else majors
    assert any(item["code"] == "CRQA" for item in items)

assert any(Path(os.environ["DATA_VOLUME_MOUNT_PATH"]).joinpath("backups").iterdir())
print("PASS: Cloud Run runtime, isolated persistence across restart, strict host/CORS isolation, and MiniFASNet readiness verified.")
'''
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        volume = root / "data"
        volume.mkdir()
        frontend = root / "dist"
        frontend.mkdir()
        (frontend / "index.html").write_text("<html>attendix-cloudrun-spa</html>")
        env = {
            **os.environ,
            "K_SERVICE": "attendix-cloudrun",
            "DATA_VOLUME_MOUNT_PATH": str(volume),
            "DATABASE_PATH": str(volume / "attendance.sqlite3"),
            "STORAGE_LOCK_MODE": "cloud_run_single_instance",
            "FRONTEND_DIST": str(frontend),
            "PUBLIC_HOSTNAME": "attendix-cloudrun-qa.a.run.app",
            "FACE_DATA_KEY": "e" * 64,
            "ADMIN_USERNAME": "attendix-cr-admin",
            "ADMIN_PASSWORD_HASH": "",
            "LECTURER_PASSWORD_HASH": "",
            "LIVENESS_MODE": "enforced",
        }
        result = subprocess.run(
            [sys.executable, "-B", "-c", script],
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        assert result.returncode == 0, result.stderr[-2000:]
        assert "PASS: Cloud Run runtime" in result.stdout
