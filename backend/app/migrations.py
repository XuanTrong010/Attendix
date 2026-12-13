from sqlalchemy import inspect
from sqlalchemy.schema import CreateIndex, CreateTable


LEGACY_CODE = "LEGACY_UNASSIGNED"


def legacy_catalog_id(connection, table, label):
    connection.exec_driver_sql(
        f"INSERT INTO {table} (code, name) VALUES (?, ?) ON CONFLICT(code) DO NOTHING",
        (LEGACY_CODE, label),
    )
    return connection.exec_driver_sql(
        f"SELECT id FROM {table} WHERE code = ?", (LEGACY_CODE,)
    ).scalar_one()


def rebuild(connection, table, columns, source, parameters=()):
    old = table.name
    temporary = f"_academic_{old}"
    ddl = str(CreateTable(table).compile(connection)).replace(
        f"CREATE TABLE {old} ", f"CREATE TABLE {temporary} ", 1
    )
    connection.exec_driver_sql(ddl)
    connection.exec_driver_sql(f"INSERT INTO {temporary} ({columns}) SELECT {source} FROM {old}", parameters)
    connection.exec_driver_sql(f"DROP TABLE {old}")
    connection.exec_driver_sql(f"ALTER TABLE {temporary} RENAME TO {old}")
    for index in table.indexes:
        connection.execute(CreateIndex(index))


def migrate_academic_schema(engine, metadata):
    with engine.connect() as connection:
        # Rebuilding referenced SQLite tables requires disabling FK actions on this connection.
        connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
        try:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            metadata.create_all(connection)
            # account_review_events is additive. Never infer ACTIVE or audit dates
            # for legacy accounts; pending/approved rows require a new admin decision.
            # Additive migration: preserve legacy ciphertext, but never infer human approval.
            connection.exec_driver_sql("""
                INSERT INTO face_reviews (student_id, status, revision, reason, duplicate_warnings)
                SELECT student_id, 'pending_review', 1, 'Hồ sơ cũ cần xác minh lại đồng ý và danh tính.', '[]'
                FROM face_profiles WHERE student_id NOT IN (SELECT student_id FROM face_reviews)
            """)
            inspector = inspect(connection)

            if "major_id" not in {column["name"] for column in inspector.get_columns("classes")}:
                major_id = cohort_id = None
                if connection.exec_driver_sql("SELECT EXISTS(SELECT 1 FROM classes)").scalar_one():
                    major_id = legacy_catalog_id(connection, "majors", "Ngành chưa phân loại")
                    cohort_id = legacy_catalog_id(connection, "cohorts", "Khóa chưa phân loại")
                rebuild(connection, metadata.tables["classes"],
                        "id, class_code, name, created_at, updated_at, major_id, cohort_id",
                        "id, class_code, name, created_at, updated_at, ?, ?", (major_id, cohort_id))

            if "class_id" not in {column["name"] for column in inspector.get_columns("students")}:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN class_id INTEGER REFERENCES classes(id)")
                connection.exec_driver_sql("""
                    UPDATE students SET class_id = (
                        SELECT MIN(class_id) FROM enrollments WHERE student_id = students.id
                        HAVING COUNT(*) = 1
                    )
                """)
                connection.exec_driver_sql("CREATE INDEX ix_students_class_id ON students(class_id)")

            if "subject_id" not in {column["name"] for column in inspector.get_columns("attendance_sessions")}:
                subject_id = None
                if connection.exec_driver_sql("SELECT EXISTS(SELECT 1 FROM attendance_sessions)").scalar_one():
                    subject_id = legacy_catalog_id(connection, "subjects", "Môn chưa phân loại")
                    connection.exec_driver_sql("""
                        INSERT INTO class_subjects (class_id, subject_id)
                        SELECT DISTINCT class_id, ? FROM attendance_sessions
                    """, (subject_id,))
                rebuild(connection, metadata.tables["attendance_sessions"],
                        "id, class_id, subject_id, starts_at, status, created_at, updated_at",
                        "id, class_id, ?, starts_at, status, created_at, updated_at", (subject_id,))

            if "legacy_roster" not in {column["name"] for column in inspector.get_columns("accounts")}:
                connection.exec_driver_sql("ALTER TABLE accounts ADD COLUMN legacy_roster BOOLEAN NOT NULL DEFAULT 0")
                connection.exec_driver_sql("UPDATE accounts SET legacy_roster = 1 WHERE legacy_source = 'teacher'")

            student_cols = {column["name"] for column in inspector.get_columns("students")}
            if "is_deleted" not in student_cols:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN is_deleted BOOLEAN NOT NULL DEFAULT 0")
                connection.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_students_is_deleted ON students(is_deleted)")
            if "deleted_at" not in student_cols:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN deleted_at DATETIME")
            if "deleted_by" not in student_cols:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN deleted_by INTEGER REFERENCES accounts(id)")
            if "deleted_scope" not in student_cols:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN deleted_scope VARCHAR(32)")

            if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                raise RuntimeError("Academic migration failed the SQLite foreign key check.")
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys = ON")
