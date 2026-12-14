"""Personal access keys (docs/MCP.md): making, listing and cancelling them, and checking one an AI tool sends.

A key acts as the person who made it. Every check reads their team row again, so turning off someone's sign-in,
deactivating them or changing their role takes effect on their keys at once, exactly as it does in the browser.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import asyncpg

from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.core.permissions import can
from app.repositories.access_keys import AccessKeysRepository
from app.repositories.team import TeamRepository
from app.schemas.access_keys import AccessKeyCreated, AccessKeyIn, AccessKeyOut, AccessKeyOwner
from app.schemas.team import Member
from app.services.auth import require_team_member
from app.services.workflow import need_text

KEY_PREFIX = "tl_"
HINT_LENGTH = 10
MAX_ACTIVE_KEYS = 5
NAME_MAX = 60
# What the MCP tools can show. A role with none of these has nothing to use a key for, so it cannot make one.
# tests/test_mcp_contract.py checks that every tool asks for one of these.
KEY_PERMISSIONS = ("sites.view", "tasks.view", "budget.view")


def may_make_keys(role: str | None) -> bool:
    return any(can(role, permission) for permission in KEY_PERMISSIONS)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> str:
    """43 random URL-safe characters after the prefix: about 256 bits, so guessing one is not possible."""
    return KEY_PREFIX + secrets.token_urlsafe(32)


def looks_like_a_key(value: str) -> bool:
    return value.startswith(KEY_PREFIX) and 30 <= len(value) <= 100


class AccessKeysService:
    def __init__(self, pool: asyncpg.Pool, now: datetime | None = None):
        self.pool = pool
        self.now = now

    def _now(self) -> datetime:
        return self.now or datetime.now(UTC)

    async def list(self, member: Member) -> list[AccessKeyOut]:
        return await AccessKeysRepository(self.pool).list_for(member.id)

    async def create(self, member: Member, data: AccessKeyIn) -> AccessKeyCreated:
        if not may_make_keys(member.app_role):
            raise Forbidden("Your role has nothing an AI tool could read, so it cannot make access keys.")
        name = need_text(
            data.name, 2, "Give the key a name, for example 'Claude Code on my laptop'.", code="name_needed"
        )
        if len(name) > NAME_MAX:
            raise Invalid(f"Keep the name under {NAME_MAX} characters.", code="name_too_long")
        repo = AccessKeysRepository(self.pool)
        if await repo.active_count(member.id) >= MAX_ACTIVE_KEYS:
            raise Conflict(
                f"You already have {MAX_ACTIVE_KEYS} active keys. Cancel one you no longer use first.",
                code="too_many_keys",
            )
        key = new_key()
        expires_at = self._now() + timedelta(days=data.expires_in_days)
        created = await repo.create(member.id, name, key[:HINT_LENGTH], hash_key(key), expires_at)
        return AccessKeyCreated(**created.model_dump(), key=key)

    async def revoke(self, member: Member, key_id: UUID) -> AccessKeyOut:
        revoked = await AccessKeysRepository(self.pool).revoke(member.id, key_id)
        if revoked is None:
            raise NotFound("No such access key.")
        return revoked

    async def authenticate(self, key: str) -> tuple[AccessKeyOwner, Member] | None:
        """The key and its owner when the key may be used right now; None for anything else, without saying why."""
        key = key.strip()
        if not looks_like_a_key(key):
            return None
        owner = await AccessKeysRepository(self.pool).active_by_hash(hash_key(key))
        if owner is None:
            return None
        try:
            member = require_team_member(await TeamRepository(self.pool).by_id(owner.member_id))
        except Forbidden:
            return None
        if not may_make_keys(member.app_role):
            return None
        await AccessKeysRepository(self.pool).touch(owner.key_id)
        return owner, member
