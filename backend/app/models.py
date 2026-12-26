from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, LargeBinary, String, text
from sqlalchemy import UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class Student(TimestampMixin, Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_code: Mapped[str] = mapped_column(String(30), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str | None] = mapped_column(String(254))
    class_id: Mapped[int | None] = mapped_column(ForeignKey("classes.id"), index=True)
    is_deleted: Mapped[bool] = mapped_column(default=False, server_default=text("0"), index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True)
    deleted_scope: Mapped[str | None] = mapped_column(String(32), nullable=True)

    classroom: Mapped["Class | None"] = relationship(back_populates="students")
    legacy_enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="student")
    face_profile: Mapped["FaceProfile | None"] = relationship(back_populates="student")
    face_images: Mapped[list["FaceImage"]] = relationship(back_populates="student")
    attendance_records: Mapped[list["AttendanceRecord"]] = relationship(
        back_populates="student"
    )


class CatalogMixin(TimestampMixin):
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(150))


class Major(CatalogMixin, Base):
    __tablename__ = "majors"


class Cohort(CatalogMixin, Base):
    __tablename__ = "cohorts"


class Subject(CatalogMixin, Base):
    __tablename__ = "subjects"


class Class(TimestampMixin, Base):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    class_code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    major_id: Mapped[int] = mapped_column(ForeignKey("majors.id"), index=True)
    cohort_id: Mapped[int] = mapped_column(ForeignKey("cohorts.id"), index=True)

    major: Mapped[Major] = relationship()
    cohort: Mapped[Cohort] = relationship()
    students: Mapped[list[Student]] = relationship(back_populates="classroom")
    legacy_enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="classroom")


class Enrollment(TimestampMixin, Base):
    """Historical memberships preserved from the schema before primary classes."""
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "class_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)

    student: Mapped[Student] = relationship(back_populates="legacy_enrollments")
    classroom: Mapped[Class] = relationship(back_populates="legacy_enrollments")


class ClassSubject(TimestampMixin, Base):
    __tablename__ = "class_subjects"

    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), primary_key=True, index=True)

    classroom: Mapped[Class] = relationship()
    subject: Mapped[Subject] = relationship()


class FaceProfile(TimestampMixin, Base):
    __tablename__ = "face_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), unique=True)
    model_version: Mapped[str] = mapped_column(String(100))
    embedding: Mapped[bytes] = mapped_column(LargeBinary)

    student: Mapped[Student] = relationship(back_populates="face_profile")


class FaceImage(TimestampMixin, Base):
    __tablename__ = "face_images"
    __table_args__ = (
        CheckConstraint("status = 'pending_ai'", name="valid_face_image_status"),
        CheckConstraint("size_bytes BETWEEN 1 AND 5242880", name="valid_image_size"),
        CheckConstraint("width > 0 AND height > 0", name="valid_image_dimensions"),
        CheckConstraint(
            "mime_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name="valid_image_type",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    storage_name: Mapped[str] = mapped_column(String(45), unique=True)
    mime_type: Mapped[str] = mapped_column(String(20))
    size_bytes: Mapped[int]
    width: Mapped[int]
    height: Mapped[int]
    consent_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    status: Mapped[str] = mapped_column(String(20), server_default="pending_ai")

    student: Mapped[Student] = relationship(back_populates="face_images")


class FaceRegistrationFailure(TimestampMixin, Base):
    __tablename__ = "face_registration_failures"

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(40))
    image_index: Mapped[int | None]


class FaceReview(TimestampMixin, Base):
    __tablename__ = "face_reviews"
    __table_args__ = (CheckConstraint("status IN ('draft','pending_review','active','rejected','deletion_requested','withdrawn')"),)

    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)
    revision: Mapped[int] = mapped_column(default=1)
    consent_at: Mapped[datetime | None]
    consent_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    policy_version: Mapped[str | None] = mapped_column(String(30))
    photo_expires_at: Mapped[datetime | None]
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    reviewed_at: Mapped[datetime | None]
    reason: Mapped[str | None] = mapped_column(String(500))
    duplicate_warnings: Mapped[list] = mapped_column(JSON, default=list)


class FaceApproval(Base):
    """Independent approved snapshot; uploading a replacement cannot overwrite it."""
    __tablename__ = "face_approvals"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True)
    embedding: Mapped[bytes] = mapped_column(LargeBinary)
    model_version: Mapped[str] = mapped_column(String(100))
    approved_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    approved_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)


class FaceReviewEvent(Base):
    __tablename__ = "face_review_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    action: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(String(500))
    revision: Mapped[int]
    policy_version: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AttendanceSession(TimestampMixin, Base):
    __tablename__ = "attendance_sessions"
    __table_args__ = (
        ForeignKeyConstraint(["class_id", "subject_id"], ["class_subjects.class_id", "class_subjects.subject_id"]),
        UniqueConstraint("class_id", "subject_id", "starts_at"),
        CheckConstraint("status IN ('open', 'closed')", name="valid_session_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int]
    subject_id: Mapped[int]
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), server_default="open")

    class_subject: Mapped[ClassSubject] = relationship()
    records: Mapped[list["AttendanceRecord"]] = relationship(back_populates="session")


