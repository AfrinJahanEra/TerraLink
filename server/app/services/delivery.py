"""What the worker does with a queued email: look up what it is about, write it, send it, and record the result.

The words are written at send time from what the database holds then. An email that no longer applies (the task was
cancelled or handed to someone else before the worker got to it) is dropped without a trace in the history.

A mail server that is unreachable or busy is tried again by the job queue; the history gets one "failed" row, after the
last attempt. A refused address, or email that is not set up, is recorded at once, since trying again cannot help."""

from datetime import datetime, timedelta
from uuid import UUID

from app.core.clock import DHAKA, today_in_dhaka
from app.integrations.email import Email, EmailFailed, EmailNotConfigured, EmailRejected, Mailer
from app.mail import templates
from app.repositories.jobs import Job
from app.repositories.notifications import NotificationsRepository
from app.repositories.team import TeamRepository
from app.services import notify

CLOSED = ("completed", "cancelled")


def _urls(app_url: str):
    base = app_url.rstrip("/")
    return (lambda task_id: f"{base}/tasks?task={task_id}"), f"{base}/budget"


async def _write(repo: NotificationsRepository, settings, payload: dict, name: str, email: str, member_id):
    """(rendered email, what the history row points at), or None when there is nothing left to say."""
    kind = payload["kind"]
    task_url, budget_url = _urls(settings.app_url)

    if kind in (
        "task_assigned", "task_reminder", "task_returned", "task_completed",
        "task_blocked", "task_cancelled", "task_unassigned", "task_changed",
    ):  # fmt: skip
        task = await repo.task(payload["task_id"])
        if task is None:
            return None
        about = {"task_id": task["id"]}
        common_for_notice = {
            "task_id": task["id"], "title": task["title"], "site_name": task["site_name"], "task_url": task_url(task["id"]),
        }  # fmt: skip
        if kind == "task_blocked":
            if task["status"] != "blocked":  # it was resumed, cancelled or finished before the worker got here
                return None
            return templates.task_blocked(
                **common_for_notice, assignee_name=payload["by"], manager_name=name, reason=payload["reason"]
            ), about
        if kind == "task_cancelled":
            if task["status"] != "cancelled":
                return None
            return templates.task_cancelled(
                **common_for_notice, assignee_name=name, cancelled_by=payload["by"], reason=payload["reason"]
            ), about
        if kind == "task_unassigned":
            # Only while it is still someone else's and still open: if it came back to them, or closed, drop it.
            if task["assignee_id"] == member_id or task["status"] in CLOSED:
                return None
            return templates.task_unassigned(**common_for_notice, assignee_name=name, changed_by=payload["by"]), about
        if kind == "task_changed":
            if task["status"] in CLOSED or task["assignee_id"] != member_id:
                return None
            return templates.task_changed(
                **common_for_notice, assignee_name=name, changed_by=payload["by"],
                changes=[(label, value) for label, value in payload["changes"]],
            ), about  # fmt: skip
        if kind == "task_completed":
            if task["status"] != "awaiting_verification":
                return None
            latest = await repo.db.fetchrow(
                """select s.summary, m.name from task_submissions s join team_members m on m.id = s.submitted_by
                   where s.task_id = $1 order by s.round desc limit 1""",
                task["id"],
            )
            if latest is None:
                return None
            return templates.task_completed(
                task_id=task["id"], title=task["title"], site_name=task["site_name"], assignee_name=latest["name"],
                manager_name=name, summary=latest["summary"], task_url=task_url(task["id"]),
            ), about  # fmt: skip
        # The rest go to the assignee: not if the task has since closed or been given to someone else.
        if task["status"] in CLOSED or task["assignee_id"] != member_id:
            return None
        common = {"task_id": task["id"], "title": task["title"], "site_name": task["site_name"], "assignee_name": name}
        if kind == "task_returned":
            return templates.task_returned(
                **common, reviewer_name=payload["reviewer"], note=payload["note"], task_url=task_url(task["id"])
            ), about
        if task["due_date"] is None:
            return None
        if kind == "task_reminder":
            return templates.task_reminder(
                **common, due=task["due_date"], priority=task["priority"], site_location=task["site_location"],
                task_url=task_url(task["id"]),
            ), about  # fmt: skip
        directions = f"https://www.google.com/maps/dir/?api=1&destination={task['lat']},{task['lon']}"
        return templates.task_assigned(
            **common, description=task["description"] or "", priority=task["priority"], due=task["due_date"],
            site_location=task["site_location"], budget=task["budget"], assigned_by=task["assigned_by"] or "",
            assignee_email=email, task_url=task_url(task["id"]), directions_url=directions,
            with_calendar=task["notify_calendar"], organizer_email=settings.smtp_user,
        ), about  # fmt: skip

    if kind == "report_update":
        report = await repo.report(payload["report_id"])
        outcome = payload["outcome"]
        if report is None:
            return None
        # Say only what is still true: a report that was rejected, then reopened, gets no "rejected" email.
        if (outcome == "rejected" and report["status"] != "rejected") or (
            outcome == "verified" and report["status"] != "verified"
        ):
            return None
        if outcome == "resolved" and not report["resolved"]:
            return None
        return templates.report_update(
            name=name or "", report_id=report["id"], outcome=outcome, category=report["category"],
            site_name=report["site_name"] or "", note=payload.get("note") or "",
            url=f"{settings.app_url.rstrip('/')}/explore",
        ), {"report_id": report["id"]}  # fmt: skip

    if kind == "over_budget":
        site = await repo.site_name(payload["site_id"])
        if site is None:
            return None
        return templates.over_budget(
            site_name=site,
            planned=payload["planned"],
            actual=payload["actual"],
            manager_name=name,
            budget_url=budget_url,
        ), {}

    if kind == "expense_decided":
        expense = await repo.expense(payload["expense_id"])
        if expense is None or expense["approval_status"] == "pending":
            return None
        task_id = expense["task_id"]
        return templates.expense_decided(
            expense_id=expense["id"], approved=expense["approval_status"] == "approved", amount=expense["amount"],
            topup=expense["topup"], granted=expense["granted"], description=expense["description"], task_id=task_id or "",
            site_name=expense["site_name"], note=expense["review_note"] or "", requester_name=name,
            reviewer_name=expense["reviewer"] or "The manager", link_url=task_url(task_id) if task_id else budget_url,
        ), {"task_id": task_id}  # fmt: skip

    if kind in ("meeting_cancelled", "meeting_changed"):
        meeting = await repo.meeting(payload["meeting_id"])
        if meeting is None:
            return None
        points_at = {"meeting_id": meeting["id"], "task_id": meeting["task_id"]}
        if kind == "meeting_cancelled":
            if meeting["status"] != "cancelled":
                return None
            return templates.meeting_cancelled(
                title=meeting["title"], day=meeting["date"], start=meeting["start_time"],
                minutes=meeting["duration_minutes"], recipient_name=name,
                organizer_name=meeting["organizer"] or "TerraLink", reason=payload.get("reason") or "",
            ), points_at  # fmt: skip
        if meeting["status"] == "cancelled":
            return None
        return templates.meeting_changed(
            title=meeting["title"], day=meeting["date"], start=meeting["start_time"],
            minutes=meeting["duration_minutes"], recipient_name=name,
            organizer_name=meeting["organizer"] or "TerraLink", meet_url=meeting["meet_url"] or "",
            changes=[(label, value) for label, value in payload["changes"]],
        ), points_at  # fmt: skip

    if kind in ("meeting_invite", "meeting_reminder"):
        meeting = await repo.meeting(payload["meeting_id"])
        if meeting is None or meeting["status"] == "cancelled":
            return None
        task_id = meeting["task_id"]
        about = dict(
            title=meeting["title"], day=meeting["date"], start=meeting["start_time"],
            minutes=meeting["duration_minutes"], agenda=meeting["agenda"] or "", recipient_name=name,
            organizer_name=meeting["organizer"] or "TerraLink", meet_url=meeting["meet_url"] or "",
            task_id=task_id or "", task_title=meeting["task_title"] or "", site_name=meeting["site_name"] or "",
            site_location=meeting["site_location"] or "", task_url=task_url(task_id) if task_id else "",
        )  # fmt: skip
        points_at = {"meeting_id": meeting["id"], "task_id": task_id}
        if kind == "meeting_invite":
            if not meeting["meet_url"]:
                return None
            return templates.meeting_invite(**about, calendar_url=meeting["calendar_url"] or ""), points_at
        # Only on the day itself: a reminder the worker reaches late is dropped.
        if meeting["date"] != today_in_dhaka():
            return None
        return templates.meeting_reminder(**about), points_at

    if kind == "weekly_digest":
        summary = await repo.weekly_summary()
        return templates.weekly_digest(
            manager_name=name, as_of=today_in_dhaka(), tasks_url=f"{settings.app_url.rstrip('/')}/tasks",
            budget_url=budget_url, **summary,
        ), {}  # fmt: skip

    if kind in ("volunteer_request", "volunteer_decided", "volunteer_assigned", "certificate_issued"):
        return await _write_volunteer(repo, settings, payload, name)

    raise ValueError(f"Unknown email kind: {kind}")


