"""Meetings the manager schedules (BACKEND_PLAN.md §2b, §5).

Google Calendar and Meet stay in the manager's browser for now: it creates the event with its own Google sign-in and sends
the link and the event id here, which stores the meeting, who was invited, and queues our own invitation
emails. The event id is unique, so saving the same event twice returns the first meeting instead of inviting everyone again."""

import re
from datetime import date

import asyncpg

from app.core.clock import today_in_dhaka
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.repositories.meetings import MeetingsRepository
from app.repositories.notifications import NotificationsRepository
from app.schemas.meetings import MeetingCancelIn, MeetingIn, MeetingOut, MeetingPatchIn
from app.schemas.team import Member
from app.services import notify
from app.services import workflow as w

EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def check_link(url: str | None, what: str) -> str | None:
    if not url:
        return None
    if not url.lower().startswith("https://"):
        raise Invalid(f"The {what} must be a secure (https) link.", code="link_invalid")
    return url


class MeetingsService:
    def __init__(self, pool: asyncpg.Pool, today: date | None = None):
        self.pool = pool
        self.today = today

    async def list(self, member: Member) -> list[MeetingOut]:
        """The manager sees every meeting; a coordinator sees those they organise or were invited to."""
        own = member.id if member.app_role == "coordinator" else None
        return await MeetingsRepository(self.pool).all(own)

    async def get(self, member: Member, meeting_id: str) -> MeetingOut:
        meeting = await MeetingsRepository(self.pool).get(meeting_id)
        if meeting is None:
            raise NotFound("No such meeting.")
        invited = member.id == meeting.organizer_id or any(a.id == member.id for a in meeting.attendees)
        if member.app_role == "coordinator" and not invited:
            raise NotFound("No such meeting.")  # not even whether it exists
        return meeting

    async def create(self, by: Member, data: MeetingIn) -> tuple[MeetingOut, bool]:
        """Returns the meeting and whether it is new (False: this Google event was already saved)."""
        title = w.need_text(data.title, 3, "Give the meeting a title.", code="title_needed")
        if data.date < (self.today or today_in_dhaka()):
            raise Invalid("The meeting date can't be in the past.", code="date_in_past")
        guests = list(dict.fromkeys(g.strip().lower() for g in data.guests if g.strip()))
        if bad := next((g for g in guests if not EMAIL.match(g)), None):
            raise Invalid(f"{bad} is not a valid email address.", code="guest_invalid")
        meet_url, calendar_url = (
            check_link(data.meet_url, "meeting link"),
            check_link(data.calendar_url, "calendar link"),
        )

        async with self.pool.acquire() as connection, connection.transaction():
            repo = MeetingsRepository(connection)
            if data.google_event_id and (existing := await repo.by_google_event(data.google_event_id)):
                return await self._one(existing), False
            site_id = data.site_id
            if data.task_id:
                site_id = await repo.task_site(data.task_id)
                if site_id is None and not await connection.fetchval("select 1 from tasks where id = $1", data.task_id):
                    raise NotFound("No such task.")
            if site_id and not await repo.site_exists(site_id):
                raise NotFound("No such water body.")
            meeting_id = await repo.insert(
                {
                    "title": title,
                    "agenda": (data.agenda or "").strip() or None,
                    "date": data.date,
                    "start_time": data.start_time,
                    "duration_minutes": data.duration_minutes,
                    "site_id": site_id,
                    "task_id": data.task_id,
                    "organizer_id": by.id,
                    "meet_url": meet_url,
                    "calendar_url": calendar_url,
                    "google_event_id": data.google_event_id,
                }
            )
            # The organiser and any guest who is on the team are attendees (they then see it in their own list).
            attendees = [by.id, *await repo.members_by_email(guests)]
            await repo.add_attendees(meeting_id, list(dict.fromkeys(attendees)))
            await repo.add_guests(meeting_id, guests)
            # Everyone picked is emailed once the meeting is saved: with the video link when there is one, and with just the
            # time and place when there is not (Google is optional).
            names = await repo.names_by_email(guests)
            await notify.meeting_invites(connection, meeting_id, [(g, names.get(g)) for g in guests])
        return await self._one(meeting_id), True

    async def resend(self, by: Member, meeting_id: str) -> dict:
        """Sends the link again to the people whose latest invitation failed, and to no one else."""
        meeting = await self.get(by, meeting_id)
        if meeting.status == "cancelled":
            raise Conflict("This meeting was cancelled, so there is nothing to send.", code="already_cancelled")
        async with self.pool.acquire() as connection, connection.transaction():
            # Lock the meeting so two clicks at once cannot queue the same invitation twice.
            await connection.execute("select 1 from meetings where id = $1 for update", meeting_id)
            failed = await NotificationsRepository(connection).failed_invites(meeting_id)
            queued = await notify.meeting_invites(connection, meeting_id, failed)
        return {"queued": queued}

    async def update(self, by: Member, meeting_id: str, patch: MeetingPatchIn) -> MeetingOut:
        """The organiser, or any manager, changes a meeting that has not happened or been cancelled. Everyone invited
        is told what is different. (The Google Calendar event is changed by the browser that holds the Google sign-in.)"""
        changes = {key: getattr(patch, key) for key in patch.model_fields_set if getattr(patch, key) is not None}
        if not changes:
            raise Invalid("Nothing to change.", code="nothing_to_change")
        async with self.pool.acquire() as connection, connection.transaction():
            repo = MeetingsRepository(connection)
            current = await repo.lock(meeting_id)
            self._must_be_changeable(by, current)
            if "title" in changes:
                changes["title"] = w.need_text(changes["title"], 3, "Give the meeting a title.", code="title_needed")
            if "date" in changes and changes["date"] < (self.today or today_in_dhaka()):
                raise Invalid("The meeting date can't be in the past.", code="date_in_past")
            shown = []
            for key, label in (
                ("date", "Date"),
                ("start_time", "Start"),
                ("duration_minutes", "Length"),
                ("title", "Title"),
            ):
                if key in changes and changes[key] != current[key]:
                    shown.append([label, f"{current[key]} → {changes[key]}"])
            await repo.update(meeting_id, changes)
            if shown:
                await notify.meeting_changed(
                    connection, meeting_id, await repo.recipients(meeting_id, except_member=by.id), shown
                )
        return await self._one(meeting_id)

    async def cancel(self, by: Member, meeting_id: str, data: MeetingCancelIn) -> MeetingOut:
        """Cancels a meeting that has not been cancelled. Everyone invited is told, and reminders stop."""
        async with self.pool.acquire() as connection, connection.transaction():
            repo = MeetingsRepository(connection)
            current = await repo.lock(meeting_id)
            self._must_be_changeable(by, current)
            reason = (data.reason or "").strip() or None
            await repo.cancel(meeting_id, by.id, reason)
            await notify.meeting_cancelled(
                connection, meeting_id, await repo.recipients(meeting_id, except_member=by.id)
            )
        return await self._one(meeting_id)

    @staticmethod
    def _must_be_changeable(by: Member, meeting) -> None:
        if meeting is None:
            raise NotFound("No such meeting.")
        if by.app_role != "manager" and meeting["organizer_id"] != by.id:
            raise Forbidden("Only the person who set up the meeting, or a manager, can change it.")
        if meeting["status"] == "cancelled":
            raise Conflict("This meeting was already cancelled.", code="already_cancelled")

    async def _one(self, meeting_id: str) -> MeetingOut:
        meeting = await MeetingsRepository(self.pool).get(meeting_id)
        if meeting is None:
            raise NotFound("No such meeting.")
        return meeting
