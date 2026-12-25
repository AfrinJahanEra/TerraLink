from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.limits import LONG_MAX, NOTE_MAX, TITLE_MAX, EstimateMoney, PositiveMoney, RecordDate

Priority = Literal["Low", "Medium", "High", "Urgent"]
TaskStatus = Literal["open", "in_progress", "blocked", "awaiting_verification", "completed", "cancelled"]
Outcome = Literal["resolved", "partial", "not_resolved"]
Origin = Literal["report", "site_review", "satellite_waste", "manual"]


class TaskIn(BaseModel):
    """Create and assign a task (BACKEND_PLAN.md §2a). The estimate becomes the task's budget."""

    title: str = Field(max_length=TITLE_MAX)
    description: str | None = Field(default=None, max_length=LONG_MAX)
    site_id: str
    report_id: str | None = None
    satellite_detection_id: UUID | None = None
    origin: Origin | None = None  # report/satellite_waste when linked, else manual unless site review says otherwise
    assignee_id: UUID
    due_date: RecordDate
    priority: Priority = "Medium"
    estimated_cost: EstimateMoney = 0
    notify_email: bool = True
    notify_calendar: bool = True


class TaskDraft(BaseModel):
    """A task proposed from a report: the report (and usually its lake) is already known."""

    title: str = Field(max_length=TITLE_MAX)
    description: str | None = Field(default=None, max_length=LONG_MAX)
    site_id: str | None = None  # needed only when the report was a pin outside every lake
    assignee_id: UUID
    due_date: RecordDate
    priority: Priority = "Medium"
    estimated_cost: EstimateMoney = 0
    notify_email: bool = True
    notify_calendar: bool = True


class PlanIn(BaseModel):
    """Assignment, deadline, estimate and notification choices. Only what is sent changes."""

    title: str | None = Field(default=None, max_length=TITLE_MAX)
    description: str | None = Field(default=None, max_length=LONG_MAX)
    assignee_id: UUID | None = None
    due_date: RecordDate | None = None
    priority: Priority | None = None
    estimated_cost: EstimateMoney | None = None
    notify_email: bool | None = None
    notify_calendar: bool | None = None


class StatusIn(BaseModel):
    status: Literal["open", "in_progress", "blocked", "cancelled"]
    reason: str | None = Field(default=None, max_length=NOTE_MAX)


class SubmissionIn(BaseModel):
    summary: str = Field(max_length=LONG_MAX)
    completed_on: RecordDate
    follow_up: str | None = Field(default=None, max_length=NOTE_MAX)
    expenses_status: str | None = Field(default=None, max_length=200)
    location: dict | None = None
    photo_ids: list[UUID] = Field(min_length=1, max_length=3)


class ReviewIn(BaseModel):
    decision: Literal["approved", "returned"]
    outcome: Outcome | None = None
    note: str | None = Field(default=None, max_length=NOTE_MAX)


class CommentIn(BaseModel):
    body: str = Field(max_length=NOTE_MAX)


class BudgetIn(BaseModel):
    amount: PositiveMoney
    reason: str | None = Field(default=None, max_length=NOTE_MAX)


class Comment(BaseModel):
    id: int
    author: str
    body: str
    at: datetime


class Activity(BaseModel):
    id: int
    kind: str
    action: str
    actor: str | None
    at: datetime


class Submission(BaseModel):
    round: int
    summary: str
    completed_on: date | None
    follow_up: str | None
    expenses_status: str | None
    location: dict | None
    ai_precheck: dict | list | None
    submitted_by: str
    submitted_by_id: UUID
    submitted_at: datetime
    decision: Literal["pending", "approved", "returned"]
    review_note: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    photo_ids: list[UUID]


class TopUp(BaseModel):
    amount: float
    reason: str | None
    expense_id: str | None
    at: datetime


class TaskOut(BaseModel):
    id: str
    title: str
    description: str | None
    site_id: str
    site_name: str
    report_id: str | None
    satellite_detection_id: UUID | None = None
    origin: str
    assignee_id: UUID | None
    assignee: str | None
    assignee_initials: str | None
    assigned_by: str | None
    assigned_at: datetime | None
    due_date: date | None
    priority: Priority
    status: TaskStatus
    overdue: bool
    estimated_cost: float
    extra_budget: float
    budget: float
    actual_cost: float
    pending_cost: float
    remaining_budget: float
    blocked_reason: str | None
    cancel_reason: str | None
    notify_email: bool
    notify_calendar: bool
    resolution: dict | None
    last_return: dict | None
    completed_at: datetime | None
    created_at: datetime
    comments: list[Comment]
    activity: list[Activity]
    submissions: list[Submission]
    top_ups: list[TopUp]
