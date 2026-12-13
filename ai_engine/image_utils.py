"""Image decoding and validation shared by enrollment and frame recognition.

Rules come from ``shared/ai_contract.md``: JPEG/PNG only, 10 MiB and 25 MP
caps, real-format check against the declared MIME, EXIF orientation applied,
no multi-frame images. Nothing here keeps or logs image data.
"""

from __future__ import annotations

import math
from typing import Final

import cv2
import numpy as np

from .config import EngineConfig
from .schemas import (
    FaceEngineError,
    IMAGE_TOO_LARGE,
    INVALID_IMAGE,
    UNSUPPORTED_IMAGE,
)

PNG_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
JPEG_PREFIX: Final = b"\xff\xd8\xff"

SUPPORTED_MIMES: Final = frozenset({"image/jpeg", "image/png"})


def sniff_format(data: bytes) -> str | None:
    """Return ``"image/jpeg"`` / ``"image/png"`` from magic bytes, else None."""
    if data.startswith(JPEG_PREFIX):
        return "image/jpeg"
    if data.startswith(PNG_SIGNATURE):
        return "image/png"
    return None


def _png_is_apng(data: bytes) -> bool:
    offset = len(PNG_SIGNATURE)
    total = len(data)
    while offset + 8 <= total:
        length = int.from_bytes(data[offset : offset + 4], "big")
        chunk_type = data[offset + 4 : offset + 8]
        if chunk_type == b"acTL":
            return True
        if chunk_type in (b"IDAT", b"IEND"):
            return False
        offset += 12 + length
    return False


def _png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def _jpeg_header(data: bytes) -> tuple[tuple[int, int] | None, bool]:
    offset = 2
    total = len(data)
    dimensions = None
    while offset + 4 <= total:
        if data[offset] != 0xFF:
            offset += 1
            continue
        marker = data[offset + 1]
        if marker == 0xFF:
            offset += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            offset += 2
            continue
        if marker in (0xD9, 0xDA):
            break
        segment = int.from_bytes(data[offset + 2 : offset + 4], "big")
        if segment < 2 or offset + 2 + segment > total:
            return None, False
        if marker == 0xE2 and segment >= 6 and data[offset + 4 : offset + 8] == b"MPF\x00":
            return dimensions, True
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if segment < 7:
                return None, False
            height = int.from_bytes(data[offset + 5 : offset + 7], "big")
            width = int.from_bytes(data[offset + 7 : offset + 9], "big")
            dimensions = (width, height)
        offset += 2 + segment
    return dimensions, False


def decode_image(
    data: object,
    mime_type: object,
    config: EngineConfig,
    *,
    image_index: int | None = None,
) -> np.ndarray:
    """Validate and decode to a BGR ``uint8`` array with EXIF orientation applied.

    Raises :class:`FaceEngineError` with ``image_index`` attached so enrollment
    can report which photo failed.
    """

    def fail(code: str, message: str) -> "FaceEngineError":
        return FaceEngineError(code, message, image_index)

    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise fail(INVALID_IMAGE, "Image data must be bytes.")
    blob = bytes(data)
    if not blob:
        raise fail(INVALID_IMAGE, "Image data is empty.")
    if not isinstance(mime_type, str) or mime_type not in SUPPORTED_MIMES:
        raise fail(UNSUPPORTED_IMAGE, "Only JPEG and PNG images are supported.")
    if len(blob) > config.max_image_bytes:
        raise fail(IMAGE_TOO_LARGE, "Image exceeds the size limit.")

    fmt = sniff_format(blob)
    if fmt is None or fmt != mime_type:
        raise fail(UNSUPPORTED_IMAGE, "Image content does not match its declared type.")
    if fmt == "image/png":
        declared, multiframe = _png_size(blob), _png_is_apng(blob)
    else:
        declared, multiframe = _jpeg_header(blob)
    if multiframe:
        raise fail(UNSUPPORTED_IMAGE, "Animated or multi-frame images are not supported.")
    if declared is None:
        raise fail(INVALID_IMAGE, "Image header is unreadable.")
    width, height = declared
    if width <= 0 or height <= 0:
        raise fail(INVALID_IMAGE, "Image has no usable dimensions.")
    if width * height > config.max_image_pixels:
        raise fail(IMAGE_TOO_LARGE, "Image exceeds the pixel limit.")
    if max(width, height) > config.max_image_side:
        raise fail(IMAGE_TOO_LARGE, "Image dimensions are out of range.")

    try:
        # OpenCV applies EXIF orientation during IMREAD_COLOR decoding.
        image = cv2.imdecode(np.frombuffer(blob, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        image = None
    if image is None or image.size == 0:
        raise fail(INVALID_IMAGE, "Image could not be decoded.")
    height, width = image.shape[:2]
    if width * height > config.max_image_pixels:
        raise fail(IMAGE_TOO_LARGE, "Image exceeds the pixel limit.")
    return np.ascontiguousarray(image, dtype=np.uint8)


def laplacian_variance(gray: np.ndarray) -> float:
    value = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    return value if math.isfinite(value) else 0.0
