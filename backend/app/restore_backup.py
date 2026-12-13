"""Verify/copy a snapshot into a NEW directory; never overwrite a live database."""
import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
from uuid import uuid4
from datetime import datetime, timezone, timedelta
import re

from .storage_backup import file_digest, volume_lock, protect_directory
from .backup_archive import decrypted_snapshot


def assert_restoration_ready(database):
    marker=database.parent/'restore-security.json'
    if not marker.exists():
        if database.parent.parent.name == 'restored':
            raise RuntimeError('Legacy/incomplete restored copy requires security reconciliation before activation.')
        return
    try:
        state=json.loads(marker.read_text(encoding='utf-8'))
        if state.get('complete') is not True or state.get('quarantined') or state.get('accounts_reconciled') is not True:
            raise ValueError()
    except (OSError,ValueError,TypeError):
        raise RuntimeError('Restored copy is incomplete/quarantined; activation is refused.') from None


def verify_snapshot(snapshot: Path, volume: Path) -> dict[str, str]:
    root = volume.resolve() / "backups"
    if snapshot.is_symlink() or snapshot.resolve().parent != root or not snapshot.is_dir():
        raise RuntimeError("Choose one existing snapshot directly inside the volume's backups directory.")
    if any(entry.is_symlink() for entry in snapshot.rglob("*")):
        raise RuntimeError("Symlinked snapshots cannot be restored.")
    metadata = json.loads((snapshot/'manifest.json').read_text(encoding='utf-8'))
    if metadata.get('version') == 2:
        with decrypted_snapshot(snapshot, volume) as (source, database):
            with closing(sqlite3.connect((source/database).as_uri()+'?mode=ro&immutable=1', uri=True)) as db:
                if db.execute('PRAGMA quick_check').fetchone() != ('ok',):
                    raise RuntimeError('Backup database integrity check failed.')
            return {p.relative_to(source).as_posix(): file_digest(p) for p in source.rglob('*') if p.is_file()}
    try:
        manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
        files = manifest["files"]
        if manifest["version"] != 1 or not isinstance(files, dict) or not files:
            raise ValueError()
        actual = {entry.relative_to(snapshot).as_posix() for entry in snapshot.rglob("*") if entry.is_file() and entry.name != "manifest.json"}
        normalized = {}
        for name, digest in files.items():
            # Windows snapshots also accept their original backslash separators.
            path = PurePosixPath(name.replace("\\", "/"))
            if path.is_absolute() or any(part in {".", ".."} or ":" in part for part in path.parts):
                raise ValueError()
            relative = path.as_posix()
            if relative in normalized or file_digest(snapshot / relative) != digest:
                raise ValueError()
            normalized[relative] = digest
        if set(normalized) != actual:
            raise ValueError()
        databases = [name for name in normalized if "/" not in name]
        if len(databases) != 1:
            raise ValueError()
        database = snapshot / databases[0]
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)) as connection:
            if connection.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError()
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error):
        raise RuntimeError("Snapshot integrity validation failed; original data was not changed.") from None
    return normalized


