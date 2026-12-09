import pytest

from app.integrations.storage import DiskStorage


async def test_a_file_can_be_written_read_and_removed(tmp_path):
    storage = DiskStorage(tmp_path)
    await storage.put("media", "report/a.jpg", b"bytes")
    assert await storage.get("media", "report/a.jpg") == b"bytes"
    assert (tmp_path / "media" / "report" / "a.jpg").exists()
    assert not list(tmp_path.rglob("*.part"))  # no half-written leftovers
    assert await storage.remove("media", ["report/a.jpg"]) == ["report/a.jpg"]
    assert await storage.get("media", "report/a.jpg") is None


async def test_removing_a_file_that_is_already_gone_counts_as_gone(tmp_path):
    assert await DiskStorage(tmp_path).remove("media", ["report/never-was.jpg"]) == ["report/never-was.jpg"]


async def test_overwriting_replaces_the_whole_file(tmp_path):
    storage = DiskStorage(tmp_path)
    await storage.put("media", "x.jpg", b"first version")
    await storage.put("media", "x.jpg", b"2nd")
    assert await storage.get("media", "x.jpg") == b"2nd"


@pytest.mark.parametrize("path", ["../outside.jpg", "report/../../outside.jpg", "/etc/passwd", "", "."])
async def test_a_path_that_leaves_the_bucket_never_reaches_the_disk(tmp_path, path):
    storage = DiskStorage(tmp_path)
    with pytest.raises(ValueError):
        await storage.put("media", path, b"x")
    with pytest.raises(ValueError):
        await storage.get("media", path)
    assert not (tmp_path.parent / "outside.jpg").exists()
