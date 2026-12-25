"""The emails TerraLink sends, one function each. They take plain values and return what to send (`Rendered`), so they are
tested without a database or a mail server. The wording of the first three is the app's own (taskEmails.js); the others
are new in Phase 4 (BACKEND_PLAN.md §3)."""

from dataclasses import dataclass
from datetime import date, time, timedelta

from app.mail.calendar import Event, google_calendar_link, invite_ics
from app.mail.layout import render_email

BRAND_BUTTON = "#1e4f53"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


@dataclass(frozen=True)
class Rendered:
    subject: str
    html: str
    text: str
    ics: str = ""


def long_date(day: date) -> str:
    return f"{WEEKDAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"


def clock(day: date, start: time, plus_minutes: int = 0) -> str:
    from datetime import datetime

    moment = datetime.combine(day, start) + timedelta(minutes=plus_minutes)
    hour = moment.hour % 12 or 12
    return f"{hour}:{moment.minute:02d} {'am' if moment.hour < 12 else 'pm'}"


def time_range(day: date, start: time, minutes: int) -> str:
    return f"{clock(day, start)} – {clock(day, start, minutes)} (GMT+6, Dhaka)"


def bdt(value) -> str:
    amount = float(value or 0)
    return f"৳{amount:,.0f}" if amount == int(amount) else f"৳{amount:,.2f}"


def _place(site_name: str, site_location: str) -> str:
    return f"{site_name}, {site_location}" if site_location else site_name


def task_assigned(
    *,
    task_id: str,
    title: str,
    description: str,
    priority: str,
    due: date,
    site_name: str,
    site_location: str,
    budget: float,
    assigned_by: str,
    assignee_name: str,
    assignee_email: str,
    task_url: str,
    directions_url: str = "",
    with_calendar: bool = True,
    organizer_email: str = "",
) -> Rendered:
    place = _place(site_name, site_location)
    event = Event(
        uid=f"{task_id.lower()}-deadline",
        title=f"{task_id} due: {title}",
        description=f"{description}\n\nAssignee: {assignee_name}\nTerraLink task: {task_url}",
        location=place,
        day=due,
        reminder_minutes=1440,
    )
    links = [{"label": "Get directions", "url": directions_url}] if directions_url else []
    if with_calendar:
        links.append({"label": "Add to Google Calendar", "url": google_calendar_link(event)})
    html, text = render_email(
        preheader=f"{title} at {site_name}, due {long_date(due)}.",
        eyebrow=f"New task · {priority} priority",
        title=title,
        greeting=f"Dear {assignee_name},",
        intro=(
            f"You have been assigned a new field task at {site_name}. "
            + ("The deadline has been added to your calendar with a reminder the day before. " if with_calendar else "")
            + "Please review the details below and start the task in TerraLink when you begin."
        ),
        rows=[
            ("Task", task_id),
            ("Water body", place),
            ("Deadline", long_date(due)),
            ("Priority", priority),
            ("Budget given", bdt(budget) if budget else ""),
            ("Assigned by", assigned_by),
        ],
        note_title="What to do",
        note=description,
        button={"label": "Open task in TerraLink", "url": task_url, "color": BRAND_BUTTON},
        links=links,
        footer="When the work is done, submit after-photos from the same spot. They are checked by TerraLink’s AI before the manager approves the task.",
    )
    ics = (
        invite_ics(
            event, organizer=("TerraLink", organizer_email), attendees=[(assignee_name, assignee_email)], url=task_url
        )
        if with_calendar and organizer_email
        else ""
    )
    return Rendered(f"New task: {title} · due {long_date(due)}", html, text, ics)


