"""Turns an uploaded file into the copy TerraLink keeps (BACKEND_PLAN.md §4a, §8).

The browser's own checks (type, size) are for the person's convenience; these are the real ones. The file is opened by
what it contains, not by its name or the type the browser claimed, and it is stored re-encoded: orientation applied,
at most 1600 px on the long side, no EXIF. The photo's GPS position is read first and kept server-side only, because a
resident's phone tags the spot they stood on."""

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import Invalid

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000  # refuses "decompression bombs": small files that unpack to enormous images
MAX_EDGE = 1600
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
JPEG_QUALITY = 85
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


def has_valid_magic_bytes(raw: bytes) -> bool:
    """Verify the leading file signature matches JPEG, PNG or WebP before decoding."""
    if len(raw) < 12:
        return False
    if raw.startswith(JPEG_MAGIC):
        return True
    if raw.startswith(PNG_MAGIC):
        return True
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return True
    return False


GPS_IFD = 0x8825


@dataclass
class Prepared:
    data: bytes  # the JPEG to store
    image: Image.Image  # the same picture, for the detector
    width: int
    height: int
    sha256: str
    exif_lat: float | None
    exif_lon: float | None


def _degrees(value, ref) -> float | None:
    try:
        d, m, s = (float(part) for part in value)
        result = d + m / 60 + s / 3600
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return -result if str(ref).upper() in ("S", "W") else result


def exif_position(image: Image.Image) -> tuple[float | None, float | None]:
    """The (latitude, longitude) the phone recorded, or (None, None). A malformed tag is ignored, never an error."""
    try:
        gps = image.getexif().get_ifd(GPS_IFD)
    except Exception:  # damaged EXIF is common; the photo itself is still fine
        return None, None
    lat = _degrees(gps.get(2), gps.get(1)) if gps.get(2) else None
    lon = _degrees(gps.get(4), gps.get(3)) if gps.get(4) else None
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None, None
    return lat, lon


def prepare(raw: bytes) -> Prepared:
    if not raw:
        raise Invalid("That file is empty.", code="photo_empty")
    if len(raw) > MAX_BYTES:
        raise Invalid("That photo is larger than 10 MB.", code="photo_too_large")
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        opened = Image.open(io.BytesIO(raw))
        if opened.format not in ALLOWED_FORMATS or not has_valid_magic_bytes(raw):
            raise Invalid("Send a JPG, PNG or WebP photo.", code="photo_type")
        if opened.width * opened.height > MAX_PIXELS:  # known from the header, before anything is decoded
            raise Invalid("That photo is too large to process. Send a smaller one.", code="photo_too_large")
        opened.load()  # decodes it fully: a truncated or corrupt file fails here, not later
    except Invalid:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as error:
        raise Invalid("That file could not be opened as a photo.", code="photo_unreadable") from error

    lat, lon = exif_position(opened)
    image = ImageOps.exif_transpose(opened)
    if image.mode in ("RGBA", "LA", "P"):  # transparent areas become white, as in a printed photo
        rgba = image.convert("RGBA")
        flat = Image.new("RGB", rgba.size, "white")
        flat.paste(rgba, mask=rgba.getchannel("A"))
        image = flat
    else:
        image = image.convert("RGB")
    image.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)

    out = io.BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)  # no exif= argument: the metadata is dropped
    data = out.getvalue()
    return Prepared(
        data=data,
        image=image,
        width=image.width,
        height=image.height,
        sha256=hashlib.sha256(data).hexdigest(),
        exif_lat=lat,
        exif_lon=lon,
    )
