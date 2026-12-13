"""Synthetic security regression suite, isolated from the user's SQLite/config."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session as DbSession

from backend.tests.security_audit_probes import SecurityAuditProbes


class SecurityRemediationTests(SecurityAuditProbes):
    def test_legacy_requires_both_transfer_classes_and_cannot_spoof_source(self):
        from backend.app.models import Account,TeacherClass,Student
        self.login();first,second,outside=self.classroom(),self.classroom(),self.classroom()
        inside=self.student(first);foreign=self.student(outside)
        with self.db() as db:
            teacher=db.scalar(select(Account).where(Account.username=='lecturer-qa'));teacher_id=teacher.id
            teacher.status='active';teacher.legacy_roster=True
            db.query(TeacherClass).filter(TeacherClass.teacher_id==teacher_id).delete()
            db.add(TeacherClass(teacher_id=teacher_id,class_id=first['id']));db.commit()
        self.client.post('/api/auth/logout')
        self.client.post('/api/auth/login',json={'username':'lecturer-qa','password':self.lecturer_password})
        self.assertEqual({r['id'] for r in self.client.get('/api/classes').json()['items']},{first['id']})
        self.assertEqual(self.client.get(f'/api/students/{foreign}').status_code,403)
        self.assertEqual(self.client.post(f'/api/students/{inside}/transfer',json={'from_class_id':first['id'],'to_class_id':second['id']}).status_code,403)
        self.assertEqual(self.client.post(f'/api/students/{foreign}/transfer',json={'from_class_id':first['id'],'to_class_id':first['id']}).status_code,409)
        with self.db() as db:self.assertEqual(db.get(Student,foreign).class_id,outside['id'])
        self.client.cookies.clear();self.login()
        response=self.client.put('/api/accounts/teachers/'+str(teacher_id),json={'username':'lecturer-qa','full_name':'Synthetic scope teacher','class_ids':[first['id'],second['id']],'active':True})
        self.assertEqual(response.status_code,200)
        self.client.post('/api/auth/logout');self.client.post('/api/auth/login',json={'username':'lecturer-qa','password':self.lecturer_password})
        self.assertEqual(self.client.post(f'/api/students/{inside}/transfer',json={'from_class_id':first['id'],'to_class_id':second['id']}).status_code,200)

    def test_acl_new_sqlite_wal_shm_and_photo_backup_inheritance(self):
        from backend.app.storage_permissions import protect_paths
        from backend.app.storage_backup import create_snapshot
        self.login();student=self.student();route=f'/api/students/{student}/face-images'
        response=self.upload(route,[('synthetic.png',self.image('PNG'))]*3)
        self.assertEqual(response.status_code,201)
        self.assertEqual(self.client.get(route+'/'+str(response.json()['items'][0]['id'])).status_code,200)
        with closing(sqlite3.connect(self.database_path)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone()[0],'wal')
            db.execute('CREATE TABLE IF NOT EXISTS acl_write_probe (v TEXT)');db.commit()
            paths=[self.database_path.parent,self.database_path,Path(str(self.database_path)+'-wal'),Path(str(self.database_path)+'-shm'),self.root]
            self.assertTrue(all(p.exists() for p in paths))
            protect_paths(paths,verify=True)
            db.execute('INSERT INTO acl_write_probe VALUES (?)',('synthetic',));db.commit()
        with TemporaryDirectory() as folder:
            volume=Path(folder);snapshot=create_snapshot(self.database_path,volume)
            protect_paths([snapshot,snapshot/'backup.enc',snapshot/'manifest.json'],verify=True)

    def test_backup_authentication_retention_authorization_and_legacy_preservation(self):
        from backend.app.backup_archive import decrypted_snapshot
        from backend.app.backup_retention import retention_plan,prune_approved
        from backend.app.storage_backup import create_snapshot,file_digest
        self.login();actor=self.app.state.admin_security.session(self.client.cookies.get('campuscheck_session'))
        with TemporaryDirectory() as folder:
            volume=Path(folder);snapshot=create_snapshot(self.database_path,volume)
            with self.assertRaises(RuntimeError):
                with decrypted_snapshot(snapshot,volume,key_hex='f'*64):pass
            payload=snapshot/'backup.enc';original=payload.read_bytes()
            self.assertNotIn(b'SQLite format 3',original)
            meta=json.loads((snapshot/'manifest.json').read_text())
            payload.write_bytes(original[:-1]+bytes([original[-1]^1]))
            meta['files']['backup.enc']=file_digest(payload)
            (snapshot/'manifest.json').write_text(json.dumps(meta))
            future=datetime.now(timezone.utc)+timedelta(days=45)
            with self.assertRaises(RuntimeError):prune_approved(volume,[snapshot.name],30,actor,self.database_path,now=future)
            self.assertTrue(snapshot.exists())
            payload.write_bytes(original);meta['files']['backup.enc']=file_digest(payload)
            (snapshot/'manifest.json').write_text(json.dumps(meta))
            legacy=volume/'backups/20000101T000000Z-deadbeef';legacy.mkdir()
            (legacy/'manifest.json').write_text(json.dumps({'version':1,'files':{}}))
            self.assertFalse(next(row for row in retention_plan(volume,30,now=future) if row['snapshot']==legacy.name)['eligible'])
            for ids,who in (([legacy.name],actor),([snapshot.name],None)):
                with self.assertRaises(RuntimeError):prune_approved(volume,ids,30,who,self.database_path,now=future)
            self.assertEqual(prune_approved(volume,[snapshot.name],30,actor,self.database_path,now=future),1)
            self.assertTrue(legacy.is_dir());self.assertFalse(snapshot.exists())
            self.assertTrue((volume/'backup-events.jsonl').is_file())

    def test_restore_revokes_old_sessions_rebases_class_scope_and_supports_quarantine(self):
        from backend.app.models import Account,TeacherClass,Student
        from backend.app.security import validate_actor,AdminSecurity
        from backend.app.errors import ApiError
        from backend.app.storage_backup import create_snapshot
        from backend.app.restore_backup import restore_snapshot
        from backend.app.restore_backup import assert_restoration_ready
        self.login();first,second=self.classroom(),self.classroom();student=self.student(first)
        actor=self.app.state.admin_security.session(self.client.cookies.get('campuscheck_session'))
        with self.db() as db:
            teacher=db.scalar(select(Account).where(Account.username=='lecturer-qa'));teacher_id=teacher.id
            db.query(TeacherClass).filter(TeacherClass.teacher_id==teacher_id).delete()
            db.add(TeacherClass(teacher_id=teacher_id,class_id=first['id']));db.commit()
        with TemporaryDirectory() as folder:
            volume=Path(folder);snapshot=create_snapshot(self.database_path,volume)
            with self.db() as db:
                db.query(TeacherClass).filter(TeacherClass.teacher_id==teacher_id).delete()
                db.add(TeacherClass(teacher_id=teacher_id,class_id=second['id']))
                db.get(Student,student).class_id=second['id'];db.get(Account,teacher_id).status='disabled';db.commit()
            restored=restore_snapshot(snapshot,volume,current_database=self.database_path,actor=actor)
            assert_restoration_ready(restored/self.database_path.name)
            engine=create_engine('sqlite:///'+(restored/self.database_path.name).as_posix())
            try:
                with DbSession(engine) as db:
                    with self.assertRaises(ApiError):validate_actor(db,actor)
                    db.rollback()
                    _,fresh=AdminSecurity().login(db,'security-qa',self.password,None)
                    self.assertGreater(fresh.credentials_version,actor.credentials_version)
                    self.assertEqual(db.get(Account,teacher_id).status,'disabled')
                    self.assertEqual(set(db.scalars(select(TeacherClass.class_id).where(TeacherClass.teacher_id==teacher_id))),{second['id']})
                    self.assertEqual(db.get(Student,student).class_id,second['id'])
            finally:engine.dispose()
            quarantine=restore_snapshot(snapshot,volume,quarantine=True)
            with closing(sqlite3.connect(quarantine/self.database_path.name)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM accounts WHERE status='active'").fetchone()[0],0)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM teacher_classes').fetchone()[0],0)
            self.assertTrue(json.loads((quarantine/'restore-security.json').read_text())['quarantined'])
            with self.assertRaises(RuntimeError):assert_restoration_ready(quarantine/self.database_path.name)
            with self.db() as db:self.assertEqual(db.get(Account,actor.account_id).status,'active')

    def test_legacy_backup_requires_acknowledgement_and_face_cipher_remains_recoverable(self):
        import shutil
        from backend.app.restore_backup import restore_snapshot
        from backend.app.storage_backup import file_digest
        from backend.app.face_crypto import FaceCipher
        self.login();student=self.student();route=f'/api/students/{student}/face-images'
        response=self.upload(route,[('fake.png',self.image('PNG'))]*3);self.assertEqual(response.status_code,201)
        with self.db() as db:
            image=db.scalar(select(self.FaceImage).where(self.FaceImage.student_id==student))
            name=image.storage_name
        actor=self.app.state.admin_security.session(self.client.cookies.get('campuscheck_session'))
        with TemporaryDirectory() as folder:
            volume=Path(folder);snapshot=volume/'backups'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-')+'deadbeef')
            snapshot.mkdir(parents=True)
            with closing(sqlite3.connect(self.database_path)) as source,closing(sqlite3.connect(snapshot/self.database_path.name)) as copied:source.backup(copied)
            shutil.copytree(self.root,snapshot/(self.database_path.name+'.face-images'))
            files={p.relative_to(snapshot).as_posix():file_digest(p) for p in snapshot.rglob('*') if p.is_file()}
            (snapshot/'manifest.json').write_text(json.dumps({'version':1,'files':files}))
            with self.assertRaises(RuntimeError):restore_snapshot(snapshot,volume,current_database=self.database_path,actor=actor)
            restored=restore_snapshot(snapshot,volume,current_database=self.database_path,actor=actor,allow_legacy=True)
            ciphertext=(restored/(self.database_path.name+'.face-images')/name).read_bytes()
            clear=FaceCipher(self.key).decrypt_photo(ciphertext,student,name)
            self.assertTrue(clear.startswith(b'\x89PNG'))
            self.assertTrue(snapshot.is_dir())

    def test_parallel_ai_revoke_and_assignment_changes_cannot_publish_or_record(self):
        from backend.app.routers import attendance as router
        from backend.app.models import AttendanceParticipant,AttendanceRecord
        for revoke in ('disable','unassign','logout'):
            self.client.cookies.clear();self.login()
            classroom=self.classroom();student=self.student(classroom)
            route,generation,_=self.create_running_session(classroom)
            body={'username':'parallel-'+str(student),'full_name':'Synthetic parallel teacher','password':self.lecturer_password,'class_ids':[classroom['id']]}
            teacher=self.client.post('/api/accounts/teachers',json=body).json()
            admin=TestClient(self.app)
            self.assertEqual(admin.post('/api/auth/login',json={'username':'security-qa','password':self.password}).status_code,200)
            self.client.post('/api/auth/logout')
            self.assertEqual(self.client.post('/api/auth/login',json={'username':body['username'],'password':self.lecturer_password}).status_code,200)
            started,release=Event(),Event()
            def stub(*args,**kwargs):
                started.set()
                if not release.wait(10):raise RuntimeError('Synthetic worker timed out')
                return self.fake_frame(student,kwargs['frame_id'])
            # Account-revocation test uses a synthetic AI result without a gallery.
            with patch.object(router,'recognize',side_effect=stub),patch.object(router,'verify_frame_registrations',return_value=None),ThreadPoolExecutor(max_workers=3) as pool:
                future=pool.submit(self.client.post,route+'/frames',params={'generation':generation,'frame_id':1},files={'frame':('fake.jpg',self.image(),'image/jpeg')})
                try:
                    self.assertTrue(started.wait(4))
                    busy=pool.submit(self.client.post,route+'/frames',params={'generation':generation,'frame_id':2},files={'frame':('fake.jpg',self.image(),'image/jpeg')}).result(4)
                    self.assertEqual(busy.status_code,429)
                    if revoke=='logout':
                        self.assertEqual(self.client.post('/api/auth/logout').status_code,204)
                    else:
                        update={**body,'password':None,'active':revoke!='disable','class_ids':[] if revoke=='unassign' else [classroom['id']]}
                        self.assertEqual(admin.put('/api/accounts/teachers/'+str(teacher['id']),json=update).status_code,200)
                finally:release.set()
                result=future.result(5)
                self.assertEqual(result.status_code,401,result.text)
                self.assertNotIn('faces',result.json())
            admin.close()
            with self.db() as db:
                participant=db.get(AttendanceParticipant,(int(route.rsplit('/',1)[1]),student))
                self.assertEqual(participant.hits,[]);self.assertIsNone(participant.proposal)
                self.assertEqual(list(db.scalars(select(AttendanceRecord).where(AttendanceRecord.student_id==student))),[])

    def test_response_gate_linearizes_delivery_before_revocation_commit(self):
        from backend.app.models import Account
        from backend.app.response_guard import GuardedJSONResponse
        from backend.app.services.accounts import save_teacher
        from backend.app.routers.accounts import TeacherInput
        self.login();classroom=self.classroom()
        body=TeacherInput(username='delivery-gate',full_name='Synthetic response gate',password=self.lecturer_password,class_ids=[classroom['id']])
        with self.db() as db:
            found=db.scalar(select(Account).where(Account.username==body.username))
            if found:body=body.model_copy(update={'username':'delivery-gate-'+str(classroom['id'])})
        created=self.client.post('/api/accounts/teachers',json={**body.model_dump(exclude={'password'}),'password':self.lecturer_password}).json()
        self.client.post('/api/auth/logout');self.client.post('/api/auth/login',json={'username':body.username,'password':self.lecturer_password})
        token=self.client.cookies.get('campuscheck_session');actor=self.app.state.admin_security.session(token)
        scope={'type':'http','app':self.app,'headers':[(b'cookie',('campuscheck_session='+token).encode())]}
        headers,release,writer_started=Event(),Event(),Event();order=[]
        async def receive():return {'type':'http.request','body':b''}
        async def send(message):
            if message['type']=='http.response.start':
                headers.set()
                import anyio
                await anyio.to_thread.run_sync(release.wait)
            if message['type']=='http.response.body':order.append('body')
        response=GuardedJSONResponse({'synthetic':True},actor,lambda db:None)
        def revoke():
            writer_started.set()
            with self.db() as db:save_teacher(db,body.model_copy(update={'password':None,'active':False}),self.app.state.admin_security.new_password_hash,created['id'])
            order.append('revoked')
        with ThreadPoolExecutor(max_workers=2) as pool:
            delivered=pool.submit(lambda:asyncio.run(response(scope,receive,send)))
            try:
                self.assertTrue(headers.wait(4));changed=pool.submit(revoke);self.assertTrue(writer_started.wait(2))
                self.assertFalse(changed.done())
            finally:release.set()
            delivered.result(5);changed.result(5)
        self.assertEqual(order,['body','revoked'])

    def test_slow_delivery_timeout_releases_revocation_gate(self):
        import anyio
        from backend.app.response_guard import GuardedJSONResponse
        from backend.app.account_guard import account_gate
        self.login();token=self.client.cookies.get('campuscheck_session')
        actor=self.app.state.admin_security.session(token)
        scope={'type':'http','app':self.app,'headers':[(b'cookie',('campuscheck_session='+token).encode())]}
        async def receive():return {'type':'http.request','body':b''}
        async def send(message):await anyio.sleep_forever()
        response=GuardedJSONResponse({'synthetic':True},actor,lambda db:None)
        with patch('backend.app.response_guard.DELIVERY_TIMEOUT_SECONDS',.03):
            with self.assertRaises(TimeoutError):asyncio.run(response(scope,receive,send))
        gate=account_gate(actor.account_id)
        self.assertTrue(gate.acquire(blocking=False));gate.release()


if __name__=='__main__':
    suite=unittest.TestSuite(SecurityRemediationTests(name) for name in sorted(SecurityRemediationTests.__dict__) if name.startswith('test_'))
    raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
