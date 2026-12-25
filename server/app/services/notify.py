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


def _managers_to_tell(task, managers: list) -> list:
    """The person who assigned the task, or every manager if they are no longer around."""
    return [task["assigned_by_id"]] if task["assigned_by_id"] in managers else managers


async def task_blocked(db, task_id: str, reason: str, by_name: str) -> None:
    """The coordinator says they cannot go on: tell whoever assigned the task, with the reason."""
    repo = NotificationsRepository(db)
    task = await repo.task(task_id)
    if not task or not task["notify_email"]:
        return
    for member_id in _managers_to_tell(task, await repo.active_managers()):
        await enqueue(db, "task_blocked", member_id=member_id, task_id=task_id, reason=reason, by=by_name)


async def task_cancelled(db, task_id: str, reason: str, by_name: str) -> None:
    """A manager cancelled the task: tell the person who was doing it, so they stop and drop the calendar reminder."""
    task = await NotificationsRepository(db).task(task_id)
    if task and task["assignee_id"] and task["notify_email"]:
        await enqueue(db, "task_cancelled", member_id=task["assignee_id"], task_id=task_id, reason=reason, by=by_name)


async def task_unassigned(db, task_id: str, old_assignee_id: UUID, by_name: str) -> None:
    """The task went to someone else: tell the person it was taken from (the new person gets the assignment)."""
    task = await NotificationsRepository(db).task(task_id)
    if task and task["notify_email"] and old_assignee_id != task["assignee_id"]:
        await enqueue(db, "task_unassigned", member_id=old_assignee_id, task_id=task_id, by=by_name)


async def task_changed(db, task_id: str, changes: list[list[str]], by_name: str) -> None:
    """The deadline, priority, budget or wording changed: tell the person doing it, with what changed."""
    task = await NotificationsRepository(db).task(task_id)
    if changes and task and task["assignee_id"] and task["notify_email"]:
        await enqueue(db, "task_changed", member_id=task["assignee_id"], task_id=task_id, changes=changes, by=by_name)


async def task_returned(db, task_id: str, note: str, reviewer: str) -> None:
    task = await NotificationsRepository(db).task(task_id)
    if task and task["assignee_id"] and task["notify_email"]:
        await enqueue(db, "task_returned", member_id=task["assignee_id"], task_id=task_id, note=note, reviewer=reviewer)


async def task_reminder(db, task_id: str, member_id: UUID, *, respect_preference: bool = False) -> bool:
    """Returns False when the same reminder is already waiting to be sent. The daily job passes respect_preference, so a
    task whose email setting is off gets none; a manager who presses "Send reminder" has asked for it, so it is sent."""
    if respect_preference:
        task = await NotificationsRepository(db).task(task_id)
        if not task or not task["notify_email"]:
            return False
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
    return await _to_each_guest(db, "meeting_invite", meeting_id, recipients)


async def meeting_reminders(db, meeting_id: str, recipients: list[tuple[str, str | None]]) -> int:
    """On the meeting day: one reminder per (email, name), unless one is already waiting to go."""
    return await _to_each_guest(db, "meeting_reminder", meeting_id, recipients)


async def meeting_changed(
    db, meeting_id: str, recipients: list[tuple[str, str | None]], changes: list[list[str]]
) -> int:
    """The meeting moved or changed: tell everyone invited what is different. One email per person."""
    return await _to_each_guest(db, "meeting_changed", meeting_id, recipients, changes=changes)


async def meeting_cancelled(db, meeting_id: str, recipients: list[tuple[str, str | None]]) -> int:
    """The meeting will not happen: tell everyone invited."""
    return await _to_each_guest(db, "meeting_cancelled", meeting_id, recipients)


async def _to_each_guest(db, kind: str, meeting_id: str, recipients: list[tuple[str, str | None]], **extra) -> int:
    repo = NotificationsRepository(db)
    queued = 0
    for email, name in recipients:
        if await repo.queued(kind, meeting_id=meeting_id, to_email=email):
            continue
        await enqueue(db, kind, email=email, name=name, meeting_id=meeting_id, **extra)
        queued += 1
    return queued


async def report_update(db, report_id: str, outcome: str, note: str | None = None) -> int:
    """Tell the resident (and anyone who joined the report) what happened to it: `verified`, `rejected` or `resolved`.
    People with no email are reached through the status page. Someone whose email for this outcome is already waiting
    to go is left alone."""
    repo = NotificationsRepository(db)
    queued = 0
    for email, name in await repo.report_contacts(report_id):
        if await repo.queued("report_update", report_id=report_id, to_email=email, outcome=outcome):
            continue
        await enqueue(
            db, "report_update", email=email, name=name, report_id=report_id, outcome=outcome, note=note or ""
        )
        queued += 1
    return queued


# --- volunteers (docs/VOLUNTEERS.md) -------------------------------------------------------------------------------


async def volunteer_requested(db, member_id: UUID) -> None:
    """A volunteer sent their form: tell every admin who can sign in."""
    from app.repositories.volunteers import VolunteersRepository

    for admin_id in await VolunteersRepository(db).active_admins():
        await enqueue(db, "volunteer_request", member_id=admin_id, volunteer_id=str(member_id))


async def volunteer_decided(db, member_id: UUID) -> None:
    """The admin approved or turned down the request: tell the volunteer, with the admin's note."""
    await enqueue(db, "volunteer_decided", member_id=member_id, volunteer_id=str(member_id))


async def volunteer_assigned(db, assignment_id: int) -> None:
    from app.repositories.volunteers import VolunteersRepository

    row = await VolunteersRepository(db).assignment(assignment_id)
    if row:
        await enqueue(db, "volunteer_assigned", member_id=row["volunteer_id"], assignment_id=assignment_id)


async def certificate_issued(db, certificate_id: int) -> None:
    from app.repositories.volunteers import VolunteersRepository

    row = await VolunteersRepository(db).certificate(certificate_id)
    if row:
        await enqueue(db, "certificate_issued", member_id=row["volunteer_id"], certificate_id=certificate_id)
