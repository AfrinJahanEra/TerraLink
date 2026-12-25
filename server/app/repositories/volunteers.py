"""Volunteers: the form, their sites, requests, assignments and certificates. SQL lives here and nowhere else.

`db` is an asyncpg Pool or, inside a transaction, a Connection."""

import json
from uuid import UUID

PROFILE = """select m.id, m.name, m.email, m.deactivated_at is not null as deactivated, m.can_sign_in,
                    p.phone, p.district, p.area, p.has_experience, p.experience, p.status, p.requested_at,
                    p.reviewed_at, p.review_note,
                    (select count(*) from volunteer_assignments a
                     where a.volunteer_id = m.id and a.contributed) as tasks_contributed
             from team_members m join volunteer_profiles p on p.member_id = m.id"""

ASSIGNMENT = """select a.id, a.volunteer_id, v.name as volunteer_name, a.site_id, s.name as site_name, a.task_id,
                       t.title as task_title, b.name as assigned_by, a.note, a.status, a.contributed, a.created_at,
                       a.responded_at, a.completed_at, a.starts_at, a.meeting_place
                from volunteer_assignments a
                join team_members v on v.id = a.volunteer_id
                join team_members b on b.id = a.assigned_by
                join sites s on s.id = a.site_id
                left join tasks t on t.id = a.task_id"""

CERTIFICATE = """select c.id, c.volunteer_id, v.name as volunteer_name, c.kind, c.tasks_count, c.title, c.status, c.code,
                        c.issued_at, c.created_at, s.name as site_name, t.title as task_title, c.revoked_at,
                        c.revoke_reason
                 from certificates c
                 join team_members v on v.id = c.volunteer_id
                 left join volunteer_assignments a on a.id = c.assignment_id
                 left join sites s on s.id = a.site_id
                 left join tasks t on t.id = a.task_id"""


