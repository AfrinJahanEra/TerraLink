"""A finished-work photo cannot be the report's own photo sent again. Pictures are drawn in the test, no files needed."""

from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image, ImageDraw

from app.core.errors import Invalid
from app.services.photo_match import average_hash, distance, same_picture
from app.services.tasks import TasksService


def picture(seed: int, size=(640, 480), quality=90, fmt="JPEG") -> bytes:
    """A made-up scene: bands of different brightness and a shape, different for each seed."""
    image = Image.new("RGB", size, (30 + seed * 17 % 200, 90, 140))
    draw = ImageDraw.Draw(image)
    for band in range(6):
        shade = (seed * 53 + band * 41) % 256
        draw.rectangle(
            [0, band * size[1] // 6, size[0], (band + 1) * size[1] // 6], fill=(shade, 255 - shade, (shade * 2) % 256)
        )
    draw.ellipse([size[0] * (seed % 5) // 6, 40, size[0] * (seed % 5) // 6 + 140, 220], fill=(255, 255, 255))
    out = BytesIO()
    image.save(out, format=fmt, quality=quality)
    return out.getvalue()


def test_the_same_picture_resaved_resized_or_at_another_quality_is_recognised():
    original = picture(1)
    assert same_picture(original, original)
    assert same_picture(original, picture(1, quality=40))  # saved again, smaller
    shrunk = BytesIO()
    Image.open(BytesIO(original)).resize((320, 240)).save(shrunk, format="JPEG", quality=85)
    assert same_picture(original, shrunk.getvalue())  # the same photo, shrunk
    assert same_picture(original, picture(1, fmt="PNG"))  # another file format


def test_a_different_picture_is_not_mistaken_for_it():
    for other in (2, 3, 4, 5):
        assert not same_picture(picture(1), picture(other)), other
    assert distance(average_hash(picture(1)), average_hash(picture(2))) > 2


def test_an_unreadable_file_is_never_called_a_match():
    assert same_picture(b"not an image", picture(1)) is False
    assert same_picture(picture(1), b"") is False


class FakeStorage:
    def __init__(self, files):
        self.files = files

    async def get(self, bucket, path):
        return self.files.get(path)


class FakeRepo:
    def __init__(self, before, sent):
        self._before, self._sent = before, sent

    async def report_photos(self, report_id):
        return [{"id": uuid4(), "bucket": "media", "path": path} for path in self._before]

    async def stored_photos(self, ids):
        return [{"id": uuid4(), "bucket": "media", "path": path} for path in self._sent]


async def refuse(before, sent, files, report_id="R-1"):
    service = TasksService(object(), storage=FakeStorage(files))
    await service._refuse_the_before_photo(FakeRepo(before, sent), {"report_id": report_id}, [uuid4()])


async def test_the_reports_own_photo_sent_as_proof_of_the_finished_work_is_refused():
    files = {"before.jpg": picture(1), "proof.jpg": picture(1, quality=50)}  # the same picture, saved again
    with pytest.raises(Invalid) as refused:
        await refuse(["before.jpg"], ["proof.jpg"], files)
    assert refused.value.code == "same_as_before" and "new photo" in refused.value.message


async def test_a_new_photo_of_the_same_spot_is_accepted():
    files = {"before.jpg": picture(1), "after.jpg": picture(4)}
    await refuse(["before.jpg"], ["after.jpg"], files)


async def test_nothing_is_compared_for_a_task_with_no_report_or_without_storage():
    await refuse(["before.jpg"], ["proof.jpg"], {"before.jpg": picture(1), "proof.jpg": picture(1)}, report_id=None)
    await TasksService(object())._refuse_the_before_photo(FakeRepo(["a"], ["a"]), {"report_id": "R-1"}, [uuid4()])
