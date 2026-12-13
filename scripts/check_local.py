"""Read-only checks for existing local data, authentication, encryption and AI models."""

from contextlib import closing
import sqlite3
import sys

from backend.app.config import settings
from backend.app.errors import ApiError
from backend.app.face_crypto import FaceCipher
from backend.app.services.ai_runtime import FaceRuntime
from backend.app.setup_security import inspect_face_storage


def main():
    if not settings.database_path.is_file():
        raise SystemExit("Initialize CampusCheck and its first admin before starting CampusCheck locally.")
    if not settings.face_data_key:
        raise SystemExit("Configure FACE_DATA_KEY with setup_security --face-key before starting CampusCheck locally.")
    try:
        cipher = FaceCipher(settings.face_data_key)
        inspect_face_storage(cipher)
        with closing(sqlite3.connect(settings.database_path.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise SystemExit("Database integrity check failed. Check the local application first.")
            admin = db.execute("SELECT 1 FROM accounts WHERE role='admin' AND status='active' LIMIT 1").fetchone()
            if admin is None:
                raise SystemExit("An active admin account is required before starting CampusCheck locally.")
        runtime = FaceRuntime()
        runtime.get().close()
    except (ApiError, RuntimeError, sqlite3.Error, OSError, ValueError):
        raise SystemExit("Local security or AI check failed. Check the key, database and model setup locally.") from None
    print("PASS: active admin, existing encryption key, private photo store, database and AI models.")


if __name__ == "__main__":
    sys.exit(main())
