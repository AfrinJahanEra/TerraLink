"""Request and response shapes for the document library and for answers taken from it (docs/DOCUMENT_SEARCH.md)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Language = Literal["en", "bn", "mixed"]
Status = Literal["queued", "processing", "ready", "failed"]


class DocumentOut(BaseModel):
    id: UUID
    title: str
    publisher: str | None = None
    source_url: str | None = None
    licence: str | None = None
    language: Language
    file_name: str
    page_count: int | None = None
    status: Status
    error: str | None = None
    chunk_count: int = 0
    relation_count: int = 0
    graph_ready: bool = False
    added_at: datetime
    ready_at: datetime | None = None


class Citation(BaseModel):
    """One source of an answer. `n` is the number in the answer text ([1], [2]); the pages say where to look."""

    n: int
    chunk_id: int
    document_id: UUID
    title: str
    publisher: str | None = None
    page_start: int
    page_end: int
    excerpt: str = Field(description="The start of the passage, so a reader can see what the answer rests on.")


class DocumentAnswer(BaseModel):
    text: str
    found: bool = Field(description="False when the documents do not answer the question.")
    citations: list[Citation] = Field(default_factory=list)
