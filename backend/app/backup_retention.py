"""Explicit, authenticated backup expiry; defaults to PLAN, never deletes v1."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shutil

from .backup_archive import decrypted_snapshot
from .storage_permissions import protect_paths

IDENTIFIER = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{8}')


def retention_plan(volume: Path, days=30, *, now=None):
    if not 1 <= days <= 365:
        raise ValueError('Retention must be between 1 and 365 days.')
    now = now or datetime.now(timezone.utc)
    root = volume.resolve()/'backups'
    if root.is_symlink():
        raise RuntimeError('Linked backup root is refused.')
    rows = []
    for path in sorted(root.iterdir()) if root.exists() else []:
        if path.is_symlink() or not path.is_dir():
            continue
        eligible = False
        try:
            data = json.loads((path/'manifest.json').read_text())
            created = datetime.strptime(path.name[:16], '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
            eligible = bool(data.get('version') == 2 and IDENTIFIER.fullmatch(path.name) and created <= now-timedelta(days=days))
            state = 'eligible-after-authenticated-explicit-approval' if eligible else 'preserved'
        except (OSError, ValueError, KeyError):
            state = 'unknown-or-legacy-preserved'
        rows.append({'snapshot': path.name, 'eligible': eligible, 'state': state})
    return rows


def prune_approved(volume, approved_ids, days, actor, current_database, *, now=None):
    from .restore_backup import security_ledger_lock
    with security_ledger_lock(current_database):
        return _prune_locked(volume,approved_ids,days,actor,current_database,now=now)


def _prune_locked(volume, approved_ids, days, actor, current_database, *, now=None):
    import sqlite3
    from contextlib import closing
    from time import monotonic
    if not actor or actor.expires<=monotonic() or not approved_ids or len(set(approved_ids)) != len(approved_ids):
        raise RuntimeError('Explicit unique snapshot IDs are required; no backups removed.')
    with closing(sqlite3.connect(current_database.resolve().as_uri()+'?mode=ro', uri=True)) as db:
        from .security import login_key
        row = db.execute('SELECT role,status,credentials_version,login_key FROM accounts WHERE id=?',(actor.account_id,)).fetchone()
        if row != ('admin','active',actor.credentials_version,login_key(actor.username)) or actor.role != 'admin':
            raise RuntimeError('Current admin authorization is required for backup deletion.')
    eligible = {r['snapshot'] for r in retention_plan(volume, days, now=now) if r['eligible']}
    if not set(approved_ids) <= eligible:
        raise RuntimeError('Selection contains protected/non-expired/legacy snapshots; none removed.')
    root = volume.resolve()/'backups'
    # Authenticate every candidate before deleting any; ciphertext/age cannot be forged.
    for identifier in approved_ids:
        with decrypted_snapshot(root/identifier, volume):
            pass
    log = volume/'backup-events.jsonl'
    with log.open('a',encoding='utf-8') as stream:
        stream.write(json.dumps({'action':'prune_approved','admin_id':actor.account_id,'retention_days':days,
                                 'snapshots':approved_ids,'at':datetime.now(timezone.utc).isoformat()})+'\n')
    protect_paths([log])
    for identifier in approved_ids:
        target = root/identifier
        if target.is_symlink() or target.resolve().parent != root or not IDENTIFIER.fullmatch(identifier):
            raise RuntimeError('Unsafe backup deletion target; stopped.')
        shutil.rmtree(target)
        with log.open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'action':'prune_completed','admin_id':actor.account_id,'snapshot':identifier,
                                     'at':datetime.now(timezone.utc).isoformat()})+'\n')
    return len(approved_ids)


if __name__ == '__main__':
    import argparse
    from getpass import getpass
    from .config import settings
    from .database import SessionLocal
    from .security import AdminSecurity
    from .storage_backup import volume_lock
    parser=argparse.ArgumentParser(description='Plan expiry; explicit admin authorization and IDs required to prune.')
    parser.add_argument('--volume',type=Path,required=True)
    parser.add_argument('--days',type=int,default=30)
    parser.add_argument('--approve-delete',nargs='+')
    args=parser.parse_args()
    with volume_lock(args.volume):
        if args.approve_delete:
            security=AdminSecurity()
            with SessionLocal() as db:
                _,actor=security.login(db,input('Current admin username: '),getpass('Current admin password: '),None)
            print('Removed approved expired snapshots:',prune_approved(args.volume,args.approve_delete,args.days,actor,settings.database_path))
        else:
            print(json.dumps(retention_plan(args.volume,args.days),indent=2))
