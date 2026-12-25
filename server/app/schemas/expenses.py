from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.limits import NOTE_MAX, SHORT_MAX, PositiveMoney, RecordDate

Category = Literal["labor", "transport", "equipment", "waste_disposal", "other"]
ApprovalStatus = Literal["pending", "approved", "rejected"]


class TopUpRequest(BaseModel):
    amount: PositiveMoney
    reason: str = Field(max_length=NOTE_MAX)


class ExpenseIn(BaseModel):
    """A coordinator records spending on their own task; the manager can also book to a lake with no task."""

    task_id: str | None = None
    site_id: str | None = None  # only for a lake-level expense; a task's lake is used otherwise
    category: Category
    amount: PositiveMoney
    date: RecordDate
    description: str = Field(max_length=SHORT_MAX)
    receipt_media_id: UUID | None = None
    receipt_note: str | None = Field(default=None, max_length=SHORT_MAX)
    top_up: TopUpRequest | None = None


class ExpenseReviewIn(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=NOTE_MAX)


class TopUpOut(TopUpRequest):
    """`amount` is what was asked for. `granted` is what approving it added, which is more when the task had since spent
    more; null until it is approved."""

    granted: float | None = None


class ExpenseOut(BaseModel):
    id: str
    task_id: str | None
    task_title: str | None
    site_id: str
    site_name: str
    category: Category
    amount: float
    date: date
    description: str
    receipt_media_id: UUID | None
    receipt_note: str | None
    approval_status: ApprovalStatus
    auto_approved: bool
    top_up: TopUpOut | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_note: str | None
    lake_budget_added: float | None
    created_by: str | None
    created_at: datetime


class LakeBudgetRow(BaseModel):
    site_id: str
    name: str
    location: str | None
    planned: float
    actual: float
    remaining: float
    over_budget: bool
    task_count: int


class BudgetSummary(BaseModel):
    total: float
    spent: float
    pending: float
    remaining: float
    over_budget: bool
    over_budget_count: int
    lakes: list[LakeBudgetRow]
