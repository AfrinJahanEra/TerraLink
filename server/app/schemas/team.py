from typing import Literal
from uuid import UUID

from pydantic import BaseModel

AppRole = Literal["admin", "manager", "coordinator"]


class Member(BaseModel):
    """A row of team_members, as the services see it."""

    id: UUID
    auth_user_id: UUID | None
    name: str
    initials: str
    email: str
    job_title: str
    app_role: AppRole | None
    can_sign_in: bool
    deactivated: bool
    availability: str
    capacity: int | None
