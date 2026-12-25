"""Volunteers (docs/VOLUNTEERS.md): signing up, the form, asking the admin, the admin's answer, assigning them to a lake,
and the certificates they earn.

The rules, in one place:
- A volunteer can only ask the admin once the form is complete: phone, district, area, whether they have volunteered
  before (and what, if so), and at least one lake they are available or interested at.
- The form is kept exactly as it was when they asked, so a later edit never changes what the admin reviewed.
- The project manager can only assign an approved volunteer to a lake that volunteer marked.
- Only an assignment the manager confirms as contributed counts. The first such assignment, and each later one, earns a
  certificate of contribution; reaching 5, 10 and 25 earns a milestone certificate too. The admin issues them."""

import secrets
from datetime import UTC, datetime
from uuid import UUID

import asyncpg

from app.core.clock import DHAKA
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.integrations.supabase_auth import SupabaseAuthAdmin
from app.repositories.team import TeamRepository
from app.repositories.volunteers import VolunteersRepository
from app.schemas.team import Member
from app.schemas.volunteers import (
    AssignIn,
    AssignmentOut,
    AvailableVolunteerOut,
    CertificateOut,
    CertificateRevokeIn,
    ProfileIn,
    RequestOut,
    ReviewIn,
    SignupIn,
    SignupOut,
    SiteChoiceOut,
    SitesIn,
    VerifiedCertificateOut,
    VolunteerDetailOut,
    VolunteerListItem,
    VolunteerOut,
)
from app.services import notify
from app.services.accounts import initials_of

MILESTONES = (5, 10, 25)
CODE_ALPHABET = (
    "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I: a code read aloud or typed from paper stays unambiguous
)
CLOSED_TASKS = ("completed", "cancelled")

LABELS = {
    "phone": "your phone number",
    "district": "the district where you live",
    "area": "your area or neighbourhood",
    "has_experience": "whether you have volunteered before",
    "experience": "what you did as a volunteer before",
    "sites": "at least one lake you are available or interested to work at",
}


def clean(value: str | None) -> str | None:
    """Trimmed text, or None for an empty one."""
    text = " ".join((value or "").split()) if value is not None else None
    return text or None


def missing_fields(profile: dict, sites: list[dict]) -> list[str]:
    """What the form still needs before the volunteer can ask the admin, as keys of LABELS."""
    missing = [key for key in ("phone", "district", "area") if not clean(profile.get(key))]
    if profile.get("has_experience") is None:
        missing.append("has_experience")
    elif profile["has_experience"] and not clean(profile.get("experience")):
        missing.append("experience")
    if not sites:
        missing.append("sites")
    return missing


def certificate_code() -> str:
    """TLC-XXXX-XXXX-XXXX: easy to read out, 32^12 possibilities, so a code cannot be guessed."""
    groups = ("".join(secrets.choice(CODE_ALPHABET) for _ in range(4)) for _ in range(3))
    return "TLC-" + "-".join(groups)


def to_out(profile: dict, sites: list[dict]) -> VolunteerOut:
    return VolunteerOut(
        id=profile["id"],
        name=profile["name"],
        email=profile["email"],
        phone=profile["phone"],
        district=profile["district"],
        area=profile["area"],
        has_experience=profile["has_experience"],
        experience=profile["experience"],
        status=profile["status"],
        requested_at=profile["requested_at"],
        reviewed_at=profile["reviewed_at"],
        review_note=profile["review_note"],
        sites=[SiteChoiceOut(**site) for site in sites],
        missing=missing_fields(profile, sites),
        tasks_contributed=profile["tasks_contributed"],
    )


