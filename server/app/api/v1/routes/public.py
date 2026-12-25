"""What residents can do without signing in: see the map, follow their own report, and report a problem.

Nothing here returns a reporter's name, contact or email, and rejected reports never appear. Rate limiting and the
Turnstile check on these endpoints arrive in Phase 8 (BACKEND_PLAN.md §3)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile

from app.api.deps import get_media, get_pool
from app.api.v1.routes.media import read_upload
from app.core.config import get_settings
from app.core.hardening import TURNSTILE_HEADER, IpRateLimiter, client_ip, verify_turnstile
from app.repositories.sites import SitesRepository
from app.schemas.media import ScanOut
from app.schemas.reports import Created, JoinIn, MineOut, PublicReportOut, PublicSiteOut, ReportIn
from app.schemas.volunteers import SignupIn, SignupOut, VerifiedCertificateOut
from app.services.media import MediaService
from app.services.reports import ReportsService
from app.services.volunteers import VolunteersService

router = APIRouter(prefix="/public", tags=["public"])
_default_limiter = IpRateLimiter()

PUBLIC_READ_LIMIT = 120  # requests / minute / IP
PUBLIC_UPLOAD_LIMIT = 15  # photo uploads / minute / IP
PUBLIC_SUBMIT_LIMIT = 10  # report submissions / minute / IP


def _rate_limiter(request: Request) -> IpRateLimiter:
    limiter = getattr(request.app.state, "public_limiter", None)
    if limiter is None:
        limiter = _default_limiter
    return limiter


def _limit_read(request: Request) -> None:
    _rate_limiter(request).check("public_read", client_ip(request), limit=PUBLIC_READ_LIMIT)


def _limit_upload(request: Request) -> None:
    _rate_limiter(request).check("public_upload", client_ip(request), limit=PUBLIC_UPLOAD_LIMIT)


async def _guard_submit(request: Request) -> None:
    ip = client_ip(request)
    _rate_limiter(request).check("public_submit", ip, limit=PUBLIC_SUBMIT_LIMIT)
    settings = getattr(request.app.state, "settings", None) or get_settings()
    token = request.headers.get(TURNSTILE_HEADER)
    await verify_turnstile(token, secret=settings.turnstile_secret, remote_ip=ip)


async def _guard_upload(request: Request) -> None:
    """Photos are limited per address only. A human-check token works once, and a report has up to three photos before
    its own submit, so the token is asked for on the submit (a report, joining one, a sign-up), where spam is made."""
    _rate_limiter(request).check("public_upload", client_ip(request), limit=PUBLIC_UPLOAD_LIMIT)


def reports_service(request: Request) -> ReportsService:
    return ReportsService(get_pool(request))


Reports = Annotated[ReportsService, Depends(reports_service)]


@router.get("/sites", response_model=list[PublicSiteOut], dependencies=[Depends(_limit_read)])
async def public_sites(request: Request):
    """Every lake's outline and its public group (stable, needs attention, not enough data)."""
    sites = await SitesRepository(get_pool(request)).all()
    return [PublicSiteOut(**site.model_dump()) for site in sites]


@router.get("/reports", response_model=list[PublicReportOut], dependencies=[Depends(_limit_read)])
async def public_reports(reports: Reports):
    return await reports.public_list()


@router.get("/reports/mine", response_model=list[MineOut], dependencies=[Depends(_limit_read)])
async def my_reports(
    reports: Reports, tokens: Annotated[str, Query(description="Tracking tokens, comma separated")] = ""
):
    """The stage and the reviewer's latest note, for the person who holds the tracking token."""
    return await reports.mine(tokens.split(","))


@router.get("/reports/{report_id}", response_model=PublicReportOut, dependencies=[Depends(_limit_read)])
async def public_report(report_id: str, reports: Reports):
    return await reports.public_get(report_id)


@router.post("/reports", response_model=Created, status_code=201, dependencies=[Depends(_guard_submit)])
async def submit_report(reports: Reports, body: ReportIn):
    """Report a problem. At least one uploaded photo must show waste. The answer carries the tracking token."""
    return await reports.submit_public(body)


@router.post(
    "/reports/{report_id}/join", response_model=Created, status_code=201, dependencies=[Depends(_guard_submit)]
)
async def join_report(reports: Reports, report_id: str, body: JoinIn):
    """Add your photos to a report of the same problem and follow it. The answer carries your own tracking token."""
    return await reports.join(report_id, body)


Media = Annotated[MediaService, Depends(get_media)]


@router.post("/reports/photos", response_model=ScanOut, status_code=201, dependencies=[Depends(_guard_upload)])
async def scan_photo(media: Media, photo: Annotated[UploadFile, File()]):
    """Upload one photo for a report. It is checked for waste on the spot and the result comes back with its id; send
    the id in `photo_ids` when submitting the report."""
    return await media.scan_report_photo(await read_upload(photo))


@router.get("/media/{media_id}", dependencies=[Depends(_limit_read)])
async def public_photo(media_id: UUID, media: Media):
    """A report photo or its marked-up copy. Photos of rejected reports are not served."""
    data, mime = await media.public_file(media_id)
    return Response(data, media_type=mime, headers={"Cache-Control": "public, max-age=86400, immutable"})


PUBLIC_SIGNUP_LIMIT = 5  # volunteer sign-ups / minute / IP


async def _guard_signup(request: Request) -> None:
    ip = client_ip(request)
    _rate_limiter(request).check("public_signup", ip, limit=PUBLIC_SIGNUP_LIMIT)
    settings = getattr(request.app.state, "settings", None) or get_settings()
    await verify_turnstile(request.headers.get(TURNSTILE_HEADER), secret=settings.turnstile_secret, remote_ip=ip)


def volunteers_service(request: Request) -> VolunteersService:
    return VolunteersService(get_pool(request), request.app.state.auth_admin)


Volunteers = Annotated[VolunteersService, Depends(volunteers_service)]


@router.post("/volunteers/signup", response_model=SignupOut, status_code=201, dependencies=[Depends(_guard_signup)])
async def volunteer_signup(volunteers: Volunteers, body: SignupIn):
    """Sign up to volunteer. This only makes the account and an empty form: the admin adds a volunteer to the system
    after they have filled the form and asked."""
    return await volunteers.signup(body)


@router.get("/certificates/{code}", response_model=VerifiedCertificateOut, dependencies=[Depends(_limit_read)])
async def verify_certificate(code: str, volunteers: Volunteers):
    """Check a certificate by its code: who it is for and what for. Nothing else about the volunteer is shown."""
    return await volunteers.verify(code)
