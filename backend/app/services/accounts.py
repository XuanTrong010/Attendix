from datetime import datetime, timezone

from sqlalchemy import delete, func, or_, select

from ..config import settings
from ..database import SessionLocal, begin_write
from ..errors import ApiError
from ..models import Account, AccountReviewEvent, Class, ClassJoinRequest, Student, TeacherClass
from ..security import AdminSecurity, login_key
from ..account_guard import guarded_teacher_write, guarded_account_write


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def live_account(db, username):
    return db.scalar(select(Account).where(Account.login_key == login_key(username), Account.status != "rejected"))


def admin_exists(db):
    return (
        db.scalar(
            select(Account.id)
            .where(Account.role == "admin", or_(Account.legacy_source.is_(None), Account.legacy_source != "demo"))
            .limit(1)
        )
        is not None
    )


def migrate_legacy_accounts():
    with SessionLocal() as db:
        begin_write(db)
        for role, name, password_hash in (
            ("admin", settings.admin_username, settings.admin_password_hash),
            ("teacher", settings.lecturer_username, settings.lecturer_password_hash),
        ):
            if not password_hash or db.scalar(select(Account.id).where(Account.legacy_source == role)) is not None:
                continue
            if role == "admin" and admin_exists(db):
                continue
            name = name.strip()
            AdminSecurity.parse_hash(password_hash, role)
            if not name or live_account(db, name):
                raise RuntimeError("Legacy account names must be nonempty and distinct from existing accounts.")
            db.add(Account(username=name, login_key=login_key(name), role=role, status="active",
                           password_hash=password_hash, legacy_source=role, legacy_roster=role == "teacher"))
        db.commit()


def create_first_admin(db, username, password_hash):
    begin_write(db)
    if admin_exists(db):
        raise ApiError(409, "admin_exists", "Quản trị viên đầu tiên đã được khởi tạo.")
    if live_account(db, username):
        raise ApiError(409, "username_in_use", "Tên đăng nhập đã được sử dụng.")
    db.add(Account(username=username, login_key=login_key(username), password_hash=password_hash,
                   role="admin", status="active"))
    db.commit()


def register(db, body, make_hash):
    if not admin_exists(db):
        raise ApiError(503, "admin_unconfigured", "Trường chưa khởi tạo tài khoản quản trị để duyệt đăng ký.")
    db.rollback()
    password_hash = make_hash(body.password.get_secret_value())
    begin_write(db)
    duplicate = db.scalar(select(Account.id).where(
        Account.status != "rejected",
        (Account.login_key == login_key(body.email)) |
        ((Account.role == "student") & (func.upper(Account.student_code) == body.student_code)),
    ).limit(1))
    if duplicate is not None:
        raise ApiError(409, "registration_duplicate", "Email hoặc mã sinh viên đã có tài khoản/đăng ký chờ duyệt. Kiểm tra trạng thái hoặc liên hệ nhà trường; không gửi lại bằng email khác.")
    db.add(Account(username=body.email, login_key=login_key(body.email), role="student", status="pending",
                   password_hash=password_hash, full_name=body.full_name, student_code=body.student_code))
    db.commit()
    return {"status": "submitted"}


def find_student_by_code(db, code):
    return db.scalar(select(Student).where(func.upper(Student.student_code) == (code or "").strip().upper()))


def registration_view(db, account):
    student = find_student_by_code(db, account.student_code)
    duplicates = db.scalar(select(func.count()).select_from(Account).where(
        Account.role == "student", Account.status != "rejected", Account.id != account.id,
        func.upper(Account.student_code) == (account.student_code or "").upper()))
    return {"id": account.id, "student_code": account.student_code, "full_name": account.full_name,
            "email": account.username, "status": account.status, "created_at": account.created_at,
            "classroom": class_view(student.classroom) if student and student.classroom else None,
            "duplicate_student_code": bool(duplicates),
            "roster": {"full_name": student.full_name, "email": student.email,
                       "account_linked": db.scalar(select(Account.id).where(Account.student_id == student.id,
                                                                           Account.id != account.id)) is not None} if student else None}


