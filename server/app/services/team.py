"""The team roster: who is on the project, their job and capacity (BACKEND_PLAN.md §2b).

Sign-in and roles are the admin's job (services/accounts.py). Tasks refer to people by id, so renaming someone needs no
sweep through their tasks, unlike the browser version that matched on the name."""

import asyncpg

from app.core.errors import Conflict, Invalid, NotFound
from app.repositories.team import TeamRepository
from app.schemas.roster import MemberIn, MemberPatch
from app.schemas.team import Member, RosterMember
from app.services.accounts import DEFAULT_COORDINATOR_CAPACITY, initials_of

FIELD_TITLE = "Field Coordinator"
TAKEN = "A team member with this name or email already exists."


def to_roster(member: Member, open_tasks: int = 0) -> RosterMember:
    return RosterMember(
        id=member.id,
        name=member.name,
        initials=member.initials,
        email=member.email,
        job_title=member.job_title,
        role=member.app_role,
        can_sign_in=member.can_sign_in,
        deactivated=member.deactivated,
        has_login=member.auth_user_id is not None,
        availability=member.availability,
        capacity=member.capacity,
        open_tasks=open_tasks,
        manager_id=member.manager_id,
    )


class TeamService:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    async def list(self) -> list[RosterMember]:
        return [to_roster(member, count) for member, count in await TeamRepository(self.pool).roster()]

    async def add(self, by: Member, data: MemberIn) -> RosterMember:
        email = data.email.strip().lower()
        name = " ".join(data.name.split())
        async with self.pool.acquire() as connection, connection.transaction():
            team = TeamRepository(connection)
            if await team.duplicate_of(name, email):
                raise Conflict(TAKEN, code="duplicate_member")
            capacity = (data.capacity or DEFAULT_COORDINATOR_CAPACITY) if data.job_title == FIELD_TITLE else None
            member = await team.insert(
                name=name, initials=initials_of(name), email=email, job_title=data.job_title,
                app_role=None, can_sign_in=False, capacity=capacity, added_by=by.id,
            )  # fmt: skip
            if data.availability != "available":
                await team.set_availability(member.id, data.availability)
            await team.add_event(member.id, "added", by.id, {"source": "team"})
        return await self.get(member.id)

    async def update(self, by: Member, member_id, patch: MemberPatch) -> RosterMember:
        changes = {key: getattr(patch, key) for key in patch.model_fields_set if getattr(patch, key) is not None}
        if not changes:
            raise Invalid("Nothing to change.", code="nothing_to_change")
        async with self.pool.acquire() as connection, connection.transaction():
            team = TeamRepository(connection)
            member = await team.by_id(member_id, lock=True)
            if member is None:
                raise NotFound("No such team member.")
            if member.deactivated:
                raise Conflict("This person was deactivated, so their record can't be changed.", code="deactivated")
            if "email" in changes:
                changes["email"] = changes["email"].strip().lower()
                if changes["email"] != member.email and member.auth_user_id is not None:
                    raise Conflict(
                        "This person has an account, so their sign-in email can only be changed by the admin.",
                        code="email_locked",
                    )
            if "name" in changes:
                changes["name"] = " ".join(changes["name"].split())
                changes["initials"] = initials_of(changes["name"])
            if await team.duplicate_of(
                changes.get("name", member.name), changes.get("email", member.email), except_id=member.id
            ):
                raise Conflict(TAKEN, code="duplicate_member")
            title = changes.get("job_title", member.job_title)
            if "capacity" in changes and title != FIELD_TITLE:
                raise Invalid("Capacity is only set for field coordinators.", code="capacity_not_applicable")
            if title != FIELD_TITLE:
                changes["capacity"] = None
            elif member.capacity is None and "capacity" not in changes:
                changes["capacity"] = DEFAULT_COORDINATOR_CAPACITY
            await team.update_details(member.id, changes)
        return await self.get(member_id)

    async def get(self, member_id) -> RosterMember:
        for member, count in await TeamRepository(self.pool).roster():
            if member.id == member_id:
                return to_roster(member, count)
        raise NotFound("No such team member.")