def withdrawal_ledger(snapshot_db: Path, snapshot: Path, current_database: Path | None):
    with closing(sqlite3.connect(snapshot_db.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not tables.intersection({"face_images", "face_profiles", "face_approvals"}):
        return set()
    with closing(sqlite3.connect(snapshot_db.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        if not any(db.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone()
                   for table in ('face_images','face_profiles','face_approvals') if table in tables):
            return set()
    if not {"face_reviews", "face_review_events"}.issubset(tables):
        raise RuntimeError("Legacy biometric snapshots require manual consent/revocation reconciliation before restore.")
    try:
        created = datetime.strptime(snapshot.name[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc)-created > timedelta(days=30):
            raise ValueError()
    except ValueError:
        raise RuntimeError("Biometric snapshot exceeds the 30-day restore window; manual reconciliation is required.") from None
    if current_database is None or not current_database.is_file() or current_database.is_symlink():
        raise RuntimeError("The current withdrawal ledger is required; do not restore biometrics without it.")
    with closing(sqlite3.connect(current_database.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        current_tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"face_reviews", "face_review_events"}.issubset(current_tables):
            raise RuntimeError("Current withdrawal ledger unavailable; restore refused.")
        return {row[0] for row in db.execute("SELECT student_id FROM face_reviews WHERE status IN ('withdrawn','deletion_requested') UNION SELECT student_id FROM face_review_events WHERE action IN ('withdraw_delete','delete_image','replace_image')")}


def _reconcile_accounts(restored_db, current_database, actor, *, quarantine=False):
    from .security import hash_password, login_key
    from secrets import token_urlsafe
    with closing(sqlite3.connect(restored_db)) as restored:
        restored.row_factory = sqlite3.Row
        tables = {r[0] for r in restored.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'accounts' not in tables:
            return  # Generic non-application backup; filesystem authorization applies.
        accounts = [dict(r) for r in restored.execute('SELECT * FROM accounts')]
        current_rows, current_classes, current_students, assignments = {}, {}, {}, []
        if not quarantine:
            if not current_database or not current_database.is_file() or current_database.is_symlink():
                raise RuntimeError('Current security ledger is required; use explicit quarantine recovery if lost.')
            with closing(sqlite3.connect(current_database.resolve().as_uri()+'?mode=ro', uri=True)) as current:
                current.row_factory = sqlite3.Row
                current_rows = {r['id']: dict(r) for r in current.execute('SELECT * FROM accounts')}
                admin = current_rows.get(actor.account_id) if actor else None
                if (not admin or admin['role'] != 'admin' or admin['status'] != 'active'
                        or actor.role != 'admin' or actor.credentials_version != admin['credentials_version']
                        or login_key(actor.username) != admin['login_key']):
                    raise RuntimeError('A freshly authenticated current admin is required to restore accounts.')
                if not any(r['id'] == admin['id'] and r['login_key'] == admin['login_key'] for r in accounts):
                    raise RuntimeError('Current admin identity is absent from snapshot; use quarantine/manual reconciliation.')
                current_classes = {r['id']: dict(r) for r in current.execute('SELECT * FROM classes')}
                current_students = {r['id']: dict(r) for r in current.execute('SELECT * FROM students')}
                assignments = list(current.execute('SELECT teacher_id,class_id FROM teacher_classes'))
        disabled_hash = hash_password(token_urlsafe(48))
        restored_students = {r['id']: dict(r) for r in restored.execute('SELECT * FROM students')}
        restored_classes = {r['id']: dict(r) for r in restored.execute('SELECT * FROM classes')}
        valid_classes = {pk for pk, row in restored_classes.items() if pk in current_classes
                         and row['class_code'] == current_classes[pk]['class_code']
                         and row['major_id'] == current_classes[pk]['major_id'] and row['cohort_id'] == current_classes[pk]['cohort_id']}
        restored.execute('UPDATE accounts SET student_id=NULL')
        for old in accounts:
            current = current_rows.get(old['id'])
            matched = bool(current and current['login_key'] == old['login_key'])
            student_id = current['student_id'] if matched else None
            if student_id is not None:
                matched = bool(student_id in restored_students and student_id in current_students
                               and restored_students[student_id]['student_code'] == current_students[student_id]['student_code'])
            version = max(old['credentials_version'], current['credentials_version'] if current else 0) + 1
            # Current hash/status/role only; stale backup credentials are never used.
            restored.execute('UPDATE accounts SET status=?,password_hash=?,role=?,student_id=?,credentials_version=?,legacy_roster=0,activation_hash=NULL,activation_expires=NULL WHERE id=?',
                             (current['status'] if matched else 'disabled', current['password_hash'] if matched else disabled_hash,
                              current['role'] if matched else old['role'], student_id if matched else None, version, old['id']))
        restored.execute('DELETE FROM teacher_classes')
        for teacher, classroom in assignments:
            if classroom in valid_classes and any(r['id'] == teacher for r in accounts):
                restored.execute('INSERT INTO teacher_classes(teacher_id,class_id) VALUES (?,?)',(teacher,classroom))
        for pk, row in restored_students.items():
            current = current_students.get(pk)
            classroom = current['class_id'] if current and current['student_code'] == row['student_code'] else None
            restored.execute('UPDATE students SET class_id=? WHERE id=?',(classroom if classroom in valid_classes else None,pk))
        if quarantine and 'face_reviews' in tables:
            restored.execute("UPDATE face_reviews SET status='draft',consent_at=NULL,photo_expires_at=NULL,reason='Quarantine recovery: independent verification required.',revision=revision+1")
        restored.commit()
        if restored.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('Restored security reconciliation failed foreign key validation.')


@contextmanager
def security_ledger_lock(database):
    if database is None or not database.is_file():
        yield
        return
    if database.is_symlink():
        raise RuntimeError('Linked security ledger is refused.')
    # No data mutation: hold a reserved SQLite lock while reading/replaying the
    # current security state so password/role revocations cannot race the copy.
    with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=rw',uri=True)) as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            yield
        finally:
            db.rollback()


def restore_snapshot(snapshot: Path, volume: Path, *, current_database: Path | None = None,
                     actor=None, quarantine=False, allow_legacy=False) -> Path:
    with security_ledger_lock(current_database):
        return _restore_locked(snapshot,volume,current_database=current_database,actor=actor,
                               quarantine=quarantine,allow_legacy=allow_legacy)


def _restore_locked(snapshot: Path, volume: Path, *, current_database=None,actor=None,quarantine=False,allow_legacy=False):
    from time import monotonic
    if actor is not None and actor.expires <= monotonic():
        raise RuntimeError('Restore authorization expired; authenticate again.')
    if current_database and current_database.is_file():
        with closing(sqlite3.connect(current_database.resolve().as_uri()+'?mode=ro', uri=True)) as current:
            if current.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='accounts'").fetchone():
                row = current.execute('SELECT role,status,credentials_version,login_key FROM accounts WHERE id=?',
                                      (actor.account_id if actor else None,)).fetchone()
                from .security import login_key
                if not actor or row != ('admin','active',actor.credentials_version,login_key(actor.username)) or actor.role != 'admin':
                    raise RuntimeError('Current admin authentication is required before decrypting/restoring application data.')
    files = verify_snapshot(snapshot, volume)
    manifest = json.loads((snapshot/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('version') == 2:
        with decrypted_snapshot(snapshot, volume) as (source, database_name):
            return _restore_copy(source, files, snapshot, volume, current_database, actor, quarantine)
    if not allow_legacy:
        raise RuntimeError('Legacy unencrypted backup requires explicit allow_legacy acknowledgement; nothing deleted.')
    return _restore_copy(snapshot, files, snapshot, volume, current_database, actor, quarantine)


def _restore_copy(source, files, snapshot, volume, current_database, actor, quarantine):
    database_name = next(name for name in files if "/" not in name)
    revoked = set() if quarantine else withdrawal_ledger(source / database_name, snapshot, current_database)
    restore_root = volume / "restored"
    if restore_root.is_symlink():
        raise RuntimeError("Cannot restore into a symlinked directory.")
    required = sum((source / name).stat().st_size for name in files) + 16 * 1024 * 1024
    if shutil.disk_usage(volume).free < required:
        raise RuntimeError("Insufficient restore space; original data was not changed.")
    destination = restore_root / uuid4().hex
    destination.mkdir(parents=True, mode=0o700)
    protect_directory(destination)
    (destination/'restore-security.json').write_text(json.dumps({'complete':False,'quarantined':True,'accounts_reconciled':False}))
    for name in files:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream, (source / name).open("rb") as original:
            shutil.copyfileobj(original, stream)
        if file_digest(target) != files[name]:
            raise RuntimeError("Restore copy verification failed; original data was not changed.")
    _reconcile_accounts(destination/database_name, current_database, actor, quarantine=quarantine)
    # Replay withdrawals into the NEW copy, never resurrect an older face approval.
    if revoked:
        restored_db = destination / database_name
        removed = []
        with closing(sqlite3.connect(restored_db)) as db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for student_id in revoked:
                if "face_images" in tables:
                    names = [row[0] for row in db.execute("SELECT storage_name FROM face_images WHERE student_id=?", (student_id,))]
                    if any(not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", name) for name in names):
                        raise RuntimeError("Invalid restored image path; refusing restore activation.")
                    removed.extend(names)
                for table in ("face_images", "face_profiles", "face_approvals", "face_registration_failures"):
                    if table in tables:
                        db.execute(f"DELETE FROM {table} WHERE student_id=?", (student_id,))
                db.execute("UPDATE face_reviews SET status='withdrawn', consent_at=NULL, photo_expires_at=NULL, reason='Rút đồng ý đã được đối soát khi phục hồi.', revision=revision+1 WHERE student_id=?", (student_id,))
            db.commit()
        for name in removed:
            (destination / (database_name+".face-images") / name).unlink(missing_ok=True)
    (destination/'restore-security.json').write_text(json.dumps({'version':2,'complete':True, 'quarantined':quarantine,
        'accounts_reconciled':not quarantine,'sessions_invalidated':True,'activation':'manual-service-stop-and-review-required'}))
    return destination


if __name__ == "__main__":
    import os
    from .production_config import validate_environment
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--restore", action="store_true", help="Copy to a new directory; default is verification only.")
    parser.add_argument('--allow-legacy', action='store_true')
    parser.add_argument('--quarantine-without-ledger', action='store_true')
    parser.add_argument('--volume',type=Path,help='Explicit private backup root for localhost recovery.')
    args = parser.parse_args()
    if os.getenv('RAILWAY_VOLUME_MOUNT_PATH'):
        config = validate_environment(os.environ)
    else:
        from .config import settings, PROJECT_ROOT
        from types import SimpleNamespace
        if not args.volume or args.volume.is_symlink() or not args.volume.is_dir():
            parser.error('Local restore requires an existing private --volume directory.')
        volume=args.volume.resolve()
        if volume.is_relative_to(PROJECT_ROOT/'frontend') or volume.is_relative_to(settings.face_image_dir):
            parser.error('Backup/restore storage must remain outside public assets and the live photo store.')
        config=SimpleNamespace(volume=volume,database=settings.database_path)
    with volume_lock(config.volume):
        verify_snapshot(args.snapshot, config.volume)
        if args.restore:
            from getpass import getpass
            from .security import AdminSecurity
            from .database import SessionLocal
            actor = None
            if not args.quarantine_without_ledger or config.database.is_file():
                security = AdminSecurity()
                with SessionLocal() as db:
                    _, actor = security.login(db, input('Current admin username: '), getpass('Current admin password: '), None)
                if actor.role != 'admin':
                    raise SystemExit('Admin authentication required.')
            destination = restore_snapshot(args.snapshot, config.volume, current_database=config.database,
                                           actor=actor, quarantine=args.quarantine_without_ledger, allow_legacy=args.allow_legacy)
            print(f"Verified copy: {destination}. Original files preserved; DATABASE_PATH is unchanged.")
        else:
            print("Snapshot integrity verified. No files restored or overwritten.")
