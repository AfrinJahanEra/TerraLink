from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_pool, require_permission
from app.schemas.sites import BudgetIn, DecisionIn, SiteBudgetOut, SiteCreateIn, SiteOut
from app.schemas.team import Member
from app.services.sites import SitesService

router = APIRouter(prefix="/sites", tags=["sites"])


def service(request: Request) -> SitesService:
    return SitesService(get_pool(request))


Sites = Annotated[SitesService, Depends(service)]
Viewer = Annotated[Member, Depends(require_permission("sites.view"))]


@router.get("", response_model=list[SiteOut])
async def list_sites(_: Viewer, sites: Sites):
    """Every water body with its shown status, open reports and latest decision."""
    return await sites.list()


@router.post("", response_model=SiteOut, status_code=201)
async def add_site(
    manager: Annotated[Member, Depends(require_permission("sites.add"))], sites: Sites, body: SiteCreateIn
):
    """Add a water body from an outline drawn on the map. The server works out the area, centre and starting status."""
    return await sites.create(manager, body)


@router.get("/{site_id}", response_model=SiteOut)
async def get_site(site_id: str, _: Viewer, sites: Sites):
    return await sites.get(site_id)


@router.post("/{site_id}/decisions", response_model=SiteOut, status_code=201)
async def record_decision(
    site_id: str,
    manager: Annotated[Member, Depends(require_permission("sites.decide"))],
    sites: Sites,
    body: DecisionIn,
):
    """The manager's call on a lake: needs review, confirmed for follow-up, or inconclusive. Kept as history."""
    return await sites.decide(manager, site_id, body)


@router.put("/{site_id}/budget", response_model=SiteBudgetOut)
async def set_budget(
    site_id: str,
    manager: Annotated[Member, Depends(require_permission("budget.edit"))],
    sites: Sites,
    body: BudgetIn,
):
    return await sites.set_budget(manager, site_id, body)
