from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.accounts import EMAIL

VolunteerStatus = Literal["draft", "pending", "approved", "rejected", "suspended"]
SiteKind = Literal["available", "interested"]


class SignupIn(BaseModel):
    """A person signing up to volunteer. The rest of the form comes after they are signed in."""

    name: str = Field(min_length=2, max_length=100)
    email: str = Field(pattern=EMAIL, max_length=200)
    password: str = Field(min_length=8, max_length=72)
    # They must agree to the terms (what is kept about them and who sees it) before an account is made.
    agree: bool


class SignupOut(BaseModel):
    id: UUID
    email: str


class ProfileIn(BaseModel):
    """The form's own fields. Only what is sent is changed; an empty text clears it."""

    phone: str | None = Field(default=None, max_length=30)
    district: str | None = Field(default=None, max_length=80)
    area: str | None = Field(default=None, max_length=120)
    has_experience: bool | None = None
    experience: str | None = Field(default=None, max_length=2000)


class SiteChoiceIn(BaseModel):
    site_id: str = Field(max_length=80)
    kind: SiteKind
    note: str | None = Field(default=None, max_length=300)


class SitesIn(BaseModel):
    """The whole list of lakes they are available or interested at; sending it replaces the old list."""

    sites: list[SiteChoiceIn] = Field(max_length=100)


class SiteChoiceOut(BaseModel):
    site_id: str
    site_name: str
    kind: SiteKind
    note: str | None


class RequestOut(BaseModel):
    id: int
    submitted_at: datetime
    decision: Literal["pending", "approved", "rejected"]
    decided_at: datetime | None
    note: str | None
    snapshot: dict


class VolunteerOut(BaseModel):
    """A volunteer's form with where they are in the process. `missing` names what stops them asking the admin."""

    id: UUID
    name: str
    email: str
    phone: str | None
    district: str | None
    area: str | None
    has_experience: bool | None
    experience: str | None
    status: VolunteerStatus
    requested_at: datetime | None
    reviewed_at: datetime | None
    review_note: str | None
    sites: list[SiteChoiceOut]
    missing: list[str]
    # How many tasks they have contributed to; for approved volunteers.
    tasks_contributed: int = 0


class VolunteerListItem(BaseModel):
    id: UUID
    name: str
    email: str
    district: str | None
    area: str | None
    status: VolunteerStatus
    requested_at: datetime | None
    site_count: int
    tasks_contributed: int


class VolunteerDetailOut(VolunteerOut):
    """What the admin reviews: the form now, and every time it was sent (newest first) as it was then."""

    requests: list[RequestOut]


class ReviewIn(BaseModel):
    decision: Literal["approve", "reject", "suspend", "reinstate"]
    note: str | None = Field(default=None, max_length=500)


class AvailableVolunteerOut(BaseModel):
    """An approved volunteer as the project manager sees them when choosing someone for a lake."""

    id: UUID
    name: str
    email: str
    phone: str | None
    district: str | None
    area: str | None
    has_experience: bool | None
    experience: str | None
    kind: SiteKind
    note: str | None
    tasks_contributed: int
    open_assignments: int


class AssignIn(BaseModel):
    volunteer_id: UUID
    site_id: str = Field(max_length=80)
    task_id: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=500)
    # When and where to turn up. A time without an offset is taken as Dhaka time.
    starts_at: datetime | None = None
    meeting_place: str | None = Field(default=None, max_length=200)


class RespondIn(BaseModel):
    accept: bool


class CompleteIn(BaseModel):
    """Did the volunteer contribute? Only a task they contributed to counts towards certificates."""

    contributed: bool


AssignmentStatus = Literal["offered", "accepted", "declined", "completed", "cancelled"]


class AssignmentOut(BaseModel):
    id: int
    volunteer_id: UUID
    volunteer_name: str
    site_id: str
    site_name: str
    task_id: str | None
    task_title: str | None
    assigned_by: str
    note: str | None
    status: AssignmentStatus
    contributed: bool | None
    created_at: datetime
    responded_at: datetime | None
    completed_at: datetime | None
    starts_at: datetime | None = None
    meeting_place: str | None = None


class CertificateOut(BaseModel):
    id: int
    volunteer_id: UUID
    volunteer_name: str
    kind: Literal["contribution", "milestone"]
    tasks_count: int
    title: str
    status: Literal["pending", "issued", "revoked"]
    code: str | None
    issued_at: datetime | None
    created_at: datetime
    site_name: str | None = None
    task_title: str | None = None
    revoked_at: datetime | None = None
    revoke_reason: str | None = None


class CertificateRevokeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class VerifiedCertificateOut(BaseModel):
    """What anyone can see when they check a certificate code: that it is real, who it is for and what for."""

    code: str
    volunteer_name: str
    title: str
    kind: Literal["contribution", "milestone"]
    tasks_count: int
    issued_at: datetime
    # "revoked": the code is real, but the certificate was withdrawn and must not be relied on.
    status: Literal["issued", "revoked"] = "issued"
    revoked_at: datetime | None = None
