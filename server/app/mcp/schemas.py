"""What each MCP tool may send out: the privacy allow-list (docs/MCP.md).

Tools build these models field by field from the service results, so a column added to the database later stays on
the server until someone adds it here on purpose. Nothing here holds a reporter's name, email or phone number, and
free text written by residents (report descriptions) is left out because it can contain them.
Money is in Bangladeshi taka (BDT). Areas are hectares unless a name says otherwise.
"""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class Decision(BaseModel):
    status: str
    note: str
    decided_at: datetime


class Lake(BaseModel):
    id: str = Field(description="Use this id, or the lake's name, when asking about one lake.")
    name: str
    name_bn: str | None = Field(description="Name in Bangla.")
    location: str
    type: str = Field(description="lake, pond, canal, river or wetland")
    area_ha: float
    status: str = Field(description="Current status, e.g. needs_review, reported_issue, no_change.")
    open_reports: int = Field(description="Residents' reports that are not closed yet.")
    planned_budget_bdt: float
    review_note: str | None
    latest_decision: Decision | None
    center_lat_lon: list[float] = Field(description="[latitude, longitude]")
    outline_geojson: dict[str, Any] | None = Field(
        default=None,
        description="The lake's outline as a GeoJSON Polygon ([longitude, latitude] pairs). "
        "Only when one lake is asked for.",
    )


class LakeInfo(BaseModel):
    summary: str
    count: int
    lakes: list[Lake]


class Comparison(BaseModel):
    id: str
    earlier_date: date | None
    later_date: date | None
    earlier_water_ha: float | None
    later_water_ha: float | None
    change_ha: float = Field(description="Later minus earlier open water. Negative means water was lost.")
    change_percent: float | None
    uncertainty_ha: float = Field(description="A change smaller than this cannot be told from noise.")
    verdict: str
    reliable: bool
    season_gap_days: int | None = Field(description="Days between the two seasons; big gaps mix wet and dry months.")
    warnings: list[str]
    saved_at: datetime


class SatelliteAnalysis(BaseModel):
    summary: str
    lake_id: str
    lake_name: str
    count: int
    comparisons: list[Comparison]


class SatelliteFinding(BaseModel):
    id: str
    waste_class: str = Field(description="debris, floating_vegetation or oil")
    area_m2: float
    mean_probability: float
    status: str = Field(description="new, confirmed or dismissed by the manager")
    task_id: str | None
    found_at: datetime


class PhotoCheck(BaseModel):
    report_id: str
    category: str
    observed_on: date
    stage: str
    has_waste: bool
    severity: str | None
    confidence: float
    waste_types: list[str]
    ai_summary: str
    recommendation: str


class WasteDetection(BaseModel):
    summary: str
    lake_id: str
    lake_name: str
    satellite_findings: list[SatelliteFinding]
    photo_checks: list[PhotoCheck]


class Task(BaseModel):
    id: str
    title: str
    lake_id: str
    lake_name: str
    status: str
    priority: str
    due_date: date | None
    overdue: bool
    assignee: str | None = Field(description="The team member the task is assigned to.")
    budget_bdt: float
    actual_cost_bdt: float
    remaining_budget_bdt: float
    blocked_reason: str | None
    completed_at: datetime | None


class ProjectTasks(BaseModel):
    summary: str
    total: int = Field(description="Tasks that match, before the limit.")
    shown: int
    tasks: list[Task]


class LakeCosts(BaseModel):
    lake_id: str
    lake_name: str
    planned_bdt: float
    spent_bdt: float
    remaining_bdt: float
    over_budget: bool
    task_count: int


class ProjectCosts(BaseModel):
    summary: str
    currency: str = "BDT"
    planned_total_bdt: float
    spent_bdt: float = Field(description="Approved expenses.")
    committed_to_open_tasks_bdt: float = Field(
        description="Money still set aside for unfinished tasks: each one's budget less what it has used so far."
    )
    remaining_bdt: float = Field(description="Planned less spent. Negative means over budget.")
    over_budget_count: int
    lakes: list[LakeCosts]
