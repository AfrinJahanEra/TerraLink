"""The live /docs page (docs/DOCS_MODULE.md): everyone reads it while it is open, and only the admin changes it."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile

from app.api.deps import get_docs, require_permission
from app.api.v1.routes.media import read_upload
from app.core.hardening import client_ip
from app.schemas.docs import (
    DocsAdmin,
    DocsPublic,
    DocsSettingsIn,
    DocsSettingsOut,
    MoveIn,
    SectionAdmin,
    SectionCreate,
    SectionPatch,
    TeamIn,
    TeamPatch,
    TeamPublic,
)
from app.schemas.team import Member
from app.services.docs import DocsService

public_router = APIRouter(prefix="/public/docs", tags=["docs"])
admin_router = APIRouter(prefix="/admin/docs", tags=["docs"])

Docs = Annotated[DocsService, Depends(get_docs)]
Editor = Annotated[Member, Depends(require_permission("docs.manage"))]
PUBLIC_READ_LIMIT = 120  # requests / minute / IP, the same as the other public reads


def _limit(request: Request) -> None:
    request.app.state.public_limiter.check("public_docs", client_ip(request), limit=PUBLIC_READ_LIMIT)


# --- for everyone ----------------------------------------------------------------------------------------------------


@public_router.get("", response_model=DocsPublic)
async def read_docs(request: Request, docs: Docs):
    """The sections, team and live numbers. If closed, answers 403 with why: docs_off, docs_not_yet or docs_ended."""
    _limit(request)
    return await docs.public()


@public_router.get("/team/{team_id}/photo")
async def team_photo(team_id: UUID, request: Request, docs: Docs):
    """One team member's photo, already cut to a square. Cached by the browser; the page's address carries a version."""
    _limit(request)
    photo = await docs.photo(team_id)
    return Response(photo, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})


# --- the admin -------------------------------------------------------------------------------------------------------


@admin_router.get("", response_model=DocsAdmin)
async def read_for_editing(member: Editor, docs: Docs):
    """Everything, including drafts and hidden sections, whether or not the page is open."""
    return await docs.admin()


@admin_router.put("/settings", response_model=DocsSettingsOut)
async def save_settings(member: Editor, docs: Docs, body: DocsSettingsIn):
    """Switch the page on or off, and optionally the window in which it is visible. Takes effect at once."""
    return await docs.save_settings(member, body)


@admin_router.post("/sections", response_model=SectionAdmin, status_code=201)
async def add_section(member: Editor, docs: Docs, body: SectionCreate):
    """A new, empty section at the end of its group. The public does not see it until it is published."""
    return await docs.create_section(member, body)


@admin_router.patch("/sections/{section_id}", response_model=SectionAdmin)
async def edit_section(section_id: str, member: Editor, docs: Docs, body: SectionPatch):
    """Rename a section, show or hide it, or save a draft of its text. The draft is not public until it is published."""
    return await docs.patch_section(member, section_id, body)


@admin_router.post("/sections/{section_id}/publish", response_model=SectionAdmin)
async def publish_section(section_id: str, member: Editor, docs: Docs):
    """Makes the saved draft the text the public reads."""
    return await docs.publish_section(member, section_id)


@admin_router.post("/sections/{section_id}/discard", response_model=SectionAdmin)
async def discard_draft(section_id: str, member: Editor, docs: Docs):
    """Throws the draft away. The published text stays as it was."""
    return await docs.discard_draft(member, section_id)


@admin_router.post("/sections/{section_id}/move", response_model=list[SectionAdmin])
async def move_section(section_id: str, member: Editor, docs: Docs, body: MoveIn):
    """Moves a section one place up or down within its group. Answers with all the sections in their new order."""
    return await docs.move_section(section_id, body.direction)


@admin_router.delete("/sections/{section_id}", status_code=204)
async def delete_section(section_id: str, member: Editor, docs: Docs):
    """Removes a section for good. The Team section cannot be removed (hide it instead)."""
    await docs.delete_section(section_id)
    return Response(status_code=204)


@admin_router.post("/team", response_model=TeamPublic, status_code=201)
async def add_team_member(member: Editor, docs: Docs, body: TeamIn):
    """Adds a person to the Team section. Their email is published on the page."""
    return await docs.add_team(member, body)


@admin_router.patch("/team/{team_id}", response_model=TeamPublic)
async def edit_team_member(team_id: UUID, member: Editor, docs: Docs, body: TeamPatch):
    """Changes a team member's name, role or email."""
    return await docs.patch_team(member, team_id, body)


@admin_router.post("/team/{team_id}/photo", response_model=TeamPublic)
async def set_team_photo(team_id: UUID, member: Editor, docs: Docs, file: Annotated[UploadFile, File()]):
    """Sets a team member's photo (JPG, PNG or WebP). It is cut to a square and shrunk, so every card looks alike."""
    return await docs.set_team_photo(member, team_id, await read_upload(file))


@admin_router.delete("/team/{team_id}", status_code=204)
async def delete_team_member(team_id: UUID, member: Editor, docs: Docs):
    """Removes a person from the Team section."""
    await docs.delete_team(team_id)
    return Response(status_code=204)
