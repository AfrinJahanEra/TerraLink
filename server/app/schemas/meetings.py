from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.limits import NAME_MAX, NOTE_MAX, TITLE_MAX, RecordDate


class MeetingIn(BaseModel):
    """A meeting the manager already created in Google Calendar: the server stores it and who was invited."""

    title: str = Field(max_length=TITLE_MAX)
    agenda: str | None = Field(default=None, max_length=NOTE_MAX)
    date: RecordDate
    start_time: time
    duration_minutes: Literal[15, 30, 45, 60, 90, 120]
    site_id: str | None = None
    task_id: str | None = None
    guests: list[Annotated[str, Field(max_length=NAME_MAX)]] = Field(default_factory=list, max_length=50)
    meet_url: str | None = Field(default=None, max_length=500)
    calendar_url: str | None = Field(default=None, max_length=500)
    google_event_id: str | None = Field(default=None, max_length=200)


class Attendee(BaseModel):
    id: UUID
    name: str


class MeetingOut(BaseModel):
    id: str
    title: str
    agenda: str | None
    date: date
    start_time: time
    duration_minutes: int
    site_id: str | None
    site_name: str | None
    task_id: str | None
    task_title: str | None
    organizer_id: UUID
    organizer: str
    attendees: list[Attendee]
    guests: list[str]
    meet_url: str | None
    calendar_url: str | None
    status: Literal["scheduled", "cancelled"]
    created_at: datetime
