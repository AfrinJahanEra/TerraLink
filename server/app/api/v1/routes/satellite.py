"""Satellite observation, job polling and comparison endpoints (BACKEND_PLAN.md §3, §4b)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import get_pool, require_permission
from app.schemas.satellite import (
    ComparisonCreateIn,
    ComparisonOut,
    JobStatusOut,
    ObservationJobOut,
    ObservationOut,
    ObservationRequestIn,
)
from app.schemas.team import Member
from app.services.satellite import SatelliteService

router = APIRouter(prefix="/satellite", tags=["satellite"])
site_comparisons_router = APIRouter(prefix="/sites", tags=["satellite"])


def service(request: Request) -> SatelliteService:
    return SatelliteService(get_pool(request), request.app.state.storage)


Satellite = Annotated[SatelliteService, Depends(service)]
Runner = Annotated[Member, Depends(require_permission("measurement.run"))]
Saver = Annotated[Member, Depends(require_permission("measurement.save"))]
SiteViewer = Annotated[Member, Depends(require_permission("sites.view"))]


@router.post("/observations", response_model=ObservationJobOut)
async def request_observation(
    member: Runner,
    sat: Satellite,
    body: ObservationRequestIn,
    response: Response,
):
    """Returns a cached Sentinel-2 observation if available, otherwise enqueues a background job."""
    outcome = await sat.request_observation(member, body)
    response.status_code = 200 if outcome.status == "cached" else 202
    return outcome


@router.get("/jobs/{job_id}", response_model=JobStatusOut)
async def get_job(job_id: int, _: Runner, sat: Satellite):
    """Poll the status and result of a queued satellite job."""
    return await sat.get_job(job_id)


@router.get("/observations/{observation_id}", response_model=ObservationOut)
async def get_observation(observation_id: UUID, _: Runner, sat: Satellite):
    """Fetch a stored satellite observation by ID."""
    return await sat.get_observation(observation_id)


@router.post("/comparisons", response_model=ComparisonOut, status_code=201)
async def save_comparison(member: Saver, sat: Satellite, body: ComparisonCreateIn):
    """Compute and save a water-area comparison between two observations of the same site."""
    return await sat.save_comparison(member, body)


@site_comparisons_router.get("/{site_id}/comparisons", response_model=list[ComparisonOut])
async def list_site_comparisons(site_id: str, _: SiteViewer, sat: Satellite):
    """Every saved satellite comparison for one water body, newest first."""
    return await sat.list_comparisons(site_id)
