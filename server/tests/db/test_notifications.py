"""Phase 4: the emails a change causes, through the real API, database and worker. Only the mail server is a fake."""

from datetime import timedelta

import pytest_asyncio

from app.core.clock import today_in_dhaka
from app.core.config import Settings
from app.integrations.email import EmailFailed, EmailRejected, SmtpMailer
from app.services.delivery import remind_due_tasks
from app.worker import pool_handlers, run_one

TODAY = today_in_dhaka()
SOON = (TODAY + timedelta(days=7)).isoformat()
SERVICE_TOKEN = "service-token-for-tests-0123456789"


class FakeMailer:
    configured = True

    def __init__(self):
        self.sent, self.refuse, self.fail = [], set(), set()

    async def send(self, email):
        if email.to_email in self.refuse:
            raise EmailRejected("550 no such mailbox")
        if email.to_email in self.fail:
            raise EmailFailed("The mail server was busy.")
        self.sent.append(email)
        return f"<{len(self.sent)}@test>"


class Team:
    def __init__(self, api, mailer):
        self.api, self.mailer = api, mailer
        self.settings = Settings(_env_file=None, smtp_user="mail@terralink.test", app_url="https://app.test/")

    async def person(self, name, role):
        member_id, auth = await self.api.add_member(name, role)
        email = await self.api.db.fetchval("select email from team_members where id = $1", member_id)
        return member_id, auth, email

    def to(self, email):
        return [mail for mail in self.mailer.sent if mail.to_email == email]

    async def deliver(self, mailer=None):
        """Runs the worker until nothing is due."""
        app = self.api.app
        handlers = pool_handlers(app.state.pool, app.state.storage, self.settings, mailer or self.mailer)
        while await run_one(app.state.pool, handlers):
            pass

    async def call(self, auth, method, path, **body):
        return await self.api.client.request(
            method, f"/api/v1{path}", json=body or None, headers=self.api.headers(auth)
        )

    async def new_task(self, **changes):
        body = {
            "title": "Clear the north bank",
            "site_id": self.site,
            "assignee_id": str(self.coord_id),
            "due_date": SOON,
        }
        response = await self.call(self.manager, "POST", "/tasks", **{**body, **changes})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    async def history(self, auth, **query):
        response = await self.api.client.get("/api/v1/communications", params=query, headers=self.api.headers(auth))
        assert response.status_code == 200, response.text
        return response.json()


@pytest_asyncio.fixture
async def team(api):
    await api.db.execute("delete from jobs")
    t = Team(api, FakeMailer())
    t.manager_id, t.manager, t.manager_email = await t.person("Nusrat Jahan", "manager")
    t.coord_id, t.coord, t.coord_email = await t.person("Rahim Uddin", "coordinator")
    t.other_id, t.other, t.other_email = await t.person("Sadia Akter", "coordinator")
    t.site = await api.add_site()
    return t


async def queued(t):
    return await t.api.db.fetchval("select count(*) from jobs where type = 'send_email' and status = 'queued'")


async def test_a_new_task_emails_its_assignee_with_a_deadline_invitation(team):
    task = await team.new_task(priority="High", estimated_cost=4000)
    assert team.mailer.sent == []  # the request only queues it
    await team.deliver()
    [mail] = team.to(team.coord_email)
    assert mail.subject.startswith("New task: Clear the north bank")
    assert f"https://app.test/tasks?task={task}" in mail.text and "৳4,000" in mail.text
    assert "BEGIN:VCALENDAR" in mail.ics and team.coord_email in mail.ics.replace("\r\n ", "")
    [row] = await team.history(team.coord, task=task)
    assert (row["channel"], row["status"]) == ("Email", "Sent")
    assert row["recipient"] == f"Rahim Uddin · {team.coord_email}" and row["message"] == mail.subject
    assert await team.history(team.other, task=task) == []  # not hers


async def test_a_change_that_is_refused_sends_nothing(team):
    body = {"title": "Too late", "site_id": team.site, "assignee_id": str(team.coord_id), "due_date": "2020-01-01"}
    assert (await team.call(team.manager, "POST", "/tasks", **body)).status_code == 422
    assert await queued(team) == 0


async def test_unticking_email_means_no_assignment_email(team):
    await team.new_task(notify_email=False)
    assert await queued(team) == 0


