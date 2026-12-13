from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backend.app.production_config import validate_environment
from backend.app.storage_backup import create_snapshot, volume_lock
from backend.app.restore_backup import restore_snapshot, verify_snapshot
from backend.app.backup_archive import decrypted_snapshot


class ProductionTests(unittest.TestCase):
    def test_requires_volume_exact_host_key_and_separate_static_directory(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            volume = root / "volume"
            volume.mkdir()
            frontend = root / "dist"
            frontend.mkdir()
            (frontend / "index.html").write_text("<html>CampusCheck</html>")
            env = {"RAILWAY_VOLUME_MOUNT_PATH": str(volume), "DATABASE_PATH": str(volume / "db.sqlite3"),
                   "FACE_DATA_KEY": "a" * 64, "PUBLIC_HOSTNAME": "campus-test.up.railway.app", "FRONTEND_DIST": str(frontend)}
            with patch("backend.app.production_config.os.path.ismount", return_value=True):
                self.assertEqual(validate_environment(env).database, volume / "db.sqlite3")
                for changes in ({"FACE_DATA_KEY": ""}, {"PUBLIC_HOSTNAME": "*.railway.app"},
                                {"DATABASE_PATH": str(root / "ephemeral.sqlite3")},
                                {"RAILWAY_VOLUME_MOUNT_PATH": ""}, {"FRONTEND_DIST": str(volume)}):
                    with self.assertRaises(RuntimeError):
                        validate_environment({**env, **changes})
            with patch("backend.app.production_config.os.path.ismount", return_value=False):
                with self.assertRaises(RuntimeError):
                    validate_environment(env)

    def test_single_volume_owner_and_consistent_snapshot(self):
        with TemporaryDirectory() as temporary:
            volume = Path(temporary)
            database = volume / "attendance.sqlite3"
            with closing(sqlite3.connect(database)) as db:
                db.execute("CREATE TABLE test_records (value TEXT)")
                db.execute("INSERT INTO test_records VALUES ('synthetic persisted row')")
                db.commit()
            photos = database.with_name(database.name + ".face-images")
            photos.mkdir()
            (photos / "synthetic.bin").write_bytes(b"synthetic ciphertext, not a portrait")
            with volume_lock(volume):
                with self.assertRaises(RuntimeError):
                    with volume_lock(volume):
                        self.fail("Concurrent owner acquired the volume")
                snapshot = create_snapshot(database, volume)
            self.assertFalse((snapshot/database.name).exists())
            self.assertEqual(json.loads((snapshot/'manifest.json').read_text())['version'],2)
            with decrypted_snapshot(snapshot,volume) as (plain,name):
                with closing(sqlite3.connect(plain / name)) as db:
                    self.assertEqual(db.execute("SELECT value FROM test_records").fetchone()[0], "synthetic persisted row")
                self.assertEqual((plain / photos.name / "synthetic.bin").read_bytes(), b"synthetic ciphertext, not a portrait")
            with volume_lock(volume):
                restored = restore_snapshot(snapshot, volume)
            self.assertNotEqual(restored / database.name, database)
            self.assertEqual((restored / photos.name / "synthetic.bin").read_bytes(), b"synthetic ciphertext, not a portrait")
            self.assertTrue(database.is_file())
            payload=snapshot/'backup.enc'
            value=payload.read_bytes();payload.write_bytes(value[:-1]+bytes([value[-1]^1]))
            with self.assertRaises(RuntimeError):
                verify_snapshot(snapshot, volume)
            manifest = {"version": 1, "files": {"../outside.txt": "a" * 64}}
            (snapshot / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(RuntimeError):
                verify_snapshot(snapshot, volume)

    def test_same_origin_production_auth_ai_and_restart_with_isolated_storage(self):
        # A subprocess isolates main.app/settings from the existing backend security suite.
        script = r'''
import os
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app.security import hash_password
os.environ['ADMIN_PASSWORD_HASH'] = hash_password('synthetic-production-test-password')
with patch('backend.app.production_config.os.path.ismount', return_value=True):
    from backend.app.production import app
host='campus-test.up.railway.app'
with TestClient(app, base_url='https://'+host) as client:
    assert client.get('/api/health').status_code == 200
    assert client.get('/sinh-vien').text == '<html>production SPA</html>'
    assert client.get('/', headers={'host':'foreign.example'}).status_code == 400
    assert client.get('http://'+host+'/',follow_redirects=False).status_code == 307
    assert client.get('http://'+host+'/',headers={'x-forwarded-proto':'https'},follow_redirects=False).status_code == 200
    assert client.get('http://healthcheck.railway.app/api/health',follow_redirects=False).status_code == 200
    assert client.get('http://healthcheck.railway.app/api/auth/status',follow_redirects=False).status_code == 404
    assert client.get('/api/students/1/face-images').status_code == 401
    for path in ['/.env','/backend/data/attendance.sqlite3','/api/no-such-api','/assets/private.map','/openapi.json']:
        assert client.get(path).status_code == 404, path
    result=client.post('/api/auth/login', json={'username':'production-qa','password':'synthetic-production-test-password'})
    assert result.status_code == 200
    assert all(flag in result.headers['set-cookie'] for flag in ['Secure','HttpOnly','SameSite=strict'])
    assert client.get('/api/health/ai').json()['status'] == 'ready'
    result=client.post('/api/majors',json={'code':'PRODQA','name':'Synthetic production major'})
    assert result.status_code == 201
    assert client.post('/api/majors',json={'code':'BAD','name':'bad'},headers={'origin':'https://foreign.example'}).status_code == 403
    assert client.post('/api/auth/logout').status_code == 204
    assert client.get('/api/students').status_code == 401
with TestClient(app, base_url='https://'+host) as client:
    assert client.post('/api/auth/login',json={'username':'production-qa','password':'synthetic-production-test-password'}).status_code == 200
    result=client.get('/api/majors').json()
    assert any(item['code']=='PRODQA' for item in result['items']) if isinstance(result,dict) else any(item['code']=='PRODQA' for item in result)
assert any(Path(os.environ['RAILWAY_VOLUME_MOUNT_PATH']).joinpath('backups').iterdir())
print('PASS: same-origin SPA/API, Secure auth, restricted static paths, real AI initialization and persisted isolated database after ASGI restart; not a real container/volume test.')
'''
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            volume = root / "data"
            volume.mkdir()
            frontend = root / "dist"
            frontend.mkdir()
            (frontend / "index.html").write_text("<html>production SPA</html>")
            env = {**os.environ, "RAILWAY_VOLUME_MOUNT_PATH": str(volume), "DATABASE_PATH": str(volume / "attendance.sqlite3"),
                   "FRONTEND_DIST": str(frontend), "PUBLIC_HOSTNAME": "campus-test.up.railway.app", "FACE_DATA_KEY": "a" * 64,
                   "ADMIN_USERNAME": "production-qa", "ADMIN_PASSWORD_HASH": "", "LECTURER_PASSWORD_HASH": ""}
            result = subprocess.run([sys.executable, "-B", "-c", script], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
