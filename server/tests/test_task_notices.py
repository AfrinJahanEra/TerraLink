"""Task notices: who is told when a task is blocked, cancelled, taken away or changed, and when such an email is dropped
because the task moved on before the worker reached it. No database or mail server: the repositories are stand-ins."""

from datetime import date
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.mail import templates as t
from app.repositories.jobs import JobsRepository
from app.repositories.notifications import NotificationsRepository
from app.services import delivery, notify
from app.services.tasks import plan_changes

ASSIGNEE, OLD, MANAGER = uuid4(), uuid4(), uuid4()
SETTINGS = SimpleNamespace(app_url="https://app.test", smtp_user="mail@terralink.test")


def task_row(**changes) -> dict:
    return {
        "id": "TL-7",
        "title": "Clear the inlet",
        "site_name": "Dhanmondi Lake",
        "status": "in_progress",
        "assignee_id": ASSIGNEE,
        "assigned_by_id": MANAGER,
        "notify_email": True,
    } | changes


class FakeRepo:
    def __init__(self, row):
        self.row = row

    async def task(self, task_id):
        return self.row


async def write(kind: str, row: dict, *, member_id: UUID = ASSIGNEE, **payload):
    return await delivery._write(
        FakeRepo(row), SETTINGS, {"kind": kind, "task_id": "TL-7", **payload}, "Rahim", "rahim@t.test", member_id
    )


# --- the emails -------------------------------------------------------------------------------------------------------


def test_the_blocked_email_tells_the_manager_who_is_stuck_and_why():
    mail = t.task_blocked(
        task_id="TL-7", title="Clear the inlet", site_name="Dhanmondi Lake", assignee_name="Rahim",
        manager_name="Nusrat", reason="The gate is locked <b>again</b>", task_url="https://app.test/tasks?task=TL-7",
    )  # fmt: skip
    assert mail.subject == "Task blocked: TL-7 · Clear the inlet"
    assert "The gate is locked" in mail.text and "Rahim" in mail.text
    assert "<b>again</b>" not in mail.html  # the reason is typed by a person, so it is escaped


def test_the_changed_email_lists_each_change():
    mail = t.task_changed(
        task_id="TL-7", title="Clear the inlet", site_name="Dhanmondi Lake", assignee_name="Rahim", changed_by="Nusrat",
        changes=[("Deadline", "2026-03-01 → 2026-03-08"), ("Budget", "1,000 → 1,500")], task_url="https://app.test",
    )  # fmt: skip
    assert "Deadline: 2026-03-01 → 2026-03-08" in mail.text and "Budget: 1,000 → 1,500" in mail.text


# --- when each one is written or dropped ------------------------------------------------------------------------------


async def test_a_blocked_notice_is_dropped_if_the_task_was_resumed_before_it_was_sent():
    stuck = await write("task_blocked", task_row(status="blocked"), member_id=MANAGER, by="Rahim", reason="Gate locked")
    assert stuck is not None and stuck[0].subject.startswith("Task blocked")
    assert (
        await write("task_blocked", task_row(status="in_progress"), member_id=MANAGER, by="Rahim", reason="x") is None
    )


async def test_a_cancelled_notice_needs_the_task_to_be_cancelled():
    sent = await write("task_cancelled", task_row(status="cancelled"), by="Nusrat", reason="Done by the city")
    assert sent is not None and "cancelled" in sent[0].subject
    assert await write("task_cancelled", task_row(status="open"), by="Nusrat", reason="x") is None


async def test_the_taken_off_notice_goes_only_to_someone_who_no_longer_has_the_task():
    # The task now belongs to ASSIGNEE; OLD is the person it was taken from.
    sent = await write("task_unassigned", task_row(), member_id=OLD, by="Nusrat")
    assert sent is not None and "reassigned" in sent[0].subject
    # It was handed back to them before the email went out: nothing to say.
    assert await write("task_unassigned", task_row(assignee_id=OLD), member_id=OLD, by="Nusrat") is None
    # Or the task closed in the meantime.
    assert await write("task_unassigned", task_row(status="completed"), member_id=OLD, by="Nusrat") is None


