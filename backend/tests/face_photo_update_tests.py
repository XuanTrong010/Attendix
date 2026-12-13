"""Synthetic-only photo lifecycle tests; run separately from shared app fixtures.

python -B -m backend.tests.face_photo_update_tests
Fake detector/features exercise real enrollment quality/consistency orchestration,
not recognition accuracy. One test separately runs real YuNet on a blank image.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.tests.security_audit_probes import SecurityAuditProbes
from ai_engine.tests.conftest import FakeFace, unit_vector
from ai_engine.tests.test_pipeline import make_engine


class PhotoUpdateTests(SecurityAuditProbes):
    def setUp(self):
        super().setUp()
        self.photo_quality_patch.stop()
        self.login()

    def engine(self, *, faces=None, vectors=None):
        return make_engine([FakeFace(2, 2, 120, 120)] if faces is None else faces,
                           [unit_vector(0)] * 40 if vectors is None else vectors)

    def enrolled(self, count=3):
        student = self.student()
        engine = self.engine()
        with patch.object(self.app.state.face_runtime, 'get', return_value=engine):
            uploaded = self.upload(f'/api/students/{student}/face-images', [('synthetic.png', self.image('PNG'))] * count)
            self.assertEqual(uploaded.status_code, 201, uploaded.text)
            registered = self.client.post(f'/api/students/{student}/face-registration', json={})
            self.assertEqual(registered.status_code, 200, registered.text)
        review = registered.json()['review']
        approved = self.client.post(f'/api/face-reviews/{student}/decision', json={
            'action': 'approve', 'revision': review['revision'], 'reason': 'Synthetic identity verified for lifecycle test',
            'identity_verified': True, 'duplicate_acknowledged': True})
        self.assertEqual(approved.status_code, 200, approved.text)
        return student, uploaded.json()['items'], engine

    def test_upload_one_three_five_encrypted_and_requires_explicit_admin_review(self):
        from backend.app.models import FaceApproval
        for count in (1, 3, 5):
            student = self.student()
            with patch.object(self.app.state.face_runtime, 'get', return_value=self.engine()):
                uploaded = self.upload(f'/api/students/{student}/face-images', [('qa.png', self.image('PNG'))] * count)
                self.assertEqual(uploaded.status_code, 201, uploaded.text)
                view = self.client.get(f'/api/students/{student}/face-registration').json()
                self.assertEqual((view['status'], view['image_count']), ('pending_ai', count))
                result = self.client.post(f'/api/students/{student}/face-registration', json={})
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()['status'], 'pending_review')
            with self.db() as db:
                row = db.scalar(select(self.FaceImage).where(self.FaceImage.student_id == student))
                stored = (self.root / row.storage_name).read_bytes()
                from backend.app.face_crypto import MAGIC
                self.assertTrue(stored.startswith(MAGIC))
                self.assertIsNone(db.get(FaceApproval, student))
                profile = db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id == student))
                self.assertTrue(profile.embedding.startswith(MAGIC))
            for private in ('"embedding"', 'storage_name', 'FACE_DATA_KEY'):
                self.assertNotIn(private, result.text)

    def test_reject_zero_six_fake_multi_face_and_mixed_people_without_writing(self):
        student = self.student(); route = f'/api/students/{student}/face-images'
        empty=self.client.post(route,files={'consent':(None,'true'),'policy_version':(None,'biometrics-2026-11-20')})
        self.assertEqual(empty.status_code,422,empty.text)
        self.assertEqual(self.upload(route,[('a.png',self.image('PNG'))]*6).status_code,422)
        self.assertEqual(self.upload(route, [('fake.png', b'<html>not an image</html>')]).status_code, 415)
        self.assertEqual(self.upload(route, [('huge.png', b'x' * (5 * 1024 * 1024 + 1))]).status_code, 413)
        for engine, code, count in [(self.engine(faces=[]), 'NO_FACE', 1),
                (self.engine(faces=[FakeFace(1,1,120,120), FakeFace(140,1,100,100)]), 'MULTIPLE_FACES', 1),
                (self.engine(vectors=[unit_vector(0), unit_vector(1)]), 'INCONSISTENT_PROFILE', 2)]:
            with patch.object(self.app.state.face_runtime, 'get', return_value=engine):
                result = self.upload(route, [('a.png', self.image('PNG'))] * count)
            self.assertEqual(result.status_code, 422, result.text)
            self.assertEqual(result.json()['error']['code'], code)
        self.assertEqual(self.client.get(route).json()['total'], 0)
        self.require_real_models()
        self.assertEqual(self.upload(route, [('blank.jpg', self.blank_frame())]).json()['error']['code'], 'NO_FACE')

    def test_admin_search_and_role_bound_deletion_endpoints(self):
        first, _, _ = self.enrolled(1)
        own = self.face_student_account()
        with self.db() as db:
            from backend.app.models import Student
            student = db.get(Student, first)
            code, class_id = student.student_code, student.class_id
        self.assertEqual([r['id'] for r in self.client.get('/api/face-reviews', params={'status':'all','q':code,'class_id':class_id}).json()['items']], [first])
        route = f'/api/admin/students/{first}/face-images'
        photo = self.client.get(f'/api/students/{first}/face-images').json()['items'][0]['id']
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.delete(route).status_code, 401)
        for username, password in [(own[2], own[3]), ('lecturer-qa', self.lecturer_password)]:
            self.assertEqual(self.client.post('/api/auth/login', json={'username':username,'password':password}).status_code,200)
            self.assertEqual(self.client.delete(route).status_code,403)
            self.assertEqual(self.client.delete(route+f'/{photo}').status_code,403)
            self.assertIn(self.client.delete(f'/api/students/{first}/face-images/{photo}').status_code,(403,404))

    def test_one_photo_supported_formats_and_blur_error(self):
        import numpy as np
        for format,mime in [('JPEG','image/jpeg'),('PNG','image/png'),('WEBP','image/webp')]:
            student=self.student();route=f'/api/students/{student}/face-images'
            with patch.object(self.app.state.face_runtime,'get',return_value=self.engine()):
                uploaded=self.upload(route,[('capture.'+format.lower(),self.image(format))])
            self.assertEqual(uploaded.status_code,201,uploaded.text)
            viewed=self.client.get(route+'/'+str(uploaded.json()['items'][0]['id']))
            self.assertEqual(viewed.headers['content-type'],mime)
        blurred=self.engine();blurred._recognizer.crop=np.full((112,112,3),128,dtype=np.uint8)
        student=self.student();route=f'/api/students/{student}/face-images'
        with patch.object(self.app.state.face_runtime,'get',return_value=blurred):
            response=self.upload(route,[('blur.png',self.image('PNG'))])
        self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(response.json()['error']['code'],'BLURRY_OR_BAD_EXPOSURE')
        self.assertEqual(self.client.get(route).json()['total'],0)

    def test_admin_single_delete_revokes_profile_and_records_tombstone(self):
        from backend.app.models import FaceApproval, FaceReviewEvent
        from backend.app.services.face_ai import candidate_rows
        student, photos, engine = self.enrolled()
        route = f'/api/admin/students/{student}/face-images'
        image_id = photos[0]['id']
        with self.db() as db:
            row = db.get(self.FaceImage,image_id); path = self.root/row.storage_name
        self.assertEqual(self.client.delete(route+f'/{image_id}').status_code,204)
        self.assertFalse(path.exists())
        self.assertEqual(self.client.get(f'/api/students/{student}/face-images').json()['total'],2)
        with self.db() as db:
            self.assertIsNone(db.get(FaceApproval,student))
            self.assertIsNone(db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id==student)))
            event = db.scalar(select(FaceReviewEvent).where(FaceReviewEvent.student_id==student,FaceReviewEvent.action=='delete_image'))
            self.assertIsNotNone(event.actor_id);self.assertIn('MSSV',event.reason)
        with patch.object(self.app.state.face_runtime,'get',return_value=self.engine()):
            result=self.client.post(f'/api/students/{student}/face-registration',json={})
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(result.json()['status'],'pending_review')

    def test_full_delete_preserves_account_class_and_official_attendance(self):
        from backend.app.models import Account, Student, AttendanceRecord, FaceApproval
        student,_,engine=self.enrolled(1)
        with self.db() as db:
            classroom=db.get(Student,student).class_id
            account=Account(username=f'keep-{student}',login_key=f'keep-{student}',role='student',status='active',
                            password_hash=__import__('backend.app.security',fromlist=['hash_password']).hash_password('Synthetic password stays intact'),student_id=student)
            db.add(account);db.commit();account_id=account.id;before=account.password_hash
        classdata=self.client.get(f'/api/classes/{classroom}').json()
        route,_,_=self.create_running_session(classdata)
        session_id=int(route.rsplit('/',1)[1])
        with self.db() as db:
            db.add(AttendanceRecord(student_id=student,session_id=session_id,status='present',confirmation_method='manual'));db.commit()
        self.assertEqual(self.client.delete(f'/api/admin/students/{student}/face-images').status_code,204)
        with self.db() as db:
            self.assertEqual(db.get(Account,account_id).password_hash,before)
            self.assertEqual(db.get(Student,student).class_id,classroom)
            self.assertEqual(db.scalar(select(AttendanceRecord).where(AttendanceRecord.student_id==student)).status,'present')
            self.assertIsNone(db.get(FaceApproval,student))
        self.assertEqual(self.client.get(f'/api/students/{student}/face-images').json()['total'],0)

    def test_delete_during_inference_discards_old_candidates_and_next_frame_has_none(self):
        from backend.app.services import face_ai
        from backend.app.models import Student
        from backend.app.errors import ApiError
        student,_,engine=self.enrolled(1)
        with self.db() as db: classroom=db.get(Student,student).class_id
        started,release=Event(),Event(); observed=[]
        def native(frame,candidates,**kwargs):
            observed.append([c['student_id'] for c in candidates]);started.set()
            if not release.wait(5):raise RuntimeError('Synthetic barrier timeout')
            return {'frame_id':frame['frame_id'],'image_width':640,'image_height':480,'model_version':engine.model_version,
                    'faces':[{'bbox':{'x':0,'y':0,'width':100,'height':100},'student_id':student,'similarity':.99,'status':'matched'}]}
        other=TestClient(self.app)
        self.assertEqual(other.post('/api/auth/login',json={'username':'security-qa','password':self.password}).status_code,200)
        with patch.object(engine,'recognize_frame',side_effect=native),patch.object(self.app.state.face_runtime,'get',return_value=engine),ThreadPoolExecutor() as pool:
            future=pool.submit(self.submit_frame,classroom,self.blank_frame())
            self.assertTrue(started.wait(4))
            try:self.assertEqual(other.delete(f'/api/admin/students/{student}/face-images').status_code,204)
            finally:release.set()
            response=future.result(5)
            self.assertEqual(response.status_code,200,response.text)
            self.assertTrue(all(f['status']=='unknown' and f['student_id'] is None for f in response.json()['faces']))
            self.assertEqual(self.submit_frame(classroom,self.blank_frame()).status_code,200)
        self.assertIn(student,observed[0]);self.assertEqual(observed[1],[])
        other.close()

    def test_filesystem_failure_compensates_or_reports_cleanup_pending(self):
        from backend.app.services import face_images
        from backend.app.models import FaceApproval
        from backend.app.errors import ApiError
        student,photos,_=self.enrolled(1);route=f'/api/admin/students/{student}/face-images/{photos[0]["id"]}'
        with patch.object(face_images,'stage_removal',side_effect=OSError('synthetic failure')):
            self.assertEqual(self.client.delete(route).status_code,500)
        self.assertEqual(self.client.get(f'/api/students/{student}/face-images').json()['total'],1)
        with self.db() as db:
            from backend.app.models import FaceReviewEvent
            self.assertIsNotNone(db.get(FaceApproval,student))
            failed=db.scalar(select(FaceReviewEvent).where(FaceReviewEvent.student_id==student,FaceReviewEvent.action=='delete_image_failed'))
            self.assertIsNotNone(failed);self.assertIn('MSSV',failed.reason)
        original=Path.unlink
        def denied(path,*args,**kwargs):
            if path.name.endswith('.deleting'):raise PermissionError('synthetic cleanup failure')
            return original(path,*args,**kwargs)
        with patch.object(Path,'unlink',denied):
            response=self.client.delete(route)
        self.assertEqual(response.status_code,503,response.text)
        self.assertEqual(response.json()['error']['code'],'photo_cleanup_pending')
        with self.db() as db:self.assertIsNone(db.get(FaceApproval,student))
        face_images.prepare_storage(self.app.state.face_cipher)
        self.assertFalse(any(p.name.endswith('.deleting') for p in self.root.iterdir()))

    def test_restore_does_not_resurrect_a_deleted_source_or_embedding(self):
        from backend.app.storage_backup import create_snapshot
        from backend.app.restore_backup import restore_snapshot
        from contextlib import closing
        import sqlite3
        student,photos,_=self.enrolled(1)
        with TemporaryDirectory() as folder:
            volume=Path(folder);snapshot=create_snapshot(self.database_path,volume)
            self.assertEqual(self.client.delete(f'/api/admin/students/{student}/face-images/{photos[0]["id"]}').status_code,204)
            actor=self.app.state.admin_security.session(self.client.cookies.get('campuscheck_session'))
            restored=restore_snapshot(snapshot,volume,current_database=self.database_path,actor=actor)
            with closing(sqlite3.connect(restored/self.database_path.name)) as db:
                for table in ('face_images','face_profiles','face_approvals'):
                    self.assertEqual(db.execute(f'SELECT count(*) FROM {table} WHERE student_id=?',(student,)).fetchone()[0],0)
            self.assertTrue(snapshot.is_dir())

    def test_delete_during_upload_validation_prevents_late_photo_commit(self):
        student,_,engine=self.enrolled(1)
        started,release=Event(),Event()
        original=engine.register_profile
        def delayed(images):
            started.set()
            if not release.wait(5):raise RuntimeError('Synthetic barrier timeout')
            return original(images)
        other=TestClient(self.app)
        other.post('/api/auth/login',json={'username':'security-qa','password':self.password})
        route=f'/api/students/{student}/face-images'
        with patch.object(engine,'register_profile',side_effect=delayed),patch.object(self.app.state.face_runtime,'get',return_value=engine),ThreadPoolExecutor() as pool:
            pending=pool.submit(self.upload,route,[('new.png',self.image('PNG'))])
            self.assertTrue(started.wait(4))
            try:self.assertEqual(other.delete(f'/api/admin/students/{student}/face-images').status_code,204)
            finally:release.set()
            response=pending.result(5)
        self.assertEqual(response.status_code,409,response.text)
        self.assertEqual(self.client.get(route).json()['total'],0)
        other.close()

    def test_already_computed_frame_is_blocked_before_delivery_and_live_write(self):
        from backend.app.models import FaceApproval,Student,AttendanceParticipant
        from backend.app.routers import attendance as live,face_ai as frame
        for live_mode in (False,True):
            student,_,engine=self.enrolled(1)
            cached=self.fake_frame(student,1);cached.model_version=engine.model_version
            with self.db() as db:
                cached._class_id=db.get(Student,student).class_id
                cached._approval_fingerprints={student:sha256(db.get(FaceApproval,student).embedding).digest()}
            if live_mode:
                classdata=self.client.get(f'/api/classes/{cached._class_id}').json()
                route,generation,_=self.create_running_session(classdata)
            started,release=Event(),Event()
            def delayed(*args,**kwargs):
                started.set()
                if not release.wait(5):raise RuntimeError('Synthetic barrier timeout')
                return cached
            other=TestClient(self.app)
            other.post('/api/auth/login',json={'username':'security-qa','password':self.password})
            target=live if live_mode else frame.service
            with patch.object(target,'recognize',side_effect=delayed),ThreadPoolExecutor() as pool:
                if live_mode:
                    future=pool.submit(self.client.post,route+'/frames',params={'generation':generation,'frame_id':1},files={'frame':('qa.jpg',self.blank_frame(),'image/jpeg')})
                else:future=pool.submit(self.submit_frame,cached._class_id,self.blank_frame())
                self.assertTrue(started.wait(4))
                try:self.assertEqual(other.delete(f'/api/admin/students/{student}/face-images').status_code,204)
                finally:release.set()
                result=future.result(5)
            self.assertEqual(result.status_code,409,result.text)
            self.assertNotIn('faces',result.json())
            if live_mode:
                with self.db() as db:
                    participant=db.get(AttendanceParticipant,(int(route.rsplit('/',1)[1]),student))
                    self.assertEqual(participant.hits,[]);self.assertIsNone(participant.proposal)
            other.close()

    def test_logout_during_photo_validation_prevents_commit(self):
        student=self.student();engine=self.engine();started,release=Event(),Event()
        original=engine.register_profile
        def delayed(images):
            started.set()
            if not release.wait(5):raise RuntimeError('Synthetic barrier timeout')
            return original(images)
        route=f'/api/students/{student}/face-images'
        with patch.object(engine,'register_profile',side_effect=delayed),patch.object(self.app.state.face_runtime,'get',return_value=engine),ThreadPoolExecutor() as pool:
            future=pool.submit(self.upload,route,[('qa.png',self.image('PNG'))])
            self.assertTrue(started.wait(4))
            try:self.assertEqual(self.client.post('/api/auth/logout').status_code,204)
            finally:release.set()
            self.assertEqual(future.result(5).status_code,401)
        self.login()
        self.assertEqual(self.client.get(route).json()['total'],0)

    def test_timed_out_native_validation_cannot_later_write_photos(self):
        from backend.app.routers import face_images
        student=self.student();engine=self.engine();release,finished=Event(),Event()
        original=engine.register_profile
        def delayed(images):
            try:
                if not release.wait(5):raise RuntimeError('Synthetic barrier timeout')
                return original(images)
            finally:finished.set()
        route=f'/api/students/{student}/face-images'
        with patch.object(engine,'register_profile',side_effect=delayed),patch.object(self.app.state.face_runtime,'get',return_value=engine),patch.object(face_images,'PHOTO_VALIDATION_TIMEOUT_SECONDS',.05):
            try:
                response=self.upload(route,[('qa.png',self.image('PNG'))])
                self.assertEqual(response.status_code,504,response.text)
            finally:release.set()
            self.assertTrue(finished.wait(4))
        self.assertEqual(self.client.get(route).json()['total'],0)

    def test_missing_internal_approval_snapshot_fails_closed(self):
        from backend.app.services.face_ai import verify_frame_registrations
        from backend.app.errors import ApiError
        result=self.fake_frame(1,1)
        with self.db() as db, self.assertRaises(ApiError) as failure:
            verify_frame_registrations(db,result)
        self.assertEqual(failure.exception.code,'INFERENCE_FAILED')
        result._approval_fingerprints={1:b'private synthetic fingerprint'}
        self.assertNotIn('_approval_fingerprints',result.model_dump())


if __name__=='__main__':
    suite=unittest.TestSuite(PhotoUpdateTests(name) for name in sorted(PhotoUpdateTests.__dict__) if name.startswith('test_'))
    raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)
