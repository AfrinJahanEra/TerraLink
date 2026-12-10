"""Request and response shapes for satellite observations, jobs and comparisons (BACKEND_PLAN.md §3, §4b)."""

from datetime import date as date_type
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ObservationMethod = Literal["ndwi-b03-b08-v1", "ndwi-composite-v1"]


class ObservationRequestIn(BaseModel):
    site_id: str
    date: date_type
    window_days: int = Field(default=15, ge=1, le=90)
    method: ObservationMethod = "ndwi-b03-b08-v1"
    force_refresh: bool = False


class ObservationOut(BaseModel):
    id: UUID
    site_id: str
    scene_id: UUID
    stac_id: str
    acquired_at: datetime
    cloud_cover: float | None = None
    method: str
    water_area_m2: float
    uncertainty_m2: float
    valid_percent: float
    quality: str
    dw_water_area_m2: float | None = None
    rgb_media_id: UUID | None = None
    mask_media_id: UUID | None = None
    result: dict[str, Any]
    created_at: datetime


class ObservationJobOut(BaseModel):
    status: Literal["queued", "cached"]
    job_id: int | None = None
    observation: ObservationOut | None = None


class JobStatusOut(BaseModel):
    id: int
    type: str
    status: str
    attempts: int
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class ComparisonCreateIn(BaseModel):
    site_id: str
    earlier_obs_id: UUID
    later_obs_id: UUID


class ComparisonOut(BaseModel):
    id: str
    site_id: str
    earlier_obs_id: UUID
    later_obs_id: UUID
    delta_m2: float
    percent: float | None = None
    uncertainty_m2: float
    verdict: str
    reliable: bool
    season_gap_days: int | None = None
    warnings: list[str]
    saved_by: str | None = None
    saved_at: datetime
    earlier: ObservationOut | None = None
    later: ObservationOut | None = None
