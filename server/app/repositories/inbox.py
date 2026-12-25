from datetime import datetime
from uuid import UUID

from app.schemas.inbox import CommunicationOut

CHANNEL = {"email": "Email", "calendar": "Calendar", "meet": "Meet", "discord": "Discord", "whatsapp": "WhatsApp"}
STATUS = {"sent": "Sent", "failed": "Failed"}


class InboxRepository:
    """The bell's last-opened time, lake attention times and the communication history."""

    def __init__(self, db):
        self.db = db

    async def last_opened(self, member_id: UUID) -> datetime | None:
        return await self.db.fetchval("select last_opened_at from user_inbox_state where member_id = $1", member_id)

    async def mark_opened(self, member_id: UUID) -> datetime:
        return await self.db.fetchval(
            """insert into user_inbox_state (member_id, last_opened_at) values ($1, now())
               on conflict (member_id) do update set last_opened_at = now() returning last_opened_at""",
            member_id,
        )

    async def lake_attention_since(self) -> dict[str, datetime]:
        """When each lake last changed in a way that can ask for a decision: its latest comparison, else its creation."""
        rows = await self.db.fetch(
            """select s.id, coalesce((select max(c.saved_at) from comparisons c where c.site_id = s.id), s.created_at) as since
               from sites s"""
        )
        return {row["id"]: row["since"] for row in rows}

    async def communications(
        self, *, task_id=None, meeting_id=None, report_id=None, member_id: UUID | None = None, limit: int = 500
    ) -> list[CommunicationOut]:
        """Newest first. With member_id, only entries about that person's own tasks or the meetings they attend."""
        where, args = [], []
        for clause, value in (
            ("l.task_id = ${n}", task_id),
            ("l.meeting_id = ${n}", meeting_id),
            ("l.report_id = ${n}", report_id),
        ):
            if value is not None:
                args.append(value)
                where.append(clause.replace("${n}", f"${len(args)}"))
        if member_id is not None:
            args.append(member_id)
            n = len(args)
            where.append(
                f"""(exists (select 1 from tasks t where t.id = l.task_id and t.assignee_id = ${n})
                     or exists (select 1 from meeting_attendees a where a.meeting_id = l.meeting_id and a.member_id = ${n}))"""
            )
        args.append(limit)
        sql = (
            "select l.id, l.at, l.channel, l.status, l.recipients, l.subject, l.reason, l.task_id, l.meeting_id, l.report_id "
            "from notification_logs l"
            + (" where " + " and ".join(where) if where else "")
            + f" order by l.at desc, l.id desc limit ${len(args)}"
        )
        return [
            CommunicationOut(
                id=row["id"],
                at=row["at"],
                # .get(): a channel or status added by a later migration must not turn the whole history into a 500.
                channel=CHANNEL.get(row["channel"], str(row["channel"]).capitalize()),
                status=STATUS.get(row["status"], str(row["status"]).capitalize()),
                recipient=", ".join(row["recipients"]),
                message=row["subject"] or "",
                detail=row["reason"] or "",
                task_id=row["task_id"],
                meeting_id=row["meeting_id"],
                report_id=row["report_id"],
            )
            for row in await self.db.fetch(sql, *args)
        ]
