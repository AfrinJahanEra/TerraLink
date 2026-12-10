from datetime import date
from uuid import UUID


class NotificationsRepository:
    """The communication history, and the lookups the emails are written from. `db` is a Pool or a Connection."""

    def __init__(self, db):
        self.db = db

    async def log(
        self, *, status: str, kind: str, subject: str, recipient_name: str | None, recipient_email: str,
        reason: str | None = None, task_id=None, meeting_id=None, report_id=None, channel: str = "email",
    ) -> None:  # fmt: skip
        recipient = f"{recipient_name} · {recipient_email}" if recipient_name else recipient_email
        await self.db.execute(
            """insert into notification_logs
                 (channel, status, reason, task_id, meeting_id, report_id, recipients, subject, kind, recipient_email)
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)""",
            channel, status, reason, task_id, meeting_id, report_id, [recipient], subject, kind, recipient_email,
        )  # fmt: skip

    async def active_managers(self) -> list[UUID]:
        rows = await self.db.fetch(
            "select id from team_members where app_role = 'manager' and deactivated_at is null order by name"
        )
        return [row["id"] for row in rows]

    async def queued(self, kind: str, **match: str) -> bool:
        """Whether an email of this kind with these payload values is still waiting to go (so it isn't queued twice)."""
        args = [kind]
        where = ["type = 'send_email'", "status in ('queued', 'running')", "payload ->> 'kind' = $1"]
        for key, value in match.items():
            args += [key, value]
            where.append(f"payload ->> ${len(args) - 1} = ${len(args)}")
        return bool(await self.db.fetchval(f"select exists (select 1 from jobs where {' and '.join(where)})", *args))

    async def task(self, task_id: str):
        return await self.db.fetchrow(
            """select t.id, t.title, t.description, t.priority, t.due_date, t.status, t.assignee_id, t.assigned_by_id,
                      t.notify_email, t.notify_calendar, t.budget::float8 as budget, t.report_id, t.site_id,
                      s.name as site_name, s.location as site_location, b.name as assigned_by,
                      coalesce(ST_Y(r.location::geometry), ST_Y(s.center)) as lat,
                      coalesce(ST_X(r.location::geometry), ST_X(s.center)) as lon
               from v_tasks t
               join sites s on s.id = t.site_id
               left join team_members b on b.id = t.assigned_by_id
               left join community_reports r on r.id = t.report_id
               where t.id = $1""",
            task_id,
        )

    async def expense(self, expense_id: str):
        return await self.db.fetchrow(
            """select e.id, e.amount::float8 as amount, e.topup_amount::float8 as topup, e.description, e.task_id,
                      e.approval_status, e.review_note, e.created_by, s.name as site_name, m.name as reviewer
               from expenses e
               join sites s on s.id = e.site_id
               left join team_members m on m.id = e.reviewed_by
               where e.id = $1""",
            expense_id,
        )

    async def meeting(self, meeting_id: str):
        return await self.db.fetchrow(
            """select g.id, g.title, g.agenda, g.date, g.start_time, g.duration_minutes, g.meet_url, g.calendar_url,
                      g.task_id, g.status, t.title as task_title, s.name as site_name, s.location as site_location,
                      o.name as organizer
               from meetings g
               left join tasks t on t.id = g.task_id
               left join sites s on s.id = g.site_id
               left join team_members o on o.id = g.organizer_id
               where g.id = $1""",
            meeting_id,
        )

    async def site_name(self, site_id: str) -> str | None:
        return await self.db.fetchval("select name from sites where id = $1", site_id)

    async def failed_invites(self, meeting_id: str) -> list[tuple[str, str | None]]:
        """Guests whose latest invitation to this meeting failed, with their team name if they have one."""
        rows = await self.db.fetch(
            """select g.email, m.name
               from meeting_guests g
               left join team_members m on m.email = g.email and m.deactivated_at is null
               where g.meeting_id = $1 and (
                 select l.status from notification_logs l
                 where l.meeting_id = g.meeting_id and l.recipient_email = g.email and l.kind = 'meeting_invite'
                 order by l.at desc, l.id desc limit 1) = 'failed'
               order by g.email""",
            meeting_id,
        )
        return [(row["email"], row["name"]) for row in rows]

    async def due_for_reminder(self, today: date, until: date) -> list:
        """Open or started tasks due by `until`, with nobody reminded about them yet today (Dhaka)."""
        return await self.db.fetch(
            """select t.id, t.assignee_id from tasks t
               where t.status in ('open', 'in_progress') and t.assignee_id is not null and t.due_date <= $2
                 and not exists (select 1 from notification_logs l
                                 where l.task_id = t.id and l.kind = 'task_reminder'
                                   and (l.at at time zone 'Asia/Dhaka')::date = $1)
                 and not exists (select 1 from jobs j
                                 where j.type = 'send_email' and j.status in ('queued', 'running')
                                   and j.payload ->> 'kind' = 'task_reminder' and j.payload ->> 'task_id' = t.id)
               order by t.due_date, t.id""",
            today,
            until,
        )
