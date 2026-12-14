"""AI Assistant endpoints (BACKEND_PLAN.md §3, §4d)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_documents, get_pool, require_permission
from app.core.config import get_settings
from app.schemas.assistant import AskIn, AskOut, ConversationOut
from app.schemas.team import Member
from app.services.assistant import AssistantService

router = APIRouter(prefix="/assistant", tags=["assistant"])


def service(request: Request) -> AssistantService:
    settings = getattr(request.app.state, "settings", None) or get_settings()
    planner = getattr(request.app.state, "assistant_planner", None)
    return AssistantService(get_pool(request), settings, planner=planner, documents=get_documents(request))


Assistant = Annotated[AssistantService, Depends(service)]
User = Annotated[Member, Depends(require_permission("assistant.use"))]


@router.post("/ask", response_model=AskOut)
async def ask_assistant(member: User, assistant: Assistant, body: AskIn):
    """Answer a question from TerraLink's database within the caller's role (English, Bangla or Banglish)."""
    return await assistant.ask(member, body)


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
async def get_conversation(conversation_id: UUID, member: User, assistant: Assistant):
    """Return one of the caller's own assistant conversations."""
    return await assistant.get_conversation(member, conversation_id)
