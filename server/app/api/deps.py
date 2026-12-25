"""What routes depend on: the signed-in member, and permission checks. Routes never read headers or tables directly."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request

from app.core.errors import Forbidden, ServiceUnavailable, Unauthorized
from app.core.permissions import can
from app.repositories.team import TeamRepository
from app.schemas.team import Member
from app.services.auth import require_team_member


def get_pool(request: Request):
    pool = request.app.state.pool
    if pool is None:
        raise ServiceUnavailable("The database is not reachable.")
    return pool


def get_media(request: Request):
    """Photo uploads and reads: the shared storage and, when its weights are installed, the waste detector."""
    from app.services.media import MediaService

    state = request.app.state
    return MediaService(get_pool(request), state.storage, state.detector, getattr(state, "vision_verifier", None))


def get_documents(request: Request):
    """The document library and document answers (docs/DOCUMENT_SEARCH.md). Tests put their own fakes on app.state."""
    from app.services.documents import DocumentsService

    state = request.app.state
    settings = state.settings
    return DocumentsService(
        get_pool(request), state.storage, state.embedder, state.doc_answerer,
        min_similarity=settings.docs_min_similarity,
        graph=getattr(state, "doc_graph", None), graph_enabled=settings.docs_graph_enabled,
        graph_hops=settings.docs_graph_hops, graph_extra=settings.docs_graph_extra,
    )  # fmt: skip


def get_docs(request: Request):
    """The live /docs page (docs/DOCS_MODULE.md): it reads the running app (models, endpoints) as well as the tables."""
    from app.services.docs import DocsService

    return DocsService(get_pool(request), request.app)


def bearer_token(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise Unauthorized("Sign in to continue.", code="not_signed_in")
    return token.strip()


async def current_member(request: Request, token: Annotated[str, Depends(bearer_token)]) -> Member:
    """The signed-in team member. Raises 401 without a valid token and 403 unless the team row lets them in (§1a)."""
    identity = await request.app.state.verifier.verify(token)
    team = TeamRepository(get_pool(request))
    member = require_team_member(await team.by_auth_user_id(identity.user_id))
    if member.invite_pending and await team.accept_invite(member.id):
        # Getting in for the first time is how an invitation is known to have been opened: from now on work can be
        # given to this person.
        await team.add_event(member.id, "invite_accepted", member.id)
        member = member.model_copy(update={"invite_pending": False})
    return member


CurrentMember = Annotated[Member, Depends(current_member)]


def require_permission(permission: str) -> Callable:
    """Passes only when the member's role has the permission: Depends(require_permission("budget.view"))."""

    async def check(member: CurrentMember) -> Member:
        if not can(member.app_role, permission):
            raise Forbidden("You don't have permission to do that.", code="forbidden")
        return member

    return check