class AttendanceRecord(TimestampMixin, Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id"),
        CheckConstraint(
            "status IN ('present', 'absent', 'late', 'excused')",
            name="valid_record_status",
        ),
        CheckConstraint(
            "confirmation_method IN ('manual', 'face')",
            name="valid_confirmation_method",
        ),
        CheckConstraint(
            "confirmation_method != 'face' OR status IN ('present', 'late')",
            name="valid_face_confirmation",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("attendance_sessions.id"))
    status: Mapped[str] = mapped_column(String(20))
    confirmation_method: Mapped[str] = mapped_column(String(20))

    student: Mapped[Student] = relationship(back_populates="attendance_records")
    session: Mapped[AttendanceSession] = relationship(back_populates="records")


class AttendanceRun(Base):
    __tablename__ = "attendance_runs"
    __table_args__ = (CheckConstraint("state IN ('ready','running','paused','review','saved')"),)

    session_id: Mapped[int] = mapped_column(ForeignKey("attendance_sessions.id"), primary_key=True)
    state: Mapped[str] = mapped_column(String(12), default="ready")
    late_minutes: Mapped[int] = mapped_column(default=10)
    window_seconds: Mapped[int] = mapped_column(default=8)
    generation: Mapped[int] = mapped_column(default=0)
    last_frame: Mapped[int] = mapped_column(default=0)
    last_sample_at: Mapped[datetime | None]
    revision: Mapped[int] = mapped_column(default=0)


class AttendanceParticipant(Base):
    __tablename__ = "attendance_participants"

    session_id: Mapped[int] = mapped_column(ForeignKey("attendance_runs.session_id"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), primary_key=True, index=True)
    hits: Mapped[list[float]] = mapped_column(JSON, default=list)
    stable_at: Mapped[datetime | None]
    proposal: Mapped[str | None] = mapped_column(String(12))


class AttendanceChange(Base):
    __tablename__ = "attendance_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("attendance_runs.session_id"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    previous: Mapped[str | None] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12))
    actor: Mapped[str] = mapped_column(String(80))
    changed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Account(TimestampMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("role IN ('admin','teacher','student')"),
        CheckConstraint("status IN ('pending','approved','active','rejected','disabled')"),
        Index("uq_accounts_live_username", "login_key", unique=True, sqlite_where=text("status <> 'rejected'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(254))
    login_key: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12), index=True)
    password_hash: Mapped[str] = mapped_column(String(110))
    full_name: Mapped[str | None] = mapped_column(String(150))
    student_code: Mapped[str | None] = mapped_column(String(30))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), unique=True)
    legacy_source: Mapped[str | None] = mapped_column(String(12), unique=True)
    legacy_roster: Mapped[bool] = mapped_column(default=False)
    activation_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    activation_expires: Mapped[datetime | None] = mapped_column(DateTime)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    credentials_version: Mapped[int] = mapped_column(default=0)


class AccountReviewEvent(Base):
    __tablename__ = "account_review_events"
    __table_args__ = (
        CheckConstraint("previous_status IN ('pending','approved')"),
        CheckConstraint("status IN ('active','rejected')"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    previous_status: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class TeacherClass(Base):
    __tablename__ = "teacher_classes"

    teacher_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True, index=True)


class ClassJoinRequest(TimestampMixin, Base):
    __tablename__ = "class_join_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected','cancelled')"),
        Index("uq_pending_class_join", "student_id", unique=True, sqlite_where=text("status = 'pending'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    status: Mapped[str] = mapped_column(String(12), index=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))


class RemoteVisionPairing(TimestampMixin, Base):
    """Additive Remote Vision V2 pairing metadata; never stores raw tokens, SDP, ICE, or media."""
    __tablename__ = "remote_vision_pairings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','requested','approved','connecting','connected',"
            "'reconnecting','disconnected','rejected','expired','revoked','failed')",
            name="valid_rv_pairing_status",
        ),
        CheckConstraint(
            "device_category IS NULL OR device_category IN ('phone','tablet','desktop','unknown')",
            name="valid_rv_device_category",
        ),
        Index(
            "uq_rv_active_short_code",
            "short_code_hash",
            unique=True,
            sqlite_where=text("short_code_hash IS NOT NULL AND status = 'pending'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    attendance_session_id: Mapped[int] = mapped_column(ForeignKey("attendance_sessions.id"), index=True)
    owner_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), unique=True)
    short_code_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32), index=True)
    token_consumed_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    device_label: Mapped[str | None] = mapped_column(String(120))
    device_category: Mapped[str | None] = mapped_column(String(16))
    active_camera_facing: Mapped[str | None] = mapped_column(String(24))
    sender_cred_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    receiver_cred_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    cred_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    requested_at: Mapped[datetime | None] = mapped_column(DateTime)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class RemoteVisionAuditEvent(Base):
    """Security audit log for Remote Vision lifecycle events (no tokens, SDP, ICE, or frames)."""
    __tablename__ = "remote_vision_audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    pairing_id: Mapped[str | None] = mapped_column(String(36), index=True)
    attendance_session_id: Mapped[int | None] = mapped_column(index=True)
    actor_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    actor_role: Mapped[str | None] = mapped_column(String(20))
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    detail: Mapped[str | None] = mapped_column(String(250))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class StudentDeletionEvent(Base):
    """Audit log for student soft-delete, class removal, restore, and face profile deletion (no biometric data)."""
    __tablename__ = "student_deletion_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    actor_username: Mapped[str | None] = mapped_column(String(150))
    actor_role: Mapped[str | None] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(32), index=True)
    scope: Mapped[str] = mapped_column(String(64))
    result: Mapped[str] = mapped_column(String(24))
    detail: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class LivenessAuditEvent(Base):
    """Privacy-preserving security audit log for Hybrid Liveness events (never stores frames, landmarks, or embeddings)."""
    __tablename__ = "liveness_audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("attendance_sessions.id"), index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("students.id"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    actor_username: Mapped[str | None] = mapped_column(String(150))
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    liveness_status: Mapped[str | None] = mapped_column(String(24))
    mode: Mapped[str | None] = mapped_column(String(16))
    camera_source: Mapped[str | None] = mapped_column(String(16))
    reason_code: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
