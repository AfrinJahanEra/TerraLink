from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_pool, require_permission
from app.schemas.expenses import BudgetSummary, ExpenseIn, ExpenseOut, ExpenseReviewIn
from app.schemas.team import Member
from app.services.expenses import ExpensesService

router = APIRouter(prefix="/expenses", tags=["expenses"])
budget_router = APIRouter(prefix="/budget", tags=["budget"])


def service(request: Request) -> ExpensesService:
    return ExpensesService(get_pool(request))


Expenses = Annotated[ExpensesService, Depends(service)]


def needs(permission: str):
    return Annotated[Member, Depends(require_permission(permission))]


@router.get("", response_model=list[ExpenseOut])
async def list_expenses(
    member: needs("expenses.add"),
    expenses: Expenses,
    task_id: str | None = None,
    site_id: str | None = None,
    status: Literal["pending", "approved", "rejected"] | None = None,
):
    """The manager sees every expense; a coordinator sees those on their own tasks."""
    return await expenses.list(member, task_id=task_id, site_id=site_id, status=status)


@router.post("", response_model=ExpenseOut, status_code=201)
async def add_expense(member: needs("expenses.add"), expenses: Expenses, body: ExpenseIn):
    """Within the task's budget it is accepted at once; above it the coordinator asks for extra, the manager decides."""
    return await expenses.add(member, body)


@router.get("/{expense_id}", response_model=ExpenseOut)
async def get_expense(expense_id: str, member: needs("expenses.add"), expenses: Expenses):
    return await expenses.get_for(member, expense_id)


@router.post("/{expense_id}/review", response_model=ExpenseOut)
async def review_expense(
    expense_id: str, manager: needs("expenses.approve"), expenses: Expenses, body: ExpenseReviewIn
):
    return await expenses.review(manager, expense_id, body)


@budget_router.get("/summary", response_model=BudgetSummary)
async def budget_summary(_: needs("budget.view"), expenses: Expenses):
    """Every lake's plan, spending and what is left, with the totals."""
    return await expenses.summary()
