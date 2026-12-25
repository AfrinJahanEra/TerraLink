"""The workspace snapshot: every record a signed-in person may see, in the shape the frontend's parseWorkspace expects.

This is the migration bridge (BACKEND_PLAN.md §3): the browser keeps deriving task costs and lake statuses with its own
domain code, but from records the server owns and has already scoped to the role. A coordinator gets only their own tasks
and what hangs off them, no budgets, no reporter details and no one else's email, exactly as AppProvider's `scope` does."""

import hashlib
import json
from datetime import UTC, date, datetime
from uuid import UUID

import asyncpg

from app.core.clock import DHAKA
from app.repositories.expenses import ExpensesRepository
from app.repositories.inbox import InboxRepository
from app.repositories.media import MediaRepository
from app.repositories.meetings import MeetingsRepository
from app.repositories.reports import ReportsRepository
from app.repositories.satellite import SatelliteRepository
from app.repositories.tasks import TasksRepository
from app.repositories.team import TeamRepository
from app.schemas.expenses import ExpenseOut
from app.schemas.meetings import MeetingOut
from app.schemas.reports import Follower, StaffReportOut
from app.schemas.satellite import ComparisonOut
from app.schemas.sites import SiteOut
from app.schemas.tasks import TaskOut
from app.schemas.team import Member
from app.services.inbox import short_date
from app.services.sites import SitesService
from app.services.waste import summarize


def iso(value: datetime | date | None) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return value.isoformat()


def shown(value: datetime) -> str:
    """The short display date the frontend stores beside a timestamp ('05 Oct 2026')."""
    return short_date(value.astimezone(DHAKA).date())


def photos(ids) -> list[dict]:
    return [{"id": str(i)} for i in ids]


def task_record(t: TaskOut) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description or "",
        "site": t.site_name,
        "siteId": t.site_id,
        "assignee": t.assignee or "",
        "assigneeId": str(t.assignee_id) if t.assignee_id else "",
        "initials": t.assignee_initials or "",
        "dueDate": iso(t.due_date),
        "status": t.status,
        "priority": t.priority,
        "estimatedCost": t.estimated_cost,
        "assignedBy": t.assigned_by or "",
        "assignedAt": iso(t.assigned_at),
        "createdAt": iso(t.created_at),
        "reportId": t.report_id,
        "origin": t.origin,
        "notifications": {"email": t.notify_email, "calendar": t.notify_calendar},
        "blockedReason": t.blocked_reason or "",
        "cancelReason": t.cancel_reason or "",
        "resolution": t.resolution,
        "lastReturn": t.last_return,
        "completedAt": iso(t.completed_at),
        "comments": [
            {"id": f"comment-{c.id}", "author": c.author, "text": c.body, "at": iso(c.at), "time": shown(c.at)}
            for c in t.comments
        ],
        "activityHistory": [
            {"id": f"history-{a.id}", "action": a.action, "actor": a.actor or "", "at": iso(a.at), "time": shown(a.at)}
            for a in t.activity
        ],
        "submissions": [
            {
                "id": f"sub-{t.id}-{s.round}",
                "summary": s.summary,
                "photos": photos(s.photo_ids),
                "completedOn": iso(s.completed_on),
                "followUp": s.follow_up or "",
                "expensesStatus": s.expenses_status or "",
                "location": s.location,
                "aiCheck": s.ai_precheck,
                "submittedBy": s.submitted_by,
                "submittedAt": iso(s.submitted_at),
                "decision": s.decision,
                "reviewNote": s.review_note or "",
                "reviewedBy": s.reviewed_by or "",
            }
            for s in t.submissions
        ],
        "budgetTopUps": [
            {"amount": u.amount, "reason": u.reason or "", "expenseId": u.expense_id or "", "at": iso(u.at)}
            for u in t.top_ups
        ],
    }


def expense_record(e: ExpenseOut) -> dict:
    record = {
        "id": e.id,
        "taskId": e.task_id or "",
        "siteId": e.site_id,
        "category": e.category,
        "amount": e.amount,
        "date": iso(e.date),
        "description": e.description,
        "receiptNote": e.receipt_note or "",
        "receiptPhotos": photos([e.receipt_media_id] if e.receipt_media_id else []),
        "approvalStatus": e.approval_status,
        "autoApproved": e.auto_approved,
        "reviewedBy": e.reviewed_by or "",
        "reviewedAt": iso(e.reviewed_at),
        "reviewNote": e.review_note or "",
        "createdBy": e.created_by or "",
        "createdAt": iso(e.created_at),
    }
    if e.top_up:
        record["topUp"] = {"amount": e.top_up.amount, "reason": e.top_up.reason}
        if e.top_up.granted:
            record["topUp"]["granted"] = e.top_up.granted
    if e.lake_budget_added:
        record["lakeBudgetAdded"] = e.lake_budget_added
    return record


