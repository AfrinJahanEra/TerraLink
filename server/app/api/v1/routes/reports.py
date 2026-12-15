from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile

from app.api.deps import get_media, get_pool, require_permission
from app.api.v1.routes.media import read_upload
from app.integrations.gemini import GeminiMessageWriter
from app.integrations.n8n import N8nWhatsApp
from app.schemas.media import ScanOut
from app.schemas.reports import (
    Created,
    MergeIn,
    ReporterMessageOut,
    ReportIn,
    ReviewIn,
    StaffReportOut,
    WhatsAppIn,
    WhatsAppQueuedOut,
)
from app.schemas.tasks import TaskDraft, TaskOut
from app.schemas.team import Member
from app.services import whatsapp
from app.services.media import MediaService
from app.services.reporter_message import ReporterMessageService
from app.services.reports import ReportsService
from app.services.tasks import TasksService

router = APIRouter(prefix="/reports", tags=["reports"])


def service(request: Request) -> ReportsService:
    return ReportsService(get_pool(request))


Reports = Annotated[ReportsService, Depends(service)]


@router.get("", response_model=list[StaffReportOut])
async def list_reports(_: Annotated[Member, Depends(require_permission("community.view"))], reports: Reports):
    """Pending and under-review reports first, then the rest, newest first. Includes who reported."""
    return await reports.staff_list()


@router.post("", response_model=Created, status_code=201)
async def enter_report(
    manager: Annotated[Member, Depends(require_permission("community.enter"))], reports: Reports, body: ReportIn
):
    """Enter a report for a resident without a smartphone. The photo is optional."""
    return await reports.enter_for_resident(manager, body)


@router.post("/photos", response_model=ScanOut, status_code=201)
async def scan_photo_for_resident(
    member: Annotated[Member, Depends(require_permission("community.enter"))],
    media: Annotated[MediaService, Depends(get_media)],
    photo: Annotated[UploadFile, File()],
):
    """A photo a resident handed over at the office: checked like any other. Its id goes in the report's `photo_ids`."""
    return await media.scan_report_photo(await read_upload(photo), by=member)


@router.post("/{report_id}/review", response_model=StaffReportOut)
async def review_report(
    report_id: str,
    manager: Annotated[Member, Depends(require_permission("community.review"))],
    reports: Reports,
    body: ReviewIn,
):
    """Move a report through review: under_review, verified, rejected (with a reason) or back to under_review."""
    return await reports.review(manager, report_id, body)


@router.post("/{report_id}/merge", response_model=StaffReportOut)
async def merge_report(
    report_id: str,
    manager: Annotated[Member, Depends(require_permission("community.review"))],
    reports: Reports,
    body: MergeIn,
):
    """Fold a duplicate into the report it repeats. Its photos, followers and tracking link move there."""
    return await reports.merge(manager, report_id, body)


@router.post("/{report_id}/reporter-message", response_model=ReporterMessageOut)
async def draft_reporter_message(
    report_id: str,
    request: Request,
    _: Annotated[Member, Depends(require_permission("community.review"))],
):
    """An AI-written Bangla + English update for the resident, about their lake and report, to send on WhatsApp.

    Falls back to a fixed template without a Gemini key. Gemini never sees who reported or what they wrote."""
    settings = request.app.state.settings
    writer = GeminiMessageWriter.from_settings(settings)
    draft = await ReporterMessageService(get_pool(request), writer, settings.app_url).draft(report_id)
    return draft.model_copy(update={"can_send": N8nWhatsApp.from_settings(settings).configured})


@router.post("/{report_id}/whatsapp", response_model=WhatsAppQueuedOut, status_code=202)
async def send_reporter_whatsapp(
    report_id: str,
    request: Request,
    _: Annotated[Member, Depends(require_permission("community.review"))],
    body: WhatsAppIn,
):
    """Hand the update the manager has read to n8n, which sends it on WhatsApp (n8n/README.md). The worker reads the
    resident's number from the report when it sends; 409 when this server has no n8n webhook set up."""
    sender = N8nWhatsApp.from_settings(request.app.state.settings)
    return await whatsapp.queue_update(get_pool(request), sender, report_id, body.message)


@router.post("/{report_id}/tasks", response_model=TaskOut, status_code=201)
async def task_from_report(
    report_id: str,
    request: Request,
    manager: Annotated[Member, Depends(require_permission("tasks.create"))],
    body: TaskDraft,
):
    """Create a task from a report under review or verified, such as a field check of a report with no photo."""
    return await TasksService(get_pool(request)).create_from_report(manager, report_id, body)