class VolunteersService:
    def __init__(self, pool: asyncpg.Pool, auth: SupabaseAuthAdmin):
        self.pool = pool
        self.auth = auth

    # --- signing up -------------------------------------------------------------------------------------------

    async def signup(self, data: SignupIn) -> SignupOut:
        """Makes the account and an empty form. Nobody is added to the system by this: the admin does that."""
        if not data.agree:
            raise Invalid("Please agree to the terms to sign up.", code="terms_needed")
        email = data.email.strip().lower()
        name = " ".join(data.name.split())
        if await TeamRepository(self.pool).by_email(email):
            raise Conflict("That email already has an account. Sign in instead.", code="account_exists")
        # The Auth account first: if it fails (weak password, email taken) nothing in our tables has changed.
        auth_id = await self.auth.create_user(email, data.password, name)
        try:
            async with self.pool.acquire() as connection, connection.transaction():
                team = TeamRepository(connection)
                member = await team.insert(
                    name=name, initials=initials_of(name), email=email, job_title="Volunteer", app_role="volunteer",
                    can_sign_in=True, capacity=None, added_by=None, auth_user_id=auth_id,
                )  # fmt: skip
                await VolunteersRepository(connection).create_profile(member.id)
                await team.add_event(member.id, "volunteer_signed_up", None)
        except Exception:
            try:
                await self.auth.delete_user(auth_id)
            except Exception:  # best effort: the original error is the one to report
                pass
            raise
        return SignupOut(id=member.id, email=email)

    # --- the volunteer's own form -----------------------------------------------------------------------------

    async def mine(self, member: Member) -> VolunteerOut:
        return await self._form(VolunteersRepository(self.pool), member.id)

    async def _form(self, repo: VolunteersRepository, member_id: UUID) -> VolunteerOut:
        profile = await repo.profile(member_id)
        if profile is None:
            raise NotFound("No such volunteer.")
        return to_out(profile, await repo.sites_of(member_id))

    async def update_profile(self, member: Member, data: ProfileIn) -> VolunteerOut:
        changes = {}
        for key in ("phone", "district", "area", "experience"):
            if key in data.model_fields_set:
                changes[key] = clean(getattr(data, key))
        if "has_experience" in data.model_fields_set:
            changes["has_experience"] = data.has_experience
            if data.has_experience is False and "experience" not in data.model_fields_set:
                changes["experience"] = None  # "no" leaves nothing to describe
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            if await repo.profile(member.id, lock=True) is None:
                raise NotFound("No such volunteer.")
            await repo.update_profile(member.id, changes)
            return await self._form(repo, member.id)

    async def set_sites(self, member: Member, data: SitesIn) -> VolunteerOut:
        choices = {}
        for item in data.sites:
            choices[item.site_id] = {"site_id": item.site_id, "kind": item.kind, "note": clean(item.note)}
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            if await repo.profile(member.id, lock=True) is None:
                raise NotFound("No such volunteer.")
            unknown = set(choices) - await repo.known_sites(list(choices))
            if unknown:
                raise Invalid(
                    "One of those lakes does not exist.", code="site_unknown", details={"sites": sorted(unknown)}
                )
            await repo.replace_sites(member.id, list(choices.values()))
            return await self._form(repo, member.id)

    async def ask(self, member: Member) -> VolunteerOut:
        """Send the form to the admin. Refused, naming what is missing, until the form is complete."""
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            profile = await repo.profile(member.id, lock=True)
            if profile is None:
                raise NotFound("No such volunteer.")
            status = profile["status"]
            if status == "pending":
                raise Conflict("Your request is already with the admin.", code="already_pending")
            if status == "approved":
                raise Conflict("You are already added to the system.", code="already_approved")
            if status == "suspended":
                raise Forbidden("Your volunteer access has been paused. Ask the admin.", code="suspended")
            sites = await repo.sites_of(member.id)
            missing = missing_fields(profile, sites)
            if missing:
                raise Invalid(
                    "Finish your details first: " + ", ".join(LABELS[key] for key in missing) + ".",
                    code="profile_incomplete",
                    details={"missing": missing},
                )
            await repo.add_request(member.id, self._snapshot(profile, sites))
            await TeamRepository(connection).add_event(member.id, "volunteer_requested", member.id)
            await notify.volunteer_requested(connection, member.id)
            return await self._form(repo, member.id)

    @staticmethod
    def _snapshot(profile: dict, sites: list[dict]) -> dict:
        return {
            "name": profile["name"],
            "email": profile["email"],
            "phone": clean(profile["phone"]),
            "district": clean(profile["district"]),
            "area": clean(profile["area"]),
            "has_experience": profile["has_experience"],
            "experience": clean(profile["experience"]),
            "sites": [{"site_id": s["site_id"], "site_name": s["site_name"], "kind": s["kind"], "note": s["note"]}
                      for s in sites],
        }  # fmt: skip

    # --- the admin -------------------------------------------------------------------------------------------

    async def everyone(self, status: str | None) -> list[VolunteerListItem]:
        return [VolunteerListItem(**row) for row in await VolunteersRepository(self.pool).everyone(status)]

    async def detail(self, member_id: UUID) -> VolunteerDetailOut:
        repo = VolunteersRepository(self.pool)
        form = await self._form(repo, member_id)
        requests = [RequestOut(**row) for row in await repo.requests_of(member_id)]
        return VolunteerDetailOut(**form.model_dump(), requests=requests)

    async def review(self, admin: Member, member_id: UUID, data: ReviewIn) -> VolunteerDetailOut:
        note = clean(data.note)
        if data.decision == "reject" and (note is None or len(note) < 5):
            raise Invalid("Tell the volunteer why, in a few words.", code="note_needed")
        async with self.pool.acquire() as connection, connection.transaction():
            repo, team = VolunteersRepository(connection), TeamRepository(connection)
            profile = await repo.profile(member_id, lock=True)
            if profile is None:
                raise NotFound("No such volunteer.")
            status = profile["status"]
            rules = {"approve": ("pending", "approved"), "reject": ("pending", "rejected"),
                     "suspend": ("approved", "suspended"), "reinstate": ("suspended", "approved")}  # fmt: skip
            needed, result = rules[data.decision]
            if status != needed:
                raise Conflict(f"This volunteer is {status}, so you can't {data.decision} them.", code="wrong_status")
            request_decision = {"approve": "approved", "reject": "rejected"}.get(data.decision)
            await repo.decide(member_id, status=result, decision=request_decision, by=admin.id, note=note)
            if data.decision in ("suspend", "reinstate"):
                await team.update_account(member_id, can_sign_in=data.decision == "reinstate")
            events = {"approve": "volunteer_approved", "reject": "volunteer_rejected",
                      "suspend": "volunteer_suspended", "reinstate": "volunteer_reinstated"}  # fmt: skip
            await team.add_event(member_id, events[data.decision], admin.id)
            if data.decision in ("approve", "reject"):
                await notify.volunteer_decided(connection, member_id)
            auth_id = (await team.by_id(member_id)).auth_user_id
        if auth_id and data.decision in ("suspend", "reinstate"):
            await self.auth.set_banned(auth_id, data.decision == "suspend")
        return await self.detail(member_id)

    # --- the project manager --------------------------------------------------------------------------------

    async def available_at(self, site_id: str) -> list[AvailableVolunteerOut]:
        return [AvailableVolunteerOut(**row) for row in await VolunteersRepository(self.pool).available_at(site_id)]

    async def assign(self, manager: Member, data: AssignIn) -> AssignmentOut:
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            profile = await repo.profile(data.volunteer_id, lock=True)
            if profile is None:
                raise NotFound("No such volunteer.")
            if profile["status"] != "approved" or profile["deactivated"] or not profile["can_sign_in"]:
                raise Conflict("Only an approved volunteer can be assigned.", code="not_approved")
            if not await repo.known_sites([data.site_id]):
                raise NotFound("No such lake.")
            if await repo.site_choice(data.volunteer_id, data.site_id) is None:
                raise Conflict(
                    f"{profile['name']} has not said they are available or interested to work at this lake.",
                    code="not_available_here",
                )
            if data.task_id:
                task = await repo.task_site(data.task_id)
                if task is None:
                    raise NotFound("No such task.")
                if task[0] != data.site_id:
                    raise Invalid("That task is at another lake.", code="task_other_site")
                if task[1] in CLOSED_TASKS:
                    raise Conflict("That task is already closed.", code="task_closed")
            starts_at = data.starts_at
            if starts_at is not None:
                if starts_at.tzinfo is None:
                    starts_at = starts_at.replace(tzinfo=DHAKA)
                if starts_at < datetime.now(UTC):
                    raise Invalid("The time to turn up can't be in the past.", code="date_in_past")
            try:
                assignment_id = await repo.add_assignment(
                    volunteer_id=data.volunteer_id, site_id=data.site_id, task_id=data.task_id, by=manager.id,
                    note=clean(data.note), starts_at=starts_at, meeting_place=clean(data.meeting_place),
                )  # fmt: skip
            except asyncpg.UniqueViolationError as error:
                what = "that task" if data.task_id else "an open offer for this lake"
                raise Conflict(f"This volunteer already has {what}.", code="already_assigned") from error
            await notify.volunteer_assigned(connection, assignment_id)
            return AssignmentOut(**await repo.assignment(assignment_id))

    async def assignments(self, *, site_id: str | None = None) -> list[AssignmentOut]:
        return [AssignmentOut(**row) for row in await VolunteersRepository(self.pool).assignments(site_id=site_id)]

    async def my_assignments(self, member: Member) -> list[AssignmentOut]:
        rows = await VolunteersRepository(self.pool).assignments(volunteer_id=member.id)
        return [AssignmentOut(**row) for row in rows]

    async def respond(self, member: Member, assignment_id: int, accept: bool) -> AssignmentOut:
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            row = await repo.assignment(assignment_id, lock=True)
            if row is None or row["volunteer_id"] != member.id:
                raise NotFound("No such assignment.")  # not even whether it exists
            if row["status"] != "offered":
                raise Conflict("You have already answered this one.", code="already_answered")
            await repo.respond(assignment_id, "accepted" if accept else "declined")
            return AssignmentOut(**await repo.assignment(assignment_id))

    async def complete(self, manager: Member, assignment_id: int, contributed: bool) -> AssignmentOut:
        """The manager says whether the volunteer contributed. If so, the certificates they earn are made."""
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            row = await repo.assignment(assignment_id, lock=True)
            if row is None:
                raise NotFound("No such assignment.")
            if row["status"] != "accepted":
                raise Conflict("Only an assignment the volunteer accepted can be completed.", code="not_accepted")
            await repo.complete(assignment_id, contributed=contributed, by=manager.id)
            if contributed:
                await self._earn(repo, row)
            return AssignmentOut(**await repo.assignment(assignment_id))

    async def cancel(self, assignment_id: int) -> AssignmentOut:
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            row = await repo.assignment(assignment_id, lock=True)
            if row is None:
                raise NotFound("No such assignment.")
            if row["status"] not in ("offered", "accepted"):
                raise Conflict("This assignment is already finished.", code="not_open")
            await repo.cancel(assignment_id)
            return AssignmentOut(**await repo.assignment(assignment_id))

    # --- certificates ----------------------------------------------------------------------------------------

    async def _earn(self, repo: VolunteersRepository, assignment: dict) -> None:
        count = await repo.contributed_count(assignment["volunteer_id"])
        where = f" at {assignment['site_name']}"
        await repo.add_certificate(
            volunteer_id=assignment["volunteer_id"], kind="contribution", assignment_id=assignment["id"],
            tasks_count=count, title=f"Certificate of Contribution{where}",
        )  # fmt: skip
        if count in MILESTONES:
            await repo.add_certificate(
                volunteer_id=assignment["volunteer_id"], kind="milestone", assignment_id=None, tasks_count=count,
                title=f"{count} contributions to TerraLink",
            )  # fmt: skip

    async def my_certificates(self, member: Member) -> list[CertificateOut]:
        rows = await VolunteersRepository(self.pool).certificates(volunteer_id=member.id, status="issued")
        return [CertificateOut(**row) for row in rows]

    async def certificates(self, status: str | None) -> list[CertificateOut]:
        return [CertificateOut(**row) for row in await VolunteersRepository(self.pool).certificates(status=status)]

    async def issue(self, admin: Member, certificate_id: int) -> CertificateOut:
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            row = await repo.certificate(certificate_id, lock=True)
            if row is None:
                raise NotFound("No such certificate.")
            if row["status"] == "issued":
                raise Conflict("This certificate is already issued.", code="already_issued")
            for _ in range(5):  # a clash on 32^12 codes is practically impossible; retry anyway
                if await repo.issue_certificate(certificate_id, code=certificate_code(), by=admin.id):
                    break
            else:
                raise Conflict("Could not make a unique code. Try again.", code="code_clash")
            await TeamRepository(connection).add_event(
                row["volunteer_id"], "certificate_issued", admin.id, {"certificate_id": certificate_id}
            )
            await notify.certificate_issued(connection, certificate_id)
            return CertificateOut(**await repo.certificate(certificate_id))

    async def revoke(self, admin: Member, certificate_id: int, data: CertificateRevokeIn) -> CertificateOut:
        """Withdraws an issued certificate. Its code keeps answering, but the public check says it was revoked."""
        reason = clean(data.reason)
        if reason is None or len(reason) < 3:
            raise Invalid("Say why the certificate is withdrawn.", code="reason_needed")
        async with self.pool.acquire() as connection, connection.transaction():
            repo = VolunteersRepository(connection)
            row = await repo.certificate(certificate_id, lock=True)
            if row is None:
                raise NotFound("No such certificate.")
            if row["status"] != "issued":
                raise Conflict(f"This certificate is {row['status']}, so it can't be withdrawn.", code="not_issued")
            await repo.revoke_certificate(certificate_id, admin.id, reason)
            await TeamRepository(connection).add_event(
                row["volunteer_id"], "certificate_revoked", admin.id, {"certificate_id": certificate_id}
            )
            return CertificateOut(**await repo.certificate(certificate_id))

    async def erase_account(self, member: Member) -> None:
        """A volunteer deletes their own account: what identifies them is removed and they are signed out for good."""
        if member.app_role != "volunteer":
            raise Forbidden("Only a volunteer can delete their account here.", code="forbidden")
        async with self.pool.acquire() as connection, connection.transaction():
            team = TeamRepository(connection)
            current = await team.by_id(member.id, lock=True)
            if current is None or current.deactivated:
                raise NotFound("This account was already deleted.")
            await VolunteersRepository(connection).erase_volunteer(member.id)
            await team.add_event(member.id, "account_erased", member.id)
            auth_id = current.auth_user_id
        if auth_id:  # after the records are gone, so a failure here cannot leave a half-erased account
            try:
                await self.auth.delete_user(auth_id)
            except Exception:  # the sign-in is already refused by the team gate; ban it so it is also dead in Auth
                await self.auth.set_banned(auth_id, True)

    async def verify(self, code: str) -> VerifiedCertificateOut:
        row = await VolunteersRepository(self.pool).verified(code)
        if row is None:
            raise NotFound("No certificate has that code.")
        return VerifiedCertificateOut(**row)
