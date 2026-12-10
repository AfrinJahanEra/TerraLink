"""What happens to an uploaded file before anything keeps it: the real checks, and what is stripped."""

import io

import pytest
from PIL import Image

from app.core.errors import Invalid
from app.services.images import MAX_BYTES, MAX_EDGE, exif_position, prepare


def encode(image, fmt="JPEG", **options):
    out = io.BytesIO()
    image.save(out, fmt, **options)
    return out.getvalue()


def with_gps(lat=23.8103, lon=90.4125, orientation=None):
    """A JPEG whose EXIF says where it was taken (and optionally how the phone was held)."""
    image = Image.new("RGB", (80, 40), "green")
    exif = Image.Exif()
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2] = ("N" if lat >= 0 else "S"), (abs(lat) // 1, (abs(lat) % 1) * 60 // 1, (abs(lat) * 3600) % 60)
    gps[3], gps[4] = ("E" if lon >= 0 else "W"), (abs(lon) // 1, (abs(lon) % 1) * 60 // 1, (abs(lon) * 3600) % 60)
    if orientation:
        exif[0x0112] = orientation
    return encode(image, exif=exif)


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_the_three_photo_types_are_accepted_and_stored_as_jpeg(fmt):
    prepared = prepare(encode(Image.new("RGB", (120, 80), "red"), fmt))
    assert prepared.data[:2] == b"\xff\xd8" and (prepared.width, prepared.height) == (120, 80)
    assert len(prepared.sha256) == 64


@pytest.mark.parametrize(
    "raw, code",
    [
        (b"", "photo_empty"),
        (b"just some text, not a picture", "photo_unreadable"),
        (b"GIF89a" + b"\x00" * 40, "photo_unreadable"),
        (encode(Image.new("RGB", (10, 10)), "GIF"), "photo_type"),
        (encode(Image.new("RGB", (10, 10)), "BMP"), "photo_type"),
    ],
)
def test_anything_that_is_not_a_jpg_png_or_webp_is_refused_by_what_it_contains(raw, code):
    with pytest.raises(Invalid) as refused:
        prepare(raw)
    assert refused.value.code == code


def test_a_truncated_photo_is_refused_not_stored_half_decoded():
    whole = encode(Image.effect_noise((300, 300), 80).convert("RGB"))
    with pytest.raises(Invalid) as refused:
        prepare(whole[: len(whole) // 2])
    assert refused.value.code == "photo_unreadable"


def test_a_file_over_10_mb_is_refused():
    with pytest.raises(Invalid) as refused:
        prepare(b"\xff\xd8" + b"0" * MAX_BYTES)
    assert refused.value.code == "photo_too_large"


@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
def test_a_small_file_that_unpacks_to_a_huge_picture_is_refused():
    bomb = encode(Image.new("1", (9000, 9000)), "PNG")  # tens of kilobytes, 81 million pixels
    assert len(bomb) < MAX_BYTES
    with pytest.raises(Invalid) as refused:
        prepare(bomb)
    assert refused.value.code == "photo_too_large"


def test_the_stored_copy_has_no_metadata_but_the_position_is_read_first():
    raw = with_gps()
    assert exif_position(Image.open(io.BytesIO(raw))) == pytest.approx((23.8103, 90.4125), abs=1e-3)
    prepared = prepare(raw)
    assert (prepared.exif_lat, prepared.exif_lon) == pytest.approx((23.8103, 90.4125), abs=1e-3)
    assert len(Image.open(io.BytesIO(prepared.data)).getexif()) == 0  # nothing of it is in the kept file


def test_southern_and_western_positions_are_negative():
    lat, lon = exif_position(Image.open(io.BytesIO(with_gps(-12.5, -70.25))))
    assert (lat, lon) == pytest.approx((-12.5, -70.25), abs=1e-3)


def test_a_photo_without_a_position_or_with_an_impossible_one_has_none():
    assert prepare(encode(Image.new("RGB", (20, 20)))).exif_lat is None
    assert prepare(with_gps(95.0, 10.0)).exif_lat is None  # there is no latitude 95
    half = Image.Exif()
    half.get_ifd(0x8825)[1], half.get_ifd(0x8825)[2] = "N", (23.0, 48.0, 37.0)  # a latitude with no longitude
    assert prepare(encode(Image.new("RGB", (20, 20)), exif=half)).exif_lat is None


def test_a_phone_held_sideways_is_turned_upright():
    prepared = prepare(with_gps(orientation=6))  # "rotate 90 degrees clockwise to view"
    assert (prepared.width, prepared.height) == (40, 80)


def test_long_edges_are_brought_down_and_transparent_areas_become_white():
    big = prepare(encode(Image.new("RGB", (4000, 1000), "blue")))
    assert max(big.width, big.height) == MAX_EDGE
    clear = prepare(encode(Image.new("RGBA", (30, 30), (255, 0, 0, 0)), "PNG"))
    assert Image.open(io.BytesIO(clear.data)).getpixel((5, 5))[:3] == pytest.approx((255, 255, 255), abs=3)
