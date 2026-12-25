"""What waits for the signed-in person, in groups for the bell (a port of notificationGroups.js).

The browser kept 'seen' ids in localStorage, so the count was per browser. Here each item carries the time it started
waiting, and the bell is unread when that is after the person last opened it, so the count follows them across devices."""

from datetime import UTC, date, datetime, time, timedelta

import asyncpg

from app.core.clock import DHAKA, today_in_dhaka
from app.repositories.expenses import ExpensesRepository
from app.repositories.inbox import InboxRepository
from app.repositories.reports import ReportsRepository
from app.repositories.satellite_waste import SatelliteWasteRepository
from app.repositories.tasks import TasksRepository
from app.schemas.expenses import ExpenseOut
from app.schemas.inbox import InboxGroup, InboxItem, InboxOut
from app.schemas.reports import StaffReportOut
from app.schemas.satellite_waste import WasteDetectionOut
from app.schemas.tasks import TaskOut
from app.schemas.team import Member
from app.services.sites import SitesService

CATEGORY_LABELS = {
    "waste_dumping": "Waste dumping",
    "water_pollution": "Water pollution concern",
    "encroachment": "Possible encroachment",
    "water_level": "Water-level concern",
    "other": "Other",
}
CLOSED = ("completed", "cancelled")
DECIDED_DAYS = 7  # how long the answer to a request for extra budget stays in the coordinator's bell


def short_date(day: date) -> str:
    """'05 Oct 2026', as en-GB prints it (September is 'Sept')."""
    month = "Sept" if day.month == 9 else day.strftime("%b")
    return f"{day.day:02d} {month} {day.year}"


def bdt(value: float) -> str:
    amount = round(abs(value))
    return f"{'−' if value < 0 else ''}৳{amount:,}"


def start_of(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=DHAKA).astimezone(UTC)


WASTE_CLASS_LABELS = {
    "debris": "Floating debris",
    "floating_vegetation": "Floating vegetation",
    "oil": "Possible oil sheen",
}


