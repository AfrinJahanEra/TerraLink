from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.team import AppRole

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
JOB_TITLES = ("Project Manager", "Field Coordinator", "Office Operator", "GIS Analyst", "Finance Officer")
DEFAULT_TITLE = {"manager": "Project Manager", "coordinator": "Field Coordinator", "admin": "Office Operator"}


class AccountOut(BaseModel):
    id: UUID
    name: str
    email: str
    job_title: str
    role: AppRole | None
    can_sign_in: bool
    deactivated: bool
    # Is there a Supabase Auth account behind this person yet?
    has_login: bool
    open_tasks: int = 0
    manager_id: UUID | None = None


class CreateAccountIn(BaseModel):
    """Give someone a sign-in. If their email is not on the team yet they are added to it."""

    email: str = Field(pattern=EMAIL, max_length=200)
    name: str = Field(min_length=2, max_length=100)
    role: AppRole
    job_title: Literal[*JOB_TITLES] | None = None
    delivery: Literal["password", "invite"] = "password"
    # What the dialog asked for. Left out, a new coordinator is "available" with the default limit of open tasks.
    availability: Literal["available", "limited", "leave"] | None = None
    capacity: int | None = Field(default=None, ge=1, le=20)
    # Required for delivery="password": a temporary password the person should change.
    password: str | None = Field(default=None, min_length=8, max_length=72)

    @model_validator(mode="after")
    def password_matches_delivery(self):
        if self.delivery == "password" and not self.password:
            raise ValueError("Choose a temporary password, or send an invite link instead.")
        if self.delivery == "invite" and self.password:
            raise ValueError("An invite link lets the person choose their own password; leave the password empty.")
        return self


class PatchAccountIn(BaseModel):
    role: AppRole | None = None
    can_sign_in: bool | None = None
    deactivated: bool | None = None
    # Who a field coordinator reports to. Sending null clears it; leaving it out changes nothing.
    manager_id: UUID | None = None

    @model_validator(mode="after")
    def something_to_change(self):
        nothing = self.role is None and self.can_sign_in is None and self.deactivated is None
        if nothing and "manager_id" not in self.model_fields_set:
            raise ValueError("Say what to change: role, can_sign_in, deactivated or manager_id.")
        return self


class PasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=72)
