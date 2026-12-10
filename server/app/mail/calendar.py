"""iCalendar invitations and "Add to Google Calendar" links (a port of the helpers in app/src/shared/services/calendar.js).

A task's deadline is an all-day event with a reminder the day before; a meeting is a timed event in Dhaka time (GMT+6, no
daylight saving)."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from urllib.parse import urlencode

DHAKA = timezone(timedelta(hours=6))
DHAKA_NAME = "Asia/Dhaka"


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


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _compact(day: date) -> str:
    return day.strftime("%Y%m%d")


def escape_text(value: str | None) -> str:
    """iCalendar text escaping: backslash, newline, comma and semicolon."""
    return (
        (value or "")
        .replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _fold(line: str) -> list[str]:
    """RFC 5545 lines are at most 75 octets; a longer one continues on the next line after a single space."""
    out, current = [], ""
    for char in line:
        if len((current + char).encode()) > (75 if not out else 74):
            out.append(current)
            current = ""
        current += char
    out.append(current)
    return [out[0], *[" " + part for part in out[1:]]]


def _name(value: str | None) -> str:
    return 'CN="' + (value or "TerraLink").replace('"', "") + '"'


def google_calendar_link(event: Event) -> str:
    begin, end = event.window()
    all_day = event.all_day
    params = {
        "action": "TEMPLATE",
        "text": event.title,
        "dates": f"{_compact(begin)}/{_compact(end)}" if all_day else f"{_stamp(begin)}/{_stamp(end)}",
        "details": event.description,
        "location": event.location,
    }
    if not all_day:
        params["ctz"] = DHAKA_NAME
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def invite_ics(
    event: Event,
    *,
    organizer: tuple[str, str],
    attendees: list[tuple[str, str]],
    url: str = "",
    now: datetime | None = None,
) -> str:
    """An iCalendar REQUEST from `organizer` ((name, email)) to `attendees`. Mail apps show it as an event card with
    Yes / Maybe / No buttons and add it to the calendar."""
    begin, end = event.window()
    reminder = event.reminder_minutes
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//TerraLink//Workspace//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:{escape_text(event.uid)}@terralink.app",
        f"DTSTAMP:{_stamp(now or datetime.now(UTC))}",
        f"DTSTART;VALUE=DATE:{_compact(begin)}" if event.all_day else f"DTSTART:{_stamp(begin)}",
        f"DTEND;VALUE=DATE:{_compact(end)}" if event.all_day else f"DTEND:{_stamp(end)}",
        f"SUMMARY:{escape_text(event.title)}",
        f"DESCRIPTION:{escape_text(event.description)}",
        f"LOCATION:{escape_text(event.location)}",
        f"URL:{url}" if url else "",
        f"ORGANIZER;{_name(organizer[0])}:mailto:{organizer[1]}",
        *[
            f"ATTENDEE;{_name(name or email)};ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{email}"
            for name, email in attendees
            if email
        ],
        "SEQUENCE:0",
        "STATUS:CONFIRMED",
        "BEGIN:VALARM",
        f"TRIGGER:-P{reminder // 1440}D" if reminder % 1440 == 0 else f"TRIGGER:-PT{reminder}M",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{escape_text('Reminder: ' + event.title)}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(part for line in lines if line for part in _fold(line)) + "\r\n"
