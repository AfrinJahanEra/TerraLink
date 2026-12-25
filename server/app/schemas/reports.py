from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.limits import NAME_MAX, NOTE_MAX, SHORT_MAX, RecordDate
from app.schemas.tasks import TaskDraft

Category = Literal["waste_dumping", "water_pollution", "encroachment", "water_level", "other"]
ReportStatus = Literal["pending", "under_review", "verified", "rejected"]
Stage = Literal["submitted", "under_review", "verified", "action_taken", "resolved", "rejected"]


class PinIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class ReportIn(BaseModel):
    """A report from the public form, or entered by staff for a resident (BACKEND_PLAN.md §2a)."""

    category: Category
    description: str = Field(max_length=2000)
    location: PinIn
    observed_at: RecordDate
    reporter_name: str | None = Field(default=None, max_length=NAME_MAX)
    reporter_contact: str | None = Field(default=None, max_length=SHORT_MAX)
    reporter_email: str | None = Field(default=None, max_length=SHORT_MAX)
    # Media ids from the photo upload step. The photos were scanned when they were uploaded.
    photo_ids: list[UUID] = Field(default_factory=list, max_length=3)
    # The resident was shown this open report nearby and said theirs is a different problem: a hint for the manager.
    possible_duplicate_of: str | None = None


class JoinIn(BaseModel):
    """A resident adds their photos to a report already open nearby (the same problem) and follows it."""

    location: PinIn
    photo_ids: list[UUID] = Field(min_length=1, max_length=3)
    # What this resident saw, shown under the report's own description.
    description: str | None = Field(default=None, max_length=1000)
    reporter_name: str | None = Field(default=None, max_length=NAME_MAX)
    reporter_contact: str | None = Field(default=None, max_length=SHORT_MAX)
    reporter_email: str | None = Field(default=None, max_length=SHORT_MAX)


class MergeIn(BaseModel):
    """Merge this report into another report about the same problem."""

    into: str


class Created(BaseModel):
    id: str
    tracking_token: str | None
    stage: Stage
    site_id: str | None
    site_name: str | None


class TaskRef(BaseModel):
    id: str
    title: str
    status: str
    resolution: dict | None


class HistoryEntry(BaseModel):
    status: ReportStatus
    by: str
    at: datetime
    note: str | None


class Reporter(BaseModel):
    name: str | None
    contact: str | None
    email: str | None


class Follower(Reporter):
    """Another resident on the same report: they added a photo, or their report was merged into it."""

    description: str | None = None
    at: datetime | None = None


class StaffReportOut(BaseModel):
    """Everything the manager sees, including who reported it."""

    id: str
    site_id: str | None
    site_name: str | None
    category: Category
    description: str
    observed_at: date
    status: ReportStatus
    stage: Stage
    resolved: bool
    latitude: float
    longitude: float
    reporter: Reporter
    submitted_via: Literal["web", "staff"]
    entered_by: str | None
    has_photo_evidence: bool
    photo_ids: list[UUID]
    tasks: list[TaskRef]
    history: list[HistoryEntry]
    created_at: datetime
    possible_duplicate_of: str | None = None
    # Residents who added their photos to this report, or whose report was merged into it.
    followers: list[Follower] = Field(default_factory=list)


class ReporterMessageOut(BaseModel):
    """A draft message to the resident about their report, for the manager to check and send on WhatsApp."""

    message: str
    source: Literal["ai", "template"]
    # True when this server can send it through n8n (n8n/README.md); otherwise the manager opens WhatsApp themselves.
    can_send: bool = False


class WhatsAppIn(BaseModel):
    """The update the manager read and approved, for n8n to send on WhatsApp."""

    message: str = Field(min_length=1, max_length=1000)


class WhatsAppQueuedOut(BaseModel):
    queued: bool
    job_id: int


class PublicReportOut(BaseModel):
    """What the public map shows: no name, no contact, no email, and no rejected reports."""

    id: str
    site_id: str | None
    site_name: str | None
    category: Category
    observed_at: date
    stage: Stage
    latitude: float
    longitude: float
    photo_ids: list[UUID]
    # What the photo check found, in the shape the pages read (see services/waste.py). None when nothing was scanned.
    ai_analysis: dict | None = None


class MineOut(BaseModel):
    """What a resident sees about their own report: where it is, and the reviewer's latest note."""

    id: str
    stage: Stage
    note: str | None


class ReviewIn(BaseModel):
    status: ReportStatus
    note: str | None = Field(default=None, max_length=NOTE_MAX)
    # Verify and assign in one step: the task is created first, in the same transaction, so if it fails nothing changes.
    task: TaskDraft | None = None


class PublicSiteOut(BaseModel):
    id: str
    name: str
    location: str
    type: str
    area_ha: float
    center: list[float]
    outline: list[list[float]]
    holes: list[list[list[float]]]
    public_group: Literal["stable", "attention", "neutral"]
    # A lake the manager added (not one of the five reference lakes the app already knows), and what the page needs to
    # draw it.
    is_custom: bool = False
    bbox: list[float] = []
    boundary_source: str | None = None