async def test_a_reassigned_task_goes_to_the_new_person_and_the_old_one_is_told_it_is_not_theirs(team):
    task = await team.new_task()
    moved = await team.call(team.manager, "PATCH", f"/tasks/{task}/plan", assignee_id=str(team.other_id))
    assert moved.status_code == 200, moved.text
    await team.deliver()  # the first assignment is still queued: it no longer applies, so it is dropped
    [assigned], [taken_off] = team.to(team.other_email), team.to(team.coord_email)
    assert assigned.subject.startswith("New task: Clear the north bank")
    assert taken_off.subject.startswith(f"Task reassigned: {task}") and "no longer yours" in taken_off.text
    assert taken_off.ics == ""  # nothing to put in a calendar


async def test_proof_tells_the_assigner_and_a_return_tells_the_coordinator_why(team):
    task = await team.new_task()
    await team.deliver()
    assert (await team.call(team.coord, "POST", f"/tasks/{task}/status", status="in_progress")).status_code == 200
    photo = await team.api.add_photo(kind="completion", by=team.coord_id)
    sent = await team.call(
        team.coord, "POST", f"/tasks/{task}/submissions",
        summary="Cleared and bagged it all", completed_on=TODAY.isoformat(), photo_ids=[str(photo)],
    )  # fmt: skip
    assert sent.status_code == 201, sent.text
    await team.deliver()
    [done] = team.to(team.manager_email)
    assert done.subject == f"Task reported complete: {task}" and "Cleared and bagged it all" in done.text

    returned = await team.call(
        team.manager, "POST", f"/tasks/{task}/review", decision="returned", note="The east side is still littered"
    )
    assert returned.status_code == 200, returned.text
    await team.deliver()
    again = team.to(team.coord_email)[-1]
    assert again.subject.startswith(f"More work needed: {task}") and "east side is still littered" in again.text


async def test_a_decided_money_request_is_emailed_to_who_asked(team):
    task = await team.new_task(estimated_cost=100)
    receipt = await team.api.add_photo(kind="receipt", by=team.coord_id)
    asked = await team.call(
        team.coord, "POST", "/expenses",
        task_id=task, category="labor", amount=900, date=TODAY.isoformat(), description="Two helpers",
        receipt_media_id=str(receipt), top_up={"amount": 800, "reason": "Much more rubbish"},
    )  # fmt: skip
    assert asked.status_code == 201, asked.text
    await team.deliver()
    before = len(team.to(team.coord_email))
    decided = await team.call(team.manager, "POST", f"/expenses/{asked.json()['id']}/review", decision="approved")
    assert decided.status_code == 200, decided.text
    await team.deliver()
    [mail] = team.to(team.coord_email)[before:]
    assert mail.subject == f"Money request approved: {asked.json()['id']}" and "৳800" in mail.text


async def test_managers_are_warned_once_when_a_lake_goes_over_and_again_only_after_it_is_back_under(team):
    async def budget(planned):
        response = await team.call(team.manager, "PUT", f"/sites/{team.site}/budget", planned=planned)
        assert response.status_code == 200, response.text

    async def spend(amount):
        response = await team.call(
            team.manager, "POST", "/expenses",
            site_id=team.site, category="labor", amount=amount, date=TODAY.isoformat(), description="Boat hire",
        )  # fmt: skip
        assert response.status_code == 201, response.text

    async def warnings():
        await team.deliver()
        return [mail for mail in team.to(team.manager_email) if mail.subject.startswith("Budget alert")]

    await budget(10_000)
    await spend(6_000)
    assert await warnings() == []
    await spend(6_000)
    assert len(await warnings()) == 1
    await spend(500)  # already over: no second warning
    assert len(await warnings()) == 1
    await budget(100_000)
    await budget(1_000)  # lowering the plan below the spending crosses it again
    assert len(await warnings()) == 2


async def test_a_lake_with_no_budget_has_nothing_to_cross(team):
    response = await team.call(
        team.manager, "POST", "/expenses",
        site_id=team.site, category="labor", amount=50, date=TODAY.isoformat(), description="Gloves",
    )  # fmt: skip
    assert response.status_code == 201, response.text
    assert await queued(team) == 0


async def test_only_the_manager_sends_a_reminder_and_two_clicks_send_one(team):
    task = await team.new_task()
    await team.deliver()
    path = f"/tasks/{task}/reminder"
    assert (await team.call(team.coord, "POST", path)).status_code == 403
    first = await team.call(team.manager, "POST", path)
    assert first.status_code == 202 and first.json() == {
        "queued": True,
        "recipient": "Rahim Uddin",
        "email": team.coord_email,
    }
    assert (await team.call(team.manager, "POST", path)).json()["queued"] is False
    await team.deliver()
    assert [m.subject for m in team.to(team.coord_email) if m.subject.startswith("Reminder")] == [
        team.to(team.coord_email)[-1].subject
    ]
    await team.call(team.manager, "POST", f"/tasks/{task}/status", status="cancelled", reason="Not needed now")
    assert (await team.call(team.manager, "POST", path)).status_code == 409


