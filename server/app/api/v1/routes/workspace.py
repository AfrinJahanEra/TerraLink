import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from app.api.deps import get_pool, require_permission
from app.core.errors import NotFound, Unauthorized
from app.repositories.inbox import InboxRepository
from app.schemas.inbox import CommunicationOut, InboxOut
from app.schemas.team import Member
from app.services.inbox import InboxService
from app.services.workspace import WorkspaceService

router = APIRouter(tags=["workspace"])
Viewer = Annotated[Member, Depends(require_permission("tasks.view"))]


@router.get("/workspace")
async def workspace(request: Request, member: Viewer):
    """Everything this person may see, in the shape the frontend loads. Send If-None-Match to poll cheaply (304)."""
    service = WorkspaceService(get_pool(request))
    return _with_etag(request, service, await service.snapshot(member))


def _with_etag(request: Request, service: WorkspaceService, snapshot: dict) -> Response:
    etag = service.etag(snapshot)
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(snapshot, headers=headers)


@router.get("/service/workspace")
async def service_workspace(request: Request):
    """For the Discord bot on this machine: a read-only view, opened with WORKSPACE_SERVICE_TOKEN instead of a sign-in.
    Off (404) until a token of at least 24 characters is set."""
    expected = request.app.state.settings.workspace_service_token
    if len(expected) < 24:
        raise NotFound("The service view is not turned on.")
    given = request.headers.get("authorization", "").removeprefix("Bearer ")
    if not secrets.compare_digest(given.encode(), expected.encode()):
        raise Unauthorized("That service token is not accepted.")
    service = WorkspaceService(get_pool(request))
    return _with_etag(request, service, await service.for_service())


@router.get("/inbox", response_model=InboxOut)
async def inbox(request: Request, member: Viewer):
    """What waits for you, in groups, with how many items are new since you last opened the bell."""
    return await InboxService(get_pool(request)).inbox(member)


@router.post("/inbox/opened", response_model=InboxOut)
async def inbox_opened(request: Request, member: Viewer):
    """Opening the bell marks everything in it as seen."""
    return await InboxService(get_pool(request)).mark_opened(member)


@router.get("/communications", response_model=list[CommunicationOut])
async def communications(
    request: Request,
    member: Viewer,
    task: str | None = None,
    meeting: str | None = None,
    report: str | None = None,
):
    """Emails, invites, Meet links and Discord posts, newest first. A coordinator sees those about their own work."""
    own = member.id if member.app_role == "coordinator" else None
    return await InboxRepository(get_pool(request)).communications(
        task_id=task, meeting_id=meeting, report_id=report, member_id=own
    )
