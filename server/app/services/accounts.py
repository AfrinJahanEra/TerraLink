"""Who may sign in, and how (BACKEND_PLAN.md §1a). Only the admin reaches this.

Each change is checked against the rules first, applied to the team row and to the Supabase Auth account in one step,
and written to account_events. If the Auth call fails, the team change is rolled back, so the two never disagree in the
dangerous direction (an account that can sign in while the team says it cannot)."""

from uuid import UUID

import asyncpg

from app.core.errors import Conflict, NotFound
from app.integrations.supabase_auth import SupabaseAuthAdmin
from app.repositories.team import TeamRepository
from app.schemas.accounts import DEFAULT_TITLE, AccountOut, CreateAccountIn, PatchAccountIn
from app.schemas.team import Member

DEFAULT_COORDINATOR_CAPACITY = 4
FIELD_TITLE = "Field Coordinator"


def initials_of(name: str) -> str:
    words = [word for word in name.split() if word]
    return "".join(word[0] for word in words[:2]).upper() or name[:1].upper()


def to_out(member: Member, open_tasks: int = 0) -> AccountOut:
    return AccountOut(
        id=member.id,
        name=member.name,
        email=member.email,
        job_title=member.job_title,
        role=member.app_role,
        can_sign_in=member.can_sign_in,
        deactivated=member.deactivated,
        has_login=member.auth_user_id is not None,
        open_tasks=open_tasks,
        manager_id=member.manager_id,
    )


