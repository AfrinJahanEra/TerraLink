"""Request and response shapes for /assistant/ask and /assistant/conversations/{id} (BACKEND_PLAN.md §3, §4d)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.documents import DocumentAnswer


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: UUID | None = None


class TableData(BaseModel):
    columns: list[str]
    rows: list[list[str]]


class AskOut(BaseModel):
    conversation_id: UUID | None = None
    title: str
    lines: list[str]
    bullets: list[str] = Field(default_factory=list)
    table: TableData | None = None
    sources: list[str] = Field(default_factory=list)
    access: Literal["confidential", "members", "personal", "public", "denied"] = "public"
    display: Literal["number", "list", "table", "refusal", "document"] = "table"
    row_count: int = 0
    fallback: bool = False
    processed_by_google: bool = False
    # What the public documents say, when the question asked for it (docs/DOCUMENT_SEARCH.md). It can come alone,
    # or beside records from the database; the two are separate answers and never mixed in one sentence.
    document: DocumentAnswer | None = None


class MessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    sql: str | None = None
    row_count: int | None = None
    created_at: datetime


class ConversationOut(BaseModel):
    id: UUID
    title: str | None = None
    created_at: datetime
    messages: list[MessageOut]
