"""Checks the access key an AI client sends as `Authorization: Bearer tl_...` (docs/MCP.md, "Access keys").

The SDK's bearer middleware calls `verify_token` on every request and answers 401 when it returns None. The key is
looked up by its SHA-256 hash and the owner's team row is read again (services/access_keys.py), so a cancelled key, an
expired one, or a person whose sign-in was turned off is refused on the very next request.
"""

import logging
from collections.abc import Callable

import asyncpg
from mcp.server.auth.provider import AccessToken

from app.services.access_keys import AccessKeysService, hash_key

SCOPE = "mcp:read"
log = logging.getLogger("terralink.mcp")


class AccessKeyVerifier:
    """`pool` returns the app's connection pool; it is opened when the server starts, after this object is made."""

    def __init__(self, pool: Callable[[], asyncpg.Pool | None]):
        self._pool = pool

    async def verify_token(self, token: str) -> AccessToken | None:
        pool = self._pool()
        if pool is None:
            return None
        try:
            found = await AccessKeysService(pool).authenticate(token)
        except (OSError, asyncpg.PostgresError):
            # The database went away mid-request. Refuse rather than fail open; limits.py answers 503 when it is down.
            log.warning("mcp: could not check an access key, the database did not answer")
            return None
        if found is None:
            return None
        owner, member = found
        return AccessToken(
            token=hash_key(token.strip()),  # never keep the key itself in the request scope
            client_id=str(owner.key_id),
            subject=str(member.id),
            scopes=list(owner.scopes),
            expires_at=int(owner.expires_at.timestamp()),
        )
