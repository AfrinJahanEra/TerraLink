"""n8n as TerraLink's scheduler and WhatsApp sender (n8n/README.md), through the real database, API and worker. Only the
mail server and the n8n webhook are fakes."""

import json
from datetime import datetime, time, timedelta

import asyncpg
import httpx
import pytest

from app.core.clock import DHAKA
from app.db import scheduler_login
from app.integrations.n8n import N8nWhatsApp
from app.services.delivery import queue_weekly_digest, remind_meetings
from app.worker import pool_handlers, run_one
from tests.db import test_notifications
from tests.db.conftest import URL
from tests.db.test_notifications import TODAY

PASSWORD = "scheduler-password-for-tests-0123"
SECRET = "n8n-webhook-secret-for-tests-0123456789"
HOOK = "https://n8n.test/webhook/terralink-whatsapp"
EARLY_TODAY = datetime.combine(TODAY, time(0, 1), tzinfo=DHAKA)
team = test_notifications.team  # the same people, site and fake mail server


async def test_n8n_login_can_start_only_the_listed_jobs_and_read_nothing(team):
    owner = team.api.db
    await scheduler_login.set_password(URL, PASSWORD)
    n8n = await asyncpg.connect(URL, user="terralink_scheduler", password=PASSWORD)
    try:
        first = await n8n.fetchval("select scheduler.start_job('remind_due_tasks')")
        assert await n8n.fetchval("select scheduler.start_job('remind_due_tasks')") == first  # twice starts it once
        for job in ("remind_meetings", "weekly_digest", "purge_unattached_media", "monthly_monitoring"):
            assert await n8n.fetchval("select scheduler.start_job($1)", job)
        with pytest.raises(asyncpg.InvalidParameterValueError):
            await n8n.fetchval("select scheduler.start_job('send_email')")  # could mail anyone: never
        for statement in (
            "select * from jobs",
            "insert into jobs (type) values ('send_email')",
            "select * from team_members",
            "select * from community_reports",
        ):
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await n8n.execute(statement)
        started = await owner.fetch("select type, status from jobs where type <> 'send_email' order by id")
        assert [row["type"] for row in started] == [
            "remind_due_tasks", "remind_meetings", "weekly_digest", "purge_unattached_media", "monthly_monitoring",
        ]  # fmt: skip
    finally:
        await n8n.close()
        await owner.execute("alter role terralink_scheduler nologin password null")
        await owner.execute("delete from jobs")


async def test_the_morning_job_reminds_everyone_invited_to_todays_meetings_once(team):
    guests = [team.coord_email, "partner@t.test"]
    for day, title in ((TODAY, "Field sync"), (TODAY + timedelta(days=1), "Tomorrow's sync")):
        made = await team.call(
            team.manager, "POST", "/meetings",
            title=title, date=day.isoformat(), start_time="23:30:00", duration_minutes=30, guests=guests,
            meet_url="https://meet.google.com/abc-defg-hij",
        )  # fmt: skip
        assert made.status_code == 201, made.text
    await team.deliver()  # the invitations
    team.mailer.sent.clear()

    pool = team.api.app.state.pool
    assert await remind_meetings(pool, now=EARLY_TODAY) == {"queued": 3}  # the organiser and both guests
    await team.deliver()
    reminders = {mail.to_email: mail for mail in team.mailer.sent}
    assert set(reminders) == {team.manager_email.lower(), team.coord_email, "partner@t.test"}
    reminder = reminders[team.coord_email]
    assert reminder.subject == "Today at 11:30 pm: Field sync"
    assert "https://meet.google.com/abc-defg-hij" in reminder.text and "Tomorrow" not in reminder.text
    assert await remind_meetings(pool, now=EARLY_TODAY) == {"queued": 0}  # once a day
    history = await team.history(team.manager)
    to_partner = [row["message"] for row in history if row["recipient"].endswith("partner@t.test")]
    assert len(to_partner) == 3  # the two invitations and one reminder
    assert to_partner.count("Today at 11:30 pm: Field sync") == 1


