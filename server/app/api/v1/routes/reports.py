from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_pool, require_permission
from app.schemas.reports import Created, ReportIn, ReviewIn, StaffReportOut
from app.schemas.tasks import TaskDraft, TaskOut
from app.schemas.team import Member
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


@router.post("/{report_id}/review", response_model=StaffReportOut)
async def review_report(
    report_id: str,
    manager: Annotated[Member, Depends(require_permission("community.review"))],
    reports: Reports,
    body: ReviewIn,
):
    """Move a report through review: under_review, verified, rejected (with a reason) or back to under_review."""
    return await reports.review(manager, report_id, body)


@router.post("/{report_id}/tasks", response_model=TaskOut, status_code=201)
async def task_from_report(
    report_id: str,
    request: Request,
    manager: Annotated[Member, Depends(require_permission("tasks.create"))],
    body: TaskDraft,
):
    """Create a task from a report under review or verified, such as a field check of a report with no photo."""
    return await TasksService(get_pool(request)).create_from_report(manager, report_id, body)