class VolunteersRepository:
    def __init__(self, db):
        self.db = db

    # --- the form ---------------------------------------------------------------------------------------------

    async def create_profile(self, member_id: UUID) -> None:
        await self.db.execute("insert into volunteer_profiles (member_id) values ($1)", member_id)

    async def profile(self, member_id: UUID, *, lock: bool = False) -> dict | None:
        suffix = " for update of p" if lock else ""
        row = await self.db.fetchrow(f"{PROFILE} where m.id = $1{suffix}", member_id)
        return dict(row) if row else None

    async def update_profile(self, member_id: UUID, changes: dict) -> None:
        if not changes:
            return
        names = list(changes)
        sets = ", ".join(f"{name} = ${i}" for i, name in enumerate(names, start=2))
        await self.db.execute(
            f"update volunteer_profiles set {sets}, updated_at = now() where member_id = $1",
            member_id, *[changes[name] for name in names],
        )  # fmt: skip

    async def sites_of(self, member_id: UUID) -> list[dict]:
        rows = await self.db.fetch(
            """select vs.site_id, s.name as site_name, vs.kind, vs.note
               from volunteer_sites vs join sites s on s.id = vs.site_id
               where vs.member_id = $1 order by s.name""",
            member_id,
        )
        return [dict(row) for row in rows]

    async def known_sites(self, site_ids: list[str]) -> set[str]:
        rows = await self.db.fetch("select id from sites where id = any($1)", site_ids)
        return {row["id"] for row in rows}

    async def replace_sites(self, member_id: UUID, choices: list[dict]) -> None:
        await self.db.execute("delete from volunteer_sites where member_id = $1", member_id)
        for choice in choices:
            await self.db.execute(
                "insert into volunteer_sites (member_id, site_id, kind, note) values ($1, $2, $3, $4)",
                member_id, choice["site_id"], choice["kind"], choice["note"],
            )  # fmt: skip
        await self.db.execute("update volunteer_profiles set updated_at = now() where member_id = $1", member_id)

    # --- asking and the admin's answer ------------------------------------------------------------------------

    async def add_request(self, member_id: UUID, snapshot: dict) -> int:
        request_id = await self.db.fetchval(
            "insert into volunteer_requests (member_id, snapshot) values ($1, $2::jsonb) returning id",
            member_id, json.dumps(snapshot, default=str),
        )  # fmt: skip
        await self.db.execute(
            """update volunteer_profiles set status = 'pending', requested_at = now(), review_note = null,
                                             updated_at = now() where member_id = $1""",
            member_id,
        )
        return request_id

    async def requests_of(self, member_id: UUID) -> list[dict]:
        rows = await self.db.fetch(
            """select id, submitted_at, decision, decided_at, note, snapshot
               from volunteer_requests where member_id = $1 order by submitted_at desc, id desc""",
            member_id,
        )
        out = []
        for row in rows:
            item = dict(row)
            item["snapshot"] = json.loads(item["snapshot"]) if isinstance(item["snapshot"], str) else item["snapshot"]
            out.append(item)
        return out

    async def decide(self, member_id: UUID, *, status: str, decision: str | None, by: UUID, note: str | None) -> None:
        await self.db.execute(
            """update volunteer_profiles set status = $2, reviewed_by = $3, reviewed_at = now(), review_note = $4,
                                             updated_at = now() where member_id = $1""",
            member_id, status, by, note,
        )  # fmt: skip
        if decision:
            await self.db.execute(
                """update volunteer_requests set decision = $2, decided_by = $3, decided_at = now(), note = $4
                   where member_id = $1 and decision = 'pending'""",
                member_id, decision, by, note,
            )  # fmt: skip

    async def everyone(self, status: str | None) -> list[dict]:
        rows = await self.db.fetch(
            """select m.id, m.name, m.email, p.district, p.area, p.status, p.requested_at,
                       (select count(*) from volunteer_sites vs where vs.member_id = m.id) as site_count,
                       (select count(*) from volunteer_assignments a
                        where a.volunteer_id = m.id and a.contributed) as tasks_contributed
                from team_members m join volunteer_profiles p on p.member_id = m.id
                where ($1::text is null or p.status = $1)
                order by (p.status = 'pending') desc, p.requested_at desc nulls last, lower(m.name)""",
            status,
        )
        return [dict(row) for row in rows]

    async def pending_count(self) -> int:
        return await self.db.fetchval("select count(*) from volunteer_profiles where status = 'pending'")

    # --- choosing a volunteer for a lake ----------------------------------------------------------------------

    async def available_at(self, site_id: str) -> list[dict]:
        rows = await self.db.fetch(
            """select m.id, m.name, m.email, p.phone, p.district, p.area, p.has_experience, p.experience,
                      vs.kind, vs.note,
                      (select count(*) from volunteer_assignments a
                       where a.volunteer_id = m.id and a.contributed) as tasks_contributed,
                      (select count(*) from volunteer_assignments a
                       where a.volunteer_id = m.id and a.status in ('offered', 'accepted')) as open_assignments
               from volunteer_sites vs
               join team_members m on m.id = vs.member_id
               join volunteer_profiles p on p.member_id = m.id
               where vs.site_id = $1 and p.status = 'approved' and m.deactivated_at is null and m.can_sign_in
               order by (vs.kind = 'available') desc, lower(m.name)""",
            site_id,
        )
        return [dict(row) for row in rows]

    async def site_choice(self, member_id: UUID, site_id: str) -> str | None:
        return await self.db.fetchval(
            "select kind from volunteer_sites where member_id = $1 and site_id = $2", member_id, site_id
        )

    async def task_site(self, task_id: str) -> tuple[str, str] | None:
        row = await self.db.fetchrow("select site_id, status from tasks where id = $1", task_id)
        return (row["site_id"], row["status"]) if row else None

    # --- assignments ------------------------------------------------------------------------------------------

    async def add_assignment(
        self, *, volunteer_id, site_id, task_id, by, note, starts_at=None, meeting_place=None
    ) -> int:
        return await self.db.fetchval(
            """insert into volunteer_assignments (volunteer_id, site_id, task_id, assigned_by, note, starts_at, meeting_place)
               values ($1, $2, $3, $4, $5, $6, $7) returning id""",
            volunteer_id, site_id, task_id, by, note, starts_at, meeting_place,
        )  # fmt: skip

    async def assignment(self, assignment_id: int, *, lock: bool = False) -> dict | None:
        suffix = " for update of a" if lock else ""
        row = await self.db.fetchrow(f"{ASSIGNMENT} where a.id = $1{suffix}", assignment_id)
        return dict(row) if row else None

    async def assignments(self, *, volunteer_id: UUID | None = None, site_id: str | None = None) -> list[dict]:
        rows = await self.db.fetch(
            f"""{ASSIGNMENT} where ($1::uuid is null or a.volunteer_id = $1) and ($2::text is null or a.site_id = $2)
                order by a.created_at desc, a.id desc""",
            volunteer_id, site_id,
        )  # fmt: skip
        return [dict(row) for row in rows]

    async def respond(self, assignment_id: int, status: str) -> None:
        await self.db.execute(
            "update volunteer_assignments set status = $2, responded_at = now() where id = $1", assignment_id, status
        )

    async def complete(self, assignment_id: int, *, contributed: bool, by: UUID) -> None:
        await self.db.execute(
            """update volunteer_assignments set status = 'completed', contributed = $2, completed_at = now(),
                                                completed_by = $3 where id = $1""",
            assignment_id, contributed, by,
        )  # fmt: skip

    async def cancel(self, assignment_id: int) -> None:
        await self.db.execute("update volunteer_assignments set status = 'cancelled' where id = $1", assignment_id)

    async def contributed_count(self, volunteer_id: UUID) -> int:
        return await self.db.fetchval(
            "select count(*) from volunteer_assignments where volunteer_id = $1 and contributed", volunteer_id
        )

    # --- certificates -----------------------------------------------------------------------------------------

    async def add_certificate(self, *, volunteer_id, kind, assignment_id, tasks_count, title) -> int | None:
        """None when this certificate already exists (the unique indexes make a second one impossible)."""
        return await self.db.fetchval(
            """insert into certificates (volunteer_id, kind, assignment_id, tasks_count, title)
               values ($1, $2, $3, $4, $5) on conflict do nothing returning id""",
            volunteer_id, kind, assignment_id, tasks_count, title,
        )  # fmt: skip

    async def certificate(self, certificate_id: int, *, lock: bool = False) -> dict | None:
        suffix = " for update of c" if lock else ""
        row = await self.db.fetchrow(f"{CERTIFICATE} where c.id = $1{suffix}", certificate_id)
        return dict(row) if row else None

    async def certificates(self, *, volunteer_id: UUID | None = None, status: str | None = None) -> list[dict]:
        rows = await self.db.fetch(
            f"""{CERTIFICATE} where ($1::uuid is null or c.volunteer_id = $1) and ($2::text is null or c.status = $2)
                order by c.created_at desc, c.id desc""",
            volunteer_id, status,
        )  # fmt: skip
        return [dict(row) for row in rows]

    async def issue_certificate(self, certificate_id: int, *, code: str, by: UUID) -> bool:
        """False when the code is already used by another certificate (the caller tries another)."""
        updated = await self.db.fetchval(
            """update certificates set status = 'issued', code = $2, issued_by = $3, issued_at = now()
               where id = $1 and status = 'pending'
               and not exists (select 1 from certificates o where o.code = $2) returning id""",
            certificate_id, code, by,
        )  # fmt: skip
        return updated is not None

    async def verified(self, code: str) -> dict | None:
        row = await self.db.fetchrow(
            f"{CERTIFICATE} where c.code = $1 and c.status in ('issued', 'revoked')", code.strip().upper()
        )
        return dict(row) if row else None

    async def revoke_certificate(self, certificate_id: int, by: UUID, reason: str) -> bool:
        """Withdraws an issued certificate. False when it was not issued (nothing to withdraw)."""
        updated = await self.db.fetchval(
            """update certificates set status = 'revoked', revoked_at = now(), revoked_by = $2, revoke_reason = $3
               where id = $1 and status = 'issued' returning id""",
            certificate_id, by, reason,
        )  # fmt: skip
        return updated is not None

    async def erase_volunteer(self, member_id: UUID) -> None:
        """Removes what identifies a volunteer. Their certificates and assignments stay (they are a record of work
        done), but with the name gone, and they can no longer sign in or be offered anything."""
        await self.db.execute(
            "update volunteer_assignments set status = 'cancelled' where volunteer_id = $1 and status in ('offered', 'accepted')",
            member_id,
        )
        await self.db.execute("delete from volunteer_sites where member_id = $1", member_id)
        await self.db.execute("delete from volunteer_requests where member_id = $1", member_id)
        await self.db.execute("delete from volunteer_profiles where member_id = $1", member_id)
        await self.db.execute(
            """update team_members
               set name = 'Former volunteer', initials = 'FV', email = 'deleted-' || id::text || '@deleted.invalid',
                   can_sign_in = false, auth_user_id = null, deactivated_at = coalesce(deactivated_at, now())
               where id = $1""",
            member_id,
        )

    async def active_admins(self) -> list[UUID]:
        rows = await self.db.fetch(
            "select id from team_members where app_role = 'admin' and can_sign_in and deactivated_at is null order by name"
        )
        return [row["id"] for row in rows]
