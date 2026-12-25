"""Personal access keys for AI tools that connect to the MCP server (docs/MCP.md)."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

# How long a new key works. People pick one; there is no key that never expires.
ExpiresInDays = Literal[30, 90, 365]


class AccessKeyIn(BaseModel):
    name: str
    expires_in_days: ExpiresInDays = 90


class AccessKeyOut(BaseModel):
    """A key as the Settings page lists it. The key itself is never sent again after it is made."""

    id: UUID
    name: str
    hint: str
    scopes: list[str]
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    status: Literal["active", "expired", "revoked"]


class AccessKeyCreated(AccessKeyOut):
    """Returned once, when the key is made: `key` is the only copy."""

    key: str


class AccessKeyOwner(BaseModel):
    """What the MCP server needs after checking a key: which key, and whose."""

    key_id: UUID
    member_id: UUID
    scopes: list[str]
    expires_at: datetime
