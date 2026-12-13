"""Authorized, synthetic-only audit probes; does not patch production code/data.

Run as a separate process: python -B -m backend.tests.security_audit_probes
Tests named ``document_*`` reproduce risks; passing means the risk is present,
NOT that the application is secure. AI stubs below test API/authorization logic,
never recognition accuracy or a real presentation attack.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import sqlite3
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from sqlalchemy import select

from backend.tests.test_face_security import FaceSecurityTests


class SecurityAuditProbes(FaceSecurityTests):
    def test_fixed_legacy_teacher_cannot_access_unassigned_roster(self):
        from backend.app.models import Account, TeacherClass
        self.login()
        classroom, target = self.classroom(), self.classroom()
        student = self.student(classroom)
        with self.db() as db:
            teacher = db.scalar(select(Account).where(Account.username == 'lecturer-qa'))
            self.assertTrue(teacher.legacy_roster)
            self.assertEqual(list(db.scalars(select(TeacherClass).where(TeacherClass.teacher_id == teacher.id))), [])
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.post('/api/auth/login',json={'username':'lecturer-qa','password':self.lecturer_password}).status_code,200)
        self.assertEqual(self.client.get(f'/api/students/{student}').status_code,403)
        self.assertEqual(self.client.get(f'/api/classes/{classroom["id"]}/enrollments').status_code,403)
        response=self.client.post(f'/api/students/{student}/transfer',json={'from_class_id':classroom['id'],'to_class_id':target['id']})
        self.assertEqual(response.status_code,403,response.text)
        with self.db() as db:
            from backend.app.models import Student
            self.assertEqual(db.get(Student,student).class_id,classroom['id'])
        # Raw biometrics are still protected by a separate owner/admin dependency.
        self.assertEqual(self.client.get(f'/api/students/{student}/face-images').status_code,403)

    def test_fixed_restore_uses_current_security_state_and_invalidates_old_session(self):
        from backend.app.models import Account
        from backend.app.security import hash_password
        from backend.app.storage_backup import create_snapshot
        from backend.app.restore_backup import restore_snapshot
        self.login()
        student=self.face_student_account()
        with self.db() as db:
            old_hash=db.get(Account,student[1]).password_hash
        with TemporaryDirectory() as folder:
            volume=Path(folder)
            snapshot=create_snapshot(self.database_path,volume)
            with self.db() as db:
                account=db.get(Account,student[1])
                account.status='disabled';account.credentials_version+=1
                account.password_hash=hash_password('synthetic-new-password-after-backup')
                db.commit()
                current_hash=account.password_hash
                current_version=account.credentials_version
            actor=self.app.state.admin_security.session(self.client.cookies.get('campuscheck_session'))
            with self.assertRaises(RuntimeError):
                restore_snapshot(snapshot,volume,current_database=self.database_path)
            restored=restore_snapshot(snapshot,volume,current_database=self.database_path,actor=actor)
            with closing(sqlite3.connect(restored/self.database_path.name)) as copied:
                status,stored=copied.execute('SELECT status,password_hash FROM accounts WHERE id=?',(student[1],)).fetchone()
            self.assertEqual(status,'disabled')
            self.assertEqual(stored,current_hash)
            self.assertNotEqual(stored,old_hash)
            with closing(sqlite3.connect(restored/self.database_path.name)) as copied:
                self.assertGreater(copied.execute('SELECT credentials_version FROM accounts WHERE id=?',(student[1],)).fetchone()[0],current_version)
            with self.db() as db:
                self.assertEqual(db.get(Account,student[1]).status,'disabled')
            # No activation of the restored copy; original database is never replaced.

    def test_document_withdrawal_leaves_encrypted_backup_unpruned(self):
        from backend.app.storage_backup import create_snapshot
        from backend.app.services.face_images import image_path
        from backend.app.face_crypto import MAGIC
        from backend.app.backup_archive import decrypted_snapshot
        self.login();student=self.student()
        route=f'/api/students/{student}/face-images'
        uploaded=self.upload(route,[(f'{i}.png',self.image('PNG')) for i in range(3)])
        self.assertEqual(uploaded.status_code,201,uploaded.text)
        with self.db() as db:
            image=db.scalar(select(self.FaceImage).where(self.FaceImage.student_id==student))
            name=image.storage_name
            encrypted=image_path(name).read_bytes()
        with TemporaryDirectory() as folder:
            volume=Path(folder)
            first=create_snapshot(self.database_path,volume)
            second=create_snapshot(self.database_path,volume)
            self.assertNotEqual(first,second)
            self.assertEqual(self.client.delete(route).status_code,204)
            self.assertFalse((first/self.database_path.name).exists())
            with decrypted_snapshot(first,volume) as (plain,_):
                copied=plain/(self.database_path.name+'.face-images')/name
                self.assertTrue(copied.is_file())
                self.assertEqual(copied.read_bytes(),encrypted)
            self.assertTrue(encrypted.startswith(MAGIC))
            self.assertFalse(image_path(name).exists())
            self.assertEqual(len(list((volume/'backups').iterdir())),2)

    def test_document_legacy_photos_without_expiry_survive_retention(self):
        import struct
        from backend.app.database import init_db
        from backend.app.face_crypto import FaceCipher
        from backend.app.models import FaceReview
        from backend.app.services.face_retention import purge_expired
        self.login();student=self.student()
        route=f'/api/students/{student}/face-images'
        uploaded=self.upload(route,[(f'{i}.png',self.image('PNG')) for i in range(3)])
        self.assertEqual(uploaded.status_code,201)
        first_id=uploaded.json()['items'][0]['id']
        with self.db() as db:
            db.delete(db.get(FaceReview,student))
            for image in db.scalars(select(self.FaceImage).where(self.FaceImage.student_id==student)):
                image.consent_at=datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(days=400)
            db.add(self.FaceProfile(student_id=student,model_version='audit-synthetic',
                embedding=FaceCipher(self.key).encrypt_embedding(struct.pack('<128f',1,*([0]*127)),student,'audit-synthetic')))
            db.commit()
        init_db();purge_expired()
        with self.db() as db:
            row=db.get(FaceReview,student)
            self.assertIsNone(row.consent_at);self.assertIsNone(row.photo_expires_at)
            self.assertEqual(row.status,'pending_review')
        self.assertEqual(len(self.client.get(route).json()['items']),3)
        self.assertEqual(self.client.get(route+f'/{first_id}').status_code,200)

    def fake_frame(self, student, frame_id):
        from backend.app.schemas.face_ai import FaceResult,FrameResult
        return FrameResult(frame_id=frame_id,image_width=28,image_height=18,model_version='AUDIT_STUB_NOT_REAL_AI',faces=[
            FaceResult(bounding_box={'x':0,'y':0,'width':12,'height':12},student_id=student,student_code='SYNTHETIC',
                       full_name='Synthetic only',similarity=0.99,status='matched')])

    def create_running_session(self, classroom):
        subject=self.attendance_subject(classroom)
        now=datetime.now(timezone.utc).replace(microsecond=0)
        created=self.client.post(f'/api/attendance/classes/{classroom["id"]}/subjects/{subject["id"]}/sessions',json={'starts_at':now.isoformat()})
        self.assertEqual(created.status_code,201,created.text)
        route=f'/api/attendance/sessions/{created.json()["id"]}'
        started=self.client.post(route+'/actions',json={'action':'start','camera_consent':True})
        self.assertEqual(started.status_code,200)
        return route,started.json()['generation'],now.replace(tzinfo=None)

    def test_document_same_jpeg_can_accumulate_stable_proposal_with_stub_ai(self):
        from backend.app.services import attendance
        from backend.app.models import AttendanceRecord
        from backend.app.routers import attendance as router
        self.login();classroom=self.classroom();student=self.student(classroom)
        route,generation,now=self.create_running_session(classroom)
        data=self.image();digests=[]
        def stub(*args,**kwargs):
            digests.append(sha256(args[2]).digest())
            return self.fake_frame(student,kwargs['frame_id'])
        # This probe isolates temporal aggregation with an explicit AI stub;
        # biometric snapshot validation is exercised in face_photo_update_tests.
        with patch.object(router,'recognize',side_effect=stub), patch.object(router,'verify_frame_registrations',return_value=None):
            for frame_id in (1,2,3):
                with patch.object(attendance,'utc_now',return_value=now+timedelta(seconds=frame_id)):
                    result=self.client.post(route+'/frames',params={'generation':generation,'frame_id':frame_id},files={'frame':('camera.jpg',data,'image/jpeg')})
                self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(len(set(digests)),1)
        self.assertEqual(result.json()['stable'][0]['student_id'],student)
        self.assertEqual(result.json()['stable'][0]['proposal'],'present')
        with self.db() as db:
            self.assertEqual(list(db.scalars(select(AttendanceRecord).where(AttendanceRecord.student_id==student))),[])

    def test_fixed_disabled_teacher_receives_no_inflight_identity(self):
        from backend.app.models import Account
        from backend.app.routers import attendance as router
        self.login();classroom=self.classroom();student=self.student(classroom)
        route,generation,now=self.create_running_session(classroom)
        name='audit-teacher-'+str(student)
        teacher=self.client.post('/api/accounts/teachers',json={'username':name,'full_name':'Synthetic audit teacher',
            'password':self.lecturer_password,'class_ids':[classroom['id']]})
        self.assertEqual(teacher.status_code,201)
        teacher_id=teacher.json()['id'];self.client.post('/api/auth/logout')
        self.assertEqual(self.client.post('/api/auth/login',json={'username':name,'password':self.lecturer_password}).status_code,200)
        def stub(*args,**kwargs):
            with self.db() as db:
                db.get(Account,teacher_id).status='disabled';db.commit()
            return self.fake_frame(student,kwargs['frame_id'])
        with patch.object(router,'recognize',side_effect=stub), patch.object(router,'verify_frame_registrations',return_value=None):
            result=self.client.post(route+'/frames',params={'generation':generation,'frame_id':1},files={'frame':('camera.jpg',self.image(),'image/jpeg')})
        self.assertEqual(result.status_code,401,result.text)
        self.assertNotIn('faces',result.json())
        from backend.app.models import AttendanceParticipant
        with self.db() as db:
            participant=db.get(AttendanceParticipant,(int(route.rsplit('/',1)[1]),student))
            self.assertEqual(participant.hits,[])
            self.assertIsNone(participant.proposal)
        self.assertEqual(self.client.get('/api/auth/session').status_code,401)

    def test_document_registration_enumeration_and_per_account_lockout(self):
        self.client.cookies.clear()
        account_id,body=self.signup_account()
        # No ownership proof required to distinguish this synthetic existing MSSV.
        result=self.client.post('/api/auth/register',json=body|{'email':'other-'+body['email']})
        self.assertEqual(result.status_code,409)
        for _ in range(8):
            result=self.client.post('/api/auth/login',json={'username':'security-qa','password':'wrong-password'})
            self.assertEqual(result.status_code,401)
        result=self.client.post('/api/auth/login',json={'username':'security-qa','password':self.password})
        self.assertEqual(result.status_code,429)
        self.assertIn('Retry-After',result.headers)

    def test_safe_sql_csrf_untrusted_inputs_and_encryption_context(self):
        from backend.app.face_crypto import FaceCipher
        from backend.app.services.face_images import validate_photo
        from backend.app.errors import ApiError
        self.login();student=self.student()
        result=self.client.get('/api/students',params={'q':"' OR 1=1 --"})
        self.assertEqual(result.status_code,200);self.assertEqual(result.json()['total'],0)
        result=self.client.post('/api/majors',headers={'Origin':'https://evil.invalid','Sec-Fetch-Site':'same-site'},json={'code':'CSRF','name':'Synthetic forbidden'})
        self.assertEqual(result.status_code,403)
        self.assertEqual(self.client.post('/api/majors',headers={'Origin':'null'},json={'code':'CSRF','name':'Synthetic forbidden'}).status_code,403)
        data=self.image('PNG')+b'<script>window.auditUnexpected=true</script>'
        photo=validate_photo(data,1)
        self.assertNotIn(b'<script>',photo.content);self.assertNotIn(b'synthetic private metadata',photo.content)
        for fake in (b'<svg xmlns="http://www.w3.org/2000/svg"/>',b'%PDF-1.7 fake photo',b'MZ fake executable'):
            with self.assertRaises(ApiError):validate_photo(fake,1)
        cipher=FaceCipher(self.key);stored=cipher.encrypt_photo(photo.content,student,'a'*32+'.png')
        self.assertEqual(cipher.decrypt_photo(stored,student,'a'*32+'.png'),photo.content)
        with self.assertRaises(InvalidTag):cipher.decrypt_photo(stored,student+1,'a'*32+'.png')
        with self.assertRaises(InvalidTag):cipher.decrypt_photo(stored[:-1]+bytes([stored[-1]^1]),student,'a'*32+'.png')


if __name__=='__main__':
    names=sorted(name for name in SecurityAuditProbes.__dict__ if name.startswith('test_'))
    suite=unittest.TestSuite(SecurityAuditProbes(name) for name in names)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