def registration_events(db, account_id):
    rows = db.execute(select(AccountReviewEvent, Account.username).join(Account, Account.id == AccountReviewEvent.admin_id)
                      .where(AccountReviewEvent.account_id == account_id)
                      .order_by(AccountReviewEvent.id.desc()).limit(50)).all()
    return [{"id": event.id, "admin_id": event.admin_id, "admin": username,
             "account_id": event.account_id, "previous_status": event.previous_status,
             "status": event.status, "reason": event.reason, "created_at": event.created_at}
            for event, username in rows]


def registration_status(db, email, password, security):
    name = login_key(email)
    security.limit("registration_status", 30)
    security.limit("registration_status:" + name, 8)
    account = db.scalar(select(Account).where(Account.login_key == name).order_by(Account.id.desc()).limit(1))
    salt, expected = security.parse_hash(account.password_hash, account.role) if account else security.dummy_hash
    db.expunge_all()
    db.rollback()
    valid = security.verify_password(password, salt, expected)
    if not valid or account is None or account.role != "student":
        raise ApiError(401, "invalid_credentials", "Email hoặc mật khẩu không đúng.")
    current = db.get(Account, account.id)
    if current is None or current.credentials_version != account.credentials_version or current.role != "student":
        raise ApiError(401, "invalid_credentials", "Email hoặc mật khẩu không đúng.")
    event = db.scalar(select(AccountReviewEvent).where(AccountReviewEvent.account_id == current.id)
                      .order_by(AccountReviewEvent.id.desc()).limit(1))
    return {"status": "pending" if current.status == "approved" else current.status,
            "reason": event.reason if event and current.status == "rejected" else None,
            "reviewed_at": event.created_at if event else None}


def _review_registration(db, account_id, body, actor):
    account = db.get(Account, account_id)
    if account is None or account.role != "student":
        raise ApiError(404, "registration_not_found", "Không tìm thấy đăng ký.")
    if account.status not in {"pending", "approved"}:
        raise ApiError(409, "registration_already_reviewed", "Đăng ký đã được xử lý.")
    previous = account.status
    if not body.approve:
        account.status = "rejected"
        account.student_id = account.activation_hash = account.activation_expires = None
    else:
        if not body.identity_verified:
            raise ApiError(422, "identity_verification_required", "Cần đối chiếu danh tính độc lập trước khi duyệt.")
        if not account.student_code or not account.full_name:
            raise ApiError(422, "registration_incomplete", "Đăng ký thiếu MSSV hoặc họ tên; cần nhà trường đối chiếu.")
        student = db.get(Student, account.student_id) if account.student_id else find_student_by_code(db, account.student_code)
        if student and student.student_code.upper() != (account.student_code or "").upper():
            raise ApiError(409, "identity_code_mismatch", "MSSV khác hồ sơ đã liên kết. Cần nhà trường đối chiếu.")
        if student and student.email and login_key(student.email) != account.login_key:
            raise ApiError(409, "identity_email_mismatch", "Email khác hồ sơ gốc. Đối chiếu lại với nhà trường trước khi duyệt.")
        if student is None:
            student = Student(student_code=account.student_code.strip().upper(), full_name=account.full_name, email=account.username)
            db.add(student)
            db.flush()
        linked = db.scalar(select(Account.id).where(Account.student_id == student.id, Account.id != account.id))
        if linked is not None:
            raise ApiError(409, "student_already_linked", "Hồ sơ sinh viên đã có tài khoản được xác minh.")
        account.status = "active"
        account.student_id = student.id
        account.activation_hash = account.activation_expires = None
    account.reviewed_by = actor.account_id
    db.add(AccountReviewEvent(account_id=account.id, admin_id=actor.account_id,
                             previous_status=previous, status=account.status, reason=body.reason))
    db.flush()
    return {"status": account.status}


