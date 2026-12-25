"""Who may open a stored photo. Receipts and proof of work are for managers and the coordinator they belong to; report
photos are public, so anyone signed in may open those. No database: the repository and storage are stand-ins."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import Forbidden
from app.repositories.media import MediaRepository
from app.services.media import MediaService

PHOTO = uuid4()


class Storage:
    async def get(self, bucket, path):
        return b"jpeg-bytes"


@pytest.fixture
def service(monkeypatch):
    """A media service whose photo is a private receipt, unless the test marks it public or the coordinator's own."""
    state = {"public": False, "mine": False}

    async def get(self, media_id):
        return {"bucket": "media", "path": "receipt/x.jpg", "mime": "image/jpeg"}

    async def public_ok(self, media_id):
        return state["public"]

    async def coordinator_ok(self, media_id, member_id):
        return state["mine"]

    monkeypatch.setattr(MediaRepository, "get", get)
    monkeypatch.setattr(MediaRepository, "public_ok", public_ok)
    monkeypatch.setattr(MediaRepository, "coordinator_ok", coordinator_ok)
    return MediaService(object(), Storage(), None), state


def member(role: str):
    return SimpleNamespace(app_role=role, id=uuid4())


async def test_a_manager_opens_any_photo(service):
    media, _ = service
    assert (await media.staff_file(member("manager"), PHOTO))[0] == b"jpeg-bytes"


@pytest.mark.parametrize("role", ["admin", "volunteer"])
async def test_an_admin_or_volunteer_cannot_open_a_receipt_or_proof_even_with_its_id(service, role):
    media, state = service
    with pytest.raises(Forbidden):
        await media.staff_file(member(role), PHOTO)
    state["public"] = True  # but a report photo, which anyone can see, is fine
    assert (await media.staff_file(member(role), PHOTO))[0] == b"jpeg-bytes"


async def test_a_coordinator_opens_their_own_and_public_photos_but_not_someone_elses(service):
    media, state = service
    with pytest.raises(Forbidden):
        await media.staff_file(member("coordinator"), PHOTO)
    state["mine"] = True
    assert (await media.staff_file(member("coordinator"), PHOTO))[0] == b"jpeg-bytes"
    state["mine"], state["public"] = False, True
    assert (await media.staff_file(member("coordinator"), PHOTO))[0] == b"jpeg-bytes"
