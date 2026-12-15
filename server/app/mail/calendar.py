"""iCalendar invitations and "Add to Google Calendar" links for TerraLink's emails.

The calendar text itself is written by `ics-calendar-mcp`, the package behind our reusable calendar MCP server
(github.com/AfrinJahanEra/mcp-servers, servers/calendar-ics). TerraLink and any AI client that uses that server make
invitations with the same, separately tested code. This module keeps TerraLink's own idea of an event: a task's deadline
is an all-day event with a reminder the day before; a meeting is a timed event in Dhaka time (GMT+6, no daylight saving).
It matches the helpers in app/src/shared/services/calendar.js.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from ics_calendar_mcp import ics as shared
from ics_calendar_mcp.ics import escape_text

__all__ = ["DHAKA", "DHAKA_NAME", "Event", "escape_text", "google_calendar_link", "invite_ics"]

DHAKA = timezone(timedelta(hours=6))
DHAKA_NAME = "Asia/Dhaka"
UID_DOMAIN = "terralink.app"


@dataclass(frozen=True)
class Event:
    uid: str
    title: str
    description: str = ""
    location: str = ""
    day: date | None = None  # the day, for an all-day event or the day a timed event starts
    start: time | None = None  # None means all day
    minutes: int = 60
    reminder_minutes: int = 60

    @property
    def all_day(self) -> bool:
        return self.start is None

    def window(self) -> tuple[date, date] | tuple[datetime, datetime]:
        assert self.day is not None
        if self.all_day:
            return self.day, self.day + timedelta(days=1)
        begin = datetime.combine(self.day, self.start, tzinfo=DHAKA)
        return begin, begin + timedelta(minutes=self.minutes)


def _name(value: str | None) -> str:
    """A name as it may stand inside CN="...": no quote marks, and no line break, which would start a new line."""
    return re.sub(r"[\r\n]+", " ", (value or "").replace('"', "")).strip()


def _shared_event(
    event: Event,
    *,
    url: str = "",
    organizer: shared.Person | None = None,
    attendees: tuple[shared.Person, ...] = (),
) -> shared.Event:
    begin, end = event.window()
    return shared.Event(
        title=event.title,
        start=begin,
        end=end,
        time_zone=DHAKA_NAME,
        description=event.description,
        location=event.location,
        url=url,
        uid=f"{event.uid}@{UID_DOMAIN}",
        reminder_minutes=event.reminder_minutes,
        organizer=organizer,
        attendees=attendees,
    )


def google_calendar_link(event: Event) -> str:
    return shared.google_calendar_link(_shared_event(event))


def invite_ics(
    event: Event,
    *,
    organizer: tuple[str, str],
    attendees: list[tuple[str, str]],
    url: str = "",
    now: datetime | None = None,
) -> str:
    """An iCalendar REQUEST from `organizer` ((name, email)) to `attendees`. Mail apps show it as an event card with
    Yes / Maybe / No buttons and add it to the calendar. An attendee without an email is left out."""
    host = shared.Person(email=organizer[1], name=_name(organizer[0]) or "TerraLink")
    guests = tuple(shared.Person(email=email, name=_name(name)) for name, email in attendees if email)
    return shared.to_ics(_shared_event(event, url=url, organizer=host, attendees=guests), method="REQUEST", now=now)