async def test_a_changed_notice_goes_to_the_current_assignee_of_an_open_task_only():
    changes = [["Deadline", "a → b"]]
    assert await write("task_changed", task_row(), by="Nusrat", changes=changes) is not None
    assert await write("task_changed", task_row(), member_id=OLD, by="Nusrat", changes=changes) is None
    assert await write("task_changed", task_row(status="cancelled"), by="Nusrat", changes=changes) is None


# --- who gets queued ---------------------------------------------------------------------------------------------------


@pytest.fixture
def queue(monkeypatch):
    queued = []

    async def enqueue(self, job_type, payload=None, *, run_after=None):
        queued.append(payload)

    async def active_managers(self):
        return [MANAGER]

    async def not_waiting(self, kind, **match):
        return False

    monkeypatch.setattr(JobsRepository, "enqueue", enqueue)
    monkeypatch.setattr(NotificationsRepository, "active_managers", active_managers)
    monkeypatch.setattr(NotificationsRepository, "queued", not_waiting)
    return queued


def with_task(monkeypatch, row):
    async def task(self, task_id):
        return row

    monkeypatch.setattr(NotificationsRepository, "task", task)


async def test_blocked_tells_the_manager_who_assigned_the_task(queue, monkeypatch):
    with_task(monkeypatch, task_row())
    await notify.task_blocked(object(), "TL-7", "Gate locked", "Rahim")
    assert [(q["kind"], q["to_member_id"], q["reason"]) for q in queue] == [
        ("task_blocked", str(MANAGER), "Gate locked")
    ]


async def test_blocked_tells_every_manager_when_the_assigner_has_left(queue, monkeypatch):
    with_task(monkeypatch, task_row(assigned_by_id=uuid4()))
    await notify.task_blocked(object(), "TL-7", "Gate locked", "Rahim")
    assert [q["to_member_id"] for q in queue] == [str(MANAGER)]


async def test_cancelled_and_changed_go_to_the_assignee_and_unassigned_to_the_old_one(queue, monkeypatch):
    with_task(monkeypatch, task_row())
    await notify.task_cancelled(object(), "TL-7", "No longer needed", "Nusrat")
    await notify.task_unassigned(object(), "TL-7", OLD, "Nusrat")
    await notify.task_changed(object(), "TL-7", [["Deadline", "a → b"]], "Nusrat")
    await notify.task_changed(object(), "TL-7", [], "Nusrat")  # nothing actually changed: no email
    assert [(q["kind"], q["to_member_id"]) for q in queue] == [
        ("task_cancelled", str(ASSIGNEE)),
        ("task_unassigned", str(OLD)),
        ("task_changed", str(ASSIGNEE)),
    ]


async def test_nothing_is_sent_when_the_task_has_email_turned_off(queue, monkeypatch):
    with_task(monkeypatch, task_row(notify_email=False))
    await notify.task_blocked(object(), "TL-7", "x", "Rahim")
    await notify.task_cancelled(object(), "TL-7", "x", "Nusrat")
    await notify.task_unassigned(object(), "TL-7", OLD, "Nusrat")
    await notify.task_changed(object(), "TL-7", [["Deadline", "a → b"]], "Nusrat")
    assert queue == []


async def test_the_daily_reminder_respects_the_email_setting_but_a_manager_pressing_send_does_not(queue, monkeypatch):
    with_task(monkeypatch, task_row(notify_email=False))
    assert await notify.task_reminder(object(), "TL-7", ASSIGNEE, respect_preference=True) is False
    assert queue == []
    assert await notify.task_reminder(object(), "TL-7", ASSIGNEE) is True  # the manager asked for this one
    assert [q["kind"] for q in queue] == ["task_reminder"]


# --- what changed in a plan edit --------------------------------------------------------------------------------------


def test_a_plan_edit_lists_only_what_really_changed():
    task = {"due_date": date(2026, 3, 1), "priority": "Medium", "estimated_cost": 1000, "title": "Clear the inlet"}
    changes = {"due_date": date(2026, 3, 8), "priority": "Medium", "estimated_cost": 1500.0, "title": "Clear the inlet"}
    assert plan_changes(task, changes) == [
        ["Deadline", "2026-03-01 → 2026-03-08"],
        ["Budget", "1,000 → 1,500"],
    ]
    assert plan_changes(task, {"description": "new words"}) == []