def build_groups(
    member: Member,
    today: date,
    tasks: list[TaskOut],
    reports: list[StaffReportOut],
    expenses: list[ExpenseOut],
    sites,
    lake_since: dict[str, datetime],
    satellite_findings: list[WasteDetectionOut] = (),
) -> list[InboxGroup]:
    open_tasks = [t for t in tasks if t.status not in CLOSED]
    lake = {s.id: s.name for s in sites}
    link = lambda t: f"/tasks?task={t.id}"  # noqa: E731
    days_late = lambda t: (today - t.due_date).days  # noqa: E731
    overdue = [t for t in open_tasks if t.due_date and t.due_date < today]

    if member.app_role == "coordinator":
        groups = [
            ("returned", "Sent back to you", "/tasks", [
                InboxItem(id=f"returned:{t.id}:{t.last_return['at']}", title=t.title, detail=t.last_return["note"],
                          to=link(t), since=datetime.fromisoformat(t.last_return["at"]))
                for t in open_tasks if t.status == "in_progress" and t.last_return
            ]),
            ("decided", "Money requests decided", "/tasks", [
                InboxItem(id=f"decided:{e.id}:{e.reviewed_at.isoformat()}",
                          title=f"{bdt(e.top_up.granted or e.top_up.amount)} extra · {e.description}",
                          detail=("Approved" if e.approval_status == "approved" else "Rejected")
                          + (f": {e.review_note}" if e.review_note else ""),
                          to=f"/tasks?task={e.task_id}" if e.task_id else "/tasks", since=e.reviewed_at)
                for e in expenses
                if e.top_up and e.approval_status in ("approved", "rejected") and e.reviewed_at
                and e.reviewed_at.astimezone(DHAKA).date() >= today - timedelta(days=DECIDED_DAYS)
            ]),
            ("late", "Late", "/tasks", [
                InboxItem(id=f"late:{t.id}", title=t.title, detail=f"{t.site_name} · {days_late(t)}d late", to=link(t),
                          since=start_of(t.due_date + timedelta(days=1)))
                for t in overdue
            ]),
            ("today", "Due today", "/tasks", [
                InboxItem(id=f"today:{t.id}:{t.due_date}", title=t.title, detail=t.site_name, to=link(t),
                          since=start_of(t.due_date))
                for t in open_tasks if t.due_date == today
            ]),
        ]  # fmt: skip
    else:
        review = sorted(
            (r for r in reports if r.status in ("pending", "under_review")), key=lambda r: r.created_at, reverse=True
        )
        groups = [
            ("reports", "Reports to review", "/community", [
                InboxItem(id=f"report:{r.id}", title=CATEGORY_LABELS.get(r.category, "Report"),
                          detail=f"{lake.get(r.site_id, 'Other place')} · {short_date(r.observed_at)}",
                          to=f"/community?report={r.id}", since=r.created_at)
                for r in review
            ]),
            ("approve", "Work to approve", "/tasks", [
                InboxItem(id=f"approve:{t.id}", title=t.title, detail=f"{t.assignee} · {t.site_name}", to=link(t),
                          since=t.submissions[-1].submitted_at if t.submissions else t.created_at)
                for t in open_tasks if t.status == "awaiting_verification"
            ]),
            ("money", "Money requests", "/budget", [
                InboxItem(id=f"money:{e.id}", title=f"{bdt(e.amount)} · {e.description}",
                          detail=" · ".join(x for x in (lake.get(e.site_id), e.created_by) if x), to="/budget",
                          since=e.created_at)
                for e in expenses if e.approval_status == "pending"
            ]),
            ("late", "Late tasks", "/tasks", [
                InboxItem(id=f"late:{t.id}", title=t.title, detail=f"{t.assignee} · {days_late(t)}d late", to=link(t),
                          since=start_of(t.due_date + timedelta(days=1)))
                for t in overdue if t.status != "awaiting_verification"
            ]),
            ("decide", "Lakes to decide", "/sites", [
                InboxItem(id=f"decide:{s.id}", title=s.name, detail="Satellite change to review", to=f"/sites/{s.id}",
                          since=lake_since.get(s.id, start_of(today)))
                for s in sites if s.status == "needs_review"
            ]),
            ("sat_waste", "Satellite findings to check", "/compare", [
                InboxItem(id=f"sat_waste:{f.id}",
                          title=WASTE_CLASS_LABELS.get(f.waste_class, f.waste_class),
                          detail=f"{f.site_name or lake.get(f.site_id, f.site_id)} · {round(f.area_m2):,} m²",
                          to=f"/compare?site={f.site_id}",
                          since=f.created_at)
                for f in satellite_findings if f.status == "new" and f.waste_class != "oil"
            ]),
        ]  # fmt: skip
    return [InboxGroup(id=i, label=label, to=to, items=items) for i, label, to, items in groups if items]


class InboxService:
    def __init__(self, pool: asyncpg.Pool, today: date | None = None):
        self.pool = pool
        self.today = today

    async def inbox(self, member: Member) -> InboxOut:
        coordinator = member.app_role == "coordinator"
        own = member.id if coordinator else None
        inbox = InboxRepository(self.pool)
        tasks = await TasksRepository(self.pool).all(own)
        reports = [] if coordinator else await ReportsRepository(self.pool).staff_list()
        # The manager waits on pending requests; a coordinator hears the answers to their own.
        expenses = (
            await ExpensesRepository(self.pool).all(member_id=own)
            if coordinator
            else await ExpensesRepository(self.pool).all(status="pending")
        )
        sites = [] if coordinator else await SitesService(self.pool).list()
        findings = [] if coordinator else await SatelliteWasteRepository(self.pool).list_new_for_inbox()
        groups = build_groups(
            member,
            self.today or today_in_dhaka(),
            tasks,
            reports,
            expenses,
            sites,
            await inbox.lake_attention_since(),
            findings,
        )
        opened = await inbox.last_opened(member.id)
        for group in groups:
            for item in group.items:
                item.unread = opened is None or item.since > opened
        return InboxOut(groups=groups, unread=sum(i.unread for g in groups for i in g.items), last_opened_at=opened)

    async def mark_opened(self, member: Member) -> InboxOut:
        await InboxRepository(self.pool).mark_opened(member.id)
        return await self.inbox(member)
