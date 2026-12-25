"""Expenses and lake budgets (BACKEND_PLAN.md §2a): auto-approve within a task's budget, otherwise ask for a top-up."""

from datetime import UTC, date, datetime

import asyncpg

from app.core.clock import today_in_dhaka
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.core.money import taka
from app.repositories.expenses import ExpensesRepository
from app.repositories.sites import SitesRepository
from app.repositories.tasks import TasksRepository
from app.schemas.expenses import BudgetSummary, ExpenseIn, ExpenseOut, ExpenseReviewIn
from app.schemas.team import Member
from app.services import notify
from app.services import workflow as w

AUTO_NOTE = "Within the task budget, accepted automatically."


class ExpensesService:
    def __init__(self, pool: asyncpg.Pool, today: date | None = None):
        self.pool = pool
        self.today = today

    async def list(self, member: Member, *, task_id=None, site_id=None, status=None) -> list[ExpenseOut]:
        own = member.id if member.app_role == "coordinator" else None
        return await ExpensesRepository(self.pool).all(member_id=own, task_id=task_id, site_id=site_id, status=status)

    async def summary(self) -> BudgetSummary:
        return await ExpensesRepository(self.pool).summary()

    async def add(self, by: Member, data: ExpenseIn) -> ExpenseOut:
        is_manager = by.app_role == "manager"
        if not data.amount > 0:
            raise Invalid("Enter an amount above zero.", code="amount_needed")
        amount = round(data.amount, 2)
        description = w.need_text(
            data.description, 3, "Describe what the money was spent on.", code="description_short"
        )
        w.not_in_future(data.date, self.today or today_in_dhaka(), "expense date")

        async with self.pool.acquire() as connection, connection.transaction():
            repo = ExpensesRepository(connection)
            if data.task_id:
                task = await repo.task(data.task_id)
                if task is None:
                    raise NotFound("No such task.")
                if not is_manager and task["assignee_id"] != by.id:
                    raise Forbidden("You cannot record expenses for this task.")
                w.no_new_spending(task["status"])
                site_id = task["site_id"]
                remaining = max(0.0, round(task["remaining"] - task["pending_reserved"], 2))
            else:
                if not is_manager:
                    raise Invalid("Choose an open task for this expense.", code="task_needed")
                if not data.site_id or not await repo.site_exists(data.site_id):
                    raise NotFound("Choose the water body for this expense.")
                site_id, remaining = data.site_id, float("inf")
            if not is_manager and not data.receipt_media_id:
                raise Invalid("Add a photo of the receipt.", code="receipt_needed")
            if data.receipt_media_id and not await repo.receipt_ok(data.receipt_media_id, by.id):
                raise Invalid("The receipt photo was not found. Upload it again.", code="receipt_missing")

            top_up = data.top_up
            verdict = w.expense_verdict(
                is_manager=is_manager,
                amount=amount,
                remaining=remaining,
                topup_amount=top_up.amount if top_up else None,
                topup_reason=top_up.reason if top_up else None,
            )
            approved = verdict == "approved"
            if approved:
                # Lock the lake's plan before reading its position, so two expenses at once warn the managers once.
                await SitesRepository(connection).planned_for_update(site_id)
                before = await repo.lake_position(site_id)
            expense_id = await repo.insert(
                {
                    "task_id": data.task_id,
                    "site_id": site_id,
                    "category": data.category,
                    "amount": amount,
                    "date": data.date,
                    "description": description,
                    "receipt_media_id": data.receipt_media_id,
                    "receipt_note": (data.receipt_note or "").strip() or None,
                    "approval_status": verdict,
                    "auto_approved": approved and not is_manager,
                    "topup_amount": None if approved else round(top_up.amount, 2),
                    "topup_reason": None if approved else top_up.reason.strip(),
                    "reviewed_by": by.id if is_manager else None,
                    "reviewed_at": datetime.now(UTC) if approved else None,
                    "review_note": AUTO_NOTE if approved and not is_manager else None,
                    "created_by": by.id,
                }
            )
            if data.task_id:
                tasks = TasksRepository(connection)
                text = f"Expense {expense_id} of {taka(amount)} added" + (
                    "" if approved else " (waiting for extra budget approval)"
                )
                # A manager's expense is approved whatever it costs, but the books must still add up: when it goes past
                # what the task has left, the task's budget is raised by the shortfall, as approving a request does.
                shortfall = (
                    round(amount - max(float(task["remaining"]), 0.0), 2) if is_manager and data.task_id else 0.0
                )
                if shortfall > 0:
                    await tasks.add_top_up(
                        data.task_id,
                        shortfall,
                        f"Raised to cover expense {expense_id} entered by the manager",
                        expense_id,
                    )
                    text += f"; task budget raised by {taka(shortfall)} to cover it"
                await tasks.add_activity(data.task_id, "expense", by.id, text)
            if approved:
                await notify.overspend(connection, site_id, before, await repo.lake_position(site_id))
        return await self.get(expense_id)

    async def review(self, by: Member, expense_id: str, data: ExpenseReviewIn) -> ExpenseOut:
        """Approving a request raises the task's budget by what was asked, and the lake's if it can't cover it."""
        approved = data.decision == "approved"
        note = (data.note or "").strip()
        if not approved:
            note = w.need_reason(note, "the expense is rejected")
        async with self.pool.acquire() as connection, connection.transaction():
            repo = ExpensesRepository(connection)
            expense = await repo.lock(expense_id)
            if expense is None:
                raise NotFound("No such expense.")
            if expense["approval_status"] != "pending":
                raise Conflict(f"This expense is already {expense['approval_status']}.", code="already_decided")
            amount = float(expense["amount"])
            lake_added = 0.0
            approved_topup = 0.0
            if approved:
                task = (
                    await repo.task(expense["task_id"]) if expense["task_id"] else None
                )  # task before lake, same lock order as adding an expense
                if task is not None and task["status"] in w.TASK_CLOSED:
                    raise Conflict(
                        f"This task is {task['status']}, so its requests can no longer be approved. Reject this one.",
                        code="task_closed",
                    )
                sites = SitesRepository(connection)
                # Lock the lake's plan first, then read its position, so two approvals cannot both think there is room.
                planned = await sites.planned_for_update(expense["site_id"])
                position = await repo.lake_position(expense["site_id"])
                lake_added = round(max(0.0, position["actual"] + amount - planned), 2)
                if lake_added > 0:
                    await sites.set_planned(
                        expense["site_id"], round(planned + lake_added, 2), by.id,
                        f"Raised to cover expense {expense_id}", planned,
                        kind="topup_approved", expense_id=expense_id,
                    )  # fmt: skip
                if expense["topup_amount"] and expense["task_id"]:
                    shortfall = max(0.0, round(task["actual_cost"] + amount - task["budget"], 2)) if task else 0.0
                    approved_topup = round(max(float(expense["topup_amount"]), shortfall), 2)
                    await TasksRepository(connection).add_top_up(
                        expense["task_id"], approved_topup, expense["topup_reason"], expense_id
                    )
            await repo.decide(expense_id, data.decision, by.id, note or None, lake_added)
            if expense["task_id"]:
                text = self._activity(expense, approved, note, approved_topup)
                await TasksRepository(connection).add_activity(expense["task_id"], "expense", by.id, text)
            await notify.expense_decided(connection, expense_id, by.id)
        return await self.get(expense_id)

    @staticmethod
    def _activity(expense, approved: bool, note: str, granted: float) -> str:
        suffix = f": {note}" if note else ""
        if approved and granted:
            return f"Extra budget of {taka(granted)} approved with expense {expense['id']}{suffix}"
        extra = " with its extra-budget request" if expense["topup_amount"] and not approved else ""
        return f"Expense {expense['id']} {'approved' if approved else 'rejected'}{extra}{suffix}"

    async def get(self, expense_id: str) -> ExpenseOut:
        expense = await ExpensesRepository(self.pool).get(expense_id)
        if expense is None:
            raise NotFound("No such expense.")
        return expense

    async def get_for(self, member: Member, expense_id: str) -> ExpenseOut:
        expense = await self.get(expense_id)
        if member.app_role == "coordinator":
            mine = await self.pool.fetchval(
                """select 1 from expenses e left join tasks t on t.id = e.task_id
                   where e.id = $1 and (t.assignee_id = $2 or e.created_by = $2)""",
                expense_id, member.id,
            )  # fmt: skip
            if not mine:
                raise NotFound("No such expense.")
        return expense
