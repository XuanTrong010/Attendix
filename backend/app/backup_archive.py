"""Authenticated streaming backup envelope, derived from the EXISTING face key."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3
import stat
import tempfile
import zipfile

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from .storage_permissions import protect_directory

MAGIC = b'CCB2'


def backup_key(key_hex=None):
    if key_hex is None:
        from .config import settings
        key_hex = os.environ.get('FACE_DATA_KEY') or settings.face_data_key
    try:
        key = bytes.fromhex(key_hex)
        if len(key) != 32:
            raise ValueError()
    except (ValueError, TypeError):
        raise RuntimeError('The existing encryption key is required for backups; no key was generated.') from None
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b'CampusCheck/backup/v2').derive(key)


class EncryptedWriter:
    def __init__(self, stream, encryptor):
        self.stream, self.encryptor, self.offset = stream, encryptor, 0

    def write(self, data):
        self.stream.write(self.encryptor.update(data))
        self.offset += len(data)
        return len(data)

    def tell(self):
        return self.offset

    def flush(self):
        self.stream.flush()


def encrypt_archive(target, database, files, *, key_hex=None, retention_days=30):
    from contextlib import closing
    from secrets import token_bytes
    maximum = int(os.getenv('BACKUP_MAX_DB_MIB', '64')) * 1024 * 1024
    if not 1024 * 1024 <= maximum <= 256 * 1024 * 1024 or database.stat().st_size > maximum:
        raise RuntimeError('Database exceeds the configured in-memory backup limit; no plaintext snapshot was created.')
    nonce = token_bytes(12)
    encryptor = Cipher(algorithms.AES(backup_key(key_hex)), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(MAGIC + target.name.encode('ascii'))
    temporary = target / 'backup.pending'
    with closing(sqlite3.connect(database.as_uri()+'?mode=ro', uri=True)) as source, closing(sqlite3.connect(':memory:')) as saved:
        if source.execute('PRAGMA page_count').fetchone()[0] * source.execute('PRAGMA page_size').fetchone()[0] > maximum:
            raise RuntimeError('Logical database exceeds the safe backup memory limit.')
        source.backup(saved)
        if saved.execute('PRAGMA quick_check').fetchone() != ('ok',):
            raise RuntimeError('Backup database integrity check failed.')
        with temporary.open('xb') as stream:
            stream.write(MAGIC + nonce)
            writer = EncryptedWriter(stream, encryptor)
            with zipfile.ZipFile(writer, 'w', zipfile.ZIP_STORED, allowZip64=True) as archive:
                archive.writestr(database.name, saved.serialize())
                for path, relative in files:
                    archive.write(path, relative)
            stream.write(encryptor.finalize())
            stream.write(encryptor.tag)
            stream.flush(); os.fsync(stream.fileno())
    temporary.replace(target / 'backup.enc')
    with (target/'backup.enc').open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    manifest = {'version': 2, 'database': database.name, 'created_at': datetime.now(timezone.utc).isoformat(),
                'retention_days': retention_days, 'retention_policy_state':'proposed-explicit-approval-required',
                'automatic_prune':False, 'files': {'backup.enc': digest}, 'key_derivation': 'face-key-hkdf-backup-v2'}
    (target/'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


@contextmanager
def decrypted_snapshot(snapshot, volume, *, key_hex=None):
    """Decrypt only into a newly created private staging directory, then remove it."""
    snapshot, volume = Path(snapshot).absolute(), Path(volume).resolve()
    if snapshot.is_symlink() or snapshot.resolve().parent != volume/'backups':
        raise RuntimeError('Choose a snapshot directly within the volume backup directory.')
    if any(p.is_symlink() for p in snapshot.rglob('*')):
        raise RuntimeError('Linked snapshots are refused.')
    try:
        manifest = json.loads((snapshot/'manifest.json').read_text(encoding='utf-8'))
        if manifest['version'] != 2 or set(manifest['files']) != {'backup.enc'}:
            raise ValueError()
        payload = snapshot/'backup.enc'
        with payload.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != manifest['files']['backup.enc']:
                raise ValueError()
        if payload.stat().st_size < 32:
            raise ValueError()
        scratch = volume/'backup-staging'
        if scratch.is_symlink():
            raise ValueError()
        scratch.mkdir(exist_ok=True); protect_directory(scratch)
        with tempfile.TemporaryDirectory(prefix='verified-', dir=scratch) as name:
            stage = Path(name)
            if not stage.resolve().is_relative_to(scratch.resolve()):
                raise ValueError()
            protect_directory(stage)
            with payload.open('rb') as encrypted, (stage/'archive.zip').open('xb') as clear:
                header = encrypted.read(16)
                if header[:4] != MAGIC:
                    raise ValueError()
                encrypted.seek(-16, 2); tag = encrypted.read(16); encrypted.seek(16)
                decryptor = Cipher(algorithms.AES(backup_key(key_hex)), modes.GCM(header[4:], tag)).decryptor()
                decryptor.authenticate_additional_data(MAGIC + snapshot.name.encode('ascii'))
                remaining = payload.stat().st_size - 32
                while remaining:
                    data = encrypted.read(min(65536, remaining))
                    if not data:
                        raise ValueError()
                    clear.write(decryptor.update(data)); remaining -= len(data)
                clear.write(decryptor.finalize())
            output = stage/'data'; output.mkdir()
            database = manifest['database']
            if Path(database).name != database or '/' in database or '\\' in database or ':' in database:
                raise ValueError()
            with zipfile.ZipFile(stage/'archive.zip') as archive:
                entries = archive.infolist()
                if len(entries) > 100000 or sum(e.file_size for e in entries) > 2 * 1024**3:
                    raise ValueError()
                seen = set()
                for entry in entries:
                    path = PurePosixPath(entry.filename)
                    if (path.is_absolute() or any(p in ('..', '.') or ':' in p for p in path.parts)
                            or '\\' in entry.filename or entry.filename in seen or stat.S_ISLNK(entry.external_attr >> 16)
                            or not (entry.filename == database or entry.filename.startswith(database+'.face-images/'))):
                        raise ValueError()
                    seen.add(entry.filename)
                    target = output/path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as source, target.open('xb') as destination:
                        import shutil
                        shutil.copyfileobj(source, destination)
            if database not in seen:
                raise ValueError()
            yield output, database
    except Exception as error:
        raise RuntimeError('Backup authentication/validation failed; original data and key are unchanged.') from error