async def test_a_meeting_that_has_started_or_was_cancelled_gets_no_reminder(team):
    made = await team.call(
        team.manager, "POST", "/meetings",
        title="Cancelled sync", date=TODAY.isoformat(), start_time="23:30:00", duration_minutes=30,
        guests=[team.coord_email], meet_url="https://meet.google.com/abc-defg-hij",
    )  # fmt: skip
    await team.api.db.execute("update meetings set status = 'cancelled' where id = $1", made.json()["id"])
    pool = team.api.app.state.pool
    assert await remind_meetings(pool, now=EARLY_TODAY) == {"queued": 0}
    await team.api.db.execute("update meetings set status = 'scheduled' where id = $1", made.json()["id"])
    late = datetime.combine(TODAY, time(23, 45), tzinfo=DHAKA)
    assert await remind_meetings(pool, now=late) == {"queued": 0}  # it has started


async def test_each_manager_gets_one_weekly_summary_with_the_numbers(team):
    task = await team.new_task()
    await team.api.db.execute("update tasks set due_date = $2 where id = $1", task, TODAY - timedelta(days=3))
    await team.deliver()
    team.mailer.sent.clear()

    pool = team.api.app.state.pool
    assert await queue_weekly_digest(pool) == {"queued": 1}  # one active manager in this team
    assert await queue_weekly_digest(pool) == {"queued": 0}  # still waiting to go
    await team.deliver()
    [summary] = team.to(team.manager_email)
    assert summary.subject.startswith("Weekly summary · ")
    assert "Overdue tasks" in summary.text and task in summary.text and "Clear the north bank" in summary.text
    assert await queue_weekly_digest(pool) == {"queued": 0}  # already had it today


async def test_a_job_n8n_starts_is_run_by_the_worker_and_the_emails_go_out(team):
    """What happens when one of n8n's schedules fires: its login queues the job, TerraLink's worker runs it, and the
    emails the job queues are sent. n8n's own side of this, the Postgres node calling start_job(), was run in n8n."""
    if datetime.now(DHAKA).time() >= time(23, 50):
        pytest.skip("Too late in Dhaka for a meeting that is still to come today.")
    due = await team.new_task(due_date=(TODAY + timedelta(days=1)).isoformat())
    made = await team.call(
        team.manager, "POST", "/meetings",
        title="Field sync", date=TODAY.isoformat(), start_time="23:59:00", duration_minutes=30,
        guests=[team.coord_email], meet_url="https://meet.google.com/abc-defg-hij",
    )  # fmt: skip
    assert made.status_code == 201, made.text
    await team.deliver()  # the assignment and the invitation
    team.mailer.sent.clear()

    await scheduler_login.set_password(URL, PASSWORD)
    n8n = await asyncpg.connect(URL, user="terralink_scheduler", password=PASSWORD)
    try:
        started = [
            await n8n.fetchval("select scheduler.start_job($1)", job)
            for job in ("remind_due_tasks", "remind_meetings", "weekly_digest")
        ]
    finally:
        await n8n.close()
        await team.api.db.execute("alter role terralink_scheduler nologin password null")
    await team.deliver()  # the worker: the three jobs, then the emails they queued

    done = await team.api.db.fetch("select type, status from jobs where id = any($1::bigint[]) order by id", started)
    assert [(row["type"], row["status"]) for row in done] == [
        ("remind_due_tasks", "succeeded"),
        ("remind_meetings", "succeeded"),
        ("weekly_digest", "succeeded"),
    ]
    to_coord = [mail.subject for mail in team.to(team.coord_email)]
    assert "Today at 11:59 pm: Field sync" in to_coord
    assert [subject for subject in to_coord if subject.startswith("Reminder") and due in subject] != []
    summaries = [mail for mail in team.mailer.sent if mail.subject.startswith("Weekly summary · ")]
    assert [mail.to_email.lower() for mail in summaries] == [team.manager_email.lower()]


