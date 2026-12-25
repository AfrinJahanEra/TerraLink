"""The document library: public PDFs the assistant answers from (docs/DOCUMENT_SEARCH.md).

Anyone who may ask the assistant can list the ready documents and open one (the page behind a citation). Adding,
retrying and removing documents is for the admin, who curates the library.
"""

from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.api.deps import get_documents, require_permission
from app.core.permissions import can
from app.schemas.documents import DocumentOut
from app.schemas.team import Member
from app.services.documents import MAX_BYTES, DocumentsService

router = APIRouter(prefix="/documents", tags=["documents"])
admin_router = APIRouter(prefix="/admin/documents", tags=["documents"])

Documents = Annotated[DocumentsService, Depends(get_documents)]
Asker = Annotated[Member, Depends(require_permission("assistant.use"))]
Curator = Annotated[Member, Depends(require_permission("documents.manage"))]


@router.get("", response_model=list[DocumentOut])
async def list_documents(member: Asker, documents: Documents):
    """The documents the assistant can answer from. The admin also sees the ones that are waiting or failed."""
    return await documents.listing(everything=can(member.app_role, "documents.manage"))


@router.get("/{document_id}/file")
async def open_document(document_id: UUID, member: Asker, documents: Documents):
    """The PDF itself, so a citation can open it at the right page."""
    data, name = await documents.file(document_id, everything=can(member.app_role, "documents.manage"))
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "private, max-age=3600",
        },
    )


@admin_router.post("", response_model=DocumentOut, status_code=201)
async def add_document(
    member: Curator,
    documents: Documents,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(max_length=200)],
    publisher: Annotated[str | None, Form(max_length=120)] = None,
    source_url: Annotated[str | None, Form(max_length=500)] = None,
    licence: Annotated[str | None, Form(max_length=120)] = None,
    language: Annotated[Literal["en", "bn", "mixed"], Form()] = "en",
):
    """Adds a public PDF. It is read in the background: its status goes queued, processing, then ready or failed."""
    return await documents.upload(
        member.id,
        filename=file.filename or "document.pdf",
        data=await file.read(MAX_BYTES + 1),  # one byte over the limit is enough to refuse it, without reading the rest
        title=title,
        publisher=publisher,
        source_url=source_url,
        licence=licence,
        language=language,
    )


@admin_router.post("/retag")
async def retag_documents(member: Curator, documents: Documents):
    """Tags every document again with today's lakes and organisations. Quick: it reads no PDF and calls no Gemini."""
    return await documents.retag_all()


@admin_router.post("/graph")
async def read_missing_graphs(member: Curator, documents: Documents):
    """Queues the reading of links for every ready document that has none. Needs DOCS_GRAPH_ENABLED."""
    return await documents.queue_missing_graphs()


@admin_router.post("/{document_id}/retry", response_model=DocumentOut)
async def retry_document(document_id: UUID, member: Curator, documents: Documents):
    """Reads a failed document again, for example after the file was fixed or the quota came back."""
    return await documents.retry(document_id)


@admin_router.delete("/{document_id}", status_code=204)
async def remove_document(document_id: UUID, member: Curator, documents: Documents):
    """Removes a document, its passages and the stored file."""
    await documents.remove(document_id)