def follower_record(f: Follower, *, manager: bool) -> dict:
    who = {"name": f.name or "", "email": f.email or "", "contact": f.contact or ""}
    if not manager:
        who = {"name": "", "email": "", "contact": ""}
    return {**who, "description": f.description or "", "at": iso(f.at) if f.at else None}


def report_record(r: StaffReportOut, *, manager: bool, scans: list[dict] | None = None) -> dict:
    who = r.reporter
    record = {
        "id": r.id,
        "siteId": r.site_id,
        "category": r.category,
        "description": r.description,
        "latitude": r.latitude,
        "longitude": r.longitude,
        "observedAt": iso(r.observed_at),
        "createdAt": iso(r.created_at),
        "status": r.status,
        # How far the report has got, as the server works it out. The progress bar and "My reports" show this word.
        "stage": r.stage,
        "photos": photos(r.photo_ids),
        # Who reported is for the manager only (BACKEND_PLAN.md §2a): a coordinator sees the report, not the person.
        "reporter": {"name": who.name or "", "email": who.email or "", "contact": who.contact or ""}
        if manager
        else {"name": "", "email": "", "contact": ""},
        "submittedVia": r.submitted_via,
        # The resident said "this is different" to a report close by: the manager may merge the two.
        "possibleDuplicateOf": r.possible_duplicate_of,
        # Other residents on this report (they added a photo, or their report was merged into it). What each wrote is shown
        # like the report's own description; who they are is for the manager only, as above.
        "followers": [follower_record(f, manager=manager) for f in r.followers],
        "history": [
            {
                "id": f"h-{r.id}-{n}",
                "status": h.status,
                "by": h.by if manager else "",
                "at": iso(h.at),
                "note": h.note or "",
            }
            for n, h in enumerate(r.history, start=1)
        ],
    }
    # What the photo check found (staff see it on the report; the hotspot map and the Copilot read it too).
    analysis = summarize(scans or [])
    if analysis:
        record["aiAnalysis"] = analysis
    return record


def meeting_record(m: MeetingOut) -> dict:
    return {
        "id": m.id,
        "title": m.title,
        "type": "team_sync",
        "date": iso(m.date),
        "startTime": m.start_time.strftime("%H:%M"),
        "durationMinutes": m.duration_minutes,
        "location": "Google Meet",
        "siteId": m.site_id or "",
        "taskId": m.task_id or "",
        "attendeeIds": [str(a.id) for a in m.attendees],
        "guests": m.guests,
        "agenda": m.agenda or "",
        "organizer": m.organizer,
        "status": m.status,
        "calendarStatus": "synced" if m.calendar_url else "none",
        "calendarUrl": m.calendar_url or "",
        "meetUrl": m.meet_url or "",
        "googleEventId": m.google_event_id or "",
        "cancelReason": m.cancel_reason or "",
        "createdAt": iso(m.created_at),
    }


def team_record(m: Member, viewer: Member) -> dict:
    record = {
        "id": str(m.id),
        "name": m.name,
        "initials": m.initials,
        "role": m.job_title,
        "email": m.email,
        "availability": m.availability,
        "capacity": m.capacity,
        # Who may be given work (a field coordinator who can sign in), and what the admin set up for them.
        "canBeAssigned": m.app_role == "coordinator" and m.can_sign_in and not m.deactivated and not m.invite_pending,
        "invitePending": m.invite_pending,
        "appRole": m.app_role,
        "canSignIn": m.can_sign_in,
        "hasLogin": m.auth_user_id is not None,
    }
    if viewer.app_role == "coordinator" and m.id != viewer.id:
        record["email"] = ""  # a coordinator needs colleagues' names, not their addresses
    return record


def custom_site_record(s: SiteOut, created_by: str) -> dict:
    return {
        "body": {
            "id": s.id,
            "name": s.name,
            "location": s.location,
            "areaHa": s.area_ha,
            "center": s.center,
            "bbox": s.bbox,
            "ring": s.outline,
            "holes": s.holes,
        },
        "status": s.status,
        "reviewNote": s.review_note or "",
        "boundarySource": s.boundary_source or "",
        "plannedBudget": s.planned_budget,
        "createdBy": created_by,
    }


def before_report(task: TaskOut, reports: list[StaffReportOut]) -> StaffReportOut | None:
    """The report whose photo shows the place before the work (a port of beforeReportFor in domain/tasks.js)."""
    linked = next((r for r in reports if r.id == task.report_id), None) if task.report_id else None
    if linked and linked.photo_ids:
        return linked
    cutoff = task.submissions[-1].submitted_at if task.submissions else None
    on_site = sorted(
        (
            r
            for r in reports
            if r.site_id == task.site_id
            and r.status != "rejected"
            and r.photo_ids
            and (cutoff is None or r.created_at <= cutoff)
        ),
        key=lambda r: r.created_at,
        reverse=True,
    )
    return on_site[0] if on_site else linked


