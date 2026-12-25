"""What every request to /mcp passes before the MCP SDK sees it (docs/MCP.md, "Limits").

1. The database must be up: without it no key can be checked, so the answer is 503, not a misleading 401.
2. A browser page may call /mcp only from one of TerraLink's own origins (CORS_ORIGINS). The MCP spec asks servers to
   check Origin so a web page cannot reach a server on someone's machine through DNS rebinding. Desktop clients send
   no Origin and pass.
3. Rate limits: per access key, and per network address so many made-up keys from one place are slowed down too.
"""

import hashlib
import json

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.hardening import IpRateLimiter, RateLimited, pick_client_ip

PER_KEY_PER_MINUTE = 120
PER_ADDRESS_PER_MINUTE = 240


def _header(scope: Scope, name: bytes) -> str:
    for key, value in scope.get("headers") or []:
        if key == name:
            return value.decode("latin-1").strip()
    return ""


def _address(scope: Scope, trusted_header: str = "", hops: int = 1) -> str:
    """The same rule as core/hardening.client_ip: the socket address, unless an operator trusts one proxy header."""
    headers = {key.decode("latin-1").lower(): value.decode("latin-1") for key, value in scope.get("headers") or []}
    client = scope.get("client")
    return pick_client_ip(headers, client[0] if client else None, trusted_header=trusted_header, hops=hops)


async def _refuse(send: Send, status: int, code: str, message: str, headers: dict[str, str] | None = None) -> None:
    body = json.dumps({"error": {"code": code, "message": message, "details": None}}).encode()
    raw = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    raw += [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    await send({"type": "http.response.start", "status": status, "headers": raw})
    await send({"type": "http.response.body", "body": body})


class McpGate:
    """Wraps the SDK's ASGI app. `state` is the FastAPI app's state: the pool is read on each request."""

    def __init__(
        self,
        inner: ASGIApp,
        state,
        allowed_origins: list[str],
        *,
        client_ip_header: str = "",
        client_ip_hops: int = 1,
    ):
        self.inner = inner
        self.state = state
        self.allowed_origins = {origin.rstrip("/") for origin in allowed_origins}
        self.client_ip_header = client_ip_header
        self.client_ip_hops = client_ip_hops
        self.limiter = IpRateLimiter()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.inner(scope, receive, send)
            return
        if getattr(self.state, "pool", None) is None:
            await _refuse(send, 503, "not_ready", "TerraLink's database is not reachable. Try again shortly.")
            return
        origin = _header(scope, b"origin").rstrip("/")
        if origin and origin not in self.allowed_origins:
            await _refuse(send, 403, "origin_not_allowed", "This web page may not call TerraLink's MCP server.")
            return
        try:
            address = _address(scope, self.client_ip_header, self.client_ip_hops)
            self.limiter.check("mcp-address", address, limit=PER_ADDRESS_PER_MINUTE)
            authorization = _header(scope, b"authorization")
            if authorization:
                # Bucket by a hash of the token alone ("Bearer  x" and "bearer x" are the same key), so the key itself
                # is never held in memory longer than this request.
                token = authorization.split()[-1]
                bucket = hashlib.sha256(token.encode()).hexdigest()
                self.limiter.check("mcp-key", bucket, limit=PER_KEY_PER_MINUTE)
        except RateLimited as error:
            await _refuse(send, 429, error.code, error.message, error.headers)
            return
        await self.inner(scope, receive, send)
