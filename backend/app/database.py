import os
import unicodedata

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings
from .migrations import migrate_academic_schema


class Base(DeclarativeBase):
    pass


engine = create_engine(URL.create("sqlite", database=str(settings.database_path)), hide_parameters=True)
SessionLocal = sessionmaker(bind=engine)


def search_key(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    return "".join(char for char in normalized if not unicodedata.combining(char))


@event.listens_for(engine, "connect")
def enable_sqlite_foreign_keys(connection, _record):
    connection.create_function("search_key", 1, search_key, deterministic=True)
    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = ON")
        if os.getenv("STORAGE_LOCK_MODE", "").strip().lower() == "cloud_run_single_instance":
            # Cloud Storage FUSE does not support WAL shared-memory mmap; DELETE + FULL guarantees atomic durability.
            cursor.execute("PRAGMA journal_mode = DELETE")
            cursor.execute("PRAGMA synchronous = FULL")
            cursor.execute("PRAGMA busy_timeout = 5000")
    finally:
        cursor.close()


def init_db() -> None:
    from . import models  # Registers model metadata.
    from .restore_backup import assert_restoration_ready
    assert_restoration_ready(settings.database_path)

    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    migrate_academic_schema(engine, Base.metadata)


def get_db():
    with SessionLocal() as session:
        yield session


def begin_write(session):
    session.execute(text("BEGIN IMMEDIATE"))