async def _write_volunteer(repo: NotificationsRepository, settings, payload: dict, name: str):
    """The volunteer emails. Each one is dropped when the thing it is about no longer applies."""
    from app.repositories.volunteers import VolunteersRepository

    volunteers = VolunteersRepository(repo.db)
    base = settings.app_url.rstrip("/")
    kind = payload["kind"]
    if kind in ("volunteer_request", "volunteer_decided"):
        profile = await volunteers.profile(UUID(payload["volunteer_id"]))
        if profile is None:
            return None
        if kind == "volunteer_request":
            if profile["status"] != "pending":
                return None  # already answered by another admin
            sites = ", ".join(site["site_name"] for site in await volunteers.sites_of(profile["id"])) or "none yet"
            return templates.volunteer_request(
                admin_name=name, volunteer_name=profile["name"], district=profile["district"] or "",
                area=profile["area"] or "", sites=sites, url=f"{base}/volunteers",
            ), {}  # fmt: skip
        if profile["status"] not in ("approved", "rejected"):
            return None
        return templates.volunteer_decided(
            name=name, approved=profile["status"] == "approved", note=profile["review_note"] or "",
            url=f"{base}/volunteer",
        ), {}  # fmt: skip
    if kind == "volunteer_assigned":
        row = await volunteers.assignment(payload["assignment_id"])
        if row is None or row["status"] != "offered":
            return None
        location = await repo.db.fetchval("select location from sites where id = $1", row["site_id"])
        starts = row.get("starts_at")
        when = (
            f"{starts.astimezone(DHAKA):%A %d %B %Y, %I:%M %p}".replace(" 0", " ") + " (Dhaka time)" if starts else ""
        )
        return templates.volunteer_assigned(
            name=name, site_name=row["site_name"], site_location=location or "", task_title=row["task_title"] or "",
            assigned_by=row["assigned_by"], note=row["note"] or "", url=f"{base}/volunteer/assignments",
            when=when, place=row.get("meeting_place") or "",
        ), {"task_id": row["task_id"]}  # fmt: skip
    certificate = await volunteers.certificate(payload["certificate_id"])
    if certificate is None or certificate["status"] != "issued":
        return None
    return templates.certificate_issued(
        name=name, title=certificate["title"], code=certificate["code"], tasks_count=certificate["tasks_count"],
        url=f"{base}/volunteer/certificates",
    ), {}  # fmt: skip