def comparison_record(c: ComparisonOut) -> dict:
    return {
        "id": c.id,
        "siteId": c.site_id,
        "earlier": c.earlier.result if c.earlier else {"id": str(c.earlier_obs_id)},
        "later": c.later.result if c.later else {"id": str(c.later_obs_id)},
        "result": {
            "deltaM2": c.delta_m2,
            "percent": c.percent,
            "uncertaintyM2": c.uncertainty_m2,
            "verdict": c.verdict,
            "reliable": c.reliable,
            "seasonGapDays": c.season_gap_days,
            "warnings": c.warnings,
        },
        "savedAt": iso(c.saved_at),
        "savedBy": c.saved_by or "System",
    }


class WorkspaceService:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    async def snapshot(self, member: Member) -> dict:
        coordinator = member.app_role == "coordinator"
        manager = not coordinator
        own = member.id if coordinator else None

        tasks = await TasksRepository(self.pool).all(own)
        all_reports = await ReportsRepository(self.pool).staff_list()
        if coordinator:
            linked = {t.report_id for t in tasks if t.report_id}
            evidence = {r.id for t in tasks if (r := before_report(t, all_reports))}
            reports = [r for r in all_reports if r.id in linked | evidence]
        else:
            reports = all_reports
        scans = await MediaRepository(self.pool).analyses_for([r.id for r in reports])
        sites = await SitesService(self.pool).list()
        if coordinator:
            mine = {t.site_id for t in tasks}
            sites = [s for s in sites if s.id in mine]
        expenses = await ExpensesRepository(self.pool).all(member_id=own)
        meetings = await MeetingsRepository(self.pool).all(own)
        roster = [m for m, _ in await TeamRepository(self.pool).roster() if not m.deactivated]
        logs = await InboxRepository(self.pool).communications(member_id=own)
        comparisons = await SatelliteRepository(self.pool).list_comparisons()
        if coordinator:
            visible_sites = {s.id for s in sites}
            comparisons = [c for c in comparisons if c.site_id in visible_sites]
        creators = {
            r["id"]: r["name"]
            for r in await self.pool.fetch(
                "select s.id, m.name from sites s join team_members m on m.id = s.created_by where s.is_custom"
            )
        }

        decisions, updates = {}, {}
        for s in sites:
            if s.decision:
                d = s.decision
                decisions[s.id] = {
                    "siteId": s.id,
                    "status": d.status,
                    "note": d.note,
                    "decidedBy": d.decided_by or "",
                    "decidedAt": iso(d.decided_at),
                    "displayDate": shown(d.decided_at),
                }
                updates[s.id] = {"status": d.status}
        return {
            "siteUpdates": updates,
            "decisions": decisions,
            "tasks": [task_record(t) for t in tasks],
            "teamMembers": [team_record(m, member) for m in roster],
            "siteBudgets": {s.id: s.planned_budget for s in sites} if manager else {},
            "expenses": [expense_record(e) for e in expenses],
            "meetings": [meeting_record(m) for m in meetings],
            "communityReports": [report_record(r, manager=manager, scans=scans.get(r.id)) for r in reports],
            "comparisons": [comparison_record(c) for c in comparisons],
            "notificationLogs": [
                {
                    "id": f"log-{c.id}",
                    "createdAt": iso(c.at),
                    "recipient": c.recipient,
                    "channel": c.channel,
                    "message": c.message,
                    "status": c.status,
                    "detail": c.detail,
                    "actionUrl": "",
                    "taskId": c.task_id or "",
                    "meetingId": c.meeting_id or "",
                    "source": "System",
                }
                for c in logs
            ],
            "customSites": [custom_site_record(s, creators.get(s.id, "")) for s in sites if s.is_custom],
        }

    async def for_service(self) -> dict:
        """The workspace as the Discord bot may read it: what lake status, tasks, reports and budgets are made of, and
        nothing personal (no reporter details, team list, meetings or email history)."""
        reader = Member(
            id=UUID(int=0), auth_user_id=None, name="Service", initials="S", email="service@localhost",
            job_title="Service", app_role="manager", can_sign_in=False, deactivated=False, availability="available",
            capacity=None,
        )  # fmt: skip
        snapshot = await self.snapshot(reader)
        nobody = {"name": "", "email": "", "contact": ""}
        for report in snapshot["communityReports"]:
            report["reporter"] = nobody
            report["followers"] = [{**f, "name": "", "email": "", "contact": ""} for f in report["followers"]]
            report.pop("history", None)
        return {**snapshot, "teamMembers": [], "meetings": [], "notificationLogs": []}

    @staticmethod
    def etag(snapshot: dict) -> str:
        body = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), default=str)
        return '"' + hashlib.sha256(body.encode()).hexdigest()[:32] + '"'
