"""User-run Windows clipboard helper; never writes credentials or touches the DB."""
import argparse
from getpass import getpass
from hashlib import scrypt
from pathlib import Path
import re
from secrets import token_hex
import subprocess


def admin_hash():
    password = getpass("Mat khau Admin moi (nhap an, it nhat 12 ky tu): ")
    confirmation = getpass("Nhap lai mat khau: ")
    if len(password) < 12 or password != confirmation:
        raise ValueError("Mat khau phai it nhat 12 ky tu va hai lan trung nhau.")
    salt = token_hex(16)
    digest = scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt),
                    n=2**17, r=8, p=1, maxmem=160 * 1024 * 1024, dklen=32)
    return f"scrypt:{salt}:{digest.hex()}"


def existing_face_key():
    from dotenv import dotenv_values
    # Same .env location as backend.app.config. Never generates or replaces keys.
    env = Path(__file__).resolve().parents[1] / "backend" / ".env"
    key = (dotenv_values(env, encoding="utf-8-sig").get("FACE_DATA_KEY") or "").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", key):
        raise ValueError("Khong tim thay FACE_DATA_KEY hop le trong backend/.env; chua sao chep.")
    return key


def main():
    parser = argparse.ArgumentParser(description="Copy a selected secret to the local Windows clipboard, never stdout.")
    parser.add_argument("kind", choices=["admin-hash", "existing-face-key"])
    args = parser.parse_args()
    try:
        value = admin_hash() if args.kind == "admin-hash" else existing_face_key()
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                        "$input | Set-Clipboard"], input=value, text=True,
                       capture_output=True, check=True)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        # Never print subprocess arguments, output, or credential values.
        message = str(error) if isinstance(error, ValueError) else "Khong sao chep duoc vao clipboard."
        raise SystemExit(message) from None
    print("Da sao chep vao clipboard. Dan vao dung bien Railway; khong dan vao chat.")
    print("Sau khi luu tren Railway, chay: Set-Clipboard -Value ''")


if __name__ == "__main__":
    main()
