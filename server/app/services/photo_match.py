"""Tells whether two photos show the same picture, so a finished-work photo cannot be the report's own photo sent again.

An "average hash" shrinks a photo to 8 by 8 grey squares and records which are lighter than the average: 64 bits that survive
re-saving, resizing and a different JPEG quality, and change a lot when the scene changes. Two photos of the same spot taken
before and after a cleanup still differ in many bits, so the limit is tight: only a picture that is (nearly) identical counts.
"""

from io import BytesIO

from PIL import Image

HASH_SIDE = 8
# Of 64 bits. A re-saved or resized copy of the same picture differs by 0 to 2; a fresh photo of the same place does not.
SAME_PICTURE_MAX_DISTANCE = 2


def average_hash(data: bytes) -> int:
    with Image.open(BytesIO(data)) as image:
        small = image.convert("L").resize((HASH_SIDE, HASH_SIDE), Image.Resampling.LANCZOS)
        pixels = list(small.tobytes())  # one byte per grey square
    mean = sum(pixels) / len(pixels)
    bits = 0
    for value in pixels:
        bits = (bits << 1) | (1 if value >= mean else 0)
    return bits


def distance(first: int, second: int) -> int:
    return (first ^ second).bit_count()


def same_picture(first: bytes, second: bytes) -> bool:
    """True when the two photos are (nearly) the same picture. A file that cannot be read is never reported as a match."""
    try:
        return distance(average_hash(first), average_hash(second)) <= SAME_PICTURE_MAX_DISTANCE
    except Exception:  # an unreadable photo is the upload step's problem, not a reason to accuse anyone
        return False
