from uuid import UUID

from app.schemas.team import Member

COLUMNS = """id, auth_user_id, name, initials, email, job_title, app_role, can_sign_in,
             deactivated_at is not null as deactivated, availability, capacity, manager_id,
             invite_pending"""

# A task is still open until it is completed or cancelled. Only its assignee can move it, so someone with open tasks
# cannot lose their access until the manager reassigns them (BACKEND_PLAN.md §1a, §2a).
OPEN_STATUSES = ("open", "in_progress", "blocked", "awaiting_verification")


class TeamRepository:
    """Reads and writes team_members. SQL lives here and nowhere else.

    `db` is an asyncpg Pool, or a Connection when the caller wants several steps in one transaction."""

    def __init__(self, db):
        self.db = db

    async def by_auth_user_id(self, auth_user_id: UUID) -> Member | None:
        row = await self.db.fetchrow(f"select {COLUMNS} from team_members where auth_user_id = $1", auth_user_id)
        return Member(**row) if row else None

    async def by_id(self, member_id: UUID, *, lock: bool = False) -> Member | None:
        suffix = " for update" if lock else ""
        row = await self.db.fetchrow(f"select {COLUMNS} from team_members where id = $1{suffix}", member_id)
        return Member(**row) if row else None

    async def by_email(self, email: str) -> Member | None:
        row = await self.db.fetchrow(f"select {COLUMNS} from team_members where email = $1", email.strip().lower())
        return Member(**row) if row else None

    async def list_with_open_tasks(self) -> list[tuple[Member, int]]:
        rows = await self.db.fetch(
            f"""select {COLUMNS},
                       (select count(*) from tasks t
                        where t.assignee_id = team_members.id and t.status = any($1)) as open_tasks
                from team_members where job_title <> 'Volunteer' order by lower(name)""",
            list(OPEN_STATUSES),
        )
        return [(Member(**{k: v for k, v in row.items() if k != "open_tasks"}), row["open_tasks"]) for row in rows]

    async def open_tasks(self, member_id: UUID) -> list[dict]:
        rows = await self.db.fetch(
            "select id, title, status from tasks where assignee_id = $1 and status = any($2) order by id",
            member_id,
            list(OPEN_STATUSES),
        )
        return [dict(row) for row in rows]

    async def other_active_admins(self, member_id: UUID) -> int:
        """How many admins besides this one can sign in. The rows are locked, so two admins cannot remove each other."""
        rows = await self.db.fetch(
            """select id from team_members
               where app_role = 'admin' and can_sign_in and deactivated_at is null and id <> $1 for update""",
            member_id,
        )
        return len(rows)

    async def insert(self, **values) -> Member:
        row = await self.db.fetchrow(
            f"""insert into team_members
                  (name, initials, email, job_title, app_role, can_sign_in, capacity, added_by, auth_user_id,
                   availability, invite_pending)
                values ($1, $2, $3, $4, $5, $6, $7, $8, $9, coalesce($10, 'available'), $11)
                returning {COLUMNS}""",
            values["name"],
            values["initials"],
            values["email"],
            values["job_title"],
            values["app_role"],
            values["can_sign_in"],
            values.get("capacity"),
            values.get("added_by"),
            values.get("auth_user_id"),
            values.get("availability"),
            bool(values.get("invite_pending")),
        )
        return Member(**row)

    async def update_account(
        self,
        member_id: UUID,
        *,
        app_role=None,
        can_sign_in=None,
        deactivated: bool | None = None,
        auth_user_id: UUID | None = None,
        availability: str | None = None,
        capacity: int | None = None,
        invite_pending: bool | None = None,
    ) -> Member:
        """Changes only what is given. Deactivating turns sign-in off too; reactivating leaves it off for the admin."""
        row = await self.db.fetchrow(
            f"""update team_members set
                  app_role = coalesce($2, app_role),
                  can_sign_in = case when $4::boolean then false else coalesce($3, can_sign_in) end,
                  deactivated_at = case when $4 then now() when $4 is false then null else deactivated_at end,
                  auth_user_id = coalesce($5, auth_user_id),
                  availability = coalesce($6, availability),
                  capacity = coalesce($7, capacity),
                  invite_pending = coalesce($8, invite_pending)
                where id = $1 returning {COLUMNS}""",
            member_id,
            app_role,
            can_sign_in,
            deactivated,
            auth_user_id,
            availability,
            capacity,
            invite_pending,
        )
        return Member(**row)

    async def accept_invite(self, member_id: UUID) -> bool:
        """Marks an invitation as opened (the person got in for the first time). True only the first time."""
        updated = await self.db.fetchval(
            "update team_members set invite_pending = false where id = $1 and invite_pending returning id", member_id
        )
        return updated is not None

    async def set_manager(self, member_id: UUID, manager_id: UUID | None) -> None:
        await self.db.execute("update team_members set manager_id = $2 where id = $1", member_id, manager_id)

    async def reporting_to(self, manager_id: UUID) -> list[Member]:
        rows = await self.db.fetch(f"select {COLUMNS} from team_members where manager_id = $1 for update", manager_id)
        return [Member(**row) for row in rows]

    async def add_event(self, member_id: UUID, action: str, by: UUID | None, detail: dict | None = None) -> None:
        await self.db.execute(
            "insert into account_events (member_id, action, by_member_id, detail) values ($1, $2, $3, $4)",
            member_id,
            action,
            by,
            detail,
        )

    async def roster(self) -> list[tuple[Member, int]]:
        return await self.list_with_open_tasks()

    async def duplicate_of(self, name: str, email: str, *, except_id: UUID | None = None) -> bool:
        """Is this name taken by an active member, or this email by anyone? (The email index covers deactivated people too.)"""
        return bool(
            await self.db.fetchval(
                """select 1 from team_members
                   where ((lower(btrim(name)) = lower(btrim($1)) and deactivated_at is null) or email = $2)
                     and ($3::uuid is null or id <> $3) limit 1""",
                name,
                email.strip().lower(),
                except_id,
            )  # fmt: skip
        )

    async def update_details(self, member_id: UUID, changes: dict) -> Member:
        """Changes only the columns given (name, initials, email, job_title, availability, capacity)."""
        sets, args = [], [member_id]
        for column, value in changes.items():
            args.append(value)
            sets.append(f"{column} = ${len(args)}")
        row = await self.db.fetchrow(
            f"update team_members set {', '.join(sets)} where id = $1 returning {COLUMNS}", *args
        )
        return Member(**row)

    async def set_availability(self, member_id: UUID, availability: str) -> None:
        await self.db.execute("update team_members set availability = $2 where id = $1", member_id, availability)
