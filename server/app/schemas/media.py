from uuid import UUID

from pydantic import BaseModel


class MediaOut(BaseModel):
    id: UUID
    kind: str
    mime: str
    width: int
    height: int


class ScanOut(BaseModel):
    """What the photo check says about one uploaded photo. `analysis` has the browser's own field names."""

    media_id: UUID
    annotated_media_id: UUID | None
    analysis: dict
