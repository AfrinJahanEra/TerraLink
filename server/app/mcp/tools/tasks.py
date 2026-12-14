"""get_project_tasks: clean-up and repair tasks, as the Tasks page shows them to the caller.

The manager sees every task and a coordinator only their own: TasksService.list makes that rule, as it does for the
web page. Comments, photos, activity and the task description stay out: only the task's state and money go out.
"""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from app.mcp.context import ToolRunner
from app.mcp.lookup import find_lake
from app.mcp.schemas import ProjectTasks, Task
from app.mcp.tools.base import plural, read_only
from app.schemas.tasks import Priority, TaskOut, TaskStatus

NAME = "get_project_tasks"
PERMISSION = "tasks.view"
TITLE = "Project tasks"
MOST = 200
FINISHED = ("completed", "cancelled")

DESCRIPTION = (
    "Clean-up and repair tasks at the lakes: title, lake, status, priority, due date, whether it is overdue, who it is "
    "assigned to, its budget and what it has cost so far. A manager sees every task; a coordinator only their own. "
    "Filter by lake, status, priority or overdue; finished tasks are left out unless asked for."
)


def to_task(row: TaskOut) -> Task:
    return Task(
        id=row.id,
        title=row.title,
        lake_id=row.site_id,
        lake_name=row.site_name,
        status=row.status,
        priority=row.priority,
        due_date=row.due_date,
        overdue=row.overdue,
        assignee=row.assignee,
        budget_bdt=row.budget,
        actual_cost_bdt=row.actual_cost,
        remaining_budget_bdt=row.remaining_budget,
        blocked_reason=row.blocked_reason,
        completed_at=row.completed_at,
    )


def _summary(tasks: list[Task], total: int) -> str:
    if total == 0:
        return "No tasks match."
    overdue = sum(1 for task in tasks if task.overdue)
    blocked = sum(1 for task in tasks if task.status == "blocked")
    shown = "" if len(tasks) == total else f" (showing {len(tasks)})"
    return f"{plural(total, 'task')}{shown}: {overdue} overdue, {blocked} blocked."


def register(server: MCPServer, runner: ToolRunner) -> None:
    @server.tool(name=NAME, title=TITLE, description=DESCRIPTION, annotations=read_only(TITLE))
    async def get_project_tasks(
        ctx: Context,
        lake: Annotated[str | None, Field(description="Only tasks at this lake (id or name).")] = None,
        status: Annotated[TaskStatus | None, Field(description="Only tasks in this state.")] = None,
        priority: Annotated[Priority | None, Field(description="Only tasks of this priority.")] = None,
        overdue_only: Annotated[bool, Field(description="Only tasks past their due date.")] = False,
        include_finished: Annotated[
            bool, Field(description="Also list completed and cancelled tasks. Ignored when a status is given.")
        ] = False,
        limit: Annotated[int, Field(ge=1, le=MOST, description="Most tasks to return.")] = 50,
    ) -> ProjectTasks:
        async with runner.call(ctx, NAME, PERMISSION) as call:
            rows = await call.services.tasks.list(call.member)
            if lake:
                site = await find_lake(call.services.sites, lake)
                rows = [row for row in rows if row.site_id == site.id]
            if status:
                rows = [row for row in rows if row.status == status]
            elif not include_finished:
                rows = [row for row in rows if row.status not in FINISHED]
            if priority:
                rows = [row for row in rows if row.priority == priority]
            if overdue_only:
                rows = [row for row in rows if row.overdue]
            tasks = [to_task(row) for row in rows[:limit]]
            return ProjectTasks(summary=_summary(tasks, len(rows)), total=len(rows), shown=len(tasks), tasks=tasks)