async def deliver(pool, mailer: Mailer, settings, job: Job) -> dict:
    payload = job.payload
    repo = NotificationsRepository(pool)
    member_id = None
    if payload.get("to_member_id"):
        member_id = UUID(payload["to_member_id"])
        member = await TeamRepository(pool).by_id(member_id)
        if member is None or member.deactivated:
            return {"skipped": "the person is no longer on the team"}
        name, email = member.name, member.email
    else:
        name, email = payload.get("to_name") or "", payload["to_email"]

    written = await _write(repo, settings, payload, name, email, member_id)
    if written is None:
        return {"skipped": "it no longer applies"}
    rendered, about = written
    record = {
        "kind": payload["kind"],
        "subject": rendered.subject,
        "recipient_name": name or None,
        "recipient_email": email,
        **about,
    }
    try:
        message_id = await mailer.send(
            Email(email, name or None, rendered.subject, rendered.text, rendered.html, rendered.ics)
        )
    except (EmailNotConfigured, EmailRejected) as error:
        await repo.log(status="failed", reason=str(error)[:500], **record)
        return {"failed": str(error)[:500]}
    except EmailFailed as error:
        if job.attempts >= job.max_attempts:
            await repo.log(status="failed", reason=str(error)[:500], **record)
        raise
    await repo.log(status="sent", **record)
    return {"sent": message_id}


async def remind_due_tasks(pool, today=None) -> dict:
    """The daily job: remind the people whose tasks are due tomorrow or are overdue. n8n starts it each morning
    (n8n/README.md), or the host's cron does; without either it never runs."""
    today = today or today_in_dhaka()
    queued = 0
    async with pool.acquire() as connection, connection.transaction():
        for task in await NotificationsRepository(connection).due_for_reminder(today, today + timedelta(days=1)):
            queued += await notify.task_reminder(connection, task["id"], task["assignee_id"], respect_preference=True)
    return {"queued": queued}


async def remind_meetings(pool, now: datetime | None = None) -> dict:
    """The daily job n8n starts in the morning (n8n/README.md): remind everyone invited to a meeting later today. Safe to
    run more than once a day: who was reminded today is not reminded again."""
    now = (now or datetime.now(DHAKA)).astimezone(DHAKA)
    queued = 0
    async with pool.acquire() as connection, connection.transaction():
        rows = await NotificationsRepository(connection).meetings_to_remind(now.date(), now.time())
        by_meeting: dict[str, list[tuple[str, str | None]]] = {}
        for row in rows:
            by_meeting.setdefault(row["meeting_id"], []).append((row["email"], row["name"]))
        for meeting_id, recipients in by_meeting.items():
            queued += await notify.meeting_reminders(connection, meeting_id, recipients)
    return {"queued": queued}


async def queue_weekly_digest(pool, today=None) -> dict:
    """The weekly job n8n starts on Sunday morning (n8n/README.md): one summary email to each active manager. A manager who
    already had it today, or whose copy is still waiting to go, is left alone."""
    today = today or today_in_dhaka()
    queued = 0
    async with pool.acquire() as connection, connection.transaction():
        repo = NotificationsRepository(connection)
        team = TeamRepository(connection)
        for member_id in await repo.active_managers():
            member = await team.by_id(member_id)
            if member is None or await repo.queued("weekly_digest", to_member_id=str(member_id)):
                continue
            if await repo.sent_today("weekly_digest", member.email, today):
                continue
            await notify.enqueue(connection, "weekly_digest", member_id=member_id)
            queued += 1
    return {"queued": queued}
