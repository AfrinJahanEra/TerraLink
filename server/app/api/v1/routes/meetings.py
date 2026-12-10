from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import get_pool, require_permission
from app.schemas.meetings import MeetingIn, MeetingOut
from app.schemas.team import Member
from app.services.meetings import MeetingsService

router = APIRouter(prefix="/meetings", tags=["meetings"])


def service(request: Request) -> MeetingsService:
    return MeetingsService(get_pool(request))


Meetings = Annotated[MeetingsService, Depends(service)]


@router.get("", response_model=list[MeetingOut])
async def list_meetings(member: Annotated[Member, Depends(require_permission("tasks.view"))], meetings: Meetings):
    """The manager sees every meeting; a coordinator sees those they were invited to."""
    return await meetings.list(member)


@router.post("", response_model=MeetingOut, status_code=201)
async def create_meeting(
    manager: Annotated[Member, Depends(require_permission("schedule.manage"))],
    meetings: Meetings,
    body: MeetingIn,
    response: Response,
):
    """Store a meeting the manager created in Google Calendar. The same Google event twice returns the first (200)."""
    meeting, created = await meetings.create(manager, body)
    if not created:
        response.status_code = 200
    return meeting


@router.get("/{meeting_id}", response_model=MeetingOut)
async def get_meeting(
    meeting_id: str, member: Annotated[Member, Depends(require_permission("tasks.view"))], meetings: Meetings
):
    return await meetings.get(member, meeting_id)


@router.post("/{meeting_id}/resend", status_code=202)
async def resend_invitations(
    meeting_id: str, manager: Annotated[Member, Depends(require_permission("schedule.manage"))], meetings: Meetings
):
    return await meetings.resend(manager, meeting_id)
