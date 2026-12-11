from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_pool, require_permission
from app.schemas.roster import MemberIn, MemberPatch
from app.schemas.team import Member, RosterMember
from app.services.team import TeamService

router = APIRouter(prefix="/team", tags=["team"])


def service(request: Request) -> TeamService:
    return TeamService(get_pool(request))


Team = Annotated[TeamService, Depends(service)]


@router.get("", response_model=list[RosterMember])
async def list_team(_: Annotated[Member, Depends(require_permission("team.view"))], team: Team):
    return await team.list()


@router.post("", response_model=RosterMember, status_code=201)
async def add_member(by: Annotated[Member, Depends(require_permission("accounts.manage"))], team: Team, body: MemberIn):
    """Add a person to the roster. Only the admin adds and invites people; sign-in is off until they have an account."""
    return await team.add(by, body)


@router.patch("/{member_id}", response_model=RosterMember)
async def edit_member(
    member_id: UUID, by: Annotated[Member, Depends(require_permission("team.manage"))], team: Team, body: MemberPatch
):
    return await team.update(by, member_id, body)
