from datetime import datetime
from uuid import UUID

from app.schemas.access_keys import AccessKeyOut, AccessKeyOwner

COLUMNS = """id, name, hint, scopes, created_at, expires_at, last_used_at, revoked_at,
             case when revoked_at is not null then 'revoked'
                  when expires_at <= now() then 'expired'
                  else 'active' end as status"""

# last_used_at is written at most once a minute per key, so a busy AI tool does not write on every call.
TOUCH_EVERY = "1 minute"


class AccessKeysRepository:
    """Reads and writes access_keys. SQL lives here and nowhere else.

    `db` is an asyncpg Pool, or a Connection when the caller wants several steps in one transaction."""

    def __init__(self, db):
        self.db = db

    async def create(self, member_id: UUID, name: str, hint: str, key_hash: str, expires_at: datetime) -> AccessKeyOut:
        row = await self.db.fetchrow(
            f"""insert into access_keys (member_id, name, hint, key_hash, expires_at)
                values ($1, $2, $3, $4, $5) returning {COLUMNS}""",
            member_id,
            name,
            hint,
            key_hash,
            expires_at,
        )
        return AccessKeyOut(**row)

    async def list_for(self, member_id: UUID) -> list[AccessKeyOut]:
        rows = await self.db.fetch(
            f"select {COLUMNS} from access_keys where member_id = $1 order by created_at desc", member_id
        )
        return [AccessKeyOut(**row) for row in rows]

    async def active_count(self, member_id: UUID) -> int:
        return await self.db.fetchval(
            "select count(*) from access_keys where member_id = $1 and revoked_at is null and expires_at > now()",
            member_id,
        )

    async def revoke(self, member_id: UUID, key_id: UUID) -> AccessKeyOut | None:
        """Cancels one of the member's own keys. Cancelling twice keeps the first time. None if it is not theirs."""
        row = await self.db.fetchrow(
            f"""update access_keys set revoked_at = coalesce(revoked_at, now())
                where id = $1 and member_id = $2 returning {COLUMNS}""",
            key_id,
            member_id,
        )
        return AccessKeyOut(**row) if row else None

    async def active_by_hash(self, key_hash: str) -> AccessKeyOwner | None:
        """The key with this hash if it can still be used: not cancelled and not expired."""
        row = await self.db.fetchrow(
            """select id as key_id, member_id, scopes, expires_at from access_keys
               where key_hash = $1 and revoked_at is null and expires_at > now()""",
            key_hash,
        )
        return AccessKeyOwner(**row) if row else None

    async def touch(self, key_id: UUID) -> None:
        await self.db.execute(
            f"""update access_keys set last_used_at = now()
                where id = $1 and (last_used_at is null or last_used_at < now() - interval '{TOUCH_EVERY}')""",
            key_id,
        )
