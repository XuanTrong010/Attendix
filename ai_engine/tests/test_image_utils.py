"""Decoding, size and format validation rules from the AI contract."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from ai_engine.config import EngineConfig
from ai_engine.image_utils import decode_image, sniff_format
from ai_engine.schemas import FaceEngineError

from .conftest import encode, flat_image, noise_image

CFG = EngineConfig()


def _error(fn, *args, **kwargs) -> FaceEngineError:
    with pytest.raises(FaceEngineError) as excinfo:
        fn(*args, **kwargs)
    return excinfo.value


def test_png_and_jpeg_decode_to_bgr():
    for fmt, mime in ((".png", "image/png"), (".jpg", "image/jpeg")):
        image = decode_image(encode(noise_image(), fmt), mime, CFG)
        assert image.dtype == np.uint8
        assert image.shape == (240, 320, 3)


def test_sniff_format_rejects_other_bytes():
    assert sniff_format(b"\xff\xd8\xff\xe0rest") == "image/jpeg"
    assert sniff_format(b"\x89PNG\r\n\x1a\nrest") == "image/png"
    assert sniff_format(b"GIF89a") is None


def test_empty_and_non_bytes_payloads_are_invalid():
    assert _error(decode_image, b"", "image/jpeg", CFG).code == "INVALID_IMAGE"
    assert _error(decode_image, None, "image/jpeg", CFG).code == "INVALID_IMAGE"
    assert _error(decode_image, "not-bytes", "image/jpeg", CFG).code == "INVALID_IMAGE"


def test_declared_mime_must_match_content():
    png = encode(flat_image())
    assert _error(decode_image, png, "image/jpeg", CFG).code == "UNSUPPORTED_IMAGE"
    assert _error(decode_image, b"RIFF....WEBP", "image/png", CFG).code == "UNSUPPORTED_IMAGE"
    assert _error(decode_image, png, ["image/png"], CFG).code == "UNSUPPORTED_IMAGE"


def test_byte_limit():
    small = EngineConfig(max_image_bytes=64)
    payload = encode(noise_image())
    assert _error(decode_image, payload, "image/png", small).code == "IMAGE_TOO_LARGE"


def test_pixel_limit_checked_before_decode():
    tiny = EngineConfig(max_image_pixels=1000)
    payload = encode(flat_image(200, 200))
    assert _error(decode_image, payload, "image/png", tiny).code == "IMAGE_TOO_LARGE"


def test_corrupt_image_reports_invalid():
    payload = b"\xff\xd8\xff\xe0" + b"\x00" * 64
    assert _error(decode_image, payload, "image/jpeg", CFG).code == "INVALID_IMAGE"


def test_apng_is_unsupported():
    frames = [Image.new("RGB", (64, 64), (i * 30, 40, 60)) for i in range(3)]
    buffer = io.BytesIO()
    frames[0].save(buffer, "PNG", save_all=True, append_images=frames[1:])
    payload = buffer.getvalue()
    assert sniff_format(payload) == "image/png"
    assert _error(decode_image, payload, "image/png", CFG).code == "UNSUPPORTED_IMAGE"


def test_mpo_is_unsupported():
    frames = [Image.new("RGB", (64, 64), (i * 30, 40, 60)) for i in range(2)]
    buffer = io.BytesIO()
    frames[0].save(buffer, "MPO", save_all=True, append_images=frames[1:])
    assert Image.open(io.BytesIO(buffer.getvalue())).n_frames == 2
    assert _error(decode_image, buffer.getvalue(), "image/jpeg", CFG).code == "UNSUPPORTED_IMAGE"


def test_exif_orientation_is_applied():
    image = Image.new("RGB", (200, 100), (10, 20, 30))
    exif = Image.Exif()
    exif[274] = 6  # rotate 90 degrees CW
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    decoded = decode_image(buffer.getvalue(), "image/jpeg", CFG)
    assert decoded.shape[:2] == (200, 100)
