from uuid import UUID

from app.schemas.tasks import Activity, Comment, Submission, TaskOut, TopUp

SELECT_TASKS = """
select t.id, t.title, t.description, t.site_id, s.name as site_name, t.report_id, t.satellite_detection_id,
       t.origin, t.assignee_id,
       a.name as assignee, a.initials as assignee_initials, ab.name as assigned_by, t.assigned_at, t.due_date, t.priority,
       t.status, t.overdue, t.estimated_cost::float8 as estimated_cost, t.extra_budget::float8 as extra_budget,
       t.budget::float8 as budget, t.actual_cost::float8 as actual_cost, t.pending_cost::float8 as pending_cost,
       t.remaining_budget::float8 as remaining_budget, t.blocked_reason, t.cancel_reason, t.notify_email,
       t.notify_calendar, t.resolution, t.last_return, t.completed_at, t.created_at,
       coalesce((select jsonb_agg(jsonb_build_object('id', c.id, 'author', cm.name, 'body', c.body, 'at', c.at)
                                  order by c.at, c.id)
                 from task_comments c join team_members cm on cm.id = c.author_id where c.task_id = t.id), '[]') as comments,
       coalesce((select jsonb_agg(jsonb_build_object('id', x.id, 'kind', x.kind, 'action', x.detail ->> 'text',
                                                     'actor', xm.name, 'at', x.at) order by x.at desc, x.id desc)
                 from task_activity x left join team_members xm on xm.id = x.by_member_id
                 where x.task_id = t.id), '[]') as activity,
       coalesce((select jsonb_agg(jsonb_build_object(
                   'round', sb.round, 'summary', sb.summary, 'completed_on', sb.completed_on, 'follow_up', sb.follow_up,
                   'expenses_status', sb.expenses_status, 'location', sb.location, 'ai_precheck', sb.ai_precheck,
                   'submitted_by', sm.name, 'submitted_by_id', sb.submitted_by, 'submitted_at', sb.submitted_at,
                   'decision', sb.decision, 'review_note', sb.review_note, 'reviewed_by', rm.name,
                   'reviewed_at', sb.reviewed_at,
                   'photo_ids', coalesce((select jsonb_agg(p.media_id order by p.position)
                                          from task_submission_media p where p.submission_id = sb.id), '[]'))
                 order by sb.round)
                 from task_submissions sb join team_members sm on sm.id = sb.submitted_by
                 left join team_members rm on rm.id = sb.reviewed_by where sb.task_id = t.id), '[]') as submissions,
       coalesce((select jsonb_agg(jsonb_build_object('amount', u.amount, 'reason', u.reason, 'expense_id', u.expense_id,
                                                     'at', u.at) order by u.at, u.id)
                 from task_budget_topups u where u.task_id = t.id), '[]') as top_ups
from v_tasks t
join sites s on s.id = t.site_id
left join team_members a on a.id = t.assignee_id
left join team_members ab on ab.id = t.assigned_by_id
"""

# Open work by deadline (late first, then priority); finished work newest first (orderTasks in domain/tasks.js).
ORDER = """
order by (t.status in ('completed', 'cancelled')),
         case when t.status in ('completed', 'cancelled') then null else coalesce(t.due_date, date '9999-12-31') end,
         case t.priority when 'Urgent' then 0 when 'High' then 1 when 'Medium' then 2 else 3 end,
         case when t.status in ('completed', 'cancelled')
              then coalesce((t.resolution ->> 'at')::timestamptz, t.due_date::timestamptz) end desc,
         t.id
"""

PLAN_COLUMNS = (
    "title",
    "description",
    "assignee_id",
    "due_date",
    "priority",
    "estimated_cost",
    "notify_email",
    "notify_calendar",
)


def to_task(row) -> TaskOut:
    values = {k: v for k, v in row.items() if k not in ("comments", "activity", "submissions", "top_ups")}
    return TaskOut(
        **values,
        comments=[Comment(**c) for c in row["comments"]],
        activity=[Activity(**a) for a in row["activity"]],
        submissions=[Submission(**s) for s in row["submissions"]],
        top_ups=[TopUp(**u) for u in row["top_ups"]],
    )


