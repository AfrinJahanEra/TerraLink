"""Queueing the emails a change causes (BACKEND_PLAN.md §3, "side effects run on the server").

Each function takes the connection of the transaction that makes the change, so the email is queued if and only if the
change is saved: a rolled-back change sends nothing, and a saved one cannot lose its email. The worker sends them
(services/delivery.py). One job is one email to one person."""

from uuid import UUID

from app.repositories.jobs import JobsRepository
from app.repositories.notifications import NotificationsRepository

JOB = "send_email"


async def enqueue(
    db, kind: str, *, member_id: UUID | None = None, email: str | None = None, name: str | None = None, **context
):
    recipient = {"to_member_id": str(member_id)} if member_id else {"to_email": email, "to_name": name}
    await JobsRepository(db).enqueue(JOB, {"kind": kind, **recipient, **context})


async def task_assigned(db, task_id: str) -> None:
    """A new task, or a task handed to someone else: the assignment, with the deadline as a calendar invitation."""
    task = await NotificationsRepository(db).task(task_id)
    if task and task["assignee_id"] and task["notify_email"]:
        await enqueue(db, "task_assigned", member_id=task["assignee_id"], task_id=task_id)


async def task_completed(db, task_id: str) -> None:
    """Proof was handed in: tell the person who assigned the task, or every manager if they are no longer around."""
    repo = NotificationsRepository(db)
    task = await repo.task(task_id)
    if not task or not task["notify_email"]:
        return
    managers = await repo.active_managers()
    for member_id in [task["assigned_by_id"]] if task["assigned_by_id"] in managers else managers:
        await enqueue(db, "task_completed", member_id=member_id, task_id=task_id)


async def task_returned(db, task_id: str, note: str, reviewer: str) -> None:
    task = await NotificationsRepository(db).task(task_id)
    if task and task["assignee_id"] and task["notify_email"]:
        await enqueue(db, "task_returned", member_id=task["assignee_id"], task_id=task_id, note=note, reviewer=reviewer)


async def task_reminder(db, task_id: str, member_id: UUID) -> bool:
    """Returns False when the same reminder is already waiting to be sent."""
    if await NotificationsRepository(db).queued("task_reminder", task_id=task_id):
        return False
    await enqueue(db, "task_reminder", member_id=member_id, task_id=task_id)
    return True


async def overspend(db, site_id: str, before, after) -> None:
    """Warn every active manager the first time spending crosses the plan. `before` and `after` are the lake's
    (planned, actual) either side of the change, read with its budget row locked, so two changes at once warn once.
    A lake with no planned budget has nothing to cross."""
    was_over = before["actual"] > before["planned"] > 0
    is_over = after["actual"] > after["planned"] > 0
    if was_over or not is_over:
        return
    for member_id in await NotificationsRepository(db).active_managers():
        await enqueue(
            db, "over_budget", member_id=member_id, site_id=site_id, planned=after["planned"], actual=after["actual"]
        )


async def expense_decided(db, expense_id: str, reviewer_id: UUID) -> None:
    """A money request was approved or rejected: tell whoever asked (unless they decided it themselves)."""
    expense = await NotificationsRepository(db).expense(expense_id)
    if expense and expense["created_by"] and expense["created_by"] != reviewer_id:
        await enqueue(db, "expense_decided", member_id=expense["created_by"], expense_id=expense_id)


async def meeting_invites(db, meeting_id: str, recipients: list[tuple[str, str | None]]) -> int:
    """One link email per (email, name). People whose invitation is already waiting to go are left alone."""
    repo = NotificationsRepository(db)
    queued = 0
    for email, name in recipients:
        if await repo.queued("meeting_invite", meeting_id=meeting_id, to_email=email):
            continue
        await enqueue(db, "meeting_invite", email=email, name=name, meeting_id=meeting_id)
        queued += 1
    return queued
