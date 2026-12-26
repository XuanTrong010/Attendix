"""Download verified OpenCV Zoo weights for CampusCheck."""

from argparse import ArgumentParser
import hashlib
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import urllib.request

from .config import (
    DEFAULT_DETECTOR_FILENAME,
    DEFAULT_MODEL_DIR,
    DEFAULT_PAD_V1SE_FILENAME,
    DEFAULT_PAD_V2_FILENAME,
    DEFAULT_RECOGNIZER_FILENAME,
)


BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
MINIFASNET_BASE = "https://github.com/yakhyo/face-anti-spoofing/releases/download/weights"
ASSETS = {
    DEFAULT_DETECTOR_FILENAME: (
        f"{BASE}/face_detection_yunet/{DEFAULT_DETECTOR_FILENAME}",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4", 232_589,
    ),
    DEFAULT_RECOGNIZER_FILENAME: (
        f"{BASE}/face_recognition_sface/{DEFAULT_RECOGNIZER_FILENAME}",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79", 38_696_353,
    ),
    # Minivision Silent-Face-Anti-Spoofing ONNX weights (Apache-2.0)
    DEFAULT_PAD_V2_FILENAME: (
        f"{MINIFASNET_BASE}/{DEFAULT_PAD_V2_FILENAME}",
        "b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907", 1_743_581,
    ),
    DEFAULT_PAD_V1SE_FILENAME: (
        f"{MINIFASNET_BASE}/{DEFAULT_PAD_V1SE_FILENAME}",
        "ebab7f90c7833fbccd46d3a555410e78d969db5438e169b6524be444862b3676", 1_742_335,
    ),
}


def verified(path: Path, expected_sha: str, expected_size: int) -> bool:
    try:
        if path.stat().st_size != expected_size:
            return False
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == expected_sha
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description="Download and verify the OpenCV Zoo model weights.")
    parser.add_argument("--directory", type=Path, default=DEFAULT_MODEL_DIR)
    directory = parser.parse_args(argv).directory
    directory.mkdir(parents=True, exist_ok=True)
    failed = False
    for name, (url, expected_sha, expected_size) in ASSETS.items():
        target = directory / name
        if verified(target, expected_sha, expected_size):
            print(f"{name}: verified")
            continue
        print(f"{name}: downloading")
        try:
            with TemporaryDirectory(dir=directory) as staging:
                downloaded = Path(staging) / name
                with urllib.request.urlopen(url, timeout=30) as response, downloaded.open("wb") as file:
                    shutil.copyfileobj(response, file)
                if not verified(downloaded, expected_sha, expected_size):
                    print(f"{name}: checksum or size mismatch", file=sys.stderr)
                    failed = True
                    continue
                downloaded.replace(target)
        except OSError as exc:
            print(f"{name}: download failed ({exc.__class__.__name__})", file=sys.stderr)
            failed = True
            continue
        print(f"{name}: ready ({expected_size} bytes)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
