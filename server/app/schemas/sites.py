from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SiteType = Literal["lake", "pond", "canal", "river", "wetland"]
StartingStatus = Literal["needs_review", "reported_issue", "no_change", "insufficient_data"]
DecisionStatus = Literal["needs_review", "confirmed", "inconclusive"]
Point = list[float]  # [lat, lon]


class DecisionOut(BaseModel):
    status: DecisionStatus
    note: str
    decided_by: str | None
    decided_at: datetime


class SiteOut(BaseModel):
    id: str
    name: str
    name_bn: str | None
    location: str
    type: SiteType
    authority: list[str]
    area_ha: float
    center: Point
    bbox: list[float]
    image_box: list[float] | None
    outline: list[Point]
    holes: list[list[Point]]
    status: str
    public_group: Literal["stable", "attention", "neutral"]
    open_reports: int
    review_note: str | None
    boundary_source: str | None
    boundary_verified: bool
    is_custom: bool
    planned_budget: float
    decision: DecisionOut | None


class SiteCreateIn(BaseModel):
    """What the 'add a water body' dialog sends (BACKEND_PLAN.md §2b). The server repeats the dialog's checks."""

    name: str
    name_bn: str | None = None
    location: str
    type: SiteType = "lake"
    authority: list[str] = Field(default_factory=list)
    outline: list[Point]
    holes: list[list[Point]] = Field(default_factory=list)
    status: StartingStatus | None = None
    review_note: str | None = None
    planned_budget: float | None = None
    baseline_media_id: str | None = None


class DecisionIn(BaseModel):
    status: DecisionStatus
    note: str


class BudgetIn(BaseModel):
    planned: float
    reason: str | None = None


class SiteBudgetOut(BaseModel):
    site_id: str
    planned: float
    actual: float
    remaining: float
    over_budget: bool