def task_reminder(
    *,
    task_id: str,
    title: str,
    due: date,
    priority: str,
    site_name: str,
    site_location: str,
    assignee_name: str,
    task_url: str,
) -> Rendered:
    html, text = render_email(
        preheader=f"{task_id} is due {long_date(due)}.",
        eyebrow="Deadline reminder",
        title=f"{title} is due {long_date(due)}",
        greeting=f"Dear {assignee_name},",
        intro="This is a friendly reminder about the task below. Please add a progress note, or submit your after-photos if the work is finished.",
        rows=[
            ("Task", task_id),
            ("Water body", _place(site_name, site_location)),
            ("Deadline", long_date(due)),
            ("Priority", priority),
        ],
        button={"label": "Open task in TerraLink", "url": task_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Reminder: {task_id} is due {long_date(due)}", html, text)


def task_returned(
    *, task_id: str, title: str, site_name: str, assignee_name: str, reviewer_name: str, note: str, task_url: str
) -> Rendered:
    html, text = render_email(
        preheader=f"{reviewer_name} sent {task_id} back for more work.",
        eyebrow="Sent back for more work",
        title=f"{title} needs more work",
        greeting=f"Dear {assignee_name},",
        intro=f"{reviewer_name} looked at the proof you sent for this task and asked for more work. Please read the note below, fix what it says, and send new photos from the same spot.",
        rows=[("Task", task_id), ("Water body", site_name), ("Sent back by", reviewer_name)],
        note_title="What to fix",
        note=note,
        button={"label": "Open task in TerraLink", "url": task_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"More work needed: {task_id} · {title}", html, text)


def task_blocked(
    *, task_id: str, title: str, site_name: str, assignee_name: str, manager_name: str, reason: str, task_url: str
) -> Rendered:
    html, text = render_email(
        preheader=f"{assignee_name} cannot continue {task_id}.",
        eyebrow="Work is blocked",
        title=f"{title} is blocked",
        greeting=f"Dear {manager_name},",
        intro=f"{assignee_name} marked this task as blocked. Read the reason below, help them get moving again, or reassign or cancel the task.",
        rows=[("Task", task_id), ("Water body", site_name), ("Blocked by", assignee_name)],
        note_title="Why it is blocked",
        note=reason,
        button={"label": "Open task in TerraLink", "url": task_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Task blocked: {task_id} · {title}", html, text)


def task_cancelled(
    *, task_id: str, title: str, site_name: str, assignee_name: str, cancelled_by: str, reason: str, task_url: str
) -> Rendered:
    html, text = render_email(
        preheader=f"{cancelled_by} cancelled {task_id}.",
        eyebrow="Task cancelled",
        title=f"{title} was cancelled",
        greeting=f"Dear {assignee_name},",
        intro=f"{cancelled_by} cancelled this task. You do not need to do anything more on it, and any calendar reminder for it can be removed.",
        rows=[("Task", task_id), ("Water body", site_name), ("Cancelled by", cancelled_by)],
        note_title="Reason",
        note=reason,
        button={"label": "Open task in TerraLink", "url": task_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Task cancelled: {task_id} · {title}", html, text)


def task_unassigned(
    *, task_id: str, title: str, site_name: str, assignee_name: str, changed_by: str, task_url: str
) -> Rendered:
    html, text = render_email(
        preheader=f"{changed_by} gave {task_id} to someone else.",
        eyebrow="Task reassigned",
        title=f"{title} is no longer yours",
        greeting=f"Dear {assignee_name},",
        intro=f"{changed_by} gave this task to another field coordinator. You do not need to do anything more on it, and any calendar reminder for it can be removed.",
        rows=[("Task", task_id), ("Water body", site_name), ("Changed by", changed_by)],
        button={"label": "Open TerraLink", "url": task_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Task reassigned: {task_id} · {title}", html, text)


def task_changed(
    *,
    task_id: str,
    title: str,
    site_name: str,
    assignee_name: str,
    changed_by: str,
    changes: list[tuple[str, str]],
    task_url: str,
) -> Rendered:
    html, text = render_email(
        preheader=f"{changed_by} changed the plan for {task_id}.",
        eyebrow="Plan changed",
        title=f"{title} was updated",
        greeting=f"Dear {assignee_name},",
        intro=f"{changed_by} changed the plan for this task. What changed is listed below; the rest stays as it was.",
        rows=[("Task", task_id), ("Water body", site_name), ("Changed by", changed_by), *changes],
        button={"label": "Open task in TerraLink", "url": task_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Task updated: {task_id} · {title}", html, text)


def task_completed(
    *, task_id: str, title: str, site_name: str, assignee_name: str, manager_name: str, summary: str, task_url: str
) -> Rendered:
    html, text = render_email(
        preheader=f"{assignee_name} reported {task_id} complete.",
        eyebrow="Waiting for your review",
        title=f"{title} was reported complete",
        greeting=f"Dear {manager_name},",
        intro=f"{assignee_name} reported this task complete and sent photos of the finished work. Please check them and approve the task, or send it back with a note.",
        rows=[("Task", task_id), ("Water body", site_name), ("Reported by", assignee_name)],
        note_title="What was done",
        note=summary,
        button={"label": "Review the work", "url": task_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Task reported complete: {task_id}", html, text)


REPORT_KINDS = {
    "waste_dumping": "waste dumping",
    "water_pollution": "water pollution",
    "encroachment": "encroachment",
    "water_level": "a water level problem",
    "other": "a problem",
}


def report_update(
    *, name: str, report_id: str, outcome: str, category: str, site_name: str, note: str, url: str
) -> Rendered:
    """What happened to a resident's report. `outcome` is verified, rejected or resolved."""
    kind = REPORT_KINDS.get(category, "a problem")
    place = f" at {site_name}" if site_name else ""
    wording = {
        "verified": (
            "Your report was checked",
            f"A reviewer checked your report about {kind}{place} and confirmed it. A field task is being arranged.",
        ),
        "rejected": (
            "Your report was reviewed",
            f"A reviewer looked at your report about {kind}{place} and could not act on it. The reason is below.",
        ),
        "resolved": (
            "Your report led to a fix",
            f"The problem you reported ({kind}{place}) was dealt with and checked by the team. Thank you for telling us.",
        ),
    }[outcome]
    title, intro = wording
    html, text = render_email(
        preheader=title,
        eyebrow="Your report",
        title=title,
        greeting=f"Dear {name}," if name else "Hello,",
        intro=intro,
        rows=[("Report", report_id), ("Where", site_name)],
        note_title="Note from the reviewer" if note else "",
        note=note,
        button={"label": "See the report", "url": url, "color": BRAND_BUTTON},
    )
    return Rendered(f"{title}: {report_id}", html, text)


def over_budget(*, site_name: str, planned: float, actual: float, manager_name: str, budget_url: str) -> Rendered:
    over = actual - planned
    html, text = render_email(
        preheader=f"{site_name} has spent {bdt(actual)} of {bdt(planned)}.",
        eyebrow="Budget alert",
        title=f"{site_name} is over its budget",
        greeting=f"Dear {manager_name},",
        intro="Spending at this water body has gone past its planned budget. This warning is sent once; it is sent again only if the budget is raised and then passed again.",
        rows=[
            ("Water body", site_name),
            ("Planned budget", bdt(planned)),
            ("Spent so far", bdt(actual)),
            ("Over by", bdt(over)),
        ],
        button={"label": "Open the budget", "url": budget_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Budget alert: {site_name}", html, text)


def expense_decided(
    *,
    expense_id: str,
    approved: bool,
    amount: float,
    topup: float | None,
    granted: float | None,
    description: str,
    task_id: str,
    site_name: str,
    note: str,
    requester_name: str,
    reviewer_name: str,
    link_url: str,
) -> Rendered:
    verdict = "approved" if approved else "not approved"
    html, text = render_email(
        preheader=f"Your money request {expense_id} was {verdict}.",
        eyebrow=f"Money request {verdict}",
        title=f"Your request for {bdt(topup or amount)} was {verdict}",
        greeting=f"Dear {requester_name},",
        intro=(
            f"{reviewer_name} approved the expense and the extra budget you asked for. You can carry on with the work."
            if approved
            else f"{reviewer_name} did not approve this request. The note below says why. If the money is still needed, ask again with a reason."
        ),
        rows=[
            ("Expense", f"{expense_id} · {description}"),
            ("Amount", bdt(amount)),
            ("Extra budget asked", bdt(topup) if topup else ""),
            ("Extra budget added", bdt(granted) if granted else ""),
            ("Task", task_id),
            ("Water body", site_name),
            ("Decided by", reviewer_name),
        ],
        note_title="Note from the manager",
        note=note,
        button={"label": "Open in TerraLink", "url": link_url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Money request {verdict}: {expense_id}", html, text)


def _meet_button(meet_url: str) -> dict:
    return {"label": "Join with Google Meet", "url": meet_url, "color": "#1a73e8", "caption": meet_url}


def _meeting_rows(
    *, day, start, minutes, organizer_name, task_id, task_title, site_name, site_location, meet_url
) -> list[tuple[str, str]]:
    """The meeting's details, the same in the invitation and in the reminder on the day."""
    return [
        ("Date", long_date(day)),
        ("Time", time_range(day, start, minutes)),
        ("Duration", f"{minutes} minutes"),
        ("Organiser", organizer_name),
        ("Task", f"{task_id} · {task_title}" if task_id else ""),
        ("Water body", _place(site_name, site_location) if site_name else ""),
        ("Meeting link", meet_url),
    ]


def meeting_invite(
    *,
    title: str,
    day: date,
    start: time,
    minutes: int,
    agenda: str,
    recipient_name: str,
    organizer_name: str,
    meet_url: str,
    calendar_url: str,
    task_id: str,
    task_title: str,
    site_name: str,
    site_location: str,
    task_url: str,
) -> Rendered:
    about = f"task {task_id} at {site_name}" if task_id else "TerraLink work"
    rows = _meeting_rows(
        day=day, start=start, minutes=minutes, organizer_name=organizer_name, task_id=task_id,
        task_title=task_title, site_name=site_name, site_location=site_location, meet_url=meet_url,
    )  # fmt: skip
    links = []
    if calendar_url:
        links.append({"label": "View in Google Calendar", "url": calendar_url})
    if task_url:
        links.append({"label": "Open task in TerraLink", "url": task_url})
    html, text = render_email(
        preheader=f"{long_date(day)}, {time_range(day, start, minutes)}."
        + (" Join with Google Meet." if meet_url else ""),
        eyebrow="Meeting invitation",
        title=title,
        greeting=f"Dear {recipient_name}," if recipient_name else "Hello,",
        intro=(
            f"{organizer_name} has invited you to an online meeting about {about}. The meeting has been added to your Google Calendar. Please join on time using the link below."
            if meet_url
            else f"{organizer_name} has invited you to a meeting about {about}. There is no video link, so it is held in person or by the arrangement the organiser gives you. Please be there on time."
        ),
        rows=rows,
        note_title="Agenda",
        note=agenda,
        button=_meet_button(meet_url) if meet_url else None,
        links=links,
        footer="Please be ready with your updates and questions. If you cannot attend, reply to this email.",
    )
    return Rendered(f"Invitation: {title} · {long_date(day)}, {clock(day, start)}", html, text)


def meeting_cancelled(
    *, title: str, day: date, start: time, minutes: int, recipient_name: str, organizer_name: str, reason: str
) -> Rendered:
    html, text = render_email(
        preheader=f"{title} on {long_date(day)} will not take place.",
        eyebrow="Meeting cancelled",
        title=f"{title} was cancelled",
        greeting=f"Dear {recipient_name}," if recipient_name else "Hello,",
        intro=f"{organizer_name} cancelled this meeting. You do not need to join, and the calendar entry can be removed.",
        rows=[("Was on", f"{long_date(day)}, {time_range(day, start, minutes)}"), ("Cancelled by", organizer_name)],
        note_title="Reason",
        note=reason,
    )
    return Rendered(f"Meeting cancelled: {title}", html, text)


def meeting_changed(
    *,
    title: str,
    day: date,
    start: time,
    minutes: int,
    recipient_name: str,
    organizer_name: str,
    meet_url: str,
    changes: list[tuple[str, str]],
) -> Rendered:
    html, text = render_email(
        preheader=f"{organizer_name} changed {title}.",
        eyebrow="Meeting changed",
        title=f"{title} was changed",
        greeting=f"Dear {recipient_name}," if recipient_name else "Hello,",
        intro=f"{organizer_name} changed this meeting. What is different is listed below; the link stays the same.",
        rows=[("Now", f"{long_date(day)}, {time_range(day, start, minutes)}"), *changes],
        button=_meet_button(meet_url) if meet_url else None,
    )
    return Rendered(f"Meeting changed: {title}", html, text)


def meeting_reminder(
    *,
    title: str,
    day: date,
    start: time,
    minutes: int,
    agenda: str,
    recipient_name: str,
    organizer_name: str,
    meet_url: str,
    task_id: str,
    task_title: str,
    site_name: str,
    site_location: str,
    task_url: str,
) -> Rendered:
    """Sent on the morning of the meeting by the daily `remind_meetings` job that n8n starts (n8n/README.md)."""
    if meet_url:
        button = _meet_button(meet_url)
    elif task_url:
        button = {"label": "Open task in TerraLink", "url": task_url, "color": BRAND_BUTTON}
    else:
        button = None
    rows = _meeting_rows(
        day=day, start=start, minutes=minutes, organizer_name=organizer_name, task_id=task_id,
        task_title=task_title, site_name=site_name, site_location=site_location, meet_url=meet_url,
    )  # fmt: skip
    html, text = render_email(
        preheader=f"Today, {time_range(day, start, minutes)}.",
        eyebrow="Meeting today",
        title=title,
        greeting=f"Dear {recipient_name}," if recipient_name else "Hello,",
        intro=f"A reminder that you have a meeting today at {clock(day, start)}, organised by {organizer_name}.",
        rows=rows,
        note_title="Agenda",
        note=agenda,
        button=button,
        footer="If you cannot attend, please tell the organiser.",
    )
    return Rendered(f"Today at {clock(day, start)}: {title}", html, text)


def weekly_digest(
    *,
    manager_name: str,
    as_of: date,
    overdue: int,
    overdue_tasks: list[dict],
    to_verify: int,
    completed: int,
    open_reports: int,
    new_reports: int,
    pending_expenses: int,
    pending_amount: float,
    over_budget: list[str],
    tasks_url: str,
    budget_url: str,
) -> Rendered:
    """The Sunday summary for each manager, from the weekly `weekly_digest` job that n8n starts (n8n/README.md)."""
    late = "\n".join(
        f"{t['id']} · {t['title']} · {t['site_name']} · due {long_date(t['due_date'])}"
        + (f" · {t['assignee']}" if t.get("assignee") else "")
        for t in overdue_tasks
    )
    if late and overdue > len(overdue_tasks):
        late += f"\n…and {overdue - len(overdue_tasks)} more."
    html, text = render_email(
        preheader=f"{overdue} overdue, {to_verify} to check, {open_reports} open reports.",
        eyebrow="Weekly summary",
        title=f"Your week at TerraLink · {long_date(as_of)}",
        greeting=f"Dear {manager_name},",
        intro="Here is where the work stands this week.",
        rows=[
            ("Overdue tasks", str(overdue)),
            ("Waiting for your check", str(to_verify)),
            ("Completed this week", str(completed)),
            ("Open reports", str(open_reports)),
            ("New reports this week", str(new_reports)),
            ("Money waiting for approval", f"{pending_expenses} · {bdt(pending_amount)}" if pending_expenses else "0"),
            ("Lakes over budget", ", ".join(over_budget) if over_budget else "None"),
        ],
        note_title="Overdue tasks" if late else "",
        note=late,
        button={"label": "Open the tasks", "url": tasks_url, "color": BRAND_BUTTON},
        links=[{"label": "Open the budget", "url": budget_url}],
    )
    return Rendered(f"Weekly summary · {long_date(as_of)}", html, text)


# --- volunteers ----------------------------------------------------------------------------------------------------


def volunteer_request(
    *, admin_name: str, volunteer_name: str, district: str, area: str, sites: str, url: str
) -> Rendered:
    html, text = render_email(
        preheader=f"{volunteer_name} asked to be added as a volunteer.",
        eyebrow="Volunteer request",
        title=f"{volunteer_name} wants to volunteer",
        greeting=f"Dear {admin_name},",
        intro="A volunteer has filled in their details and asked to be added to TerraLink. Please review the request.",
        rows=[("Name", volunteer_name), ("Lives in", f"{area}, {district}"), ("Lakes", sites)],
        button={"label": "Review the request", "url": url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Volunteer request: {volunteer_name}", html, text)


def volunteer_decided(*, name: str, approved: bool, note: str, url: str) -> Rendered:
    if approved:
        title, intro = "You are now a TerraLink volunteer", (
            "The admin has added you to the system. The project manager can now assign you to the lakes you "
            "marked, and you earn a certificate for each task you contribute to."
        )  # fmt: skip
        label = "Open your volunteer page"
    else:
        title, intro = "About your volunteer request", (
            "The admin could not add you this time. You can update your details and send your request again."
        )  # fmt: skip
        label = "Update my details"
    html, text = render_email(
        preheader=title,
        eyebrow="Volunteering",
        title=title,
        greeting=f"Dear {name},",
        intro=intro,
        note=note,
        note_title="A note from the admin" if note else "",
        button={"label": label, "url": url, "color": BRAND_BUTTON},
    )
    return Rendered(title, html, text)


def volunteer_assigned(*, name: str, site_name: str, site_location: str, task_title: str, assigned_by: str, note: str,
                       url: str, when: str = "", place: str = "") -> Rendered:  # fmt: skip
    html, text = render_email(
        preheader=f"You were asked to help at {site_name}.",
        eyebrow="Volunteering",
        title=f"You were asked to help at {site_name}",
        greeting=f"Dear {name},",
        intro=f"{assigned_by} would like you to volunteer at a lake you marked. Please accept or decline on your volunteer page.",
        rows=[
            ("Lake", site_name),
            ("Where", site_location),
            ("Task", task_title),
            ("When", when),
            ("Meet at", place),
            ("Note", note),
        ],  # fmt: skip
        button={"label": "Answer the request", "url": url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Volunteer assignment: {site_name}", html, text)


def certificate_issued(*, name: str, title: str, code: str, tasks_count: int, url: str) -> Rendered:
    html, text = render_email(
        preheader="Thank you for your contribution.",
        eyebrow="Certificate",
        title="Your TerraLink certificate is ready",
        greeting=f"Dear {name},",
        intro="Thank you for your work. Your certificate is ready to download from your volunteer page.",
        rows=[("Certificate", title), ("Contributions so far", str(tasks_count)), ("Verification code", code)],
        button={"label": "Download your certificate", "url": url, "color": BRAND_BUTTON},
    )
    return Rendered(f"Your certificate: {title}", html, text)
