"""Backend tests for mobile face registration photo normalization (EXIF, downscale, HEIC, limits)."""
from io import BytesIO
import pytest
from PIL import Image

from backend.app.errors import ApiError
from backend.app.services.face_images import MAX_IMAGE_BYTES, MAX_NORMALIZED_SIDE, validate_photo


def _make_image_bytes(size: tuple[int, int], fmt: str, *, exif_orientation: int | None = None) -> bytes:
    img = Image.new("RGB", size, color=(120, 140, 160))
    buf = BytesIO()
    kwargs = {}
    if exif_orientation is not None and fmt == "JPEG":
        exif = img.getexif()
        exif[274] = exif_orientation  # 274 == Orientation
        kwargs["exif"] = exif.tobytes()
    if fmt == "JPEG":
        kwargs["quality"] = 92
    img.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


def test_iphone_12mp_jpeg_downscaled_proportionally_and_metadata_stripped():
    raw = _make_image_bytes((4032, 3024), "JPEG", exif_orientation=1)
    photo = validate_photo(raw, 1)
    assert photo.mime_type == "image/jpeg"
    assert photo.width == MAX_NORMALIZED_SIDE
    assert photo.height == 1200
    assert 0 < len(photo.content) <= MAX_IMAGE_BYTES
    with Image.open(BytesIO(photo.content)) as out:
        assert out.size == (1600, 1200)
        assert not out.getexif()


def test_iphone_rotated_exif_orientation_transposed_upright_and_capped():
    # Raw sensor 3000x2000 with EXIF Orientation=6 (90 deg CW) -> upright portrait 2000x3000 -> capped 1067x1600
    raw = _make_image_bytes((3000, 2000), "JPEG", exif_orientation=6)
    photo = validate_photo(raw, 1)
    assert photo.mime_type == "image/jpeg"
    assert photo.height == MAX_NORMALIZED_SIDE
    assert photo.width < photo.height
    assert abs(photo.width - 1067) <= 1


def test_large_png_and_webp_preserve_format_and_cap_long_side():
    for fmt, expected_mime in [("PNG", "image/png"), ("WEBP", "image/webp")]:
        raw = _make_image_bytes((2400, 1800), fmt)
        photo = validate_photo(raw, 1)
        assert photo.mime_type == expected_mime
        assert (photo.width, photo.height) == (1600, 1200)
        assert 0 < len(photo.content) <= MAX_IMAGE_BYTES


def test_heic_heif_signature_returns_clear_415_message():
    for brand in (b"heic", b"mif1"):
        fake_heic = b"\x00\x00\x00\x18ftyp" + brand + b"\x00\x00\x00\x00" + b"0" * 64
        with pytest.raises(ApiError) as exc_info:
            validate_photo(fake_heic, 2)
        err = exc_info.value
        assert err.status_code == 415
        assert err.code == "unsupported_image"
        assert "HEIC/HEIF" in str(err.detail)


def test_rejects_oversized_empty_and_spoofed_files():
    with pytest.raises(ApiError) as empty_err:
        validate_photo(b"", 1)
    assert empty_err.value.status_code == 422

    with pytest.raises(ApiError) as huge_err:
        validate_photo(b"\xff\xd8\xff" + b"0" * MAX_IMAGE_BYTES, 1)
    assert huge_err.value.status_code == 413

    with pytest.raises(ApiError) as html_err:
        validate_photo(b"<html>fake image</html>", 1)
    assert html_err.value.status_code == 415
