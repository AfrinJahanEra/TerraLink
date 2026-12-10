"""Community reports: the public form, staff entry for residents without a smartphone, and the manager's review."""

import hashlib
import secrets
from datetime import date

import asyncpg

from app.core.clock import today_in_dhaka
from app.core.errors import Forbidden, Invalid, NotFound
from app.core.permissions import can
from app.repositories.media import MediaRepository
from app.repositories.reports import ReportsRepository
from app.schemas.reports import Created, MineOut, PublicReportOut, ReportIn, ReviewIn, StaffReportOut
from app.schemas.team import Member
from app.services.tasks import TasksService
from app.services.waste import summarize
from app.services.workflow import check_report_move, need_reason, need_text, not_in_future

MAX_PHOTOS = 3


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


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

    async def mine(self, tokens: list[str]) -> list[MineOut]:
        """Stage and the reviewer's latest note for the holder of each tracking token. Unknown tokens are ignored."""
        hashes = [token_hash(token) for token in tokens[:50] if token.strip()]
        return await ReportsRepository(self.pool).mine(hashes) if hashes else []

    # --- the manager's side ------------------------------------------------------------------------------------------

    async def staff_list(self) -> list[StaffReportOut]:
        return await ReportsRepository(self.pool).staff_list()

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
                if not can(by.app_role, "tasks.create"):
                    raise Forbidden("You cannot create tasks.")
                tasks = TasksService(self.pool, self.today)
                task = await tasks.from_report(connection, report_id, data.task)
                await tasks.create_in(connection, by, task, report_must_be_reviewed=False)
            await reports.set_status(report_id, data.status)
            await reports.add_history(report_id, data.status, by.id, note or None)
        return await self._staff_one(report_id)

    # --- shared ------------------------------------------------------------------------------------------------------

    async def _staff_one(self, report_id: str) -> StaffReportOut:
        report = await ReportsRepository(self.pool).staff_get(report_id)
        if report is None:
            raise NotFound("No such report.")
        return report

    async def _create(self, data: ReportIn, by: Member | None) -> Created:
        description = need_text(
            data.description, 10, "Describe what you saw (at least 10 characters).", code="description_short"
        )
        not_in_future(data.observed_at, self._today(), "date you saw it")
        repo = ReportsRepository(self.pool)

        photos = await repo.photos(data.photo_ids) if data.photo_ids else []
        if len(set(data.photo_ids)) != len(photos):
            raise Invalid("One of the photos was not found. Upload it again.", code="photo_missing")
        shows_waste = any(photo["has_waste"] for photo in photos)
        if by is None:
            if not photos:
                raise Invalid("Add at least one photo of the problem.", code="photo_needed")
            if not shows_waste:
                raise Invalid("None of your photos shows waste. Try a closer photo.", code="no_waste_in_photos")

        site = await repo.site_for_pin(data.location.lat, data.location.lon)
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
                reporter_contact=(data.reporter_contact or "").strip() or None,
                reporter_email=(data.reporter_email or "").strip().lower() or None,
                submitted_via="staff" if by else "web",
                entered_by=by.id if by else None,
                has_photo_evidence=shows_waste if by else True,
                token_hash=token_hash(token) if token else None,
            )
            if photos:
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