def review_registrations(db, account_ids, body, actor):
    if len(account_ids) != len(set(account_ids)):
        raise ApiError(422, "duplicate_selection", "Danh sách có tài khoản bị chọn trùng.")
    begin_write(db)
    admin = db.get(Account, actor.account_id)
    if (admin is None or admin.role != "admin" or admin.status != "active"
            or admin.credentials_version != actor.credentials_version):
        raise ApiError(403, "admin_required", "Chỉ Admin đang hoạt động có quyền duyệt tài khoản.")
    results = [{"id": account_id, **_review_registration(db, account_id, body, actor)} for account_id in account_ids]
    db.commit()
    return results


def review_registration(db, account_id, body, actor):
    result = review_registrations(db, [account_id], body, actor)[0]
    return {"status": result["status"]}


@guarded_account_write
def change_password(db, actor, current_password, new_password, security):
    account = db.get(Account, actor.account_id)
    if account is None or account.status != "active" or account.credentials_version != actor.credentials_version:
        raise ApiError(401, "authentication_required", "Hãy đăng nhập để tiếp tục.")
    salt, expected = security.parse_hash(account.password_hash, account.role)
    db.rollback()
    if not security.verify_password(current_password, salt, expected):
        raise ApiError(403, "wrong_current_password", "Mật khẩu hiện tại không đúng.")
    if current_password == new_password:
        raise ApiError(422, "password_unchanged", "Hãy chọn mật khẩu mới khác mật khẩu hiện tại.")
    encoded = security.new_password_hash(new_password)

    begin_write(db)
    db.refresh(account)
    if account.status != "active" or account.credentials_version != actor.credentials_version:
        raise ApiError(401, "authentication_required", "Hãy đăng nhập để tiếp tục.")
    account.password_hash = encoded
    account.credentials_version += 1
    db.commit()


def teacher_ids(actor):
    if getattr(actor, "is_demo", False):
        return select(Class.id).where(Class.class_code == "DEMO-AI01")
    return select(TeacherClass.class_id).where(TeacherClass.teacher_id == actor.account_id)


def attendance_scope(actor, legacy_codes=None):
    if getattr(actor, "is_demo", False):
        return Class.class_code == "DEMO-AI01"
    if actor.role == "admin":
        return True
    return Class.id.in_(teacher_ids(actor)) if actor.role == 'teacher' else False


def restricted_teacher(actor):
    return actor.role == "teacher" or bool(getattr(actor, "is_demo", False))


def require_teacher_classes(db, actor, class_ids):
    if not restricted_teacher(actor):
        return
    allowed = set(db.scalars(teacher_ids(actor)))
    if None in class_ids or not set(class_ids) <= allowed:
        raise ApiError(403, "class_scope_required", "Bạn chỉ có quyền quản lý lớp được phân công.")


def teacher_view(db, account):
    ids = set(db.scalars(select(TeacherClass.class_id).where(TeacherClass.teacher_id == account.id)))
    return {"id": account.id, "username": account.username, "full_name": account.full_name,
            "active": account.status == "active", "legacy": account.legacy_roster, "class_ids": sorted(ids)}


