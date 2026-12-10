"""Photo uploads and downloads for signed-in staff. A resident's photos go through /public/reports/photos instead."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.api.deps import CurrentMember, get_media
from app.core.errors import Forbidden
from app.core.permissions import can
from app.schemas.media import MediaOut
from app.services.images import MAX_BYTES
from app.services.media import MediaService

router = APIRouter(prefix="/media", tags=["media"])

Media = Annotated[MediaService, Depends(get_media)]
# Who may upload each kind: proof photos by whoever can see tasks, receipts by whoever can add expenses, and a lake's
# baseline photo by whoever can add lakes.
UPLOAD_PERMISSION = {"completion": "tasks.view", "receipt": "expenses.add", "baseline": "sites.add"}


async def read_upload(file: UploadFile) -> bytes:
    """At most one byte more than the limit is read, so a huge upload is refused without filling memory."""
    return await file.read(MAX_BYTES + 1)


@router.post("", response_model=MediaOut, status_code=201)
async def upload_photo(
    member: CurrentMember,
    media: Media,
    kind: Annotated[Literal["completion", "receipt", "baseline"], Form()],
    file: Annotated[UploadFile, File()],
):
    """Stores a photo for proof of work, a receipt or a lake's baseline. It stays unattached until a record uses it."""
    if not can(member.app_role, UPLOAD_PERMISSION[kind]):
        raise Forbidden("You don't have permission to do that.", code="forbidden")
    return await media.upload(member, kind, await read_upload(file))


@router.get("/{media_id}")
async def get_photo(media_id: UUID, member: CurrentMember, media: Media):
    """A stored photo: a manager may open any; a coordinator their own uploads, proof, receipts and report photos."""
    data, mime = await media.staff_file(member, media_id)
    return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=3600"})