class FakeN8n:
    """Stands in for n8n's webhook: records what it was sent and answers like the workflow does."""

    def __init__(self, status=200):
        self.status, self.calls = status, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.headers.get("X-TerraLink-Secret"), json.loads(request.content)))
        return httpx.Response(self.status, json={"sent": self.status == 200})


async def staff_report(team, contact):
    response = await team.call(
        team.manager, "POST", "/reports",
        category="waste_dumping", description="Plastic bags along the north bank, entered for a resident.",
        location={"lat": 23.8005, "lon": 90.4006}, observed_at=TODAY.isoformat(), reporter_name="Karim Hossain",
        reporter_contact=contact, photo_ids=[],
    )  # fmt: skip
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_whatsapp_goes_through_n8n_only_after_the_manager_presses_send(team):
    report = await staff_report(team, "017-1234-5678")
    app = team.api.app
    plain = app.state.settings

    draft = await team.call(team.manager, "POST", f"/reports/{report}/reporter-message")
    assert draft.status_code == 200 and draft.json()["can_send"] is False
    refused = await team.call(team.manager, "POST", f"/reports/{report}/whatsapp", message="Hello")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "whatsapp_not_configured"

    app.state.settings = plain.model_copy(update={"n8n_whatsapp_webhook_url": HOOK, "n8n_webhook_secret": SECRET})
    try:
        assert (await team.call(team.manager, "POST", f"/reports/{report}/reporter-message")).json()["can_send"]
        assert (await team.call(team.coord, "POST", f"/reports/{report}/whatsapp", message="Hi")).status_code == 403
        sent = await team.call(team.manager, "POST", f"/reports/{report}/whatsapp", message="Your report is fixed.")
        assert sent.status_code == 202, sent.text
    finally:
        app.state.settings = plain

    payload = await team.api.db.fetchval("select payload from jobs where type = 'send_whatsapp'")
    assert "8801712345678" not in json.dumps(payload) and "1234" not in json.dumps(payload)  # no number in the queue

    n8n = FakeN8n()
    sender = N8nWhatsApp(HOOK, SECRET, transport=httpx.MockTransport(n8n))
    handlers = pool_handlers(app.state.pool, app.state.storage, team.settings, team.mailer, sender)
    while await run_one(app.state.pool, handlers):
        pass
    assert n8n.calls == [(SECRET, {"to": "8801712345678", "text": "Your report is fixed.", "report_id": report})]
    row = await team.api.db.fetchrow(
        "select channel, status, kind, recipients from notification_logs where report_id = $1 and channel = 'whatsapp'",
        report,
    )
    assert (row["channel"], row["status"], row["kind"]) == ("whatsapp", "sent", "reporter_update")
    assert row["recipients"] == ["WhatsApp +88017••••678"]
    await team.api.db.execute("delete from jobs where type = 'send_whatsapp'")


async def test_whatsapp_refused_by_n8n_is_recorded_and_not_retried(team):
    report = await staff_report(team, "01812345678")
    await team.api.db.execute(
        "insert into jobs (type, payload) values ('send_whatsapp', $1::jsonb)",
        json.dumps({"report_id": report, "message": "Hello"}),
    )
    n8n = FakeN8n(status=400)
    app = team.api.app
    sender = N8nWhatsApp(HOOK, SECRET, transport=httpx.MockTransport(n8n))
    handlers = pool_handlers(app.state.pool, app.state.storage, team.settings, team.mailer, sender)
    while await run_one(app.state.pool, handlers):
        pass
    assert len(n8n.calls) == 1
    status, reason = await team.api.db.fetchrow(
        "select status, reason from notification_logs where report_id = $1 and channel = 'whatsapp'", report
    )
    assert status == "failed" and "refused" in reason
    await team.api.db.execute("delete from jobs where type = 'send_whatsapp'")
