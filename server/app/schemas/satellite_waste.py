"""Request and response shapes for satellite waste findings and reviews (BACKEND_PLAN.md §3, §4c)."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

WasteClass = Literal["debris", "floating_vegetation", "oil"]
DetectionStatus = Literal["new", "confirmed", "dismissed"]


class WasteDetectionOut(BaseModel):
    id: UUID
    site_id: str
    site_name: str | None = None
    observation_id: UUID
    waste_class: WasteClass
    geometry: dict[str, Any]
    area_m2: float
    pixel_count: int
    mean_prob: float
    max_prob: float
    model_version: str
    status: DetectionStatus
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    task_id: str | None = None
    created_at: datetime


class WasteReviewIn(BaseModel):
    status: Literal["confirmed", "dismissed"]
    note: str | None = None


class SiteWasteOut(BaseModel):
    site_id: str
    findings: list[WasteDetectionOut]
    latest_summary: dict[str, Any] | None = None
