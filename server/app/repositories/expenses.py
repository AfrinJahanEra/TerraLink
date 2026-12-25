from uuid import UUID

from app.schemas.expenses import BudgetSummary, ExpenseOut, LakeBudgetRow, TopUpOut

SELECT_EXPENSES = """
select e.id, e.task_id, t.title as task_title, e.site_id, s.name as site_name, e.category, e.amount::float8 as amount,
       e.date, e.description, e.receipt_media_id, e.receipt_note, e.approval_status, e.auto_approved,
       e.topup_amount::float8 as topup_amount, e.topup_reason,
       (select sum(u.amount) from task_budget_topups u where u.expense_id = e.id)::float8 as topup_granted, rv.name as reviewed_by, e.reviewed_at, e.review_note,
       e.lake_budget_added::float8 as lake_budget_added, cb.name as created_by, e.created_at
from expenses e
join sites s on s.id = e.site_id
left join tasks t on t.id = e.task_id
left join team_members rv on rv.id = e.reviewed_by
left join team_members cb on cb.id = e.created_by
"""


def to_expense(row) -> ExpenseOut:
    values = dict(row)
    amount, reason = values.pop("topup_amount"), values.pop("topup_reason")
    granted = values.pop("topup_granted")
    top_up = TopUpOut(amount=amount, reason=reason or "", granted=granted) if amount else None
    return ExpenseOut(**values, top_up=top_up)


class ExpensesRepository:
    """Expenses and the lake budget figures. `db` is a Pool or, inside a transaction, a Connection."""

    def __init__(self, db):
        self.db = db

    async def all(self, *, member_id: UUID | None = None, task_id=None, site_id=None, status=None) -> list[ExpenseOut]:
        """A coordinator (member_id given) sees expenses on their own tasks and ones they entered."""
        where, args = [], []
        for clause, value in (
            ("(t.assignee_id = ${n} or e.created_by = ${n})", member_id),
            ("e.task_id = ${n}", task_id),
            ("e.site_id = ${n}", site_id),
            ("e.approval_status = ${n}", status),
        ):
            if value is not None:
                args.append(value)
                where.append(clause.replace("${n}", f"${len(args)}"))
        sql = SELECT_EXPENSES + (" where " + " and ".join(where) if where else "") + " order by e.date desc, e.id desc"
        return [to_expense(row) for row in await self.db.fetch(sql, *args)]

    async def get(self, expense_id: str) -> ExpenseOut | None:
        row = await self.db.fetchrow(SELECT_EXPENSES + " where e.id = $1", expense_id)
        return to_expense(row) if row else None

    async def lock(self, expense_id: str):
        return await self.db.fetchrow("select * from expenses where id = $1 for update", expense_id)

    async def task(self, task_id: str):
        """The task with its money position, locked so two expenses cannot both spend the last of its budget."""
        await self.db.execute("select 1 from tasks where id = $1 for update", task_id)
        return await self.db.fetchrow(
            """select t.id, t.site_id, t.assignee_id, t.status,
                      t.budget::float8 as budget, t.actual_cost::float8 as actual_cost,
                      t.remaining_budget::float8 as remaining,
                      coalesce((
                        select sum(greatest(e.amount - coalesce(e.topup_amount, 0), 0))
                        from expenses e
                        where e.task_id = t.id and e.approval_status = 'pending'
                      ), 0)::float8 as pending_reserved
               from v_tasks t where t.id = $1""",
            task_id,
        )

    async def site_exists(self, site_id: str) -> bool:
        return bool(await self.db.fetchval("select 1 from sites where id = $1", site_id))

    async def receipt_ok(self, media_id: UUID, member_id: UUID) -> bool:
        return bool(
            await self.db.fetchval(
                "select 1 from media where id = $1 and kind = 'receipt' and attached_at is null and uploaded_by = $2",
                media_id,
                member_id,
            )  # fmt: skip
        )

    async def insert(self, v: dict) -> str:
        expense_id = await self.db.fetchval(
            """insert into expenses (task_id, site_id, category, amount, date, description, receipt_media_id, receipt_note,
                                     approval_status, auto_approved, topup_amount, topup_reason, reviewed_by, reviewed_at,
                                     review_note, created_by)
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16) returning id""",
            v["task_id"], v["site_id"], v["category"], v["amount"], v["date"], v["description"], v["receipt_media_id"],
            v["receipt_note"], v["approval_status"], v["auto_approved"], v["topup_amount"], v["topup_reason"],
            v["reviewed_by"], v["reviewed_at"], v["review_note"], v["created_by"],
        )  # fmt: skip
        if v["receipt_media_id"]:
            await self.db.execute(
                "update media set linked_table = 'expenses', linked_id = $2, attached_at = now() where id = $1",
                v["receipt_media_id"], expense_id,
            )  # fmt: skip
        return expense_id

    async def decide(self, expense_id: str, decision: str, by: UUID, note: str | None, lake_added: float) -> None:
        await self.db.execute(
            """update expenses set approval_status = $2, reviewed_by = $3, reviewed_at = now(), review_note = $4,
                                   lake_budget_added = $5 where id = $1""",
            expense_id, decision, by, note, lake_added or None,
        )  # fmt: skip

    async def reject_pending_for_task(self, task_id: str, by: UUID, note: str) -> list[str]:
        """Closes the money requests still waiting on a task that has just been cancelled. Returns their ids."""
        rows = await self.db.fetch(
            """update expenses set approval_status = 'rejected', reviewed_by = $2, reviewed_at = now(), review_note = $3
               where task_id = $1 and approval_status = 'pending' returning id""",
            task_id, by, note,
        )  # fmt: skip
        return [row["id"] for row in rows]

    async def lake_position(self, site_id: str):
        return await self.db.fetchrow(
            "select planned::float8, actual::float8 from v_site_budgets where site_id = $1", site_id
        )

    async def summary(self) -> BudgetSummary:
        rows = await self.db.fetch(
            """select site_id, name, location, planned::float8 as planned, actual::float8 as actual,
                      remaining::float8 as remaining, over_budget, task_count::int as task_count
               from v_site_budgets order by name"""
        )
        # Money still to be spent on open tasks: what each was given, less what it has used (calculateBudgetSummary).
        pending = await self.db.fetchval(
            """select coalesce(sum(greatest(budget - actual_cost, 0)), 0)::float8 from v_tasks
               where status not in ('completed', 'cancelled')"""
        )
        lakes = [LakeBudgetRow(**row) for row in rows]
        total, spent = sum(r.planned for r in lakes), sum(r.actual for r in lakes)
        return BudgetSummary(
            total=total,
            spent=spent,
            pending=pending,
            remaining=total - spent,
            over_budget=spent > total,
            over_budget_count=sum(1 for r in lakes if r.over_budget),
            lakes=lakes,
        )
