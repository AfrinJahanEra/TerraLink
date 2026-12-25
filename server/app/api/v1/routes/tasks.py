from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentMember, get_pool, require_permission
from app.schemas.tasks import BudgetIn, CommentIn, PlanIn, ReviewIn, StatusIn, SubmissionIn, TaskIn, TaskOut
from app.schemas.team import Member
from app.services.tasks import TasksService

router = APIRouter(prefix="/tasks", tags=["tasks"])


def service(request: Request) -> TasksService:
    return TasksService(get_pool(request), storage=request.app.state.storage)


Tasks = Annotated[TasksService, Depends(service)]


def needs(permission: str):
    return Annotated[Member, Depends(require_permission(permission))]


@router.get("", response_model=list[TaskOut])
async def list_tasks(member: needs("tasks.view"), tasks: Tasks):
    """The manager sees every task; a coordinator sees only their own. Open work by deadline, finished work last."""
    return await tasks.list(member)


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(manager: needs("tasks.create"), tasks: Tasks, body: TaskIn):
    """Create and assign a task. The assignee must be a field coordinator who can sign in."""
    return await tasks.create(manager, body)


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: str, member: needs("tasks.view"), tasks: Tasks):
    return await tasks.get(member, task_id)


@router.patch("/{task_id}/plan", response_model=TaskOut)
async def change_plan(task_id: str, manager: needs("tasks.assign"), tasks: Tasks, body: PlanIn):
    """Reassign, move the deadline, change the estimate or the notification choices."""
    return await tasks.update_plan(manager, task_id, body)


@router.post("/{task_id}/status", response_model=TaskOut)
async def change_status(task_id: str, member: CurrentMember, tasks: Tasks, body: StatusIn):
    """The assignee starts, blocks and resumes; the manager cancels and reopens. Blocking or cancelling needs why."""
    return await tasks.set_status(member, task_id, body)


@router.post("/{task_id}/submissions", response_model=TaskOut, status_code=201)
async def submit_work(task_id: str, member: needs("tasks.progress"), tasks: Tasks, body: SubmissionIn):
    """The assignee submits 1 to 3 new photos and a summary. The task waits for the manager's review."""
    return await tasks.submit(member, task_id, body)


@router.post("/{task_id}/review", response_model=TaskOut)
async def review_work(task_id: str, manager: needs("tasks.review"), tasks: Tasks, body: ReviewIn):
    """Approve with an outcome, or send back with a reason. The reviewer cannot be the person who submitted."""
    return await tasks.review(manager, task_id, body)


@router.post("/{task_id}/comments", response_model=TaskOut, status_code=201)
async def add_comment(task_id: str, member: needs("tasks.comment"), tasks: Tasks, body: CommentIn):
    return await tasks.comment(member, task_id, body)


@router.post("/{task_id}/budget", response_model=TaskOut, status_code=201)
async def add_budget(task_id: str, manager: needs("tasks.assign"), tasks: Tasks, body: BudgetIn):
    """Give the task more money directly."""
    return await tasks.add_budget(manager, task_id, body)


@router.post("/{task_id}/reminder", status_code=202)
async def remind(task_id: str, manager: needs("tasks.remind"), tasks: Tasks):
    """Email the assignee a deadline reminder. The result appears in the communication history once sent."""
    return await tasks.remind(manager, task_id)
