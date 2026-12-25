from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.limits import (
    MAX_HOLES,
    MAX_OUTLINE_POINTS,
    NAME_MAX,
    NOTE_MAX,
    SHORT_MAX,
    BudgetMoney,
    PointIn,
)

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

    name: str = Field(max_length=NAME_MAX)
    name_bn: str | None = Field(default=None, max_length=NAME_MAX)
    location: str = Field(max_length=SHORT_MAX)
    type: SiteType = "lake"
    authority: list[str] = Field(default_factory=list, max_length=20)
    outline: list[PointIn] = Field(max_length=MAX_OUTLINE_POINTS)
    holes: list[list[PointIn]] = Field(default_factory=list, max_length=MAX_HOLES)
    status: StartingStatus | None = None
    review_note: str | None = Field(default=None, max_length=NOTE_MAX)
    planned_budget: BudgetMoney | None = None
    baseline_media_id: str | None = None


class SiteUpdateIn(BaseModel):
    """What can change about a lake the manager added. The outline is fixed once drawn; the rest can be corrected."""

    name: str | None = Field(default=None, max_length=NAME_MAX)
    name_bn: str | None = Field(default=None, max_length=NAME_MAX)
    location: str | None = Field(default=None, max_length=SHORT_MAX)
    type: SiteType | None = None
    authority: list[str] | None = Field(default=None, max_length=20)
    review_note: str | None = Field(default=None, max_length=NOTE_MAX)


class DecisionRevokeIn(BaseModel):
    reason: str = Field(max_length=NOTE_MAX)


class DecisionIn(BaseModel):
    status: DecisionStatus
    note: str = Field(max_length=NOTE_MAX)


class BudgetIn(BaseModel):
    planned: BudgetMoney
    reason: str | None = Field(default=None, max_length=NOTE_MAX)


class SiteBudgetOut(BaseModel):
    site_id: str
    planned: float
    actual: float
    remaining: float
    over_budget: bool
