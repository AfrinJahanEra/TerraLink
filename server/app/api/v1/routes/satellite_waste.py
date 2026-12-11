"""Satellite waste findings and manager review endpoints (BACKEND_PLAN.md §3, §4c)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import get_pool, require_permission
from app.schemas.satellite_waste import SiteWasteOut, WasteDetectionOut, WasteReviewIn
from app.schemas.team import Member
from app.services.satellite_waste import SatelliteWasteService

site_waste_router = APIRouter(prefix="/sites", tags=["satellite-waste"])
waste_router = APIRouter(prefix="/satellite-waste", tags=["satellite-waste"])


def service(request: Request) -> SatelliteWasteService:
    return SatelliteWasteService(get_pool(request))


Waste = Annotated[SatelliteWasteService, Depends(service)]
SiteViewer = Annotated[Member, Depends(require_permission("sites.view"))]
Reviewer = Annotated[Member, Depends(require_permission("satellite_waste.review"))]


@site_waste_router.get("/{site_id}/satellite-waste", response_model=SiteWasteOut)
async def list_site_satellite_waste(
    site_id: str,
    _: SiteViewer,
    waste: Waste,
    include_oil: bool = Query(default=False),
):
    """Satellite waste findings and latest per-class summary for a lake. Oil is hidden unless asked for."""
    return await waste.list_for_site(site_id, include_oil=include_oil)


@waste_router.post("/{detection_id}/review", response_model=WasteDetectionOut)
async def review_satellite_waste(
    detection_id: UUID,
    manager: Reviewer,
    waste: Waste,
    body: WasteReviewIn,
):
    """Confirm or dismiss a satellite waste finding. Dismissing requires a note."""
    return await waste.review(manager, detection_id, body)