class TasksRepository:
    """Reads and writes tasks and their trail. `db` is a Pool or, inside a transaction, a Connection."""

    def __init__(self, db):
        self.db = db

    async def all(self, assignee_id: UUID | None = None) -> list[TaskOut]:
        where, args = ("where t.assignee_id = $1", [assignee_id]) if assignee_id else ("", [])
        return [to_task(row) for row in await self.db.fetch(f"{SELECT_TASKS} {where} {ORDER}", *args)]

    async def get(self, task_id: str) -> TaskOut | None:
        row = await self.db.fetchrow(f"{SELECT_TASKS} where t.id = $1", task_id)
        return to_task(row) if row else None

    async def lock(self, task_id: str):
        """The task's own columns, locked, so two people cannot move it at the same moment."""
        return await self.db.fetchrow("select * from tasks where id = $1 for update", task_id)

    async def site_exists(self, site_id: str) -> bool:
        return bool(await self.db.fetchval("select 1 from sites where id = $1", site_id))

    async def report(self, report_id: str):
        return await self.db.fetchrow("select id, status, site_id from community_reports where id = $1", report_id)

    async def insert(self, **v) -> str:
        return await self.db.fetchval(
            """insert into tasks (title, description, site_id, report_id, satellite_detection_id, origin, assignee_id,
                                  assigned_by_id, assigned_at, due_date, priority, estimated_cost, notify_email,
                                  notify_calendar, created_by)
               values ($1, $2, $3, $4, $5, $6, $7, $8, now(), $9, $10, $11, $12, $13, $8) returning id""",
            v["title"], v["description"], v["site_id"], v["report_id"], v.get("satellite_detection_id"), v["origin"],
            v["assignee_id"], v["assigned_by"], v["due_date"], v["priority"], v["estimated_cost"], v["notify_email"],
            v["notify_calendar"],
        )  # fmt: skip

    async def update_plan(self, task_id: str, changes: dict, reassigned_by: UUID | None) -> None:
        sets, args = [], [task_id]
        for column in PLAN_COLUMNS:
            if column in changes:
                args.append(changes[column])
                sets.append(f"{column} = ${len(args)}")
        if reassigned_by:
            args.append(reassigned_by)
            sets.append(f"assigned_by_id = ${len(args)}, assigned_at = now()")
        if sets:
            await self.db.execute(f"update tasks set {', '.join(sets)} where id = $1", *args)

    async def set_status(self, task_id: str, status: str, *, blocked_reason=None, cancel_reason=None) -> None:
        await self.db.execute(
            "update tasks set status = $2, blocked_reason = $3, cancel_reason = $4 where id = $1",
            task_id, status, blocked_reason, cancel_reason,
        )  # fmt: skip

    async def add_activity(self, task_id: str, kind: str, by: UUID | None, text: str) -> None:
        await self.db.execute(
            "insert into task_activity (task_id, kind, by_member_id, detail) values ($1, $2, $3, $4)",
            task_id, kind, by, {"text": text},
        )  # fmt: skip

    async def add_comment(self, task_id: str, author: UUID, body: str) -> None:
        await self.db.execute(
            "insert into task_comments (task_id, author_id, body) values ($1, $2, $3)", task_id, author, body
        )

    async def completion_photos(self, media_ids: list[UUID], member_id: UUID) -> int:
        """How many of the given ids are this person's unattached completion photos."""
        return await self.db.fetchval(
            """select count(*) from media where id = any($1) and kind = 'completion' and attached_at is null
               and uploaded_by = $2""",
            media_ids, member_id,
        )  # fmt: skip

    async def report_photos(self, report_id: str) -> list:
        """Where the photos of the report behind a task are stored (the pictures the work is meant to change)."""
        return await self.db.fetch(
            """select id, bucket, path from media
               where linked_table = 'community_reports' and linked_id = $1 and kind = 'report'""",
            report_id,
        )

    async def stored_photos(self, media_ids: list[UUID]) -> list:
        return await self.db.fetch("select id, bucket, path from media where id = any($1)", media_ids)

    async def next_round(self, task_id: str) -> int:
        return await self.db.fetchval(
            "select coalesce(max(round), 0) + 1 from task_submissions where task_id = $1", task_id
        )

    async def add_submission(self, task_id: str, round_no: int, by: UUID, v: dict, media_ids: list[UUID]) -> int:
        submission_id = await self.db.fetchval(
            """insert into task_submissions (task_id, round, summary, completed_on, follow_up, expenses_status, location,
                                             submitted_by)
               values ($1, $2, $3, $4, $5, $6, $7, $8) returning id""",
            task_id, round_no, v["summary"], v["completed_on"], v["follow_up"], v["expenses_status"], v["location"], by,
        )  # fmt: skip
        for position, media_id in enumerate(media_ids, start=1):
            await self.db.execute(
                "insert into task_submission_media (submission_id, media_id, position) values ($1, $2, $3)",
                submission_id, media_id, position,
            )  # fmt: skip
        await self.db.execute(
            """update media set linked_table = 'task_submissions', linked_id = $2, attached_at = now() where id = any($1)""",
            media_ids, str(submission_id),
        )  # fmt: skip
        return submission_id

    async def latest_submission(self, task_id: str):
        return await self.db.fetchrow(
            "select id, submitted_by, decision from task_submissions where task_id = $1 order by round desc limit 1",
            task_id,
        )

    async def decide_submission(self, submission_id: int, decision: str, note: str | None, by: UUID) -> None:
        await self.db.execute(
            "update task_submissions set decision = $2, review_note = $3, reviewed_by = $4, reviewed_at = now() where id = $1",
            submission_id, decision, note, by,
        )  # fmt: skip

    async def complete(self, task_id: str, resolution: dict) -> None:
        await self.db.execute(
            "update tasks set status = 'completed', resolution = $2, completed_at = now(), blocked_reason = null where id = $1",
            task_id, resolution,
        )  # fmt: skip

    async def send_back(self, task_id: str, last_return: dict) -> None:
        await self.db.execute(
            "update tasks set status = 'in_progress', last_return = $2 where id = $1", task_id, last_return
        )

    async def add_top_up(self, task_id: str, amount: float, reason: str | None, expense_id: str | None = None) -> None:
        await self.db.execute(
            "insert into task_budget_topups (task_id, expense_id, amount, reason) values ($1, $2, $3, $4)",
            task_id, expense_id, amount, reason,
        )  # fmt: skip
