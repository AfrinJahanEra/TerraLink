from uuid import UUID

import asyncpg

from app.schemas.team import Member

COLUMNS = """id, auth_user_id, name, initials, email, job_title, app_role, can_sign_in,
             deactivated_at is not null as deactivated, availability, capacity"""


class TeamRepository:
    """Reads and writes team_members. SQL lives here and nowhere else."""

    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    async def by_auth_user_id(self, auth_user_id: UUID) -> Member | None:
        row = await self.pool.fetchrow(f"select {COLUMNS} from team_members where auth_user_id = $1", auth_user_id)
        return Member(**row) if row else None

    async def by_id(self, member_id: UUID) -> Member | None:
        row = await self.pool.fetchrow(f"select {COLUMNS} from team_members where id = $1", member_id)
        return Member(**row) if row else None

    async def by_email(self, email: str) -> Member | None:
        row = await self.pool.fetchrow(f"select {COLUMNS} from team_members where email = $1", email.strip().lower())
        return Member(**row) if row else None