class AccountsService:
    def __init__(self, pool: asyncpg.Pool, auth: SupabaseAuthAdmin):
        self.pool = pool
        self.auth = auth

    async def list(self) -> list[AccountOut]:
        return [to_out(member, count) for member, count in await TeamRepository(self.pool).list_with_open_tasks()]

    async def create(self, by: Member, data: CreateAccountIn) -> AccountOut:
        """Give someone a sign-in. A person already on the team is upgraded; a new email is added to the team first."""
        email = data.email.strip().lower()
        existing = await TeamRepository(self.pool).by_email(email)
        if existing and existing.app_role == "volunteer":
            raise Conflict(
                "That email belongs to a volunteer. Volunteers are managed on the Volunteers page.", code="is_volunteer"
            )
        if existing and existing.deactivated:
            raise Conflict("That person was deactivated. Reactivate them first.", code="deactivated")
        if existing and existing.auth_user_id:
            raise Conflict(
                "That person already has a sign-in. Change it with the account's own controls.", code="account_exists"
            )

        # The Auth account first: if it fails (weak password, email taken) nothing in our tables has changed.
        if data.delivery == "password":
            auth_id = await self.auth.create_user(email, data.password, data.name)
        else:
            auth_id = await self.auth.invite_user(email, data.name)
        try:
            async with self.pool.acquire() as connection, connection.transaction():
                team = TeamRepository(connection)
                if existing:
                    member = await team.update_account(
                        existing.id,
                        app_role=data.role,
                        can_sign_in=True,
                        auth_user_id=auth_id,
                        availability=data.availability,
                        capacity=data.capacity if data.role == "coordinator" else None,
                        invite_pending=data.delivery == "invite",
                    )
                    if data.role != "coordinator" and member.manager_id:
                        member = await self._change_manager(team, by, member, None)
                else:
                    member = await team.insert(
                        name=data.name.strip(),
                        initials=initials_of(data.name),
                        email=email,
                        job_title=data.job_title or DEFAULT_TITLE[data.role],
                        app_role=data.role,
                        can_sign_in=True,
                        capacity=(data.capacity or DEFAULT_COORDINATOR_CAPACITY)
                        if data.role == "coordinator"
                        else None,
                        availability=data.availability,
                        invite_pending=data.delivery == "invite",
                        added_by=by.id,
                        auth_user_id=auth_id,
                    )
                    await team.add_event(member.id, "added", by.id)
                await team.add_event(member.id, "sign_in_enabled", by.id, {"role": data.role})
                if data.delivery == "invite":
                    await team.add_event(member.id, "invite_sent", by.id)
        except Exception:
            await self._undo_auth_user(auth_id)
            raise
        return to_out(member)

    async def update(self, by: Member, member_id: UUID, patch: PatchAccountIn) -> AccountOut:
        async with self.pool.acquire() as connection, connection.transaction():
            team = TeamRepository(connection)
            member = await team.by_id(member_id, lock=True)
            if member is None:
                raise NotFound("No such team member.")
            if member.app_role == "volunteer":
                raise Conflict("Volunteers are managed on the Volunteers page.", code="is_volunteer")
            await self._check_change(team, by, member, patch)

            deactivating = patch.deactivated is True
            reactivating = patch.deactivated is False and member.deactivated
            can_sign_in = False if deactivating else patch.can_sign_in
            updated = await team.update_account(
                member.id,
                app_role=patch.role,
                can_sign_in=can_sign_in,
                deactivated=patch.deactivated if (deactivating or reactivating) else None,
            )
            if patch.role and patch.role != member.app_role:
                await team.add_event(member.id, "role_changed", by.id, {"from": member.app_role, "to": patch.role})
            if deactivating:
                await team.add_event(member.id, "deactivated", by.id)
            elif can_sign_in is not None and can_sign_in != member.can_sign_in:
                await team.add_event(member.id, "sign_in_enabled" if can_sign_in else "sign_in_disabled", by.id)
            if "manager_id" in patch.model_fields_set:
                updated = await self._change_manager(team, by, updated, patch.manager_id)
            elif updated.manager_id and patch.role not in (None, "coordinator"):
                updated = await self._change_manager(team, by, updated, None)

            # A manager who is deactivated or given another role leaves their coordinators visible to every manager.
            # Without this they would still point at that account and no active manager would see them.
            stops_managing = member.app_role == "manager" and (deactivating or patch.role not in (None, "manager"))
            if stops_managing:
                for coordinator in await team.reporting_to(member.id):
                    await self._change_manager(team, by, coordinator, None)

            # Keep Supabase Auth in step: a person who cannot sign in is also banned, so no session can be refreshed.
            if member.auth_user_id and (deactivating or can_sign_in is False):
                await self.auth.set_banned(member.auth_user_id, True)
            elif member.auth_user_id and can_sign_in is True:
                await self.auth.set_banned(member.auth_user_id, False)
        return to_out(updated)

    async def _check_change(self, team: TeamRepository, by: Member, member: Member, patch: PatchAccountIn) -> None:
        loses_sign_in = patch.deactivated is True or patch.can_sign_in is False
        leaves_admin = member.app_role == "admin" and patch.role not in (None, "admin")
        leaves_coordinator = member.app_role == "coordinator" and patch.role not in (None, "coordinator")

        if member.id == by.id and (loses_sign_in or patch.role not in (None, member.app_role)):
            raise Conflict("You can't change your own access. Ask another admin.", code="own_account")
        if patch.can_sign_in is True and not (patch.role or member.app_role):
            raise Conflict("Choose a role before turning sign-in on.", code="role_needed")
        if patch.can_sign_in is True and not member.auth_user_id:
            raise Conflict("This person has no sign-in yet. Create one first.", code="no_login")
        if patch.can_sign_in is True and (member.deactivated and patch.deactivated is not False):
            raise Conflict("This person is deactivated. Reactivate them first.", code="deactivated")
        if patch.manager_id is not None:
            role = patch.role or member.app_role
            if not (role == "coordinator" or (role is None and member.job_title == FIELD_TITLE)):
                raise Conflict("Only a field coordinator reports to a manager.", code="not_a_coordinator")
            # Locked, so the manager cannot be deactivated while we point someone at them.
            manager = await team.by_id(patch.manager_id, lock=True)
            if manager is None or manager.app_role != "manager" or manager.deactivated:
                raise Conflict("Choose an active project manager.", code="not_a_manager")
        if member.app_role == "admin" and (loses_sign_in or leaves_admin) and member.can_sign_in:
            if await team.other_active_admins(member.id) == 0:
                raise Conflict("There must always be one admin who can sign in.", code="last_admin")
        if (loses_sign_in or leaves_coordinator) and member.app_role == "coordinator":
            open_tasks = await team.open_tasks(member.id)
            if open_tasks:
                raise Conflict(
                    f"{member.name} still has {len(open_tasks)} open task(s). Reassign them first: "
                    "only the assignee can move a task.",
                    code="has_open_tasks",
                    details={"open_tasks": open_tasks},
                )

    async def _change_manager(
        self, team: TeamRepository, by: Member, member: Member, manager_id: UUID | None
    ) -> Member:
        if manager_id == member.manager_id:
            return member
        await team.set_manager(member.id, manager_id)
        detail = {"from": str(member.manager_id) if member.manager_id else None,
                  "to": str(manager_id) if manager_id else None}  # fmt: skip
        await team.add_event(member.id, "manager_changed", by.id, detail)
        return member.model_copy(update={"manager_id": manager_id})

    async def set_password(self, by: Member, member_id: UUID, password: str) -> None:
        member = await self._member_with_login(member_id)
        await self.auth.set_password(member.auth_user_id, password)
        await TeamRepository(self.pool).add_event(member.id, "password_reset", by.id)

    async def resend_invite(self, by: Member, member_id: UUID) -> None:
        member = await self._member_with_login(member_id)
        await self.auth.send_recovery(member.email)
        await TeamRepository(self.pool).add_event(member.id, "invite_sent", by.id)

    async def _member_with_login(self, member_id: UUID) -> Member:
        member = await TeamRepository(self.pool).by_id(member_id)
        if member is None:
            raise NotFound("No such team member.")
        if member.auth_user_id is None:
            raise Conflict("This person has no sign-in yet. Create one first.", code="no_login")
        if member.deactivated:
            raise Conflict("This person is deactivated. Reactivate them first.", code="deactivated")
        return member

    async def _undo_auth_user(self, auth_id: UUID) -> None:
        try:
            await self.auth.delete_user(auth_id)
        except Exception:  # best effort: the original error is the one to report
            pass
