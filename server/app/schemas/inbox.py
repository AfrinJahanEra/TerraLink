from datetime import datetime

from pydantic import BaseModel


class InboxItem(BaseModel):
    id: str
    title: str
    detail: str
    to: str
    since: datetime  # when it started waiting; it is unread if this is after the person last opened the bell
    unread: bool = True


class InboxGroup(BaseModel):
    id: str
    label: str
    to: str
    items: list[InboxItem]


class InboxOut(BaseModel):
    groups: list[InboxGroup]
    unread: int
    last_opened_at: datetime | None


class CommunicationOut(BaseModel):
    """One line of the communication history: an email, calendar invite, Meet link or Discord post."""

    id: int
    at: datetime
    channel: str
    status: str
    recipient: str
    message: str
    detail: str
    task_id: str | None
    meeting_id: str | None
    report_id: str | None
