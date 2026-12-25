"""Volunteers (docs/VOLUNTEERS.md): the volunteer's own form, the admin's queue and certificates, and the project
manager's assignments. The public sign-up and the certificate check are in routes/public.py (they need no sign-in)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import get_pool, require_permission
from app.schemas.team import Member
from app.schemas.volunteers import (
    AssignIn,
    AssignmentOut,
    AvailableVolunteerOut,
    CertificateOut,
    CertificateRevokeIn,
    CompleteIn,
    ProfileIn,
    RespondIn,
    ReviewIn,
    SitesIn,
    VolunteerDetailOut,
    VolunteerListItem,
    VolunteerOut,
)
from app.services.volunteers import VolunteersService

Volunteer = Annotated[Member, Depends(require_permission("volunteer.profile"))]
Reviewer = Annotated[Member, Depends(require_permission("volunteer.review"))]
Issuer = Annotated[Member, Depends(require_permission("certificates.issue"))]
Assigner = Annotated[Member, Depends(require_permission("volunteer.assign"))]
Viewer = Annotated[Member, Depends(require_permission("volunteer.view"))]


def service(request: Request) -> VolunteersService:
    return VolunteersService(get_pool(request), request.app.state.auth_admin)


Volunteers = Annotated[VolunteersService, Depends(service)]

# What a volunteer does with their own things: /me/volunteer/...
me_router = APIRouter(prefix="/me/volunteer", tags=["volunteers"])


@me_router.get("", response_model=VolunteerOut)
async def my_form(member: Volunteer, volunteers: Volunteers):
    """The volunteer's form, where they are in the process, and what is still missing before they can ask the admin."""
    return await volunteers.mine(member)


@me_router.patch("", response_model=VolunteerOut)
async def update_my_form(member: Volunteer, volunteers: Volunteers, body: ProfileIn):
    return await volunteers.update_profile(member, body)


@me_router.put("/sites", response_model=VolunteerOut)
async def set_my_sites(member: Volunteer, volunteers: Volunteers, body: SitesIn):
    """Replace the list of lakes they are available or interested at. Allowed at any time, also once approved."""
    return await volunteers.set_sites(member, body)


@me_router.post("/request", response_model=VolunteerOut)
async def ask_the_admin(member: Volunteer, volunteers: Volunteers):
    """Send the form to the admin. 422 `profile_incomplete` (with `missing`) until the form is complete."""
    return await volunteers.ask(member)


@me_router.get("/assignments", response_model=list[AssignmentOut])
async def my_assignments(member: Volunteer, volunteers: Volunteers):
    return await volunteers.my_assignments(member)


@me_router.post("/assignments/{assignment_id}/respond", response_model=AssignmentOut)
async def respond(assignment_id: int, member: Volunteer, volunteers: Volunteers, body: RespondIn):
    return await volunteers.respond(member, assignment_id, body.accept)


@me_router.delete("", status_code=204)
async def delete_my_account(member: Volunteer, volunteers: Volunteers):
    """Delete my volunteer account: my details are removed, open offers are cancelled and I am signed out. The
    certificates I earned stay as a record of the work, without my name."""
    await volunteers.erase_account(member)
    return Response(status_code=204)


@me_router.get("/certificates", response_model=list[CertificateOut])
async def my_certificates(member: Volunteer, volunteers: Volunteers):
    """Only issued certificates: one the admin has not issued yet is not shown."""
    return await volunteers.my_certificates(member)


# The admin: who asked, the answer, and the certificates.
admin_router = APIRouter(prefix="/admin", tags=["volunteers"])


@admin_router.get("/volunteers", response_model=list[VolunteerListItem])
async def list_volunteers(
    _: Reviewer,
    volunteers: Volunteers,
    status: Annotated[Literal["draft", "pending", "approved", "rejected", "suspended"] | None, Query()] = None,
):
    """Everyone who signed up, requests waiting first."""
    return await volunteers.everyone(status)


@admin_router.get("/volunteers/{volunteer_id}", response_model=VolunteerDetailOut)
async def volunteer_detail(volunteer_id: UUID, _: Reviewer, volunteers: Volunteers):
    return await volunteers.detail(volunteer_id)


@admin_router.post("/volunteers/{volunteer_id}/review", response_model=VolunteerDetailOut)
async def review_volunteer(volunteer_id: UUID, admin: Reviewer, volunteers: Volunteers, body: ReviewIn):
    """approve or reject a pending request (rejecting needs a note), suspend an approved volunteer, or reinstate one."""
    return await volunteers.review(admin, volunteer_id, body)


@admin_router.get("/certificates", response_model=list[CertificateOut])
async def list_certificates(
    _: Issuer, volunteers: Volunteers, status: Annotated[Literal["pending", "issued", "revoked"] | None, Query()] = None
):
    return await volunteers.certificates(status)


@admin_router.post("/certificates/{certificate_id}/issue", response_model=CertificateOut)
async def issue_certificate(certificate_id: int, admin: Issuer, volunteers: Volunteers):
    """Give the certificate its code and email the volunteer."""
    return await volunteers.issue(admin, certificate_id)


@admin_router.post("/certificates/{certificate_id}/revoke", response_model=CertificateOut)
async def revoke_certificate(certificate_id: int, admin: Issuer, volunteers: Volunteers, body: CertificateRevokeIn):
    """Withdraw an issued certificate, with a reason. Its code then says "revoked" on the public check page."""
    return await volunteers.revoke(admin, certificate_id, body)


# The project manager: who is available at a lake, and who is assigned.
manager_router = APIRouter(tags=["volunteers"])


@manager_router.get("/sites/{site_id}/volunteers", response_model=list[AvailableVolunteerOut])
async def available_volunteers(site_id: str, _: Viewer, volunteers: Volunteers):
    """Approved volunteers who marked this lake as available or interested, available ones first."""
    return await volunteers.available_at(site_id)


@manager_router.get("/volunteer-assignments", response_model=list[AssignmentOut])
async def list_assignments(_: Viewer, volunteers: Volunteers, site_id: Annotated[str | None, Query()] = None):
    return await volunteers.assignments(site_id=site_id)


@manager_router.post("/volunteer-assignments", response_model=AssignmentOut, status_code=201)
async def assign_volunteer(manager: Assigner, volunteers: Volunteers, body: AssignIn):
    """409 `not_available_here` unless the volunteer marked this lake, `not_approved` unless the admin approved them."""
    return await volunteers.assign(manager, body)


@manager_router.post("/volunteer-assignments/{assignment_id}/complete", response_model=AssignmentOut)
async def complete_assignment(assignment_id: int, manager: Assigner, volunteers: Volunteers, body: CompleteIn):
    """Say whether the volunteer contributed. If so, their certificates are made for the admin to issue."""
    return await volunteers.complete(manager, assignment_id, body.contributed)


@manager_router.post("/volunteer-assignments/{assignment_id}/cancel", response_model=AssignmentOut)
async def cancel_assignment(assignment_id: int, _: Assigner, volunteers: Volunteers):
    return await volunteers.cancel(assignment_id)