async def test_the_daily_job_reminds_once_a_day_about_tasks_due_by_tomorrow(team):
    due = await team.new_task(due_date=(TODAY + timedelta(days=1)).isoformat())
    await team.new_task()  # due next week
    await team.deliver()
    pool = team.api.app.state.pool
    await remind_due_tasks(pool)
    await team.deliver()
    reminders = [m for m in team.to(team.coord_email) if m.subject.startswith("Reminder")]
    assert [due in m.subject for m in reminders] == [True]
    assert (await remind_due_tasks(pool)) == {"queued": 0}


async def test_everyone_picked_gets_the_meeting_link_and_only_failures_are_sent_again(team):
    guests = [team.coord_email, "partner@t.test"]
    team.mailer.refuse.add("partner@t.test")
    made = await team.call(
        team.manager, "POST", "/meetings",
        title="Field sync", date=SOON, start_time="10:30:00", duration_minutes=45, guests=guests,
        meet_url="https://meet.google.com/abc-defg-hij",
    )  # fmt: skip
    assert made.status_code == 201, made.text
    meeting = made.json()["id"]
    await team.deliver()
    [invite] = team.to(team.coord_email)
    assert "https://meet.google.com/abc-defg-hij" in invite.text and "10:30 am – 11:15 am" in invite.text
    rows = {r["recipient"]: (r["status"], r["detail"]) for r in await team.history(team.manager, meeting=meeting)}
    assert rows[f"Rahim Uddin · {team.coord_email}"] == ("Sent", "")
    assert rows["partner@t.test"] == ("Failed", "550 no such mailbox")

    team.mailer.refuse.clear()
    again = await team.call(team.manager, "POST", f"/meetings/{meeting}/resend")
    assert again.status_code == 202 and again.json() == {"queued": 1}
    await team.deliver()
    assert len(team.to("partner@t.test")) == 1 and len(team.to(team.coord_email)) == 1
    assert (await team.call(team.manager, "POST", f"/meetings/{meeting}/resend")).json() == {"queued": 0}
    assert (await team.call(team.coord, "POST", f"/meetings/{meeting}/resend")).status_code == 403


async def test_a_busy_mail_server_is_retried_and_recorded_once_when_it_gives_up(team):
    task = await team.new_task()
    team.mailer.fail.add(team.coord_email)
    attempts = 0
    while await queued(team):
        await team.api.db.execute("update jobs set run_after = now() where type = 'send_email' and status = 'queued'")
        await team.deliver()
        attempts += 1
        assert attempts <= 3
    assert attempts == 3
    [row] = await team.history(team.manager, task=task)
    assert row["status"] == "Failed" and "busy" in row["detail"]


async def test_without_smtp_settings_the_history_says_email_is_not_set_up(team):
    task = await team.new_task()
    await team.deliver(SmtpMailer(host="smtp.example.test", port=465, user="", password=""))
    [row] = await team.history(team.manager, task=task)
    assert row["status"] == "Failed" and "Email is not set up" in row["detail"]


async def test_the_service_view_needs_its_token_and_holds_nothing_personal(team):
    async def get(token=None, **headers):
        auth = {"Authorization": f"Bearer {token}"} if token else {}
        return await team.api.client.get("/api/v1/service/workspace", headers={**auth, **headers})

    assert (await get(SERVICE_TOKEN)).status_code == 404  # not turned on
    team.api.app.state.settings.workspace_service_token = SERVICE_TOKEN
    task = await team.new_task()
    report = await team.api.client.post(
        "/api/v1/public/reports",
        json={
            "category": "other", "description": "Something odd on the bank", "location": {"lat": 23.805, "lon": 90.405},
            "observed_at": TODAY.isoformat(), "reporter_name": "Karim", "reporter_email": "karim@t.test",
            "reporter_contact": "01700000000", "photo_ids": [str(await team.api.add_photo())],
        },
    )  # fmt: skip
    assert report.status_code == 201, report.text
    assert (await get()).status_code == 401
    assert (await get("wrong-token-wrong-token-wrong")).status_code == 401
    response = await get(SERVICE_TOKEN)
    assert response.status_code == 200
    body = response.json()
    assert task in [item["id"] for item in body["tasks"]]
    assert (body["teamMembers"], body["meetings"], body["notificationLogs"]) == ([], [], [])
    assert "Karim" not in response.text and "karim@t.test" not in response.text and "01700000000" not in response.text
    assert (await get(SERVICE_TOKEN, **{"If-None-Match": response.headers["etag"]})).status_code == 304
