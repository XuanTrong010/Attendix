"""Seed strictly anonymized synthetic test data for a fresh Cloud Run staging/parallel instance.

NEVER copies real student PII, accounts, attendance history, or biometric face embeddings/photos
from Railway or local production databases.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.migrations import migrate_academic_schema
from backend.app.models import (
    AttendanceParticipant,
    AttendanceRun,
    AttendanceSession,
    Class,
    ClassSubject,
    Cohort,
    Major,
    Student,
    Subject,
)


SYNTHETIC_STUDENTS = (
    ("DEMO001", "Sinh viên Thử nghiệm 01", "demo01@example.invalid"),
    ("DEMO002", "Sinh viên Thử nghiệm 02", "demo02@example.invalid"),
    ("DEMO003", "Sinh viên Thử nghiệm 03", "demo03@example.invalid"),
    ("DEMO004", "Sinh viên Thử nghiệm 04", "demo04@example.invalid"),
    ("DEMO005", "Sinh viên Thử nghiệm 05", "demo05@example.invalid"),
)


def seed_anonymized(database_path: Path) -> dict[str, int]:
    engine = create_engine(URL.create("sqlite", database=str(database_path)), hide_parameters=True)
    migrate_academic_schema(engine, Base.metadata)
    SessionLocal = sessionmaker(bind=engine)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

    created = {"classes": 0, "subjects": 0, "students": 0, "sessions": 0}
    with SessionLocal() as db:
        cohort = db.scalar(select(Cohort).where(Cohort.code == "K-DEMO"))
        if cohort is None:
            cohort = Cohort(code="K-DEMO", name="Khóa Thử Nghiệm (Ẩn danh)")
            db.add(cohort)
            db.flush()

        major = db.scalar(select(Major).where(Major.code == "DEMO"))
        if major is None:
            major = Major(code="DEMO", name="Ngành Kiểm Thử Cloud Run")
            db.add(major)
            db.flush()

        classroom = db.scalar(select(Class).where(Class.class_code == "CR-DEMO-01"))
        if classroom is None:
            classroom = Class(
                class_code="CR-DEMO-01",
                name="Lớp Kiểm Thử Cloud Run (Ẩn danh)",
                cohort_id=cohort.id,
                major_id=major.id,
            )
            db.add(classroom)
            db.flush()
            created["classes"] += 1

        subject = db.scalar(select(Subject).where(Subject.code == "CR101"))
        if subject is None:
            subject = Subject(code="CR101", name="Học phần Kiểm thử Hệ thống")
            db.add(subject)
            db.flush()
            created["subjects"] += 1

        if db.scalar(
            select(ClassSubject).where(
                ClassSubject.class_id == classroom.id,
                ClassSubject.subject_id == subject.id,
            )
        ) is None:
            db.add(ClassSubject(class_id=classroom.id, subject_id=subject.id))
            db.flush()

        student_ids: list[int] = []
        for code, full_name, email in SYNTHETIC_STUDENTS:
            st = db.scalar(select(Student).where(Student.student_code == code))
            if st is None:
                st = Student(
                    student_code=code,
                    full_name=full_name,
                    email=email,
                    class_id=classroom.id,
                )
                db.add(st)
                db.flush()
                created["students"] += 1
            student_ids.append(st.id)

        existing_session = db.scalar(
            select(AttendanceSession).where(
                AttendanceSession.class_id == classroom.id,
                AttendanceSession.subject_id == subject.id,
            )
        )
        if existing_session is None:
            sess = AttendanceSession(
                class_id=classroom.id,
                subject_id=subject.id,
                starts_at=now - timedelta(minutes=5),
                status="open",
            )
            db.add(sess)
            db.flush()
            db.add(AttendanceRun(session_id=sess.id, state="ready", late_minutes=15, window_seconds=10))
            db.flush()
            for sid in student_ids:
                db.add(AttendanceParticipant(session_id=sess.id, student_id=sid))
            created["sessions"] += 1

        db.commit()
    engine.dispose()
    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed strictly anonymized synthetic test data into SQLite.")
    parser.add_argument("--database", type=Path, required=True, help="Target SQLite database path.")
    args = parser.parse_args(argv)
    summary = seed_anonymized(args.database.resolve())
    print(f"Anonymized demo seed complete: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
