from argparse import ArgumentParser
from contextlib import closing
from getpass import getpass
import re
from secrets import token_hex
import sqlite3
import sys

from dotenv import dotenv_values, set_key
from .config import ENV_PATH, settings
from .database import SessionLocal, init_db
from .errors import ApiError
from .face_crypto import MAGIC, FaceCipher
from .security import hash_password
from .services.accounts import admin_exists, create_first_admin, migrate_legacy_accounts
from .storage_permissions import protect_paths


def inspect_face_storage(cipher):
    images, profiles = [], []
    if settings.database_path.is_file():
        # The key setup must never initialize or migrate the user's database.
        with closing(sqlite3.connect(settings.database_path.as_uri() + "?mode=ro", uri=True)) as connection:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "face_images" in tables:
                images = connection.execute("SELECT student_id, storage_name FROM face_images").fetchall()
            if "face_profiles" in tables:
                profiles = connection.execute("SELECT student_id, model_version, embedding FROM face_profiles").fetchall()
            if "face_approvals" in tables:
                profiles += connection.execute("SELECT student_id, model_version, embedding FROM face_approvals").fetchall()
    photo_dir = settings.face_image_dir
    entries = list(photo_dir.iterdir()) if photo_dir.exists() else []
    if cipher is None and (images or profiles or entries):
        raise SystemExit("Đã có dữ liệu khuôn mặt. Hãy khôi phục FACE_DATA_KEY gốc trước khi sử dụng.")
    if cipher:
        try:
            referenced = set()
            for student_id, name in images:
                if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png|webp)", name):
                    raise ValueError("Invalid storage name")
                referenced.add(name)
                stored = (photo_dir / name).read_bytes()
                if stored.startswith(MAGIC):
                    cipher.decrypt_photo(stored, student_id, name)
            for student_id, version, vector in profiles:
                cipher.decrypt_embedding(vector, student_id, version)
            if any(entry.name not in referenced for entry in entries):
                raise ValueError("Unreconciled photo store")
        except Exception:
            raise SystemExit("Không xác minh được khóa với dữ liệu đã lưu. Dừng thao tác và khôi phục khóa gốc, "
                             "hoặc kiểm tra kho ảnh đang dở. Dữ liệu được giữ nguyên.") from None
    return len(images), len(profiles)


def initialize_face_key(*, check_only=False):
    lock = ENV_PATH.with_name(".env.face-key.lock")
    try:
        stream = lock.open("x")
    except FileExistsError:
        raise SystemExit("Thiết lập khóa đang được thực hiện. Kiểm tra tiến trình trước khi thử lại.") from None
    try:
        with stream:
            # Re-read the file under the setup lock, even when settings was loaded earlier.
            disk = (dotenv_values(ENV_PATH, encoding="utf-8-sig").get("FACE_DATA_KEY") or "").strip()
            configured = settings.face_data_key
            if disk and configured and disk.lower() != configured.lower():
                raise SystemExit("FACE_DATA_KEY trong môi trường khác với .env. Giữ cả hai khóa và xác định "
                                 "cấu hình đúng trước khi tiếp tục.")
            current = configured or disk
            try:
                cipher = FaceCipher(current) if current else None
            except RuntimeError:
                raise SystemExit("FACE_DATA_KEY hiện có sai định dạng. Cần đúng 64 ký tự hex. Khóa được giữ nguyên.") from None
            image_count, profile_count = inspect_face_storage(cipher)
            if cipher:
                print(f"FACE_DATA_KEY hợp lệ. Kiểm tra {image_count} ảnh và {profile_count} embedding. Khóa được giữ nguyên.")
                return
            if check_only:
                raise SystemExit("Chưa có FACE_DATA_KEY. Kho ảnh trống. Chạy lại với --face-key để thiết lập.")
            key = token_hex(32)
            trial = FaceCipher(key)
            sample = b"CampusCheck key setup verification"
            encrypted = trial.encrypt_embedding(sample, 1, "key-check")
            if trial.decrypt_embedding(encrypted, 1, "key-check") != sample:
                raise SystemExit("Kiểm thử mã hóa thất bại. Chưa ghi khóa.")
            # Read PowerShell-created UTF-8 files with or without a BOM.
            set_key(ENV_PATH, "FACE_DATA_KEY", key, encoding="utf-8-sig")
            protect_paths([ENV_PATH])
            print("Đã tạo FACE_DATA_KEY trong .env. Khởi động lại backend để áp dụng. "
                  "Giữ bản sao khóa riêng trong nơi lưu trữ an toàn.")
    finally:
        lock.unlink()


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = ArgumentParser(description="Khởi tạo quản trị viên đầu tiên từ máy chủ CampusCheck.")
    parser.add_argument("--username", default=settings.admin_username)
    parser.add_argument("--face-key", action="store_true", help="Tạo khóa cho hệ thống chưa có dữ liệu khuôn mặt.")
    parser.add_argument("--check-face-key", action="store_true", help="Kiểm tra khóa và dữ liệu mà không thay đổi SQLite hoặc ảnh.")
    args = parser.parse_args()
    username = args.username.strip()
    if args.face_key or args.check_face_key:
        initialize_face_key(check_only=args.check_face_key and not args.face_key)
        return
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,80}", username):
        parser.error("Tên đăng nhập cần 3–80 ký tự chữ cái, số, dấu chấm, gạch dưới hoặc gạch ngang.")
    init_db()
    migrate_legacy_accounts()
    with SessionLocal() as db:
        if admin_exists(db):
            raise SystemExit("Quản trị viên đã tồn tại. Hãy đăng nhập bằng tài khoản hiện có.")
    if not sys.stdin.isatty():
        raise SystemExit("Chạy lệnh trong cửa sổ PowerShell có thể nhập mật khẩu ẩn.")
    password = getpass(f"Mật khẩu cho {username} (12–256 ký tự): ")
    if not 12 <= len(password) <= 256:
        raise SystemExit("Mật khẩu phải có từ 12 đến 256 ký tự.")
    if password != getpass("Nhập lại mật khẩu: "):
        raise SystemExit("Hai mật khẩu không khớp.")
    try:
        with SessionLocal() as db:
            create_first_admin(db, username, hash_password(password))
    except ApiError as error:
        raise SystemExit(error.detail) from None
    print("Đã tạo quản trị viên. Bạn có thể đăng nhập CampusCheck ngay.")


if __name__ == "__main__":
    main()
