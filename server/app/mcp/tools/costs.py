"""get_project_costs: planned money against what was spent, overall and per lake, as on the Budget page."""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from app.mcp.context import ToolRunner
from app.mcp.lookup import find_lake
from app.mcp.schemas import LakeCosts, ProjectCosts
from app.mcp.tools.base import plural, read_only, taka
from app.schemas.expenses import LakeBudgetRow
from app.schemas.tasks import TaskOut

NAME = "get_project_costs"
PERMISSION = "budget.view"
TITLE = "Project costs"
FINISHED = ("completed", "cancelled")

DESCRIPTION = (
    "TerraLink's budget in Bangladeshi taka (BDT): the planned total, what has been spent (approved expenses), "
    "what is still set aside for unfinished tasks and what is left, overall and for each lake, and which lakes are "
    "over budget. Give a lake to see only that one."
)


def to_lake_costs(row: LakeBudgetRow) -> LakeCosts:
    return LakeCosts(
        lake_id=row.site_id,
        lake_name=row.name,
        planned_bdt=row.planned,
        spent_bdt=row.actual,
        remaining_bdt=row.remaining,
        over_budget=row.over_budget,
        task_count=row.task_count,
    )


def committed(tasks: list[TaskOut]) -> float:
    """The same sum the Budget page shows (ExpensesRepository.summary): open tasks' budget not used yet."""
    return sum(max(task.budget - task.actual_cost, 0) for task in tasks if task.status not in FINISHED)


def _summary(name: str, planned: float, spent: float, committed_bdt: float, left: float, over: int) -> str:
    return (
        f"{name}: planned {taka(planned)}, spent {taka(spent)}, set aside for unfinished tasks {taka(committed_bdt)}, "
        f"left {taka(left)}. {plural(over, 'lake')} over budget."
    )


def register(server: MCPServer, runner: ToolRunner) -> None:
    @server.tool(name=NAME, title=TITLE, description=DESCRIPTION, annotations=read_only(TITLE))
    async def get_project_costs(
        ctx: Context,
        lake: Annotated[
            str | None, Field(description="Only this lake (id or name). Leave out for the whole project.")
        ] = None,
    ) -> ProjectCosts:
        async with runner.call(ctx, NAME, PERMISSION) as call:
            budget = await call.services.expenses.summary()
            lakes = [to_lake_costs(row) for row in budget.lakes]
            if not lake:
                return ProjectCosts(
                    summary=_summary(
                        "Whole project",
                        budget.total,
                        budget.spent,
                        budget.pending,
                        budget.remaining,
                        budget.over_budget_count,
                    ),
                    planned_total_bdt=budget.total,
                    spent_bdt=budget.spent,
                    committed_to_open_tasks_bdt=budget.pending,
                    remaining_bdt=budget.remaining,
                    over_budget_count=budget.over_budget_count,
                    lakes=lakes,
                )
            site = await find_lake(call.services.sites, lake)
            one = next((row for row in lakes if row.lake_id == site.id), None) or LakeCosts(
                lake_id=site.id,
                lake_name=site.name,
                planned_bdt=0,
                spent_bdt=0,
                remaining_bdt=0,
                over_budget=False,
                task_count=0,
            )
            tasks = [task for task in await call.services.tasks.list(call.member) if task.site_id == site.id]
            set_aside = committed(tasks)
            return ProjectCosts(
                summary=_summary(
                    one.lake_name, one.planned_bdt, one.spent_bdt, set_aside, one.remaining_bdt, int(one.over_budget)
                ),
                planned_total_bdt=one.planned_bdt,
                spent_bdt=one.spent_bdt,
                committed_to_open_tasks_bdt=set_aside,
                remaining_bdt=one.remaining_bdt,
                over_budget_count=int(one.over_budget),
                lakes=[one],
            )
