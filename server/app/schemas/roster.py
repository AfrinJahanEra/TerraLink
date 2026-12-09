from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.accounts import EMAIL, JOB_TITLES

Email = Annotated[str, StringConstraints(strip_whitespace=True, pattern=EMAIL, max_length=200)]
Availability = Literal["available", "limited", "leave"]


class MemberIn(BaseModel):
    """Add a person to the team. They cannot sign in until the admin gives them an account."""

    name: str = Field(min_length=2, max_length=100)
    email: Email
    job_title: Literal[*JOB_TITLES]
    availability: Availability = "available"
    capacity: int | None = Field(default=None, ge=1, le=20)


class MemberPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    email: Email | None = None
    job_title: Literal[*JOB_TITLES] | None = None
    availability: Availability | None = None
    capacity: int | None = Field(default=None, ge=1, le=20)
