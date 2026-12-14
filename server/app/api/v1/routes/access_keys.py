"""The signed-in member's own personal access keys, for AI tools that use the MCP server (docs/MCP.md)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import CurrentMember, get_pool
from app.schemas.access_keys import AccessKeyCreated, AccessKeyIn, AccessKeyOut
from app.services.access_keys import AccessKeysService

router = APIRouter(prefix="/me/access-keys", tags=["access-keys"])


def service(request: Request) -> AccessKeysService:
    return AccessKeysService(get_pool(request))


Keys = Annotated[AccessKeysService, Depends(service)]


@router.get("", response_model=list[AccessKeyOut])
async def list_keys(member: CurrentMember, keys: Keys):
    """Your keys, newest first, with when each was last used. The keys themselves are never shown again."""
    return await keys.list(member)


@router.post("", response_model=AccessKeyCreated, status_code=201)
async def create_key(member: CurrentMember, keys: Keys, body: AccessKeyIn, response: Response):
    """Makes a read-only key that acts as you. The answer holds the only copy of the key: show it once."""
    response.headers["Cache-Control"] = "no-store"
    return await keys.create(member, body)


@router.post("/{key_id}/revoke", response_model=AccessKeyOut)
async def revoke_key(key_id: UUID, member: CurrentMember, keys: Keys):
    """Cancels one of your keys. It stops working at once."""
    return await keys.revoke(member, key_id)
