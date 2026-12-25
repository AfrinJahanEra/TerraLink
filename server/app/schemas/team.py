from typing import Literal
from uuid import UUID

from pydantic import BaseModel

AppRole = Literal["admin", "manager", "coordinator", "volunteer"]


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
    # The manager a field coordinator reports to. None = every manager sees them.
    manager_id: UUID | None = None
    # Invited, and has not opened the invitation yet: they cannot see work, so they cannot be given any.
    invite_pending: bool = False


class RosterMember(BaseModel):
    """A team record as the Team page shows it. Sign-in and role belong to the admin's /accounts endpoints."""

    id: UUID
    name: str
    initials: str
    email: str
    job_title: str
    role: AppRole | None
    can_sign_in: bool
    deactivated: bool
    has_login: bool
    availability: Literal["available", "limited", "leave"]
    capacity: int | None
    open_tasks: int = 0
    manager_id: UUID | None = None
