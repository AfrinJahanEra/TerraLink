from fastapi import APIRouter

from app.api.deps import CurrentMember
from app.core.permissions import permissions_for
from app.schemas.me import MeOut

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeOut)
async def me(member: CurrentMember) -> MeOut:
    """The signed-in member's profile and permissions. There is no register endpoint: the admin makes accounts."""
    return MeOut(
        id=member.id,
        name=member.name,
        initials=member.initials,
        email=member.email,
        job_title=member.job_title,
        role=member.app_role,
        availability=member.availability,
        capacity=member.capacity,
        permissions=permissions_for(member.app_role),
    )
