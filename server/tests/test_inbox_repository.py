"""The communication history must show every channel the server writes, including ones a later migration adds."""

from datetime import UTC, datetime

from app.repositories.inbox import InboxRepository


class FakeDb:
    def __init__(self, rows):
        self.rows = rows
        self.sql = ""

    async def fetch(self, sql, *args):
        self.sql = sql
        return self.rows


def row(channel: str, status: str = "sent", **extra) -> dict:
    base = {
        "id": 1,
        "at": datetime(2026, 2, 1, tzinfo=UTC),
        "channel": channel,
        "status": status,
        "recipients": ["+8801700000000"],
        "subject": "Your report was checked",
        "reason": None,
        "task_id": None,
        "meeting_id": None,
        "report_id": "R-1",
    }
    return base | extra


async def test_a_whatsapp_row_is_listed_instead_of_breaking_the_history():
    # services/whatsapp.py writes channel='whatsapp' with no task or meeting. The manager's /workspace and
    # /communications read the newest rows with no filter, so one such row used to raise KeyError and answer 500.
    logs = await InboxRepository(FakeDb([row("whatsapp"), row("email")])).communications()
    assert [log.channel for log in logs] == ["WhatsApp", "Email"]
    assert logs[0].report_id == "R-1"


async def test_an_unknown_channel_or_status_is_shown_as_written_not_a_crash():
    logs = await InboxRepository(FakeDb([row("sms", status="queued")])).communications()
    assert (logs[0].channel, logs[0].status) == ("Sms", "Queued")
