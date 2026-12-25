"""Community reports: the public form, staff entry for residents without a smartphone, and the manager's review."""

import hashlib
import re
import secrets
from datetime import date

import asyncpg

from app.core.clock import today_in_dhaka
from app.core.errors import Forbidden, Invalid, NotFound
from app.core.permissions import can
from app.repositories.media import MediaRepository
from app.repositories.reports import ReportsRepository
from app.schemas.reports import Created, JoinIn, MergeIn, MineOut, PublicReportOut, ReportIn, ReviewIn, StaffReportOut
from app.schemas.team import Member
from app.services import notify
from app.services.tasks import TasksService
from app.services.waste import summarize
from app.services.workflow import check_report_move, need_reason, need_text, not_in_future

MAX_PHOTOS = 3
# How far a resident may stand from a report they say is theirs. The app suggests reports within 50 m; GPS drifts.
JOIN_RADIUS_M = 100


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


EMAIL_SHAPE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def contact_and_email(contact: str | None, email: str | None) -> tuple[str | None, str | None]:
    """The web form has one box, "phone or email". When an email was typed there, keep it as the email too, so the resident
    can be written to; a phone number stays a phone number."""
    contact = (contact or "").strip() or None
    email = (email or "").strip().lower() or None
    if email is None and contact and EMAIL_SHAPE.match(contact):
        email = contact.lower()
    return contact, email


