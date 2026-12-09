"""What residents can do without signing in: see the map, follow their own report, and report a problem.

Nothing here returns a reporter's name, contact or email, and rejected reports never appear. Rate limiting and the
Turnstile check on these endpoints arrive in Phase 8 (BACKEND_PLAN.md §3)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import get_pool
from app.repositories.sites import SitesRepository
from app.schemas.reports import Created, MineOut, PublicReportOut, PublicSiteOut, ReportIn
from app.services.reports import ReportsService

router = APIRouter(prefix="/public", tags=["public"])


def reports_service(request: Request) -> ReportsService:
    return ReportsService(get_pool(request))


Reports = Annotated[ReportsService, Depends(reports_service)]


@router.get("/sites", response_model=list[PublicSiteOut])
async def public_sites(request: Request):
    """Every lake's outline and its public group (stable, needs attention, not enough data)."""
    sites = await SitesRepository(get_pool(request)).all()
    return [PublicSiteOut(**site.model_dump()) for site in sites]


@router.get("/reports", response_model=list[PublicReportOut])
async def public_reports(reports: Reports):
    return await reports.public_list()


@router.get("/reports/mine", response_model=list[MineOut])
async def my_reports(
    reports: Reports, tokens: Annotated[str, Query(description="Tracking tokens, comma separated")] = ""
):
    """The stage and the reviewer's latest note, for the person who holds the tracking token."""
    return await reports.mine(tokens.split(","))


@router.get("/reports/{report_id}", response_model=PublicReportOut)
async def public_report(report_id: str, reports: Reports):
    return await reports.public_get(report_id)


@router.post("/reports", response_model=Created, status_code=201)
async def submit_report(reports: Reports, body: ReportIn):
    """Report a problem. At least one uploaded photo must show waste. The answer carries the tracking token."""
    return await reports.submit_public(body)
