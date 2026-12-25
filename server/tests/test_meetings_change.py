"""Changing and cancelling a meeting: who may, what is refused, and that everyone invited is told. No database."""

from contextlib import asynccontextmanager
from datetime import date, time
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.mail import templates
from app.repositories.meetings import MeetingsRepository
from app.schemas.meetings import MeetingCancelIn, MeetingPatchIn
from app.services import delivery, notify
from app.services.meetings import MeetingsService

ORGANIZER = uuid4()
TODAY = date(2026, 2, 1)


class FakeConnection:
    @asynccontextmanager
    async def transaction(self):
        yield


class FakePool:
    @asynccontextmanager
    async def acquire(self):
        yield FakeConnection()


def meeting_row(**changes) -> dict:
    return {
        "id": "MTG-1", "title": "Field sync", "date": date(2026, 3, 1), "start_time": time(10, 0),
        "duration_minutes": 30, "organizer_id": ORGANIZER, "status": "scheduled", "meet_url": "https://meet.example/abc",
    } | changes  # fmt: skip


@pytest.fixture
def world(monkeypatch):
    state = {"row": meeting_row(), "updated": [], "cancelled": [], "told": []}

    async def lock(self, meeting_id):
        return state["row"]

    async def update(self, meeting_id, changes):
        state["updated"].append(changes)

    async def cancel(self, meeting_id, by, reason):
        state["cancelled"].append((by, reason))

    async def recipients(self, meeting_id, *, except_member=None):
        return [("rahim@t.test", "Rahim"), ("guest@t.test", None)]

    async def one(self, meeting_id):
        return SimpleNamespace(id=meeting_id)

    async def changed(db, meeting_id, recipients, changes):
        state["told"].append(("changed", recipients, changes))

    async def cancelled(db, meeting_id, recipients):
        state["told"].append(("cancelled", recipients))

    monkeypatch.setattr(MeetingsRepository, "lock", lock)
    monkeypatch.setattr(MeetingsRepository, "update", update)
    monkeypatch.setattr(MeetingsRepository, "cancel", cancel)
    monkeypatch.setattr(MeetingsRepository, "recipients", recipients)
    monkeypatch.setattr(MeetingsService, "_one", lambda self, meeting_id: one(self, meeting_id))
    monkeypatch.setattr(notify, "meeting_changed", changed)
    monkeypatch.setattr(notify, "meeting_cancelled", cancelled)
    state["service"] = MeetingsService(FakePool(), today=TODAY)
    return state


def manager(member_id=None):
    return SimpleNamespace(id=member_id or uuid4(), app_role="manager")


async def test_changing_the_time_tells_everyone_invited_what_is_different(world):
    await world["service"].update(manager(), "MTG-1", MeetingPatchIn(start_time=time(14, 0), duration_minutes=60))
    assert world["updated"] == [{"start_time": time(14, 0), "duration_minutes": 60}]
    kind, recipients, shown = world["told"][0]
    assert kind == "changed" and len(recipients) == 2
    assert ["Start", "10:00:00 → 14:00:00"] in shown and ["Length", "30 → 60"] in shown


async def test_saving_what_is_already_there_tells_nobody(world):
    await world["service"].update(manager(), "MTG-1", MeetingPatchIn(duration_minutes=30))
    assert world["told"] == []


async def test_a_meeting_cannot_be_moved_into_the_past_or_emptied(world):
    with pytest.raises(Invalid) as past:
        await world["service"].update(manager(), "MTG-1", MeetingPatchIn(date=date(2026, 1, 1)))
    assert past.value.code == "date_in_past"
    with pytest.raises(Invalid) as empty:
        await world["service"].update(manager(), "MTG-1", MeetingPatchIn())
    assert empty.value.code == "nothing_to_change"
    assert world["updated"] == []


async def test_cancelling_tells_everyone_and_a_cancelled_meeting_cannot_be_changed_again(world):
    boss = manager()
    await world["service"].cancel(boss, "MTG-1", MeetingCancelIn(reason="  The lake is flooded  "))
    assert world["cancelled"] == [(boss.id, "The lake is flooded")]
    assert world["told"][0][0] == "cancelled"
    world["row"] = meeting_row(status="cancelled")
    for action in (
        world["service"].cancel(boss, "MTG-1", MeetingCancelIn()),
        world["service"].update(boss, "MTG-1", MeetingPatchIn(title="New title")),
    ):
        with pytest.raises(Conflict) as again:
            await action
        assert again.value.code == "already_cancelled"


async def test_someone_who_did_not_set_it_up_and_is_not_a_manager_cannot_change_it(world):
    with pytest.raises(Forbidden):
        await world["service"].cancel(SimpleNamespace(id=uuid4(), app_role="coordinator"), "MTG-1", MeetingCancelIn())
    world["row"] = None
    with pytest.raises(NotFound):
        await world["service"].cancel(manager(), "MTG-404", MeetingCancelIn())


async def test_a_meeting_with_no_video_link_still_tells_everyone_when_it_changes_or_is_cancelled(world):
    # Google is optional: a meeting held in person has no link, and the people invited still need to hear it moved.
    world["row"] = meeting_row(meet_url=None)
    await world["service"].update(manager(), "MTG-1", MeetingPatchIn(duration_minutes=60))
    await world["service"].cancel(manager(), "MTG-1", MeetingCancelIn())
    assert [item[0] for item in world["told"]] == ["changed", "cancelled"]


# --- the emails --------------------------------------------------------------------------------------------------------


def test_the_cancelled_and_changed_emails_say_what_happened():
    gone = templates.meeting_cancelled(
        title="Field sync", day=date(2026, 3, 1), start=time(10, 0), minutes=30, recipient_name="Rahim",
        organizer_name="Nusrat", reason="Flooded <b>site</b>",
    )  # fmt: skip
    assert gone.subject == "Meeting cancelled: Field sync" and "Flooded" in gone.text and "<b>site</b>" not in gone.html
    moved = templates.meeting_changed(
        title="Field sync", day=date(2026, 3, 1), start=time(14, 0), minutes=30, recipient_name="",
        organizer_name="Nusrat", meet_url="https://meet.example/abc", changes=[("Start", "10:00 → 14:00")],
    )  # fmt: skip
    assert moved.subject == "Meeting changed: Field sync" and "Start: 10:00 → 14:00" in moved.text


class FakeRepo:
    def __init__(self, row):
        self.row = row

    async def meeting(self, meeting_id):
        return self.row | {"task_id": None, "organizer": "Nusrat", "start_time": time(10, 0)}


async def test_a_cancel_or_change_email_is_dropped_if_the_meeting_is_no_longer_in_that_state():
    settings = SimpleNamespace(app_url="https://app.test", smtp_user="m@t.test")
    base = {"id": "MTG-1", "title": "Sync", "date": date(2026, 3, 1), "duration_minutes": 30, "meet_url": "https://m"}

    async def write(kind, status, **payload):
        row = base | {"status": status}
        return await delivery._write(
            FakeRepo(row), settings, {"kind": kind, "meeting_id": "MTG-1", **payload}, "R", "r@t", None
        )

    assert await write("meeting_cancelled", "cancelled", reason="x") is not None
    assert await write("meeting_cancelled", "scheduled", reason="x") is None  # it was reinstated, or never cancelled
    assert await write("meeting_changed", "scheduled", changes=[["Start", "a → b"]]) is not None
    assert await write("meeting_changed", "cancelled", changes=[["Start", "a → b"]]) is None