class ReportsService:
    def __init__(self, pool: asyncpg.Pool, today: date | None = None):
        self.pool = pool
        self.today = today

    def _today(self) -> date:
        return self.today or today_in_dhaka()

    # --- the public side ---------------------------------------------------------------------------------------------

    async def submit_public(self, data: ReportIn) -> Created:
        """A resident's report. At least one stored photo must show waste: that is the rule of the form."""
        return await self._create(data, by=None)

    async def _with_scans(self, reports: list[PublicReportOut]) -> list[PublicReportOut]:
        scans = await MediaRepository(self.pool).analyses_for([r.id for r in reports])
        for report in reports:
            report.ai_analysis = summarize(scans.get(report.id, []))
        return reports

    async def public_list(self) -> list[PublicReportOut]:
        return await self._with_scans(await ReportsRepository(self.pool).public_list())

    async def public_get(self, report_id: str) -> PublicReportOut:
        report = await ReportsRepository(self.pool).public_get(report_id)
        if report is None:
            raise NotFound("No such report.")
        return (await self._with_scans([report]))[0]

    async def join(self, report_id: str, data: JoinIn) -> Created:
        """A resident whose problem was already reported adds their photos to that report and follows it.

        They get their own tracking link for it; what they wrote is shown with the report, and their contact is kept for
        the update when it is fixed."""
        token = secrets.token_urlsafe(24)
        async with self.pool.acquire() as connection, connection.transaction():
            reports = ReportsRepository(connection)
            target = await reports.duplicate_target(report_id, data.location.lat, data.location.lon)
            if target is None:
                raise NotFound("No such report.")
            if target["merged_into"] or target["status"] == "rejected" or target["resolved"]:
                raise Invalid("That report is already closed. Send yours as a new report.", code="report_closed")
            if target["metres"] > JOIN_RADIUS_M:
                raise Invalid("That report is too far from your pin. Send yours as a new report.", code="too_far")
            photos = await self._checked_photos(data.photo_ids, require_waste=target["category"] == "waste_dumping")
            if await reports.lock_photos([photo["id"] for photo in photos]) != len(photos):
                raise Invalid("One of the photos was already sent. Upload it again.", code="photo_missing")
            await reports.attach_photos(report_id, [photo["id"] for photo in photos])
            await reports.mark_photo_evidence(report_id)
            await reports.add_follower(
                report_id,
                token_hash(token),
                (data.reporter_name or "").strip() or None,
                *contact_and_email(data.reporter_contact, data.reporter_email),
                (data.description or "").strip() or None,
            )
            await reports.add_history(report_id, target["status"], None, "Another resident added a photo")
            now = await reports.stage(report_id)
        return Created(
            id=report_id, tracking_token=token, stage=now["stage"], site_id=now["site_id"], site_name=now["site_name"]
        )

    async def mine(self, tokens: list[str]) -> list[MineOut]:
        """Stage and the reviewer's latest note for the holder of each tracking token. Unknown tokens are ignored."""
        hashes = [token_hash(token) for token in tokens[:50] if token.strip()]
        return await ReportsRepository(self.pool).mine(hashes) if hashes else []

    # --- the manager's side ------------------------------------------------------------------------------------------

    async def staff_list(self) -> list[StaffReportOut]:
        return await ReportsRepository(self.pool).staff_list()

    async def photo_checks_for_site(self, site_id: str) -> list[tuple[StaffReportOut, dict | None]]:
        """Each report at one water body with what the photo check found (None when no photo was scanned)."""
        # A rejected report is not evidence of anything, and a resolved one describes a problem that was cleaned up.
        reports = [
            r for r in await self.staff_list() if r.site_id == site_id and r.status != "rejected" and not r.resolved
        ]
        scans = await MediaRepository(self.pool).analyses_for([r.id for r in reports]) if reports else {}
        return [(report, summarize(scans.get(report.id, []))) for report in reports]

    async def enter_for_resident(self, by: Member, data: ReportIn) -> Created:
        """The manager enters a report for someone without a smartphone. A photo is optional."""
        return await self._create(data, by=by)

    async def review(self, by: Member, report_id: str, data: ReviewIn) -> StaffReportOut:
        async with self.pool.acquire() as connection, connection.transaction():
            reports = ReportsRepository(connection)
            current = await reports.lock(report_id)
            if current is None:
                raise NotFound("No such report.")
            field_check_done = await reports.field_check_done(report_id)
            check_report_move(
                current["status"],
                data.status,
                has_photo_evidence=current["has_photo_evidence"],
                field_check_done=field_check_done,
            )
            note = (
                need_reason(data.note, "the report is rejected")
                if data.status == "rejected"
                else (data.note or "").strip()
            )
            if data.task:
                # Verify and assign in one step: the task goes in first, so if it fails the report does not move.
                # A task on a report that is being rejected or only put under review would be work nobody approved.
                if data.status != "verified":
                    raise Invalid("A task can only be created while verifying the report.", code="task_needs_verified")
                if not can(by.app_role, "tasks.create"):
                    raise Forbidden("You cannot create tasks.")
                tasks = TasksService(self.pool, self.today)
                task = await tasks.from_report(connection, report_id, data.task)
                await tasks.create_in(connection, by, task, report_must_be_reviewed=False)
            await reports.set_status(report_id, data.status)
            await reports.add_history(report_id, data.status, by.id, note or None)
            if data.status in ("verified", "rejected") and data.status != current["status"]:
                await notify.report_update(connection, report_id, data.status, note)
        return await self._staff_one(report_id)

    async def merge(self, by: Member, report_id: str, data: MergeIn) -> StaffReportOut:
        """Folds a duplicate into the report it repeats. Its photos, followers, description and tracking link move to
        that report, and it is closed as merged, so nothing the resident sent is lost."""
        into = data.into.strip()
        if into == report_id:
            raise Invalid("A report cannot be merged into itself.", code="same_report")
        async with self.pool.acquire() as connection, connection.transaction():
            reports = ReportsRepository(connection)
            # Locked in id order, so two managers merging the same pair the other way round cannot deadlock.
            rows = {rid: await reports.duplicate_target(rid) for rid in sorted({report_id, into})}
            child, parent = rows[report_id], rows[into]
            if child is None or parent is None:
                raise NotFound("No such report.")
            if child["merged_into"] or child["status"] == "rejected":
                raise Invalid("This report is already closed.", code="report_closed")
            if parent["merged_into"] or parent["status"] == "rejected" or parent["resolved"]:
                raise Invalid("Pick a report that is still open.", code="report_closed")
            if child["has_tasks"]:
                raise Invalid(
                    "This report already has a task. Finish or cancel the task, or keep both reports.",
                    code="has_tasks",
                )
            # Its reporter joins the report, with what they wrote and when, even when there is no way to reach them.
            await reports.add_follower(
                into,
                child["tracking_token_hash"],
                child["reporter_name"],
                child["reporter_contact"],
                child["reporter_email"],
                child["description"],
                child["created_at"],
            )
            # A waste report is only backed by a photo that shows waste, the same rule as sending or joining one.
            backs = child["has_photo_evidence"] and (
                parent["category"] != "waste_dumping" or await reports.has_waste_photo(report_id)
            )
            await reports.merge(report_id, into)
            if backs:
                await reports.mark_photo_evidence(into)
            await reports.add_history(report_id, "rejected", by.id, f"Merged into {into}: the same problem")
            await reports.add_history(into, parent["status"], by.id, f"{report_id} was merged into this report")
        return await self._staff_one(into)

    # --- shared ------------------------------------------------------------------------------------------------------

    async def _staff_one(self, report_id: str) -> StaffReportOut:
        report = await ReportsRepository(self.pool).staff_get(report_id)
        if report is None:
            raise NotFound("No such report.")
        return report

    async def _checked_photos(self, photo_ids, *, require_waste: bool = True):
        """The resident's stored photos; waste dumping reports require at least one photo showing waste."""
        photos = await ReportsRepository(self.pool).photos(photo_ids)
        if len(set(photo_ids)) != len(photos):
            raise Invalid("One of the photos was not found. Upload it again.", code="photo_missing")
        if require_waste and not any(photo["has_waste"] for photo in photos):
            raise Invalid("None of your photos shows waste. Try a closer photo.", code="no_waste_in_photos")
        return photos

    async def _create(self, data: ReportIn, by: Member | None) -> Created:
        description = need_text(
            data.description, 10, "Describe what you saw (at least 10 characters).", code="description_short"
        )
        not_in_future(data.observed_at, self._today(), "date you saw it")
        repo = ReportsRepository(self.pool)

        photos = await repo.photos(data.photo_ids) if data.photo_ids else []
        if len(set(data.photo_ids)) != len(photos):
            raise Invalid("One of the photos was not found. Upload it again.", code="photo_missing")
        requires_waste = data.category == "waste_dumping"
        shows_waste = any(photo["has_waste"] for photo in photos)
        if by is None:
            if not photos:
                raise Invalid("Add at least one photo of the problem.", code="photo_needed")
            if requires_waste and not shows_waste:
                raise Invalid("None of your photos shows waste. Try a closer photo.", code="no_waste_in_photos")

        site = await repo.site_for_pin(data.location.lat, data.location.lon)
        # The resident said "this is different" to a nearby report: a hint for the manager, kept only if it is real.
        duplicate_of = (data.possible_duplicate_of or "").strip() or None
        if duplicate_of and not await repo.exists_open(duplicate_of):
            duplicate_of = None
        token = secrets.token_urlsafe(24) if by is None else None
        async with self.pool.acquire() as connection, connection.transaction():
            reports = ReportsRepository(connection)
            report_id = await reports.insert(
                site_id=site[0] if site else None,
                category=data.category,
                description=description,
                lat=data.location.lat,
                lon=data.location.lon,
                observed_at=data.observed_at,
                reporter_name=(data.reporter_name or "").strip() or None,
                reporter_contact=contact_and_email(data.reporter_contact, data.reporter_email)[0],
                reporter_email=contact_and_email(data.reporter_contact, data.reporter_email)[1],
                submitted_via="staff" if by else "web",
                entered_by=by.id if by else None,
                has_photo_evidence=(shows_waste if requires_waste else bool(photos)) if by else True,
                token_hash=token_hash(token) if token else None,
                possible_duplicate_of=duplicate_of,
            )
            if photos:
                # Two submits of the same photos (a double tap, or a retry after a lost answer) take the lock in turn;
                # the second finds them already used and fails, which rolls back its report instead of leaving one
                # with no photos.
                if await reports.lock_photos(data.photo_ids) != len(set(data.photo_ids)):
                    raise Invalid("One of the photos was already sent. Upload it again.", code="photo_missing")
                await reports.attach_photos(report_id, data.photo_ids)
            note = f"Entered by {by.name} for a resident" if by else "Report submitted"
            await reports.add_history(report_id, "pending", by.id if by else None, note)
        return Created(
            id=report_id,
            tracking_token=token,
            stage="submitted",
            site_id=site[0] if site else None,
            site_name=site[1] if site else None,
        )