@guarded_teacher_write
def save_teacher(db, body, make_hash, account_id=None):
    if account_id is None and body.password is None:
        raise ApiError(422, "password_required", "Cần đặt mật khẩu ban đầu cho giảng viên.")
    password_hash = make_hash(body.password.get_secret_value()) if body.password else None
    begin_write(db)
    account = db.get(Account, account_id) if account_id else None
    if account_id is not None and (account is None or account.role != "teacher"):
        raise ApiError(404, "teacher_not_found", "Không tìm thấy tài khoản giảng viên.")
    duplicate = live_account(db, body.username)
    if duplicate and duplicate.id != account_id:
        raise ApiError(409, "username_in_use", "Tên đăng nhập đã được sử dụng.")
    ids = set(body.class_ids)
    if ids != set(db.scalars(select(Class.id).where(Class.id.in_(ids)))):
        raise ApiError(422, "class_not_found", "Một lớp được phân công không còn tồn tại.")
    if account is None:
        account = Account(role="teacher", password_hash=password_hash)
        db.add(account)
    else:
        account.credentials_version += 1
        if password_hash is not None:
            account.password_hash = password_hash
    account.username, account.login_key = body.username, login_key(body.username)
    account.full_name = body.full_name
    account.status = "active" if body.active else "disabled"
    account.legacy_roster = False
    db.flush()
    db.execute(delete(TeacherClass).where(TeacherClass.teacher_id == account.id))
    db.add_all(TeacherClass(teacher_id=account.id, class_id=class_id) for class_id in sorted(ids))
    db.commit()
    return teacher_view(db, account)


def class_view(classroom):
    return {"id": classroom.id, "code": classroom.class_code, "name": classroom.name,
            "major_id": classroom.major_id, "cohort_id": classroom.cohort_id,
            "major": classroom.major.name, "cohort": classroom.cohort.name}


def student_for(db, actor):
    account = db.get(Account, actor.account_id)
    student = db.get(Student, account.student_id) if account and account.student_id else None
    if student is None:
        raise ApiError(403, "student_profile_required", "Tài khoản cần hồ sơ sinh viên đã xác minh.")
    return student


def join_view(db, row, student=None):
    student = student or db.get(Student, row.student_id)
    return {"id": row.id, "student_code": student.student_code, "full_name": student.full_name,
            "classroom": class_view(db.get(Class, row.class_id)), "status": row.status}


def request_class(db, actor, class_id):
    begin_write(db)
    student = student_for(db, actor)
    if student.class_id is not None:
        raise ApiError(409, "student_already_assigned", "Bạn đã có lớp chính. Liên hệ phòng đào tạo nếu cần chuyển lớp.")
    if db.get(Class, class_id) is None:
        raise ApiError(404, "class_not_found", "Không tìm thấy lớp.")
    pending = db.scalar(select(ClassJoinRequest.id).where(ClassJoinRequest.student_id == student.id,
                                                         ClassJoinRequest.status == "pending"))
    if pending is not None:
        raise ApiError(409, "join_pending", "Bạn đã có yêu cầu đang chờ duyệt.")
    row = ClassJoinRequest(student_id=student.id, class_id=class_id, status="pending")
    db.add(row)
    db.commit()
    return join_view(db, row, student)


def cancel_class_request(db, actor, request_id):
    begin_write(db)
    student = student_for(db, actor)
    row = db.get(ClassJoinRequest, request_id)
    if row is None or row.student_id != student.id:
        raise ApiError(404, "join_not_found", "Không tìm thấy yêu cầu.")
    if row.status != "pending":
        raise ApiError(409, "join_already_reviewed", "Yêu cầu đã được xử lý.")
    row.status = "cancelled"
    db.commit()


def review_class_request(db, actor, request_id, approve):
    begin_write(db)
    row = db.scalar(select(ClassJoinRequest).join(Class, Class.id == ClassJoinRequest.class_id)
                    .where(ClassJoinRequest.id == request_id, attendance_scope(actor)))
    if row is None:
        raise ApiError(404, "join_not_found", "Không tìm thấy yêu cầu trong lớp được phân quyền.")
    student = db.get(Student, row.student_id)
    if row.status != "pending":
        raise ApiError(409, "join_already_reviewed", "Yêu cầu đã được xử lý.")
    if approve:
        if student.class_id not in {None, row.class_id}:
            raise ApiError(409, "student_already_assigned", "Sinh viên đã thuộc lớp khác.")
        student.class_id = row.class_id
    row.status = "approved" if approve else "rejected"
    row.reviewed_by = actor.account_id
    db.commit()
    return join_view(db, row, student)
