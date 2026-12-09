from uuid import UUID

from pydantic import BaseModel

from app.schemas.team import AppRole


class MeOut(BaseModel):
    """Who is signed in and what they may do. The frontend's can() reads `permissions`, so it agrees with the server."""

    id: UUID
    name: str
    initials: str
    email: str
    job_title: str
    role: AppRole
    availability: str
    capacity: int | None
    permissions: list[str]
