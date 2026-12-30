"""Consistent startup snapshots while the single production process owns the volume."""
from contextlib import contextmanager
from datetime import datetime, timezone
import errno
import hashlib
import os
from pathlib import Path
import shutil
from uuid import uuid4
from .storage_permissions import protect_directory


@contextmanager
def volume_lock(volume: Path, *, allow_unsupported_flock: bool = False):
    lock_path = volume / ".campuscheck.lock"
    if lock_path.is_symlink():
        raise RuntimeError("Cannot lock a symlinked volume marker.")
    stream = lock_path.open("a+b")
    locked = False
    try:
        if os.name == "nt":
            import msvcrt
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            locked = True
        else:
            import fcntl
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except OSError as exc:
                if allow_unsupported_flock and exc.errno in {errno.ENOTSUP, errno.ENOSYS, errno.EOPNOTSUPP}:
                    # Cloud Storage FUSE (gcsfuse) with max-instances=1 does not implement POSIX flock.
                    locked = False
                else:
                    raise
        yield
    except (BlockingIOError, PermissionError) as exc:
        raise RuntimeError("The volume is busy; run only one production worker/replica.") from exc
    finally:
        if locked:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_UN)
        stream.close()


def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def create_snapshot(database: Path, volume: Path, *, key_hex=None, relax_disk_check: bool = False) -> Path | None:
    if not database.is_file():
        return None
    photos = database.with_name(database.name + ".face-images")
    files = list(photos.rglob("*")) if photos.exists() else []
    if photos.is_symlink() or any(file.is_symlink() for file in files):
        raise RuntimeError("Cannot snapshot a symlinked photo store.")
    required = database.stat().st_size + sum(file.stat().st_size for file in files if file.is_file()) + 16 * 1024 * 1024
    usage = shutil.disk_usage(volume)
    if not (relax_disk_check and usage.total == 0) and usage.free < required:
        raise RuntimeError("Insufficient backup space; data is preserved and migration is refused.")
    backup_root = volume / "backups"
    if backup_root.is_symlink():
        raise RuntimeError("Cannot snapshot into a symlinked backup directory.")
    backup_root.mkdir(exist_ok=True)
    protect_directory(backup_root)
    days = int(os.getenv('BACKUP_RETENTION_DAYS', '30'))
    if not 1 <= days <= 365:
        raise RuntimeError('BACKUP_RETENTION_DAYS must be between 1 and 365; existing backups preserved.')
    target = backup_root / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8])
    target.mkdir(parents=True)
    protect_directory(target)
    from .backup_archive import encrypt_archive
    encrypt_archive(target, database, [(p, photos.name+'/'+p.relative_to(photos).as_posix()) for p in files if p.is_file()],
                    key_hex=key_hex, retention_days=days)
    # Never deletes snapshots or writes the encryption key to the volume.
    return target
