from uuid import UUID

from app.schemas.meetings import Attendee, MeetingOut

SELECT_MEETINGS = """
select m.id, m.title, m.agenda, m.date, m.start_time, m.duration_minutes, m.site_id, s.name as site_name, m.task_id,
       t.title as task_title, m.organizer_id, o.name as organizer, m.meet_url, m.calendar_url, m.status, m.created_at,
       m.cancel_reason, m.google_event_id,
       coalesce((select jsonb_agg(jsonb_build_object('id', a.member_id, 'name', am.name) order by am.name)
                 from meeting_attendees a join team_members am on am.id = a.member_id where a.meeting_id = m.id),
                '[]') as attendees,
       coalesce((select jsonb_agg(g.email order by g.email) from meeting_guests g where g.meeting_id = m.id),
                '[]') as guests
from meetings m
join team_members o on o.id = m.organizer_id
left join sites s on s.id = m.site_id
left join tasks t on t.id = m.task_id
"""


def to_meeting(row) -> MeetingOut:
    values = {k: v for k, v in row.items() if k not in ("attendees", "guests")}
    return MeetingOut(**values, attendees=[Attendee(**a) for a in row["attendees"]], guests=list(row["guests"]))


class MeetingsRepository:
    """Meetings, their attendees and guests. `db` is a Pool or, inside a transaction, a Connection."""

    def __init__(self, db):
        self.db = db

    async def all(self, attendee_id: UUID | None = None) -> list[MeetingOut]:
        where, args = ("where m.organizer_id = $1 or exists (select 1 from meeting_attendees x where x.meeting_id = m.id"
                       " and x.member_id = $1)", [attendee_id]) if attendee_id else ("", [])  # fmt: skip
        rows = await self.db.fetch(
            f"{SELECT_MEETINGS} {where} order by m.date desc, m.start_time desc, m.id desc", *args
        )
        return [to_meeting(row) for row in rows]

    async def get(self, meeting_id: str) -> MeetingOut | None:
        row = await self.db.fetchrow(f"{SELECT_MEETINGS} where m.id = $1", meeting_id)
        return to_meeting(row) if row else None

    async def lock(self, meeting_id: str):
        return await self.db.fetchrow("select * from meetings where id = $1 for update", meeting_id)

    async def update(self, meeting_id: str, changes: dict) -> None:
        sets, args = [], [meeting_id]
        for column in ("title", "agenda", "date", "start_time", "duration_minutes"):
            if column in changes:
                args.append(changes[column])
                sets.append(f'"{column}" = ${len(args)}')
        if sets:
            await self.db.execute(f"update meetings set {', '.join(sets)} where id = $1", *args)

    async def cancel(self, meeting_id: str, by: UUID, reason: str | None) -> None:
        await self.db.execute(
            """update meetings set status = 'cancelled', cancelled_at = now(), cancelled_by = $2, cancel_reason = $3
               where id = $1""",
            meeting_id, by, reason,
        )  # fmt: skip

    async def recipients(self, meeting_id: str, *, except_member: UUID | None = None) -> list[tuple[str, str | None]]:
        """Everyone invited: team members who attend, and guests by email. The person acting is left out."""
        rows = await self.db.fetch(
            """select m.email, m.name from meeting_attendees a join team_members m on m.id = a.member_id
               where a.meeting_id = $1 and m.deactivated_at is null and ($2::uuid is null or m.id <> $2)
               union
               select g.email, null from meeting_guests g where g.meeting_id = $1
                 and not exists (select 1 from team_members t where t.email = g.email)""",
            meeting_id, except_member,
        )  # fmt: skip
        return [(row["email"], row["name"]) for row in rows]

    async def by_google_event(self, event_id: str) -> str | None:
        return await self.db.fetchval("select id from meetings where google_event_id = $1", event_id)

    async def task_site(self, task_id: str) -> str | None:
        return await self.db.fetchval("select site_id from tasks where id = $1", task_id)

    async def site_exists(self, site_id: str) -> bool:
        return bool(await self.db.fetchval("select 1 from sites where id = $1", site_id))

    async def members_by_email(self, emails: list[str]) -> list[UUID]:
        rows = await self.db.fetch(
            "select id from team_members where email = any($1) and deactivated_at is null", emails
        )
        return [row["id"] for row in rows]

    async def names_by_email(self, emails: list[str]) -> dict[str, str]:
        rows = await self.db.fetch(
            "select email, name from team_members where email = any($1) and deactivated_at is null", emails
        )
        return {row["email"]: row["name"] for row in rows}

    async def insert(self, v: dict) -> str:
        return await self.db.fetchval(
            """insert into meetings (title, agenda, date, start_time, duration_minutes, site_id, task_id, organizer_id,
                                     meet_url, calendar_url, google_event_id)
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11) returning id""",
            v["title"], v["agenda"], v["date"], v["start_time"], v["duration_minutes"], v["site_id"], v["task_id"],
            v["organizer_id"], v["meet_url"], v["calendar_url"], v["google_event_id"],
        )  # fmt: skip

    async def add_attendees(self, meeting_id: str, member_ids: list[UUID]) -> None:
        for member_id in member_ids:
            await self.db.execute(
                "insert into meeting_attendees (meeting_id, member_id) values ($1, $2) on conflict do nothing",
                meeting_id, member_id,
            )  # fmt: skip

    async def add_guests(self, meeting_id: str, emails: list[str]) -> None:
        for email in emails:
            await self.db.execute(
                "insert into meeting_guests (meeting_id, email) values ($1, $2) on conflict do nothing",
                meeting_id,
                email,
            )
