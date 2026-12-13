from collections import deque
from contextlib import closing, redirect_stdout
from dataclasses import replace
from datetime import timedelta, timezone
from io import BytesIO, StringIO
import logging
import os
from pathlib import Path
import sqlite3
import struct
from secrets import token_bytes, token_hex, token_urlsafe
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from threading import Event
from time import monotonic
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient
from openpyxl import Workbook
from PIL import Image, PngImagePlugin
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.face_crypto import MAGIC, FaceCipher
from backend.app.errors import ApiError
from backend.app.security import COOKIE_NAME, hash_password


class FaceSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.database_path = Path(directory.name).resolve() / "face-security.sqlite3"
        cls.password = token_urlsafe(24)
        cls.lecturer_password = token_urlsafe(24)
        cls.key = token_hex(32)
        env = patch.dict(os.environ, {
            "DATABASE_PATH": str(cls.database_path),
            "ADMIN_USERNAME": "security-qa",
            "ADMIN_PASSWORD_HASH": hash_password(cls.password),
            "LECTURER_USERNAME": "lecturer-qa",
            "LECTURER_PASSWORD_HASH": hash_password(cls.lecturer_password),
            "ADMIN_COOKIE_SECURE": "0",
            "FACE_DATA_KEY": cls.key,
        })
        env.start()
        cls.addClassCleanup(env.stop)
        from backend.app import main
        from backend.app.config import settings
        from backend.app.database import SessionLocal
        from backend.app.models import FaceImage, FaceProfile
        from backend.app.services.face_images import prepare_storage
        if settings.database_path != cls.database_path:
            raise RuntimeError("Security tests require their isolated database.")
        cls.app = main.app
        cls.db = SessionLocal
        cls.root = settings.face_image_dir
        cls.FaceImage = FaceImage
        cls.FaceProfile = FaceProfile
        cls.prepare_storage = staticmethod(prepare_storage)

    def setUp(self):
        self.client = self.enterContext(TestClient(self.app))
        # Storage/auth tests use non-face pixels, not biometric fixtures. Dedicated
        # photo-update tests and the real-model test disable this explicit stub.
        def synthetic_preflight(db, student_id, photos, cipher, runtime, actor, **kwargs):
            from backend.app.services.face_ai import photo_snapshot
            from backend.app.services.face_images import list_images
            snapshot = photo_snapshot(list_images(db, student_id))
            db.rollback()
            return snapshot
        self.photo_quality_patch = patch('backend.app.services.face_ai.validate_photo_update', side_effect=synthetic_preflight)
        self.photo_quality_patch.start()
        self.addCleanup(self.photo_quality_patch.stop)
        # The application suppresses server access logs, including URL query strings.
        self.assertTrue(logging.getLogger("uvicorn.access").disabled)

    def login(self):
        response = self.client.post("/api/auth/login", json={
            "username": "security-qa", "password": self.password,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"username": "security-qa", "role": "admin"})
        for flag in ("HttpOnly", "SameSite=strict", "Path=/api"):
            self.assertIn(flag, response.headers["set-cookie"])
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        return self.client.cookies.get(COOKIE_NAME)

    def classroom(self):
        major = self.client.post("/api/majors", json={"code": token_hex(4), "name": "Test major"}).json()
        cohort = self.client.post("/api/cohorts", json={"code": token_hex(4), "name": "Test cohort"}).json()
        response = self.client.post("/api/classes", json={
            "class_code": token_hex(4), "name": "Test classroom", "major_id": major["id"], "cohort_id": cohort["id"],
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def student(self, classroom=None):
        if classroom is None:
            classroom = self.classroom()
        response = self.client.post("/api/students", json={
            "student_code": token_hex(5), "full_name": "Synthetic Test",
            "class_id": classroom["id"],
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    @staticmethod
    def image(fmt="JPEG", oriented=False):
        metadata = Image.Exif()
        metadata[0x010E] = "synthetic private metadata"
        metadata[0x0112] = 6 if oriented else 1
        output = BytesIO()
        Image.new("RGB", (28, 18), "royalblue").save(output, format=fmt, exif=metadata)
        return output.getvalue()

    def upload(self, path, photos, *, consent="true"):
        return self.client.post(path, data={"consent": consent, "policy_version": "biometrics-2026-11-20"}, files=[
            ("files", (name, content, "image/jpeg")) for name, content in photos
        ])

    def test_password_hash_and_session_permissions(self):
        self.assertNotEqual(hash_password(self.password), hash_password(self.password))
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        for method, path in [
            ("GET", "/api/students"), ("GET", "/api/classes"),
            ("GET", "/api/students/1/face-images"), ("GET", "/api/students/1/face-images/1"),
            ("POST", "/api/students/1/face-images"), ("PUT", "/api/students/1/face-images/1"),
            ("DELETE", "/api/students/1/face-images/1"), ("DELETE", "/api/students/1/face-images"),
        ]:
            self.assertEqual(self.client.request(method, path).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "username": "security-qa", "password": "incorrect",
        }).status_code, 401)

        token = self.login()
        security = self.app.state.admin_security
        self.assertNotIn(token, security.sessions)
        key = security.token_digest(token)
        session = security.sessions[key]
        security.sessions[key] = replace(session, role="viewer")
        # A session whose cached role disagrees with the database is invalid, not a valid lower-privilege login.
        self.assertEqual(self.client.get("/api/students/1/face-images/1").status_code, 401)
        security.sessions[key] = replace(session, expires=monotonic() - 1)
        self.assertEqual(self.client.get("/api/auth/session").status_code, 401)
        token = self.login()
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/session", headers={
            "Cookie": f"{COOKIE_NAME}={token}",
        }).status_code, 401)

    def test_first_admin_is_once_and_preserves_other_rows(self):
        from backend.app.database import Base
        from backend.app.models import Account, Student
        from backend.app.services.accounts import create_first_admin

        local = create_engine("sqlite://")
        self.addCleanup(local.dispose)
        self.addCleanup(local.dispose)
        Base.metadata.create_all(local)
        with Session(local) as db:
            db.add(Student(student_code="RETAINED", full_name="Existing profile"))
            db.commit()
            encoded = hash_password(self.password)
            create_first_admin(db, "First.Admin", encoded)
            with self.assertRaises(ApiError) as blocked:
                create_first_admin(db, "other-admin", encoded)
            self.assertEqual(blocked.exception.code, "admin_exists")
            db.rollback()
            admin = db.scalar(select(Account))
            self.assertEqual((admin.username, admin.role, admin.status), ("First.Admin", "admin", "active"))
            self.assertEqual(db.scalar(select(Student.student_code)), "RETAINED")

    def test_student_identity_class_approval_and_teacher_session_revocation(self):
        from backend.app.models import Account, Student

        def login_as(username, password):
            return self.client.post("/api/auth/login", json={"username": username, "password": password})

        def logout():
            self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)

        self.login()
        classroom, other = self.classroom(), self.classroom()
        key = token_hex(6)
        code = key.upper()
        email = key + "@example.com"
        attacker = key + ".other@example.com"
        with self.db() as db:
            roster = Student(student_code=code, full_name="Hồ sơ nhà trường", email=email)
            db.add(roster)
            db.commit()
            roster_id = roster.id

        teachers_path = "/api/accounts/teachers"
        teacher_body = {"username": "teacher-" + key, "full_name": "Giảng viên thử nghiệm", "class_ids": [classroom["id"]]}
        other_body = teacher_body | {"username": "outside-" + key, "class_ids": [other["id"]]}
        for data in (teacher_body, other_body):
            created = self.client.post(teachers_path, json=data | {"password": self.lecturer_password})
            self.assertEqual(created.status_code, 201, created.text)
            if data is teacher_body:
                teacher_id = created.json()["id"]
        logout()

        registration_path = "/api/auth/register"
        body = {"student_code": code.lower(), "full_name": "Người gửi đăng ký", "email": attacker, "password": self.password}
        self.assertEqual(self.client.post(registration_path, json=body | {"role": "admin"}).status_code, 422)
        self.assertEqual(self.client.post(registration_path, json=body).status_code, 202)
        self.assertEqual(self.client.post(registration_path, json=body | {"email": email}).status_code, 409)
        # Existing installations may already contain conflicting pending claims.
        # Preserve and verify those records; new duplicate claims are now refused.
        with self.db() as db:
            first_claim = db.scalar(select(Account).where(Account.login_key == attacker))
            db.add(Account(username=email, login_key=email, role="student", status="pending",
                           password_hash=first_claim.password_hash, student_code=code, full_name="Người gửi đăng ký"))
            db.commit()
        self.assertEqual(self.client.post(registration_path, json=body | {"email": email.upper()}).status_code, 409)
        self.assertEqual(login_as(email, self.password).json()["error"]["code"], "account_pending")
        self.assertEqual(self.client.get("/api/accounts/student").status_code, 401)
        with self.db() as db:
            claims = list(db.scalars(select(Account).where(Account.student_code == code)))
            self.assertEqual(len(claims), 2)
            self.assertTrue(all(item.student_id is None and item.password_hash.startswith("scrypt:") for item in claims))

        self.login()
        reviews = {item["email"]: item["id"] for item in self.client.get("/api/accounts/registrations").json()["items"]}
        review = f"/api/accounts/registrations/{reviews[email]}/review"
        other_review = f"/api/accounts/registrations/{reviews[attacker]}/review"
        verified = {"approve": True, "identity_verified": True}
        self.assertEqual(self.client.post(review, json={"approve": True}).status_code, 422)
        self.assertEqual(self.client.post(other_review, json=verified).json()["error"]["code"], "identity_email_mismatch")
        self.assertEqual(self.client.post(other_review, json={"approve": False}).json()["status"], "rejected")
        approved = self.client.post(review, json=verified)
        self.assertEqual(approved.json(), {"status": "active"})
        self.assertEqual(self.client.post(review, json=verified).status_code, 409)
        with self.db() as db:
            account = db.get(Account, reviews[email])
            self.assertEqual(account.student_id, roster_id)
            self.assertEqual(account.status, "active")
            self.assertIsNone(account.activation_hash)
        logout()

        self.assertEqual(self.client.post("/api/auth/activate", json={"email":email,"code":"x"*32,"password":self.lecturer_password}).status_code,410)
        self.assertEqual(login_as(email, "incorrect-password").status_code, 401)
        self.assertEqual(login_as(email.upper(), self.password).json()["role"], "student")
        self.assertEqual(self.client.get("/api/auth/session").json()["role"], "student")
        for path in ("/api/students", "/api/accounts/teachers", "/api/accounts/class-requests",
                     "/api/attendance/catalog", "/api/dashboard", "/api/health/ai"):
            self.assertEqual(self.client.get(path).status_code, 403)
        student = self.client.get("/api/accounts/student").json()
        self.assertEqual((student["student_code"], student["full_name"]), (code, "Hồ sơ nhà trường"))
        self.assertIsNone(student["classroom"])
        joins = "/api/accounts/student/requests"
        response = self.client.post(joins, json={"class_id": classroom["id"]})
        self.assertEqual(response.status_code, 201, response.text)
        join = response.json()
        self.assertEqual(self.client.post(joins, json={"class_id": other["id"]}).status_code, 409)
        review_join = f"/api/accounts/class-requests/{join['id']}/review"
        self.assertEqual(self.client.post(review_join, json={"approve": True}).status_code, 403)
        logout()

        self.assertEqual(login_as(other_body["username"], self.lecturer_password).json()["role"], "teacher")
        self.assertEqual(self.client.get("/api/accounts/class-requests").json()["items"], [])
        self.assertEqual(self.client.post(review_join, json={"approve": True}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/classes/{classroom['id']}/enrollments").status_code, 403)
        self.assertEqual(self.client.get(teachers_path).status_code, 403)
        logout()

        self.assertEqual(login_as(teacher_body["username"], self.lecturer_password).json()["role"], "teacher")
        teacher_session = self.client.cookies.get(COOKIE_NAME)
        self.assertEqual([item["id"] for item in self.client.get("/api/accounts/class-requests").json()["items"]], [join["id"]])
        self.assertEqual(self.client.post(review_join, json={"approve": True}).json()["status"], "approved")
        self.assertEqual(self.client.post(review_join, json={"approve": True}).status_code, 409)
        self.assertEqual(self.client.get(f"/api/students/{roster_id}").json()["classroom"]["id"], classroom["id"])
        self.client.cookies.clear()
        self.login()
        disabled = self.client.put(f"{teachers_path}/{teacher_id}", json=teacher_body | {"active": False})
        self.assertEqual(disabled.status_code, 200, disabled.text)
        logout()
        self.assertEqual(self.client.get("/api/auth/session", headers={"Cookie": f"{COOKIE_NAME}={teacher_session}"}).status_code, 401)
        self.assertEqual(login_as(teacher_body["username"], self.lecturer_password).json()["error"]["code"], "account_disabled")
        self.assertEqual(login_as(email, self.password).status_code, 200)
        self.assertEqual(self.client.get("/api/accounts/student").json()["classroom"]["id"], classroom["id"])
        self.assertEqual(self.client.post(joins, json={"class_id": other["id"]}).status_code, 409)
        logout()
        self.assertEqual(self.client.get("/api/accounts/student").status_code, 401)

    def test_profile_password_change_revokes_sessions_and_ai_health_is_separate(self):
        for path in ("/api/dashboard", "/api/auth/profile", "/api/health/ai"):
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.put("/api/auth/password", json={
            "current_password": self.password, "new_password": token_urlsafe(24),
        }).status_code, 401)
        self.login()
        with patch.object(self.app.state.face_runtime, "get", side_effect=ApiError(503, "MODEL_UNAVAILABLE", "QA")):
            self.assertEqual(self.client.get("/api/health/ai").json(), {"status": "unavailable", "code": "MODEL_UNAVAILABLE"})
            self.assertEqual(self.client.get("/api/health").json()["status"], "ok")
        username = "change-" + token_hex(5)
        password = token_urlsafe(24)
        later = token_urlsafe(24)
        teacher = self.client.post("/api/accounts/teachers", json={
            "username": username, "password": password, "full_name": "Giảng viên QA",
        })
        self.assertEqual(teacher.status_code, 201, teacher.text)

        def login_as(value):
            return self.client.post("/api/auth/login", json={"username": username, "password": value})

        self.assertEqual(login_as(password).status_code, 200)
        older_cookie = self.client.cookies.get(COOKIE_NAME)
        self.client.cookies.clear()
        self.assertEqual(login_as(password).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/profile").json()["full_name"], "Giảng viên QA")
        data = {"current_password": "incorrect", "new_password": later}
        self.assertEqual(self.client.put("/api/auth/password", json=data).json()["error"]["code"], "wrong_current_password")
        self.assertEqual(self.client.put("/api/auth/password", json=data | {"current_password": password}).status_code, 204)
        self.assertEqual(self.client.get("/api/auth/session").status_code, 401)
        self.assertEqual(self.client.get("/api/auth/session", headers={"Cookie": f"{COOKIE_NAME}={older_cookie}"}).status_code, 401)
        self.assertEqual(login_as(password).status_code, 401)
        self.assertEqual(login_as(later).status_code, 200)

    def test_csrf_rate_and_request_limits(self):
        self.login()
        self.assertEqual(self.client.post("/api/classes", json={"class_code": "X", "name": "X"},
                                        headers={"Origin": "https://untrusted.invalid"}).status_code, 403)
        self.assertEqual(self.client.post("/api/auth/login", content=b"x" * 4100).status_code, 413)
        self.assertEqual(self.client.post("/api/auth/login", content=iter([b"x" * 4097]),
                                        headers={"Content-Type": "application/json"}).status_code, 413)
        path = f"/api/students/{self.student()}/face-images"
        self.assertEqual(self.client.put(path + "/1", content=iter([b"x" * (6 * 1024 * 1024)]),
                                       headers={"Content-Type": "multipart/form-data; boundary=x"}).status_code,
                         413)
        now = monotonic()
        security = self.app.state.admin_security
        for group, count, method, target in [
            ("login", 60, "POST", "/api/auth/login"),
            ("login:security-qa", 8, "POST", "/api/auth/login"),
            ("face_writes", 20, "DELETE", path),
            ("admin_api", 300, "GET", "/api/students"),
        ]:
            security.windows[group] = deque([now] * count)
            kwargs = {"json": {"username": "security-qa", "password": self.password}} if group.startswith("login") else {}
            response = self.client.request(method, target, **kwargs)
            self.assertEqual(response.status_code, 429)
            self.assertIn("Retry-After", response.headers)
            security.windows.pop(group)
        self.assertEqual(self.client.delete(path).status_code, 204)

    def test_validation_paths_encryption_and_deletion(self):
        self.login()
        student = self.student()
        other = self.student()
        path = f"/api/students/{student}/face-images"
        photos = [("../../escape.jpg", self.image(oriented=True)),
                  ("test.png", self.image("PNG")), ("test.webp", self.image("WEBP"))]
        self.assertEqual(self.upload(path, photos, consent="false").status_code, 422)
        self.assertEqual(self.upload(path, [("fake.jpg", b"<html>test</html>"), *photos[1:]]).status_code, 415)
        self.assertEqual(self.upload(path, [("large.jpg", b"x" * (5 * 1024 * 1024 + 1)), *photos[1:]]).status_code, 413)
        output = BytesIO()
        Image.new("1", (5001, 5000)).save(output, format="PNG")
        self.assertEqual(self.upload(path, [("too-many-pixels.png", output.getvalue()), *photos[1:]]).status_code, 413)

        response = self.upload(path, photos)
        self.assertEqual(response.status_code, 201, response.text)
        items = response.json()["items"]
        photo = items[0]
        self.assertEqual((photo["width"], photo["height"]), (18, 28))
        self.assertTrue(photo["consent_at"])
        self.assertNotIn("storage_name", photo)
        url = f"{path}/{photo['id']}"
        self.assertEqual(self.client.get(f"/api/students/{other}/face-images/{photo['id']}").status_code, 404)
        self.assertIn(self.client.get(path + "/%2e%2e%2f.env").status_code, (404, 422))

        response = self.client.get(url, params={"path": "../../.env"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "private, no-store")
        with Image.open(BytesIO(response.content)) as cleaned:
            self.assertFalse(cleaned.getexif())
            self.assertEqual(cleaned.size, (18, 28))

        with self.db() as db:
            rows = list(db.scalars(select(self.FaceImage).where(self.FaceImage.student_id == student)
                                   .order_by(self.FaceImage.id)))
            paths = [self.root / item.storage_name for item in rows]
            original_name = rows[0].storage_name
            rows[0].storage_name = "../escape.jpg"
            db.commit()
        self.assertEqual(self.client.get(url).status_code, 500)
        with self.db() as db:
            row = db.get(self.FaceImage, photo["id"])
            row.storage_name = original_name
            db.commit()
        cipher = FaceCipher(self.key)
        encrypted = paths[0].read_bytes()
        self.assertTrue(encrypted.startswith(MAGIC))
        self.assertNotIn(b"synthetic private metadata", encrypted)
        self.assertEqual(cipher.decrypt_photo(encrypted, student, original_name), response.content)
        with self.assertRaises(InvalidTag):
            cipher.decrypt_photo(encrypted, other, original_name)
        paths[0].write_bytes(encrypted[:-1] + bytes([encrypted[-1] ^ 1]))
        self.assertEqual(self.client.get(url).json()["error"]["code"], "photo_integrity_error")
        paths[0].write_bytes(encrypted)

        replacement = self.client.put(url, data={"consent": "true", "policy_version": "biometrics-2026-11-20"},
                                      files={"files": ("changed.png", self.image("PNG"), "image/png")})
        self.assertEqual(replacement.status_code, 200)
        self.assertFalse(paths[0].exists())
        with self.db() as db:
            replacement_path = self.root / db.get(self.FaceImage, photo["id"]).storage_name
        self.assertTrue(replacement_path.read_bytes().startswith(MAGIC))
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertFalse(replacement_path.exists())

        with self.db() as db:
            db.add(self.FaceProfile(student_id=student, model_version="test",
                                    embedding=cipher.encrypt_embedding(b"vector", student, "test")))
            db.commit()
        self.assertEqual(self.client.delete(path).status_code, 204)
        self.assertEqual(self.client.get(path).json()["total"], 0)
        with self.db() as db:
            self.assertIsNone(db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id == student)))
        self.assertTrue(all(not file.exists() for file in paths))
        self.assertEqual(self.client.get(f"/api/students/{student}").status_code, 200)

    def test_large_valid_upload_stays_in_memory(self):
        self.login()
        path = f"/api/students/{self.student()}/face-images"
        output = BytesIO()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("private", "synthetic private metadata")
        Image.frombytes("RGB", (700, 700), token_bytes(700 * 700 * 3)).save(
            output, format="PNG", pnginfo=metadata,
        )
        name = "large.png"
        data = output.getvalue()
        self.assertGreater(len(data), 1024 * 1024)
        with patch.object(SpooledTemporaryFile, "rollover", side_effect=AssertionError("Plaintext disk spill")):
            response = self.upload(path, [(name, data), ("a.jpg", self.image()), ("b.jpg", self.image())])
        self.assertEqual(response.status_code, 201)
        first = response.json()["items"][0]["id"]
        with Image.open(BytesIO(self.client.get(f"{path}/{first}").content)) as cleaned:
            self.assertNotIn("private", cleaned.info)
        self.assertEqual(self.client.delete(path).status_code, 204)

    def test_legacy_migration_and_embedding_codec(self):
        self.login()
        student = self.student()
        original = self.image(oriented=True)
        name = token_hex(16) + ".jpg"
        raw_path = self.root / name
        raw_path.write_bytes(original)
        with self.db() as db:
            row = self.FaceImage(student_id=student, storage_name=name, mime_type="image/jpeg",
                                 width=28, height=18, size_bytes=len(original))
            db.add(row)
            db.commit()
            image_id = row.id
        with self.assertRaises(RuntimeError):
            self.prepare_storage(None)
        self.assertEqual(raw_path.read_bytes(), original)
        cipher = FaceCipher(self.key)
        self.prepare_storage(cipher)
        encrypted = raw_path.read_bytes()
        self.assertTrue(encrypted.startswith(MAGIC))
        orphan = self.root / (token_hex(16) + ".jpg")
        orphan.write_bytes(b"synthetic orphan")
        with self.assertRaises(RuntimeError):
            self.prepare_storage(FaceCipher(token_hex(32)))
        self.assertEqual(orphan.read_bytes(), b"synthetic orphan")
        self.prepare_storage(cipher)
        self.assertEqual(raw_path.read_bytes(), encrypted)
        path = f"/api/students/{student}/face-images"
        recovered = self.client.get(f"{path}/{image_id}")
        self.assertEqual(recovered.status_code, 200)
        with Image.open(BytesIO(recovered.content)) as cleaned:
            self.assertEqual(cleaned.size, (18, 28))
            self.assertFalse(cleaned.getexif())
        self.assertEqual(self.client.delete(path).status_code, 204)

        vector = b"synthetic float32 bytes"
        packed = cipher.encrypt_embedding(vector, student, "model-a")
        self.assertNotEqual(packed, cipher.encrypt_embedding(vector, student, "model-a"))
        self.assertEqual(cipher.decrypt_embedding(packed, student, "model-a"), vector)
        with self.assertRaises(InvalidTag):
            cipher.decrypt_embedding(packed, student, "model-b")
        with self.assertRaises(InvalidTag):
            cipher.decrypt_photo(packed, student, name)

    def test_key_setup_preserves_existing_key_and_refuses_existing_data(self):
        from dotenv import dotenv_values
        from backend.app import setup_security as setup

        with TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "storage.sqlite3"
            env = root / ".env"
            configured = replace(setup.settings, face_data_key="", database_path=database)
            output = StringIO()
            with patch.object(setup, "settings", configured), patch.object(setup, "ENV_PATH", env), redirect_stdout(output):
                setup.initialize_face_key()
                self.assertFalse(database.exists())
                original = env.read_bytes()
                key = dotenv_values(env, encoding="utf-8-sig")["FACE_DATA_KEY"]
                self.assertEqual(len(key), 64)
                self.assertNotIn(key, output.getvalue())
                setup.initialize_face_key()
                self.assertEqual(env.read_bytes(), original)
                setup.initialize_face_key(check_only=True)
                self.assertEqual(env.read_bytes(), original)
                env.write_text("FACE_DATA_KEY='invalid'\n", encoding="utf-8")
                with self.assertRaises(SystemExit):
                    setup.initialize_face_key()
                self.assertIn("invalid", env.read_text())
                env.unlink()
                photo_store = configured.face_image_dir
                photo_store.mkdir()
                retained = photo_store / (token_hex(16) + ".jpg")
                retained.write_bytes(b"private synthetic test fixture")
                with self.assertRaises(SystemExit):
                    setup.initialize_face_key()
                self.assertFalse(env.exists())
                self.assertEqual(retained.read_bytes(), b"private synthetic test fixture")
                retained.unlink()
                with closing(sqlite3.connect(database)) as connection:
                    connection.execute("CREATE TABLE face_profiles (student_id INTEGER, model_version TEXT, embedding BLOB)")
                    vector = FaceCipher(key).encrypt_embedding(b"synthetic vector", 1, "qa-model")
                    connection.execute("INSERT INTO face_profiles VALUES (1, 'qa-model', ?)", (vector,))
                    connection.commit()
                saved = database.read_bytes()
                with self.assertRaises(SystemExit):
                    setup.initialize_face_key()
                self.assertEqual(database.read_bytes(), saved)
                env.write_text(f"FACE_DATA_KEY='{key}'\n", encoding="utf-8-sig")
                setup.initialize_face_key(check_only=True)
                with patch.object(setup, "settings", replace(configured, face_data_key=token_hex(32))):
                    with self.assertRaises(SystemExit):
                        setup.initialize_face_key()
                self.assertEqual(database.read_bytes(), saved)

    def test_env_key_resolution_accepts_bom_empty_shell_and_other_working_directory(self):
        import runpy
        from backend.app.config import PROJECT_ROOT

        with TemporaryDirectory() as directory:
            root = Path(directory)
            config_path = root / "backend/app/config.py"
            config_path.parent.mkdir(parents=True)
            config_path.write_bytes((PROJECT_ROOT / "backend/app/config.py").read_bytes())
            key = token_hex(32)
            (root / ".env").write_text(f"FACE_DATA_KEY='{key}'\n", encoding="utf-8-sig")
            with patch.dict(os.environ, {"FACE_DATA_KEY": ""}):
                loaded = runpy.run_path(str(config_path))
                self.assertEqual(loaded["settings"].face_data_key, key)
                self.assertEqual(loaded["ENV_PATH"], root / ".env")
            with patch.dict(os.environ, {"FACE_DATA_KEY": self.key}):
                self.assertEqual(runpy.run_path(str(config_path))["settings"].face_data_key, self.key)

    def test_local_origin_encrypted_upload_view_and_ai_input(self):
        from backend.app.security import ApiProtection
        from backend.app.services.face_ai import engine_image
        from backend.app.services.face_images import read_registration_photo

        self.login()
        student = self.student()
        path = f"/api/students/{student}/face-images"
        local_origin = "http://localhost:15173"
        with patch.object(self.app.state, "face_cipher", None):
            unavailable = self.client.post(path)
            self.assertEqual(unavailable.status_code, 503)
            self.assertEqual(unavailable.json()["error"]["code"], "face_data_unconfigured")
        middleware = self.app.middleware_stack
        while not isinstance(middleware, ApiProtection):
            middleware = middleware.app
        with patch.object(middleware, "trusted_origins", (*middleware.trusted_origins, local_origin)):
            uploaded = self.client.post(path, data={"consent": "true", "policy_version": "biometrics-2026-11-20"}, headers={
                "Origin": local_origin, "Host": "127.0.0.1:8000", "X-Forwarded-Proto": "http",
                "Sec-Fetch-Site": "same-origin",
            }, files=[("files", ("camera.jpg", self.image(), "image/jpeg")) for _ in range(3)])
            self.assertEqual(uploaded.status_code, 201, uploaded.text)
            image = uploaded.json()["items"][0]
            viewed = self.client.get(f"{path}/{image['id']}", headers={"Origin": local_origin})
            self.assertEqual(viewed.status_code, 200)
            self.assertEqual(viewed.headers["cache-control"], "private, no-store")
            with self.db() as db:
                row = db.get(self.FaceImage, image["id"])
                saved = (self.root / row.storage_name).read_bytes()
                self.assertTrue(saved.startswith(MAGIC))
                photo = read_registration_photo(row, self.app.state.face_cipher)
                self.assertEqual(photo, viewed.content)
                self.assertEqual(engine_image(photo, row.mime_type, 0)["data"], photo)
            denied = self.client.post(path, data={"consent": "true"}, headers={"Origin": "https://attacker.invalid"})
            self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.client.delete(path).status_code, 204)

    def test_academic_management_and_class_scoped_roster(self):
        from backend.app.models import AttendanceRecord

        self.assertEqual(self.client.get("/api/majors").status_code, 401)
        self.login()
        first, second = self.classroom(), self.classroom()
        source = first["id"]
        target = second["id"]
        filters = {"major_id": first["major"]["id"], "cohort_id": first["cohort"]["id"]}
        classes = self.client.get("/api/classes", params=filters).json()["items"]
        self.assertEqual([item["id"] for item in classes], [source])
        self.assertEqual(self.client.post("/api/students", json={
            "student_code": token_hex(5), "full_name": "Missing class",
        }).status_code, 422)
        student = self.student(first)
        self.assertEqual(self.client.post(f"/api/classes/{target}/enrollments", json={
            "student_id": student,
        }).json()["error"]["code"], "student_has_primary_class")

        source_id = f"/api/classes/{source}"
        target_id = f"/api/classes/{target}"
        subjects = []
        for name in ("Subject A", "Subject B"):
            body = {"code": token_hex(4), "name": name}
            response = self.client.post("/api/subjects", json=body)
            self.assertEqual(response.status_code, 201)
            subject = response.json()["id"]
            self.assertEqual(self.client.post("/api/subjects", json=body).status_code, 409)
            self.assertEqual(self.client.post(source_id + "/subjects", json={"subject_id": subject}).status_code, 201)
            subjects.append(subject)
        self.assertEqual(self.client.get(source_id).json()["subject_count"], 2)
        self.assertEqual(self.client.post(target_id + "/subjects", json={"subject_id": subjects[0]}).status_code, 201)
        self.assertEqual(self.client.post(target_id + "/subjects", json={"subject_id": subjects[0]}).status_code, 409)

        body = {"subject_id": subjects[0], "starts_at": "2026-11-16T10:00:00+07:00", "status": "open"}
        created = self.client.post(source_id + "/sessions", json=body)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["starts_at"], "2026-11-16T03:00:00Z")
        self.assertEqual(self.client.post(source_id + "/sessions", json={
            **body, "starts_at": "2026-11-16T03:00:00Z",
        }).status_code, 409)
        self.assertEqual(self.client.post(source_id + "/sessions", json={**body, "subject_id": subjects[1]}).status_code, 201)
        self.assertEqual(self.client.post(target_id + "/sessions", json={**body, "subject_id": subjects[1]}).status_code, 404)
        self.assertEqual(self.client.post(target_id + "/sessions", json=body).status_code, 201)
        session = created.json()["id"]
        self.assertEqual(self.client.put(f"{target_id}/sessions/{session}", json=body).status_code, 404)
        self.assertEqual(self.client.delete(f"{source_id}/subjects/{subjects[0]}").status_code, 409)

        student_path = f"/api/students/{student}"
        student_data = self.client.get(student_path).json()
        self.assertEqual(student_data["classroom"]["id"], source)
        self.assertEqual(self.client.put(student_path, json={
            "student_code": student_data["student_code"], "full_name": student_data["full_name"], "class_id": target,
        }).json()["error"]["code"], "transfer_confirmation_required")
        with self.db() as db:
            db.add(AttendanceRecord(student_id=student, session_id=session, status="present",
                                    confirmation_method="manual"))
            db.commit()
        transfer_data = {"from_class_id": source, "to_class_id": target}
        self.assertEqual(self.client.post(student_path + "/transfer", json=transfer_data).status_code, 200)
        self.assertEqual(self.client.post(student_path + "/transfer", json=transfer_data).json()["error"]["code"],
                         "stale_primary_class")
        self.assertEqual(self.client.get(source_id + "/enrollments").json()["total"], 0)
        self.assertEqual(self.client.get(target_id + "/enrollments").json()["items"][0]["id"], student)
        self.assertEqual(self.client.delete(f"{source_id}/sessions/{session}").status_code, 409)
        with self.db() as db:
            record = db.scalar(select(AttendanceRecord).where(AttendanceRecord.session_id == session))
            self.assertEqual((record.student_id, record.status), (student, "present"))

    @staticmethod
    def workbook(rows, headers=("student_code", "full_name", "major", "cohort", "class_code"), padding=False):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        if padding:
            sheet["A2"].number_format = "000000"
        stream = BytesIO()
        workbook.save(stream)
        workbook.close()
        return stream.getvalue()

    def send_workbook(self, step, content, *, token=None, classroom=None, filename="sample.xlsx"):
        return self.client.post(
            f"/api/students/import/{step}", files={"file": (filename, content)},
            data={"token": token} if token is not None else None,
            params={"class_id": classroom["id"]} if classroom is not None else None,
        )

    def test_lecturer_can_manage_roster_but_cannot_access_biometrics_or_admin_actions(self):
        self.login()
        first, second = self.classroom(), self.classroom()
        existing = self.student(first)
        from backend.app.models import Account, TeacherClass
        with self.db() as db:
            teacher_id=db.scalar(select(Account.id).where(Account.username=='lecturer-qa'))
            db.query(TeacherClass).filter(TeacherClass.teacher_id==teacher_id).delete()
            db.add_all([TeacherClass(teacher_id=teacher_id,class_id=item['id']) for item in (first,second)])
            db.commit()
        self.client.post("/api/auth/logout")
        self.assertEqual(self.send_workbook("preview", b"not a sheet").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "username": "lecturer-qa", "password": self.lecturer_password,
        }).json()["role"], "teacher")
        self.assertEqual(self.client.get("/api/auth/session").json()["role"], "teacher")
        self.assertEqual(self.client.get("/api/classes").status_code, 200)
        self.assertEqual(self.client.get("/api/majors").status_code, 200)
        self.assertEqual(self.client.post("/api/majors", json={"code": "DENIED", "name": "Denied"}).status_code, 403)
        self.assertEqual(self.client.get(f"/api/students/{existing}/face-images").status_code, 403)
        self.assertIsNone(self.client.get(f"/api/students/{existing}").json()["image_count"])
        self.student(first)
        transfer_data = {"from_class_id": first["id"], "to_class_id": second["id"]}
        self.assertEqual(self.client.post(f"/api/students/{existing}/transfer", json=transfer_data).status_code, 200)
        columns = [second["major"]["code"], second["cohort"]["code"], second["class_code"]]
        code = token_hex(5).upper()
        content = self.workbook([(code, "Đặng Minh An", *columns)])
        result = self.send_workbook("preview", content, classroom=second)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["valid_count"], 1)
        receipt = result.json()["token"]
        self.assertEqual(self.send_workbook("confirm", content, token=receipt, classroom=first).status_code, 409)
        self.assertEqual(self.send_workbook("confirm", content, token=receipt, classroom=second).json(),
                         {"imported_count": 1})
        roster = self.client.get(f"/api/classes/{second['id']}/enrollments", params={"q": "dang minh an"}).json()
        self.assertEqual([student["student_code"] for student in roster["items"]], [code])
        self.login()
        record = self.client.get("/api/students", params={"q": code}).json()["items"][0]
        self.assertEqual((record["image_count"], record["face_status"]), (0, "no_images"))

    def test_xlsx_preview_row_errors_revalidation_and_atomic_import(self):
        self.login()
        classroom, other = self.classroom(), self.classroom()
        columns = [classroom["major"]["code"], classroom["cohort"]["code"], classroom["class_code"]]
        existing_id = self.student(classroom)
        existing = self.client.get(f"/api/students/{existing_id}").json()["student_code"]
        self.assertEqual(self.send_workbook("preview", b"not a workbook").status_code, 422)
        self.assertEqual(self.send_workbook("preview", b"x", filename="wrong.xls").status_code, 415)
        self.assertEqual(self.send_workbook("preview", b"x" * (2 * 1024 * 1024 + 1)).status_code, 413)
        bad_header = self.workbook([("A",)], headers=("student_code", "student_code"))
        self.assertEqual(self.send_workbook("preview", bad_header).json()["error"]["code"], "xlsx_headers")
        self.assertEqual(self.send_workbook("preview", self.workbook([])).json()["error"]["code"], "xlsx_empty")

        bad = self.workbook([
            ("dup", "First", *columns), (None,) * 5, (" DUP ", "Second", *columns),
            (existing.lower(), "Existing", *columns), ("F", "=1+1", *columns),
            ("G", None, columns[0], columns[1], "MISSING"),
            ("H", "Mismatch", "INVALID", "WRONG", columns[2]),
        ])
        preview = self.send_workbook("preview", bad, classroom=classroom).json()
        self.assertEqual(preview["error_count"], 6)
        self.assertIsNone(preview["token"])
        errors = {row["row"]: " ".join(row["errors"]) for row in preview["rows"]}
        self.assertEqual(set(errors), {2, 4, 5, 6, 7, 8})
        self.assertTrue(all("Trùng" in errors[row] for row in (2, 4)))
        self.assertIn("đã tồn tại", errors[5])
        self.assertIn("công thức", errors[6])
        self.assertIn("Thiếu full_name", errors[7])
        self.assertIn("Ngành không khớp", errors[8])
        self.assertIn("Khóa tuyển sinh không khớp", errors[8])
        self.assertEqual(self.send_workbook("confirm", bad).status_code, 409)

        numeric_id = 271
        code_a, code_b = token_hex(5).upper(), token_hex(5).upper()
        valid = self.workbook([
            (numeric_id, "Padded code", classroom["major"]["name"], classroom["cohort"]["name"], columns[2]),
            (code_a, "Winner", *columns), (code_b, "Rollback", *columns),
        ], padding=True)
        self.assertEqual(self.send_workbook("preview", valid, classroom=other).json()["error_count"], 3)
        result = self.send_workbook("preview", valid, classroom=classroom)
        self.assertEqual(result.status_code, 200, result.text)
        preview = result.json()
        self.assertEqual(preview["valid_count"], 3)
        self.assertEqual(preview["rows"][0]["student_code"], "000271")
        self.assertEqual(self.client.get("/api/students", params={"q": code_a}).json()["total"], 0)
        forged = self.workbook([("FORGED", "Different file", *columns)])
        self.assertEqual(self.send_workbook("confirm", forged, token=preview["token"], classroom=classroom).status_code, 409)
        self.assertEqual(self.client.post("/api/students", json={
            "student_code": code_a, "full_name": "Race winner", "class_id": classroom["id"],
        }).status_code, 201)
        result = self.send_workbook("confirm", valid, token=preview["token"], classroom=classroom)
        self.assertEqual(result.status_code, 409)
        self.assertIn("đã tồn tại", result.json()["error"]["fields"]["3"])
        self.assertEqual(self.client.get("/api/students", params={"q": code_b}).json()["total"], 0)

    @staticmethod
    def blank_frame():
        output = BytesIO()
        Image.new("RGB", (640, 480), "slategray").save(output, format="JPEG")
        return output.getvalue()

    def require_real_models(self):
        try:
            return self.app.state.face_runtime.get()
        except ApiError as error:
            self.skipTest(f"Real model test blocked: {error.code}")

    def submit_frame(self, class_id, data):
        return self.client.post(f"/api/classes/{class_id}/face-recognition/test",
                                files={"frame": ("frame.jpg", data, "image/jpeg")})

    def test_real_models_reject_no_face_and_frame_never_saves_attendance(self):
        from backend.app.models import AttendanceRecord
        from sqlalchemy import func

        self.require_real_models()
        self.photo_quality_patch.stop()
        frame = self.blank_frame()
        self.assertEqual(self.submit_frame(1, frame).status_code, 401)
        self.login()
        classroom = self.classroom()
        student = self.student(classroom)
        images = f"/api/students/{student}/face-images"
        enrollment = f"/api/students/{student}/face-registration"
        self.assertEqual(self.client.post(enrollment, json={}).json()["error"]["code"], "INVALID_IMAGE_COUNT")
        uploaded = self.upload(images, [(f"{index}.jpg", frame) for index in range(3)])
        self.assertEqual(uploaded.status_code, 422)
        self.assertEqual(uploaded.json()["error"]["code"], "NO_FACE")
        self.assertEqual(self.client.get(enrollment).json()['status'], 'no_images')
        self.assertEqual(self.client.get(images).json()["total"], 0)
        self.assertEqual(self.submit_frame(classroom["id"], b"fake JPEG").status_code, 415)
        self.assertEqual(self.submit_frame(classroom["id"], b"x" * (10 * 1024 * 1024 + 1)).status_code, 413)
        stored_files = set(self.root.iterdir())
        response = self.submit_frame(classroom["id"], frame)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["faces"], [])
        self.assertEqual((response.json()["image_width"], response.json()["image_height"]), (640, 480))
        self.assertEqual(set(self.root.iterdir()), stored_files)
        with self.db() as db:
            self.assertIsNone(db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id == student)))
            self.assertEqual(db.scalar(select(func.count(AttendanceRecord.id)).where(
                AttendanceRecord.student_id == student
            )), 0)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "username": "lecturer-qa", "password": self.lecturer_password,
        }).status_code, 200)
        self.assertEqual(self.client.get(enrollment).status_code, 403)
        self.assertEqual(self.client.post(enrollment, json={}).status_code, 403)
        self.assertEqual(self.submit_frame(classroom["id"], frame).status_code, 403)
        self.login()
        self.assertEqual(self.client.delete(images).status_code, 204)
        self.assertEqual(self.client.get(enrollment).json()["status"], "no_images")

    def test_ai_candidate_scope_and_cipher_using_non_biometric_vectors(self):
        from backend.app.services.face_ai import candidate_rows, safe_result, unpack_vector
        from backend.app.models import Account, FaceApproval
        from backend.app.services.face_review import now

        self.login()
        selected, other = self.classroom(), self.classroom()
        inside, outside, invalid = self.student(selected), self.student(other), self.student(selected)
        frame = self.blank_frame()
        cipher = FaceCipher(self.key)
        packed = struct.pack("<2f", 1.0, 0.0)
        version = "contract-test"
        for student in (inside, outside, invalid):
            path = f"/api/students/{student}/face-images"
            self.assertEqual(self.upload(path, [(f"{index}.jpg", frame) for index in range(3)]).status_code, 201)
            self.addCleanup(self.client.delete, path)
            with self.db() as db:
                encrypted = cipher.encrypt_embedding(packed, student, version)
                if student == invalid:
                    encrypted = encrypted[:-1] + bytes([encrypted[-1] ^ 1])
                db.add(self.FaceProfile(student_id=student, model_version=version, embedding=encrypted))
                db.add(FaceApproval(student_id=student, model_version=version, embedding=encrypted,
                                    approved_by=db.scalar(select(Account.id).where(Account.role == "admin").limit(1)),
                                    approved_at=now(), expires_at=now()+timedelta(days=1)))
                db.commit()

        with self.db() as db:
            identities = {row.id: row for row in candidate_rows(db, selected["id"], version)}
            self.assertEqual(set(identities), {inside, invalid})
            self.assertNotEqual(identities[inside].embedding, packed)
            self.assertEqual(unpack_vector(cipher, identities[inside].embedding, inside, version, 2), [1, 0])
            self.assertIsNone(unpack_vector(cipher, identities[invalid].embedding, invalid, version, 2))
            self.assertEqual(candidate_rows(db, selected["id"], "different-model"), [])
        result = safe_result({
            "frame_id": 1, "model_version": version, "image_width": 20, "image_height": 20,
            "faces": [{"bbox": {"x": 0, "y": 0, "width": 10, "height": 10},
                       "student_id": outside, "similarity": .99, "status": "matched"}],
        }, SimpleNamespace(model_version=version), {inside: identities[inside]}, .363).faces[0]
        self.assertEqual((result.status, result.student_id, result.student_code, result.full_name),
                         ("unknown", None, None, None))
        for student in (inside, outside, invalid):
            path = f"/api/students/{student}/face-images"
            self.assertEqual(self.client.delete(path).status_code, 204)
        with self.db() as db:
            self.assertFalse(list(db.scalars(select(self.FaceProfile).where(
                self.FaceProfile.student_id.in_([inside, outside, invalid])
            ))))

    def test_real_portraits_enroll_reregister_and_match_when_configured(self):
        location = os.getenv("CAMPUSCHECK_FACE_TEST_DIR")
        if not location:
            self.skipTest("BLOCKED: no consented portrait fixtures configured")
        root = Path(location)
        samples = {
            group: sorted((root / group / "enroll").glob("*"))
            for group in ("member", "outside")
        }
        probes = {name: root / name / "probe.jpg" for name in ("member", "outside", "unknown")}
        if any(not 1 <= len(paths) <= 5 for paths in samples.values()) or not all(p.is_file() for p in probes.values()):
            self.skipTest("BLOCKED: incomplete consented portrait fixtures")
        self.require_real_models()
        self.photo_quality_patch.stop()
        self.login()
        classes = {group: self.classroom() for group in samples}
        students = {group: self.student(classes[group]) for group in samples}
        for group, paths in samples.items():
            student = students[group]
            self.addCleanup(self.client.delete, f"/api/students/{student}/face-images")
            uploaded = self.upload(f"/api/students/{student}/face-images", [(p.name, p.read_bytes()) for p in paths])
            self.assertEqual(uploaded.status_code, 201)
            route = f"/api/students/{student}/face-registration"
            initial = self.client.post(route, json={})
            self.assertEqual(initial.status_code, 200, initial.text)
            self.assertEqual(initial.json()["status"], "pending_review")
            review = self.client.get(f"/api/students/{student}/face-review").json()
            self.assertEqual(self.client.post(f"/api/face-reviews/{student}/decision", json={
                "action": "approve", "revision": review["revision"], "reason": "Verified consented fixture identity",
                "identity_verified": True, "duplicate_acknowledged": True,
            }).status_code, 200)
            with self.db() as db:
                profile = db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id == student))
                self.assertTrue(profile.embedding.startswith(MAGIC))
                profile_id = profile.id
            again = self.client.post(route, json={"reprocess": True})
            self.assertEqual(again.status_code, 200, again.text)
            with self.db() as db:
                ids = db.scalars(select(self.FaceProfile.id).where(self.FaceProfile.student_id == student)).all()
                self.assertEqual(ids, [profile_id])

        target = classes["member"]["id"]
        for group, path in probes.items():
            result = self.submit_frame(target, path.read_bytes())
            self.assertEqual(result.status_code, 200, result.text)
            faces = result.json()["faces"]
            self.assertEqual(len(faces), 1, f"Expected one clear face for {group}")
            expected = students["member"] if group == "member" else None
            self.assertEqual(faces[0]["student_id"], expected)
            self.assertEqual(faces[0]["status"], "matched" if expected else "unknown")

    def attendance_subject(self, classroom):
        created = self.client.post("/api/subjects", json={"code": token_hex(5), "name": "Môn QA"})
        self.assertEqual(created.status_code, 201)
        subject = created.json()
        assigned = self.client.post(f"/api/classes/{classroom['id']}/subjects", json={"subject_id": subject["id"]})
        self.assertEqual(assigned.status_code, 201)
        return subject

    def test_live_attendance_workflow_scope_stability_results_and_audit(self):
        from backend.app.models import AttendanceRecord, Account, TeacherClass
        from backend.app.services import attendance

        self.login()
        classroom, other = self.classroom(), self.classroom()
        subject, other_subject = self.attendance_subject(classroom), self.attendance_subject(other)
        students = [self.student(classroom) for _ in range(4)]
        outside = self.student(other)
        with self.db() as db:
            teacher_id=db.scalar(select(Account.id).where(Account.username=='lecturer-qa'))
            db.query(TeacherClass).filter(TeacherClass.teacher_id==teacher_id).delete()
            db.add(TeacherClass(teacher_id=teacher_id,class_id=classroom['id']));db.commit()
        now = attendance.utc_now().replace(microsecond=0)
        starts_at = now.replace(tzinfo=timezone.utc).isoformat()
        scope = f"/api/attendance/classes/{classroom['id']}/subjects/{subject['id']}/sessions"
        other_scope = f"/api/attendance/classes/{other['id']}/subjects/{other_subject['id']}/sessions"
        options = {"starts_at": starts_at, "late_minutes": 1, "window_seconds": 8}
        self.assertEqual(self.client.post(other_scope, json=options).status_code, 201)
        deleted_in_draft = self.client.delete(f"/api/students/{outside}")
        self.assertEqual(deleted_in_draft.status_code, 200)
        self.assertEqual(deleted_in_draft.json()["mode"], "soft_deleted")
        self.assertEqual(self.client.post(f"/api/students/{outside}/restore").status_code, 200)
        self.client.post("/api/auth/logout")
        self.assertEqual(self.client.get("/api/attendance/catalog").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={
            "username": "lecturer-qa", "password": self.lecturer_password,
        }).status_code, 200)
        with patch.object(attendance, "settings", replace(attendance.settings,
                          lecturer_attendance_classes=frozenset({classroom["class_code"]}))):
            self.assertEqual([row["id"] for row in self.client.get("/api/attendance/catalog").json()["classes"]],
                             [classroom["id"]])
            self.assertEqual(self.client.get(f"/api/attendance/classes/{other['id']}/subjects").status_code, 404)
            self.assertEqual(self.client.post(other_scope, json=options).status_code, 404)
            response = self.client.post(scope, json=options)
            self.assertEqual(response.status_code, 201, response.text)
            snapshot = response.json()
            session_id = snapshot["id"]
            self.assertEqual(self.client.post(scope, json=options).status_code, 409)
            self.assertEqual({row["student_id"] for row in snapshot["participants"]}, set(students))
            dashboard = self.client.get("/api/dashboard").json()
            self.assertEqual((dashboard["students"], dashboard["classes"], dashboard["subjects"], dashboard["sessions"]), (4, 1, 1, 1))
            self.assertEqual((dashboard["eligible"], dashboard["by_class"], dashboard["by_subject"]), (0, [], []))
            self.assertEqual([row["id"] for row in dashboard["recent"]], [session_id])
            self.assertTrue(all(row["proposal"] == "pending" and row["official"] is None for row in snapshot["participants"]))
            path = f"/api/attendance/sessions/{session_id}"
            self.assertEqual(self.client.post(path + "/actions", json={"action": "start"}).status_code, 422)
            started = self.client.post(path + "/actions", json={"action": "start", "camera_consent": True}).json()
            generation = started["generation"]
            with self.db() as db, patch.object(attendance, "utc_now", return_value=now + timedelta(seconds=1)):
                actor = self.app.state.admin_security.session(self.client.cookies.get(COOKIE_NAME))
                attendance.reserve_frame(db, session_id, generation, 1, actor)
                stable, eligible = attendance.apply_frame(db, session_id, generation, 1, {students[0], outside}, actor)
                self.assertEqual((stable, eligible), ([], {students[0]}))
                with self.assertRaises(ApiError):
                    attendance.reserve_frame(db, session_id, generation, 1, actor)
                db.rollback()
            paused = self.client.post(path + "/actions", json={"action": "pause"}).json()
            self.assertEqual(paused["state"], "paused")
            stale = self.client.post(path + "/frames", params={"generation": generation, "frame_id": 2})
            self.assertEqual(stale.status_code, 409)
            resumed = self.client.post(path + "/actions", json={"action": "resume", "camera_consent": True}).json()
            self.assertGreater(resumed["generation"], generation)
            for frame_id, seconds in enumerate((2, 3, 4, 61, 62, 63), start=2):
                member = students[0] if seconds < 60 else students[1]
                with self.db() as db, patch.object(attendance, "utc_now", return_value=now + timedelta(seconds=seconds)):
                    attendance.reserve_frame(db, session_id, resumed["generation"], frame_id, actor)
                    stable, _ = attendance.apply_frame(db, session_id, resumed["generation"], frame_id, {member}, actor)
                if seconds not in {4, 63}:
                    self.assertEqual(stable, [])
            finished = self.client.post(path + "/actions", json={"action": "finish"}).json()
            proposals = {row["student_id"]: row["proposal"] for row in finished["participants"]}
            self.assertEqual(proposals, dict(zip(students, ("present", "late", "pending", "pending"))))
            self.assertEqual(self.client.get(path + "/csv").status_code, 409)
            self.assertEqual(self.client.put(path + "/results", json={"revision": 0, "results": []}).status_code, 422)
            results = [{"student_id": key, "status": value} for key, value in zip(students, attendance.STATUSES)]
            body = {"revision": 0, "results": results}
            self.assertEqual(self.client.put(path + "/results", json=body).status_code, 200)
            dashboard = self.client.get("/api/dashboard").json()
            self.assertEqual((dashboard["attended"], dashboard["eligible"]), (2, 3))
            self.assertEqual([row["id"] for row in dashboard["by_class"]], [classroom["id"]])
            self.assertEqual([row["id"] for row in dashboard["by_subject"]], [subject["id"]])
            self.assertEqual(self.client.put(path + "/results", json=body).json()["revision"], 1)
            amended = [{**item, "status": "excused"} if item["student_id"] == students[2] else item for item in results]
            self.assertEqual(self.client.put(path + "/results", json={"revision": 0, "results": amended}).status_code, 409)
            saved = self.client.put(path + "/results", json={"revision": 1, "results": amended}).json()
            self.assertEqual(saved["counts"], {"present": 1, "late": 1, "absent": 0, "excused": 2})
            self.assertEqual(len(saved["changes"]), 5)
            self.assertEqual((saved["changes"][0]["actor"], saved["changes"][0]["previous"]),
                             ("lecturer-qa", "absent"))
            history = self.client.get("/api/attendance/sessions", params={"history": True}).json()
            self.assertIn(session_id, [row["id"] for row in history["items"]])
            self.assertEqual(self.client.get(path + "/csv").status_code, 200)
            with self.db() as db:
                records = list(db.scalars(select(AttendanceRecord).where(AttendanceRecord.session_id == session_id)))
                self.assertEqual(len(records), 4)
                self.assertEqual({row.student_id for row in records}, set(students))

    def test_live_frame_round_trip_actual_models_no_face(self):
        from datetime import datetime

        self.require_real_models()
        self.login()
        classroom = self.classroom()
        subject = self.attendance_subject(classroom)
        self.student(classroom)
        created = self.client.post(f"/api/attendance/classes/{classroom['id']}/subjects/{subject['id']}/sessions",
            json={"starts_at": datetime.now(timezone.utc).isoformat()}).json()
        path = f"/api/attendance/sessions/{created['id']}"
        run = self.client.post(path + "/actions", json={"action": "start", "camera_consent": True}).json()
        frame_params = {"generation": run["generation"], "frame_id": 1}
        invalid = self.client.post(path + "/frames", params=frame_params,
            files={"frame": ("camera.jpg", b"not an image", "image/jpeg")})
        self.assertEqual(invalid.status_code, 415)
        response = self.client.post(path + "/frames",
            params=frame_params,
            files={"frame": ("camera.jpg", self.blank_frame(), "image/jpeg")})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual((response.json()["frame_id"], response.json()["faces"], response.json()["stable"]), (1, [], []))
        current = self.client.get(path).json()
        self.assertEqual(current["participants"][0]["proposal"], "pending")
        self.assertIsNone(current["participants"][0]["official"])

    def test_live_frame_timeout_never_applies_inference(self):
        from datetime import datetime

        from backend.app.routers import attendance

        self.login()
        classroom = self.classroom()
        subject = self.attendance_subject(classroom)
        self.student(classroom)
        created = self.client.post(f"/api/attendance/classes/{classroom['id']}/subjects/{subject['id']}/sessions",
            json={"starts_at": datetime.now(timezone.utc).isoformat()}).json()
        path = f"/api/attendance/sessions/{created['id']}"
        run = self.client.post(path + "/actions", json={"action": "start", "camera_consent": True}).json()
        started, release, completed = Event(), Event(), Event()

        def slow_inference(*_args):
            started.set()
            release.wait(3)
            completed.set()

        with patch.object(attendance, "infer", slow_inference), patch.object(attendance, "FRAME_TIMEOUT_SECONDS", 0.5), \
                patch.object(attendance, "record_inference") as apply:
            try:
                response = self.client.post(path + "/frames", params={"generation": run["generation"], "frame_id": 1},
                    files={"frame": ("camera.jpg", self.blank_frame(), "image/jpeg")})
                self.assertTrue(started.is_set())
                self.assertEqual(response.status_code, 504)
                self.assertEqual(response.json()["error"]["code"], "attendance_ai_timeout")
            finally:
                release.set()
            self.assertTrue(completed.wait(2))
            apply.assert_not_called()

    def test_academic_migration_keeps_legacy_memberships_records_and_embedding(self):
        from backend.app.database import Base, enable_sqlite_foreign_keys
        from backend.app.migrations import migrate_academic_schema
        from backend.app.services.management import assign_primary_class, get_student, list_students

        legacy_path = self.database_path.with_name("academic-legacy.sqlite3")
        with sqlite3.connect(legacy_path) as legacy:
            legacy.executescript("""
                CREATE TABLE classes (id INTEGER PRIMARY KEY, class_code TEXT UNIQUE, name TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE students (id INTEGER PRIMARY KEY, student_code TEXT UNIQUE, full_name TEXT, email TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE enrollments (id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
                    class_id INTEGER REFERENCES classes(id), created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, UNIQUE(student_id, class_id));
                CREATE TABLE attendance_sessions (id INTEGER PRIMARY KEY, class_id INTEGER REFERENCES classes(id),
                    starts_at DATETIME, status TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, UNIQUE(class_id, starts_at));
                CREATE TABLE attendance_records (id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
                    session_id INTEGER REFERENCES attendance_sessions(id), status TEXT, confirmation_method TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(session_id, student_id));
                CREATE TABLE face_profiles (id INTEGER PRIMARY KEY, student_id INTEGER REFERENCES students(id),
                    model_version TEXT, embedding BLOB, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, UNIQUE(student_id));
                INSERT INTO classes(id, class_code, name) VALUES (1, 'A', 'Class A'), (2, 'B', 'Class B');
                INSERT INTO students(id, student_code, full_name) VALUES
                    (1, 'ONE', 'One class'), (2, 'MANY', 'Multiple classes'), (3, 'NONE', 'No class');
                INSERT INTO enrollments(id, student_id, class_id) VALUES (10, 1, 1), (11, 2, 1), (12, 2, 2);
                INSERT INTO attendance_sessions(id, class_id, starts_at, status)
                    VALUES (42, 2, '2026-11-16 03:00:00.000000', 'closed');
                INSERT INTO attendance_records(id, student_id, session_id, status, confirmation_method)
                    VALUES (99, 2, 42, 'present', 'manual');
                INSERT INTO face_profiles(id, student_id, model_version, embedding)
                    VALUES (98, 2, 'test', X'435446');
            """)
        legacy.close()
        engine = create_engine(f"sqlite:///{legacy_path.as_posix()}")
        self.addCleanup(engine.dispose)
        self.addCleanup(engine.dispose)
        event.listen(engine, "connect", enable_sqlite_foreign_keys)
        migrate_academic_schema(engine, Base.metadata)
        migrate_academic_schema(engine, Base.metadata)
        with engine.connect() as db:
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_keys").scalar_one(), 1)
            self.assertEqual(db.exec_driver_sql("PRAGMA foreign_key_check").all(), [])
            self.assertEqual(db.exec_driver_sql("SELECT id, class_id FROM students ORDER BY id").all(),
                             [(1, 1), (2, None), (3, None)])
            self.assertEqual(db.exec_driver_sql("SELECT id FROM enrollments ORDER BY id").all(),
                             [(10,), (11,), (12,)])
            self.assertEqual(db.exec_driver_sql("SELECT id, session_id, student_id FROM attendance_records").one(),
                             (99, 42, 2))
            self.assertEqual(db.exec_driver_sql("SELECT id, embedding FROM face_profiles").one(), (98, b"CTF"))
            subject = db.exec_driver_sql("SELECT subject_id FROM attendance_sessions WHERE id = 42").scalar_one()
            with self.assertRaises(IntegrityError):
                db.exec_driver_sql("""
                    INSERT INTO attendance_sessions(class_id, subject_id, starts_at) VALUES (1, ?, '2026-11-17')
                """, (subject,))
            with self.assertRaises(IntegrityError):
                db.exec_driver_sql("""
                    INSERT INTO attendance_records(student_id, session_id, status, confirmation_method)
                    VALUES (2, 42, 'present', 'manual')
                """)
        with Session(engine) as db:
            unassigned = list_students(db, page=1, page_size=10, unassigned=True)
            self.assertEqual({item.id for item in unassigned.items}, {2, 3})
            self.assertEqual([item.id for item in get_student(db, 2).legacy_classes], [1, 2])
            db.rollback()
            assign_primary_class(db, 1, 2)
            self.assertEqual(get_student(db, 2).classroom.id, 1)
            self.assertEqual(db.connection().exec_driver_sql(
                "SELECT session_id FROM attendance_records WHERE student_id=2"
            ).scalar_one(), 42)

    def signup_account(self):
        from backend.app.models import Account
        key = token_hex(7)
        body = {"student_code": key.upper(), "full_name": "Synthetic registration",
                "email": key + "@example.com", "password": self.password}
        result = self.client.post('/api/auth/register', json=body)
        self.assertEqual(result.status_code, 202, result.text)
        with self.db() as db:
            return db.scalar(select(Account.id).where(Account.login_key == body['email'])), body

    def test_registration_duplicates_and_password_protected_status(self):
        self.login()
        account_id, body = self.signup_account()
        for altered in ({'email': 'other-' + body['email']}, {'student_code': token_hex(7)}, {'email': body['email'].upper()}):
            self.assertEqual(self.client.post('/api/auth/register', json=body | altered).status_code, 409)
        self.assertEqual(self.client.post('/api/auth/register', json=body | {'role': 'admin'}).status_code, 422)
        self.client.post('/api/auth/logout')
        route = '/api/auth/registration-status'
        status_body = {'email': body['email'], 'password': self.password}
        result = self.client.post(route, json=status_body)
        self.assertEqual(result.json(), {'status': 'pending', 'reason': None, 'reviewed_at': None})
        self.assertNotIn('set-cookie', result.headers)
        self.assertEqual(result.headers['cache-control'], 'private, no-store')
        for data in (status_body | {'password': 'incorrect'}, status_body | {'email': 'missing@example.com'}):
            result = self.client.post(route, json=data)
            self.assertEqual((result.status_code, result.json()['error']['code']), (401, 'invalid_credentials'))
        result = self.client.post('/api/auth/login', json={'username': body['email'], 'password': self.password})
        self.assertEqual(result.status_code, 403)
        self.assertIn('không cần mã kích hoạt', result.json()['error']['message'])
        self.assertEqual(self.client.get(f'/api/accounts/registrations/{account_id}').status_code, 401)
        for _ in range(6):
            self.client.post(route, json=status_body | {'password': 'wrong'})
        self.assertEqual(self.client.post(route, json=status_body).status_code, 429)

    def test_admin_review_activates_without_code_and_records_history(self):
        from backend.app.models import Account, AccountReviewEvent, FaceReview, Student
        self.login()
        classroom = self.classroom()
        account_id, body = self.signup_account()
        with self.db() as db:
            db.add(Student(student_code=body['student_code'], full_name='Verified roster identity',
                           email=body['email'], class_id=classroom['id']))
            db.commit()
        path = f'/api/accounts/registrations/{account_id}'
        detail = self.client.get(path).json()
        self.assertEqual(detail['classroom']['code'], classroom['class_code'])
        self.assertIsNotNone(detail['created_at'])
        self.assertEqual(detail['events'], [])
        self.assertEqual(self.client.post(path+'/review', json={'approve': True}).status_code, 422)
        self.assertEqual(self.client.post(path+'/review', json={'approve': False, 'reason': '  '}).status_code, 422)
        decision = {'approve': True, 'identity_verified': True, 'reason': 'Verified via independent school channel'}
        self.assertEqual(self.client.post(path+'/review', json=decision).json(), {'status': 'active'})
        self.assertEqual(self.client.post(path+'/review', json=decision).status_code, 409)
        self.assertEqual(self.client.post(path+'/review', json={'approve': False}).status_code, 409)
        detail = self.client.get(path).json()
        self.assertEqual(len(detail['events']), 1)
        self.assertEqual(detail['events'][0]['status'], 'active')
        self.assertEqual(detail['events'][0]['admin'], 'security-qa')
        self.assertEqual(detail['events'][0]['account_id'], account_id)
        self.assertIsNotNone(detail['events'][0]['created_at'])
        with self.db() as db:
            account = db.get(Account, account_id)
            self.assertIsNone(account.activation_hash)
            self.assertIsNone(account.activation_expires)
            self.assertIsNone(db.get(FaceReview, account.student_id))
            admin = db.scalar(select(Account).where(Account.username == 'security-qa'))
            self.assertEqual((admin.role, admin.status), ('admin', 'active'))
            self.assertEqual(db.scalar(select(AccountReviewEvent.admin_id).where(AccountReviewEvent.account_id == account_id)), admin.id)
        self.client.post('/api/auth/logout')
        result = self.client.post('/api/auth/login', json={'username': body['email'], 'password': self.password})
        self.assertEqual((result.status_code, result.json()['role']), (200, 'student'))
        result = self.client.post('/api/auth/registration-status', json={'email': body['email'], 'password': self.password})
        self.assertEqual(result.json()['status'], 'active')

    def test_rejection_reason_private_and_cannot_be_approved_again(self):
        self.login()
        account_id, body = self.signup_account()
        route = f'/api/accounts/registrations/{account_id}'
        result = self.client.post(route+'/review', json={'approve': False, 'reason': 'Email not confirmed through school channel'})
        self.assertEqual(result.json(), {'status': 'rejected'})
        self.assertEqual(self.client.post(route+'/review', json={'approve': True, 'identity_verified': True}).status_code, 409)
        self.assertEqual(len(self.client.get(route).json()['events']), 1)
        self.client.post('/api/auth/logout')
        result = self.client.post('/api/auth/registration-status', json={'email': body['email'], 'password': self.password})
        self.assertEqual(result.json()['status'], 'rejected')
        self.assertIn('school channel', result.json()['reason'])
        self.assertEqual(self.client.post('/api/auth/registration-status', json={'email': body['email'], 'password': 'wrong'}).status_code, 401)
        self.assertEqual(self.client.post('/api/auth/login', json={'username': body['email'], 'password': self.password}).status_code, 401)

    def test_bulk_approval_atomic_confirmation_and_duplicate_guard(self):
        from backend.app.models import Account, AccountReviewEvent, Student
        self.login()
        first, first_body = self.signup_account()
        second, second_body = self.signup_account()
        route = '/api/accounts/registrations/bulk-review'
        body = {'account_ids': [first, second], 'approve': True, 'identity_verified': True, 'confirmed': True}
        for altered in ({'confirmed': False}, {'identity_verified': False}, {'account_ids': [first, first]}, {'account_ids': []}, {'approve': False}, {'confirmed': 1}):
            self.assertEqual(self.client.post(route, json=body | altered).status_code, 422)
        self.assertEqual(self.client.post(route, json=body | {'account_ids': [first, 9223372036854775806]}).status_code, 404)
        with self.db() as db:
            student = Student(student_code=second_body['student_code'], full_name='Synthetic conflict', email='other@example.com')
            db.add(student); db.commit(); student_id = student.id
        self.assertEqual(self.client.post(route, json=body).status_code, 409)
        with self.db() as db:
            self.assertTrue(all(db.get(Account, pk).status == 'pending' for pk in (first, second)))
            self.assertEqual(list(db.scalars(select(AccountReviewEvent).where(AccountReviewEvent.account_id.in_([first, second])))), [])
            db.get(Student, student_id).email = second_body['email']; db.commit()
        result = self.client.post(route, json=body)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['items'], [{'id': first, 'status': 'active'}, {'id': second, 'status': 'active'}])
        self.assertEqual(self.client.post(route, json=body).status_code, 409)
        with self.db() as db:
            self.assertEqual(len(list(db.scalars(select(AccountReviewEvent).where(AccountReviewEvent.account_id.in_([first, second]))))), 2)

    def test_review_endpoints_admin_only_and_invalid_target(self):
        from backend.app.models import Account
        self.login()
        student = self.face_student_account()
        account_id, body = self.signup_account()
        path = f'/api/accounts/registrations/{account_id}'
        bulk = {'account_ids': [account_id], 'confirmed': True, 'identity_verified': True}
        with self.db() as db:
            admin_id = db.scalar(select(Account.id).where(Account.username == 'security-qa'))
            teacher = db.scalar(select(Account.id).where(Account.role == 'teacher'))
        for invalid in (admin_id, teacher):
            self.assertEqual(self.client.post(f'/api/accounts/registrations/{invalid}/review', json={'approve': False}).status_code, 404)
        self.client.post('/api/auth/logout')
        for username, password in ((student[2], student[3]), ('lecturer-qa', self.lecturer_password)):
            self.assertEqual(self.client.post('/api/auth/login', json={'username': username, 'password': password}).status_code, 200)
            for url in ('/api/accounts/registrations', path):
                self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(path+'/review', json={'approve': True, 'identity_verified': True}).status_code, 403)
            self.assertEqual(self.client.post('/api/accounts/registrations/bulk-review', json=bulk).status_code, 403)
            self.client.post('/api/auth/logout')
        self.assertEqual(self.client.post(path+'/review', json={'approve': False}).status_code, 401)
        with self.db() as db:
            self.assertEqual(db.get(Account, account_id).status, 'pending')

    def test_account_review_migration_preserves_pending_and_admin(self):
        from backend.app.database import init_db
        from backend.app.models import Account
        self.login()
        account_id, body = self.signup_account()
        with self.db() as db:
            pending = db.get(Account, account_id)
            original_hash = pending.password_hash
            pending.status = 'approved'
            db.commit()
            before = [(row.id, row.role, row.status, row.password_hash, row.student_id) for row in db.scalars(select(Account))]
        init_db(); init_db()
        with self.db() as db:
            after = [(row.id, row.role, row.status, row.password_hash, row.student_id) for row in db.scalars(select(Account))]
        self.assertEqual(before, after)
        self.assertTrue(any(row['id'] == account_id for row in self.client.get('/api/accounts/registrations').json()['items']))
        self.assertEqual(self.client.post(f'/api/accounts/registrations/{account_id}/review', json={'approve': True, 'identity_verified': True}).status_code, 200)
        with self.db() as db:
            self.assertEqual(db.get(Account, account_id).password_hash, original_hash)

    def face_student_account(self, status="active"):
        from backend.app.models import Account
        student_id = self.student()
        username, password = "self-"+token_hex(6), token_urlsafe(24)
        with self.db() as db:
            account = Account(username=username, login_key=username, password_hash=hash_password(password),
                              role="student", status=status, student_id=student_id)
            db.add(account)
            db.commit()
            return student_id, account.id, username, password

    def test_student_self_registration_requires_review_and_invalidates_replaced_sources(self):
        from backend.app.models import FaceApproval
        from backend.app.services.face_ai import candidate_rows
        self.login()
        first = self.face_student_account()
        second = self.face_student_account()
        version = "logical-review-fixture"
        class LogicalEngine:
            embedding_size, model_version = 128, version
            def register_profile(self, images):
                assert len(images) == 3
                return {"model_version": version, "embedding": [1.0]+[0.0]*127}
        def sign(student):
            self.assertEqual(self.client.post("/api/auth/login", json={"username":student[2],"password":student[3]}).status_code,200)
        sign(first)
        self.assertEqual(self.client.get('/api/accounts/student/face-profile').json()['id'], first[0])
        hidden = f"/api/students/{second[0]}/face-images"
        for method, path in [("GET",hidden),("POST",hidden),("PUT",hidden+'/1'),("DELETE",hidden),
                             ("GET",f"/api/students/{second[0]}/face-registration"),
                             ("POST",f"/api/students/{second[0]}/face-registration")]:
            self.assertEqual(self.client.request(method,path,json={} if method=='POST' else None).status_code,404)
        self.assertEqual(self.client.get('/api/face-reviews').status_code,403)
        route = f"/api/students/{first[0]}"
        payload = self.blank_frame()
        self.assertEqual(self.client.post(route+'/face-images',data={'consent':'true'},files=[('files',('a.jpg',payload,'image/jpeg'))]*3).status_code,422)
        self.assertEqual(self.upload(route+'/face-images',[('a.jpg',payload)]*3).status_code,201)
        with patch.object(self.app.state.face_runtime,'get',return_value=LogicalEngine()):
            response=self.client.post(route+'/face-registration',json={})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'pending_review')
        for secret in ('"embedding"','storage_name','FACE_DATA_KEY','password_hash'):
            self.assertNotIn(secret,response.text)
        review=response.json()['review']
        self.assertNotIn('duplicate_warnings',review)
        self.assertEqual(self.client.post(f'/api/face-reviews/{first[0]}/decision',json={'action':'approve','revision':review['revision'],'reason':'Cannot self approve'}).status_code,403)
        self.assertEqual(self.client.post('/api/auth/login',json={'username':'lecturer-qa','password':self.lecturer_password}).status_code,200)
        self.assertEqual(self.client.post(f'/api/face-reviews/{first[0]}/decision',json={'action':'approve','revision':review['revision'],'reason':'Teacher cannot approve'}).status_code,403)
        self.assertEqual(self.client.get(f'/api/face-reviews/{first[0]}/events').status_code,403)
        with self.db() as db:
            classroom=db.get(__import__('backend.app.models',fromlist=['Student']).Student,first[0]).class_id
            self.assertEqual(candidate_rows(db,classroom,version),[])
        self.login()
        decision={'action':'approve','revision':review['revision'],'reason':'Synthetic identity verification fixture','identity_verified':True,'duplicate_acknowledged':True}
        self.assertEqual(self.client.post(f'/api/face-reviews/{first[0]}/decision',json={**decision,'identity_verified':False}).status_code,422)
        self.assertEqual(self.client.post(f'/api/face-reviews/{first[0]}/decision',json=decision).status_code,200)
        with self.db() as db:
            original=db.get(FaceApproval,first[0]).embedding
            self.assertTrue(original.startswith(MAGIC))
            self.assertEqual([row.id for row in candidate_rows(db,classroom,version)],[first[0]])
        sign(second)
        second_route=f'/api/students/{second[0]}'
        self.assertEqual(self.upload(second_route+'/face-images',[('b.jpg',payload)]*3).status_code,201)
        with patch.object(self.app.state.face_runtime,'get',return_value=LogicalEngine()):
            self.assertEqual(self.client.post(second_route+'/face-registration',json={}).status_code,200)
        self.assertNotIn('duplicate_warnings',self.client.get(second_route+'/face-review').json())
        self.login()
        warning=self.client.get(second_route+'/face-review').json()['duplicate_warnings']
        self.assertEqual(warning,[{'student_id':first[0],'possible_duplicate':True}])
        # Changing another approval while a form is open must force warning re-review.
        with self.db() as db:
            db.get(FaceApproval,first[0]).embedding=FaceCipher(self.key).encrypt_embedding(struct.pack('<128f',0,1,*([0]*126)),first[0],version)
            db.commit()
        second_review=self.client.get(second_route+'/face-review').json()
        self.assertEqual(self.client.post(f'/api/face-reviews/{second[0]}/decision',json={**decision,'revision':second_review['revision']}).status_code,409)
        with self.db() as db:
            self.assertIsNone(db.get(FaceApproval,second[0]))
            db.get(FaceApproval,first[0]).embedding=original
            db.commit()
        sign(first)
        photo=self.client.get(route+'/face-images').json()['items'][0]['id']
        replaced=self.client.put(route+f'/face-images/{photo}',data={'consent':'true','policy_version':'biometrics-2026-11-20'},files={'files':('new.jpg',payload,'image/jpeg')})
        self.assertEqual(replaced.status_code,200,replaced.text)
        with patch.object(self.app.state.face_runtime,'get',return_value=LogicalEngine()):
            newer=self.client.post(route+'/face-registration',json={'reprocess':True}).json()['review']
        with self.db() as db:
            self.assertIsNone(db.get(FaceApproval,first[0]))
        self.login()
        self.assertEqual(self.client.post(f'/api/face-reviews/{first[0]}/decision',json=decision).status_code,409)
        self.assertEqual(self.client.post(f'/api/face-reviews/{first[0]}/decision',json={'action':'reject','revision':newer['revision'],'reason':'Synthetic replacement rejected'}).status_code,200)
        self.assertNotIn(first[0], [item['id'] for item in self.client.get('/api/face-reviews?status=active').json()['items']])
        with self.db() as db:
            self.assertIsNone(db.get(FaceApproval,first[0]))
        sign(first)
        self.assertEqual(self.client.delete(route+'/face-images').status_code,204)
        self.assertEqual(self.client.get(route+'/face-review').json()['status'],'deletion_requested')
        with self.db() as db:
            self.assertIsNone(db.get(FaceApproval,first[0]))
            self.assertEqual(candidate_rows(db,classroom,version),[])
        self.login()
        revision=self.client.get(route+'/face-review').json()['revision']
        self.assertEqual(self.client.post(f'/api/face-reviews/{first[0]}/decision',json={'action':'complete_deletion','revision':revision,'reason':'Confirmed synthetic biometric deletion'}).status_code,200)
        self.assertTrue(self.client.get(f'/api/face-reviews/{first[0]}/events').json()['items'])
        self.client.delete(second_route+'/face-images')

    def test_student_disabled_during_inference_cannot_commit_candidate(self):
        from backend.app.models import Account, FaceApproval
        self.login()
        student=self.face_student_account()
        path=f'/api/students/{student[0]}'
        self.client.post('/api/auth/login',json={'username':student[2],'password':student[3]})
        self.assertEqual(self.upload(path+'/face-images',[('x.jpg',self.blank_frame())]*3).status_code,201)
        parent=self
        class DisableEngine:
            embedding_size, model_version=128,'disabled-fixture'
            def register_profile(self,images):
                with parent.db() as db:
                    db.get(Account,student[1]).status='disabled'
                    db.commit()
                return {'model_version':self.model_version,'embedding':[1.0]+[0.0]*127}
        with patch.object(self.app.state.face_runtime,'get',return_value=DisableEngine()):
            self.assertEqual(self.client.post(path+'/face-registration',json={}).status_code,401)
        self.assertEqual(self.client.get(path+'/face-images').status_code,401)
        with self.db() as db:
            self.assertIsNone(db.get(FaceApproval,student[0]))
            self.assertIsNone(db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id==student[0])))
        self.login()
        pending=self.face_student_account(status='pending')
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.post('/api/auth/login',json={'username':pending[2],'password':pending[3]}).status_code,403)
        self.assertEqual(self.client.post(f'/api/students/{pending[0]}/face-images').status_code,401)
        self.login()
        self.client.delete(path+'/face-images')

    def test_legacy_activation_code_does_not_make_student_active(self):
        from hashlib import sha256
        from backend.app.models import Account
        from backend.app.services.face_review import now
        self.login()
        student=self.face_student_account(status='approved')
        code=token_urlsafe(24)
        email='legacy-'+token_hex(5)+'@example.com'
        with self.db() as db:
            account=db.get(Account,student[1])
            account.username=account.login_key=email
            account.activation_hash=sha256(code.encode()).digest()
            account.activation_expires=now()+timedelta(hours=1)
            db.commit()
        self.client.post('/api/auth/logout')
        new_password=token_urlsafe(24)
        self.assertEqual(self.client.post('/api/auth/activate',json={'email':email,'code':code,'password':new_password}).status_code,410)
        self.assertEqual(self.client.post('/api/auth/login',json={'username':email,'password':new_password}).status_code,401)
        self.assertEqual(self.client.post('/api/auth/login',json={'username':email,'password':student[3]}).status_code,403)
        with self.db() as db:
            self.assertEqual(db.get(Account,student[1]).status,'approved')

    def test_enrollment_timeout_and_busy_worker_never_store_late_candidate(self):
        from backend.app.routers import face_ai
        self.login()
        student=self.student()
        path=f'/api/students/{student}'
        self.assertEqual(self.upload(path+'/face-images',[('qa.jpg',self.blank_frame())]*3).status_code,201)
        started,release,finished=Event(),Event(),Event()
        class SlowEngine:
            model_version,embedding_size='timeout-fixture',128
            def register_profile(self,images):
                started.set()
                release.wait(3)
                finished.set()
                return {'model_version':self.model_version,'embedding':[1.0]+[0.0]*127}
        with patch.object(self.app.state.face_runtime,'get',return_value=SlowEngine()), patch.object(face_ai,'ENROLLMENT_TIMEOUT_SECONDS',.1):
            try:
                self.assertEqual(self.client.post(path+'/face-registration',json={}).status_code,504)
                self.assertTrue(started.is_set())
                self.assertEqual(self.client.post(path+'/face-registration',json={}).status_code,429)
            finally:
                release.set()
                self.assertTrue(finished.wait(3))
        # Lock acquisition proves the detached worker completed its final deadline check.
        self.assertTrue(self.app.state.face_runtime.enrollment_lock.acquire(timeout=3))
        self.app.state.face_runtime.enrollment_lock.release()
        with self.db() as db:
            self.assertIsNone(db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id==student)))
        self.assertEqual(self.client.delete(path+'/face-images').status_code,204)

    def test_biometric_restore_requires_current_withdrawals_and_does_not_resurrect_images(self):
        from backend.app.storage_backup import create_snapshot, volume_lock
        from backend.app.restore_backup import restore_snapshot
        self.login()
        student=self.student()
        path=f'/api/students/{student}/face-images'
        self.assertEqual(self.upload(path,[('qa.jpg',self.blank_frame())]*3).status_code,201)
        with TemporaryDirectory() as temporary:
            volume=Path(temporary).resolve()
            with volume_lock(volume):
                snapshot=create_snapshot(self.database_path,volume)
            self.assertEqual(self.client.delete(path).status_code,204)
            with volume_lock(volume):
                with self.assertRaises(RuntimeError):
                    restore_snapshot(snapshot,volume)
                restored=restore_snapshot(snapshot,volume,current_database=self.database_path,
                    actor=self.app.state.admin_security.session(self.client.cookies.get(COOKIE_NAME)))
            with closing(sqlite3.connect(restored/self.database_path.name)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM face_images WHERE student_id=?',(student,)).fetchone()[0],0)
                self.assertEqual(db.execute('SELECT status FROM face_reviews WHERE student_id=?',(student,)).fetchone()[0],'withdrawn')

    def test_face_retention_and_legacy_migration_preserve_ciphertext_without_auto_approval(self):
        from backend.app.models import Account, FaceApproval, FaceReview, Student
        from backend.app.database import Base, engine
        from backend.app.migrations import migrate_academic_schema
        from backend.app.services.face_ai import candidate_rows
        from backend.app.services.face_retention import purge_expired
        from backend.app.services.face_review import now
        self.login()
        student=self.student()
        encrypted=FaceCipher(self.key).encrypt_embedding(struct.pack('<128f',1,*([0]*127)),student,'legacy-review')
        with self.db() as db:
            db.add(self.FaceProfile(student_id=student,model_version='legacy-review',embedding=encrypted))
            db.commit()
        migrate_academic_schema(engine,Base.metadata)
        with self.db() as db:
            self.assertEqual(db.scalar(select(self.FaceProfile).where(self.FaceProfile.student_id==student)).embedding,encrypted)
            self.assertEqual(db.get(FaceReview,student).status,'pending_review')
            self.assertIsNone(db.get(FaceApproval,student))
        path=f'/api/students/{student}/face-images'
        self.assertEqual(self.upload(path,[('x.jpg',self.blank_frame())]*3).status_code,201)
        with self.db() as db:
            admin=db.scalar(select(Account.id).where(Account.role=='admin').limit(1))
            review=db.get(FaceReview,student)
            review.status='active'
            review.photo_expires_at=now()-timedelta(seconds=1)
            db.add(FaceApproval(student_id=student,model_version='legacy-review',embedding=encrypted,
                                approved_by=admin,approved_at=now(),expires_at=now()+timedelta(days=1)))
            db.commit()
        purge_expired()
        self.assertEqual(self.client.get(path).json()['total'],0)
        with self.db() as db:
            self.assertIsNotNone(db.get(FaceApproval,student))
            self.assertEqual([row.id for row in candidate_rows(db,db.get(Student,student).class_id,'legacy-review')],[student])
            db.get(FaceApproval,student).expires_at=now()-timedelta(seconds=1)
            db.commit()
        purge_expired()
        with self.db() as db:
            self.assertIsNone(db.get(FaceApproval,student))
