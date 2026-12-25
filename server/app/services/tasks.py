"""Field tasks: create and assign, work them, submit proof, review (BACKEND_PLAN.md §2a).

The rules are the ones AppProvider.jsx applies in the browser, now enforced here for everyone: only the assignee starts or
submits work, the person who submitted cannot review it, a return needs a reason, and proof needs its own new photos."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, date, datetime
from uuid import UUID

import asyncpg

from app.core.clock import today_in_dhaka
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.core.money import taka
from app.core.permissions import can
from app.repositories.expenses import ExpensesRepository
from app.repositories.satellite_waste import SatelliteWasteRepository
from app.repositories.tasks import TasksRepository
from app.repositories.team import TeamRepository
from app.schemas.tasks import (
    BudgetIn,
    CommentIn,
    PlanIn,
    ReviewIn,
    StatusIn,
    SubmissionIn,
    TaskDraft,
    TaskIn,
    TaskOut,
)
from app.schemas.team import Member
from app.services import notify
from app.services import workflow as w
from app.services.photo_match import same_picture

DEFAULT_TOP_UP_REASON = "Budget added by the project manager"
LABELS = {
    "in_progress": "Work started",
    "blocked": "Marked blocked",
    "cancelled": "Task cancelled",
    "open": "Task reopened",
}


def with_reason(text: str, reason: str | None) -> str:
    return f"{text}: {reason}" if reason else text


def plan_changes(task, changes: dict) -> list[list[str]]:
    """What a plan edit changes, as [label, "before → after"] rows for the email to the assignee."""
    shown = {"due_date": "Deadline", "priority": "Priority", "estimated_cost": "Budget", "title": "Title"}
    rows = []
    for key, label in shown.items():
        if key not in changes:
            continue
        before, after = task[key], changes[key]
        if key == "estimated_cost":
            before, after = f"{float(before or 0):,.0f}", f"{float(after):,.0f}"
        if str(before) != str(after):
            rows.append([label, f"{before} → {after}"])
    return rows


class TasksService:
    def __init__(self, pool: asyncpg.Pool, today: date | None = None, storage=None):
        self.pool = pool
        self.today = today
        # Where photos are kept. Without it (the unit tests) a finished-work photo is not compared with the report's.
        self.storage = storage

    def _today(self) -> date:
        return self.today or today_in_dhaka()

    # --- reading -----------------------------------------------------------------------------------------------------

    async def list(self, member: Member) -> list[TaskOut]:
        """The manager sees every task; a coordinator sees their own."""
        own = member.id if member.app_role == "coordinator" else None
        return await TasksRepository(self.pool).all(own)

    async def get(self, member: Member, task_id: str) -> TaskOut:
        task = await TasksRepository(self.pool).get(task_id)
        # A coordinator asking for someone else's task is told it does not exist, not that it is forbidden.
        if task is None or (member.app_role == "coordinator" and task.assignee_id != member.id):
            raise NotFound("No such task.")
        return task

    # --- creating ----------------------------------------------------------------------------------------------------

    async def create(self, by: Member, data: TaskIn) -> TaskOut:
        async with self.pool.acquire() as connection, connection.transaction():
            task_id = await self.create_in(connection, by, data)
        return await self.get(by, task_id)

    async def create_from_report(self, by: Member, report_id: str, draft: TaskDraft) -> TaskOut:
        async with self.pool.acquire() as connection, connection.transaction():
            task_id = await self.create_in(connection, by, await self.from_report(connection, report_id, draft))
        return await self.get(by, task_id)

    async def from_report(self, connection, report_id: str, draft: TaskDraft) -> TaskIn:
        """The full task for a report: its lake comes from the report unless the pin was outside every lake."""
        report = await TasksRepository(connection).report(report_id)
        if report is None:
            raise NotFound("No such report.")
        site_id = report["site_id"] or draft.site_id
        if not site_id:
            raise Invalid("This report is not at a known lake. Choose the water body for the task.", code="site_needed")
        values = draft.model_dump() | {"site_id": site_id, "report_id": report_id, "origin": "report"}
        return TaskIn(**values)

    async def create_in(self, connection, by: Member, data: TaskIn, *, report_must_be_reviewed: bool = True) -> str:
        """Creates the task on the caller's connection, so a report review can create it in the same transaction."""
        repo = TasksRepository(connection)
        title = w.need_text(data.title, 3, "Give the task a title.", code="title_needed")
        if data.estimated_cost < 0:
            raise Invalid("The estimate cannot be negative.", code="estimate_negative")
        if data.due_date < self._today():
            raise Invalid("The deadline can't be in the past.", code="date_in_past")
        if not await repo.site_exists(data.site_id):
            raise NotFound("No such water body.")
        await self._require_eligible(connection, data.assignee_id)

        origin = data.origin or (
            "report" if data.report_id else ("satellite_waste" if data.satellite_detection_id else "manual")
        )
        if (origin == "report") != bool(data.report_id):
            raise Invalid("A task from a report names the report, and only then.", code="origin_mismatch")
        if (origin == "satellite_waste") != bool(data.satellite_detection_id):
            raise Invalid(
                "A task from a satellite finding names the finding, and only then.",
                code="origin_mismatch",
            )
        if data.report_id:
            report = await repo.report(data.report_id)
            if report is None:
                raise NotFound("No such report.")
            if report_must_be_reviewed and report["status"] not in ("under_review", "verified"):
                raise Conflict(
                    "Review the report first: only a report under review or verified can have a task.",
                    code="report_not_reviewed",
                )
            if report["site_id"] and report["site_id"] != data.site_id:
                raise Invalid("This report is at a different water body.", code="site_mismatch")
        if data.satellite_detection_id:
            finding = await SatelliteWasteRepository(connection).lock(data.satellite_detection_id)
            if finding is None:
                raise NotFound("No such satellite finding.")
            if finding["status"] == "dismissed":
                raise Conflict("Cannot create a task from a dismissed satellite finding.", code="finding_dismissed")
            if finding["task_id"]:
                raise Conflict(
                    f"This satellite finding already has task {finding['task_id']}.", code="finding_has_task"
                )
            if finding["site_id"] != data.site_id:
                raise Invalid("This satellite finding is at a different water body.", code="site_mismatch")

        task_id = await repo.insert(
            title=title,
            description=(data.description or "").strip() or None,
            site_id=data.site_id,
            report_id=data.report_id,
            satellite_detection_id=data.satellite_detection_id,
            origin=origin,
            assignee_id=data.assignee_id,
            assigned_by=by.id,
            due_date=data.due_date,
            priority=data.priority,
            estimated_cost=data.estimated_cost,
            notify_email=data.notify_email,
            notify_calendar=data.notify_calendar,
        )
        if data.satellite_detection_id:
            await SatelliteWasteRepository(connection).link_task(data.satellite_detection_id, task_id, by.id)
        source = {
            "report": f"Task created from report {data.report_id}",
            "site_review": "Task created from the water body review",
            "satellite_waste": "Task created from a satellite waste finding",
            "manual": "Task created",
        }[origin]
        await repo.add_activity(task_id, "created", by.id, source)
        await notify.task_assigned(connection, task_id)
        return task_id

    # --- changing the plan -------------------------------------------------------------------------------------------

    async def update_plan(self, by: Member, task_id: str, data: PlanIn) -> TaskOut:
        changes = {key: getattr(data, key) for key in data.model_fields_set if getattr(data, key) is not None}
        if not changes:
            raise Invalid("Nothing to change.", code="nothing_to_change")
        async with self.pool.acquire() as connection, connection.transaction():
            repo = TasksRepository(connection)
            task = await self._lock(repo, task_id)
            if task["status"] in w.TASK_CLOSED:
                raise Conflict(f"This task is {task['status']}, so its plan can't be changed.", code="task_closed")
            if "title" in changes:
                changes["title"] = w.need_text(changes["title"], 3, "Give the task a title.", code="title_needed")
            if changes.get("estimated_cost", 0) < 0:
                raise Invalid("The estimate cannot be negative.", code="estimate_negative")
            reassigned = "assignee_id" in changes and changes["assignee_id"] != task["assignee_id"]
            told = [] if reassigned else plan_changes(task, changes)
            if reassigned:
                new = await self._require_eligible(connection, changes["assignee_id"])
                old = await TeamRepository(connection).by_id(task["assignee_id"]) if task["assignee_id"] else None
                text = f"Reassigned from {old.name} to {new.name}" if old else f"Assigned to {new.name}"
            else:
                changes.pop("assignee_id", None)
                text = "Plan updated: " + ", ".join(sorted(key.replace("_", " ") for key in changes))
            await repo.update_plan(task_id, changes, by.id if reassigned else None)
            await repo.add_activity(task_id, "reassigned" if reassigned else "plan_updated", by.id, text)
            if reassigned:
                await notify.task_assigned(connection, task_id)
                if task["assignee_id"]:  # the person it was taken from is told too
                    await notify.task_unassigned(connection, task_id, task["assignee_id"], by.name)
            elif told:
                await notify.task_changed(connection, task_id, told, by.name)
        return await self.get(by, task_id)

    # --- working the task --------------------------------------------------------------------------------------------

    async def set_status(self, member: Member, task_id: str, data: StatusIn) -> TaskOut:
        async with self.pool.acquire() as connection, connection.transaction():
            repo = TasksRepository(connection)
            task = await self._lock(repo, task_id)
            self._visible_or_forbidden(member, task, "You cannot change the status of this task.")
            actor = w.task_move_actor(task["status"], data.status)
            if actor == w.ASSIGNEE:
                self._require_assignee(member, task, "You cannot change the status of this task.")
            elif not can(member.app_role, "tasks.cancel"):
                raise Forbidden("You cannot change the status of this task.")
            reason = (data.reason or "").strip()
            if data.status in ("blocked", "cancelled"):
                reason = w.need_reason(
                    reason, "the task is " + ("blocked" if data.status == "blocked" else "cancelled")
                )
            await repo.set_status(
                task_id,
                data.status,
                blocked_reason=reason if data.status == "blocked" else None,
                cancel_reason=reason if data.status == "cancelled" else None,
            )
            label = (
                "Work resumed" if data.status == "in_progress" and task["status"] == "blocked" else LABELS[data.status]
            )
            await repo.add_activity(task_id, "status", member.id, with_reason(label, reason or None))
            if data.status == "blocked":
                await notify.task_blocked(connection, task_id, reason, member.name)
            elif data.status == "cancelled":
                await notify.task_cancelled(connection, task_id, reason, member.name)
                # Money requests still waiting on a task that will not happen are closed, and their owners told.
                closed = await ExpensesRepository(connection).reject_pending_for_task(
                    task_id, member.id, "The task was cancelled, so this request was closed."
                )
                for expense_id in closed:
                    await notify.expense_decided(connection, expense_id, member.id)
                if closed:
                    await repo.add_activity(
                        task_id, "expense", member.id, f"{len(closed)} waiting money request(s) closed with the task"
                    )
        return await self.get(member, task_id)

    async def submit(self, member: Member, task_id: str, data: SubmissionIn) -> TaskOut:
        """The assigned coordinator hands in photos and a summary. It does not close the task: the manager decides."""
        async with self.pool.acquire() as connection, connection.transaction():
            repo = TasksRepository(connection)
            task = await self._lock(repo, task_id)
            self._visible_or_forbidden(
                member, task, "Only the person assigned to this task can submit its completion evidence."
            )
            self._require_assignee(
                member, task, "Only the person assigned to this task can submit its completion evidence."
            )
            if task["status"] != "in_progress":
                raise Conflict("Start the task before submitting completion evidence.", code="not_in_progress")
            summary = w.need_text(
                data.summary, w.MIN_SUMMARY, "Describe what was done (at least 10 characters).", code="summary_short"
            )
            w.not_in_future(data.completed_on, self._today(), "completion date")
            ids = list(dict.fromkeys(data.photo_ids))
            if await repo.completion_photos(ids, member.id) != len(ids):
                raise Invalid("One of the photos was not found. Upload it again.", code="photo_missing")
            await self._refuse_the_before_photo(repo, task, ids)
            fields = {
                "summary": summary,
                "completed_on": data.completed_on,
                "follow_up": (data.follow_up or "").strip() or None,
                "expenses_status": data.expenses_status,
                "location": data.location,
            }
            await repo.add_submission(task_id, await repo.next_round(task_id), member.id, fields, ids)
            await repo.set_status(task_id, "awaiting_verification")
            plural = "" if len(ids) == 1 else "s"
            await repo.add_activity(
                task_id, "submitted", member.id, f"Completion evidence submitted ({len(ids)} photo{plural})"
            )
            await notify.task_completed(connection, task_id)
        return await self.get(member, task_id)

    async def _refuse_the_before_photo(self, repo: TasksRepository, task, photo_ids: Sequence[UUID]) -> None:
        """Proof of finished work must show the finished work. A photo that is the report's own photo again (the "before")
        proves nothing, so it is refused, and the coordinator is asked for a new one from the same spot."""
        if self.storage is None or not task["report_id"]:
            return
        before = await repo.report_photos(task["report_id"])
        if not before:
            return
        sent = await repo.stored_photos(photo_ids)
        pictures = [await self.storage.get(row["bucket"], row["path"]) for row in before]
        pictures = [data for data in pictures if data]
        for row in sent:
            data = await self.storage.get(row["bucket"], row["path"])
            if not data:
                continue
            for picture in pictures:
                if await asyncio.to_thread(same_picture, data, picture):
                    raise Invalid(
                        "One of these photos is the photo from the report, so it does not show the finished work. "
                        "Take a new photo from the same spot after the cleanup.",
                        code="same_as_before",
                    )

    async def review(self, by: Member, task_id: str, data: ReviewIn) -> TaskOut:
        """The manager closes the task with an outcome, or sends it back with a reason. Never their own work."""
        async with self.pool.acquire() as connection, connection.transaction():
            repo = TasksRepository(connection)
            task = await self._lock(repo, task_id)
            if task["status"] != "awaiting_verification":
                raise Conflict("This task has no completion evidence waiting for review.", code="nothing_to_review")
            latest = await repo.latest_submission(task_id)
            if latest["submitted_by"] == by.id:
                raise Forbidden("You cannot review work you submitted yourself.", code="own_work")
            now = datetime.now(UTC)
            if data.decision == "approved":
                if data.outcome not in w.OUTCOMES:
                    raise Invalid(
                        "Choose an outcome: resolved, partly resolved or not resolved.", code="outcome_needed"
                    )
                note = (data.note or "").strip()
                await repo.decide_submission(latest["id"], "approved", note or None, by.id)
                await repo.complete(
                    task_id, {"outcome": data.outcome, "note": note, "by": by.name, "at": now.isoformat()}
                )
                text = f"Completion approved, outcome: {data.outcome.replace('_', ' ')}" + (f". {note}" if note else "")
                await repo.add_activity(task_id, "approved", by.id, text)
                if data.outcome == "resolved" and task["report_id"]:
                    await notify.report_update(connection, task["report_id"], "resolved")
            else:
                note = w.need_reason(data.note, "the work is sent back")
                await repo.decide_submission(latest["id"], "returned", note, by.id)
                await repo.send_back(task_id, {"note": note, "by": by.name, "at": now.isoformat()})
                await repo.add_activity(task_id, "returned", by.id, f"Returned for more work: {note}")
                await notify.task_returned(connection, task_id, note, by.name)
        return await self.get(by, task_id)

    async def comment(self, member: Member, task_id: str, data: CommentIn) -> TaskOut:
        async with self.pool.acquire() as connection, connection.transaction():
            repo = TasksRepository(connection)
            task = await self._lock(repo, task_id)
            if member.app_role == "coordinator" and task["assignee_id"] != member.id:
                raise Forbidden("You can only comment on your own tasks.")
            body = w.need_text(data.body, 1, "Write a comment.", code="comment_empty")
            await repo.add_comment(task_id, member.id, body)
        return await self.get(member, task_id)

    async def add_budget(self, by: Member, task_id: str, data: BudgetIn) -> TaskOut:
        """The manager gives a task more money directly: no approval and no receipt."""
        if not data.amount > 0:
            raise Invalid("Enter an amount above zero.", code="amount_needed")
        async with self.pool.acquire() as connection, connection.transaction():
            repo = TasksRepository(connection)
            task = await self._lock(repo, task_id)
            if task["status"] in w.TASK_CLOSED:
                raise Conflict(f"This task is {task['status']}, so no budget can be added.", code="task_closed")
            reason = (data.reason or "").strip()
            await repo.add_top_up(task_id, data.amount, reason or DEFAULT_TOP_UP_REASON)
            await repo.add_activity(
                task_id, "budget", by.id, with_reason(f"Budget increased by {taka(data.amount)}", reason or None)
            )
        return await self.get(by, task_id)

    # --- helpers -----------------------------------------------------------------------------------------------------

    async def remind(self, by: Member, task_id: str) -> dict:
        """The manager's "send a reminder": queued for the assignee of a task that is still open."""
        async with self.pool.acquire() as connection, connection.transaction():
            repo = TasksRepository(connection)
            task = await self._lock(repo, task_id)
            if task["status"] in w.TASK_CLOSED:
                raise Conflict(
                    f"This task is {task['status']}, so there is nothing to remind about.", code="task_closed"
                )
            if not task["assignee_id"] or task["due_date"] is None:
                raise Conflict("This task needs an assignee and a deadline before a reminder.", code="nobody_to_remind")
            assignee = await TeamRepository(connection).by_id(task["assignee_id"])
            queued = await notify.task_reminder(connection, task_id, task["assignee_id"])
        return {"queued": queued, "recipient": assignee.name, "email": assignee.email}

    async def _lock(self, repo: TasksRepository, task_id: str):
        task = await repo.lock(task_id)
        if task is None:
            raise NotFound("No such task.")
        return task

    @staticmethod
    def _visible_or_forbidden(member: Member, task, message: str) -> None:
        if member.app_role == "coordinator" and task["assignee_id"] != member.id:
            raise Forbidden(message)

    @staticmethod
    def _require_assignee(member: Member, task, message: str) -> None:
        if not can(member.app_role, "tasks.progress") or task["assignee_id"] != member.id:
            raise Forbidden(message)

    async def _require_eligible(self, connection, member_id: UUID) -> Member:
        """Only a field coordinator who can sign in can be given work: only the assignee can move a task."""
        person = await TeamRepository(connection).by_id(member_id)
        if person is None or person.app_role != "coordinator" or not person.can_sign_in or person.deactivated:
            raise Invalid(
                "Tasks can only be given to a field coordinator who can sign in. Ask the admin to turn sign-in on.",
                code="assignee_not_eligible",
            )
        if person.invite_pending:
            raise Invalid(
                f"{person.name} has not opened their invitation yet, so they cannot see the task. "
                "Give it to them once they have signed in for the first time.",
                code="invite_pending",
            )
        return person
