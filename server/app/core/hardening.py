"""Public endpoint hardening: IP rate limiting and Cloudflare Turnstile verification (BACKEND_PLAN.md §8)."""

from __future__ import annotations

import logging
import math
import time
from collections import deque
from collections.abc import Mapping
from typing import Any

import httpx
from fastapi import Request

from app.core.errors import AppError, Forbidden

log = logging.getLogger("terralink.hardening")

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TURNSTILE_HEADER = "cf-turnstile-response"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"

    def __init__(
        self,
        message: str = "Too many requests. Please wait a moment and try again.",
        *,
        retry_after: int = 60,
    ):
        super().__init__(message)
        self.headers = {"Retry-After": str(max(1, retry_after))}


MAX_ADDRESS_LENGTH = 64  # an IPv6 address is at most 45 characters; anything longer is not an address


def pick_client_ip(
    headers: Mapping[str, str],
    socket_host: str | None,
    *,
    trusted_header: str = "",
    hops: int = 1,
) -> str:
    """The address rate limits are counted by.

    A client can send any header it likes, so by default only the socket address counts (uvicorn already replaces it
    with the proxy's X-Forwarded-For value when --proxy-headers is on and the proxy is trusted). Name a header in
    CLIENT_IP_HEADER only when a proxy you run sets it and strips any copy the client sent: Cloudflare sets
    CF-Connecting-IP, and Caddy or nginx set X-Forwarded-For. For X-Forwarded-For the entry `hops` from the right is
    used, because each proxy appends the address it saw; the left-most entries are whatever the client claimed.
    """
    name = (trusted_header or "").strip().lower()
    if name:
        raw = (headers.get(name) or "").strip()
        if raw:
            if name == "x-forwarded-for":
                parts = [part.strip() for part in raw.split(",") if part.strip()]
                if parts:
                    return parts[max(0, len(parts) - max(1, hops))][:MAX_ADDRESS_LENGTH]
            else:
                return raw.split(",")[0].strip()[:MAX_ADDRESS_LENGTH]
    return (socket_host or "unknown")[:MAX_ADDRESS_LENGTH]


def client_ip(request: Request) -> str:
    """The address of the caller, by the CLIENT_IP_HEADER rule in `pick_client_ip`."""
    settings = getattr(getattr(getattr(request, "app", None), "state", None), "settings", None)
    return pick_client_ip(
        request.headers,
        request.client.host if request.client else None,
        trusted_header=getattr(settings, "client_ip_header", ""),
        hops=getattr(settings, "client_ip_hops", 1),
    )


class IpRateLimiter:
    """In-memory per-(bucket, IP) sliding-window rate limiter for public endpoints."""

    SWEEP_EVERY = 512  # calls between clean-ups of addresses that have gone quiet
    MAX_KEYS = 50_000  # a hard ceiling, so a flood of different addresses cannot grow memory without bound

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._widest_window = 60.0
        self._calls = 0

    def check(
        self,
        bucket: str,
        ip: str,
        *,
        limit: int,
        window_seconds: float = 60.0,
        now: float | None = None,
    ) -> None:
        ts = time.monotonic() if now is None else now
        self._widest_window = max(self._widest_window, window_seconds)
        self._calls += 1
        if self._calls % self.SWEEP_EVERY == 0 or len(self._hits) > self.MAX_KEYS:
            self._sweep(ts)
        key = (bucket, ip)
        q = self._hits.setdefault(key, deque())
        cutoff = ts - window_seconds
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= limit:
            retry_after = math.ceil((q[0] + window_seconds) - ts)
            raise RateLimited(retry_after=max(1, retry_after))
        q.append(ts)

    def _sweep(self, ts: float) -> None:
        """Forget addresses with no hit inside the widest window, then, if still too many, the oldest ones."""
        cutoff = ts - self._widest_window
        for key in [key for key, q in self._hits.items() if not q or q[-1] <= cutoff]:
            del self._hits[key]
        overflow = len(self._hits) - self.MAX_KEYS
        if overflow > 0:  # dicts keep insertion order, so the first keys are the oldest
            for key in list(self._hits)[:overflow]:
                del self._hits[key]

    def reset(self) -> None:
        self._hits.clear()


async def verify_turnstile(
    token: str | None,
    *,
    secret: str,
    remote_ip: str | None = None,
    http_client: Any = None,
) -> None:
    """Verify a Cloudflare Turnstile token. No-op when `secret` is empty (local development)."""
    if not (secret or "").strip():
        return
    cleaned = (token or "").strip()
    if not cleaned:
        raise Forbidden("Complete the human verification check before submitting.", code="turnstile_failed")

    payload = {"secret": secret.strip(), "response": cleaned}
    if remote_ip and remote_ip != "unknown":
        payload["remoteip"] = remote_ip

    try:
        if http_client is not None:
            resp = await http_client.post(TURNSTILE_VERIFY_URL, data=payload, timeout=5.0)
        else:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(TURNSTILE_VERIFY_URL, data=payload)
        data = resp.json() if resp.status_code == 200 else {}
    except Exception as exc:
        log.warning("Cloudflare Turnstile verification error: %s", exc)
        raise Forbidden("Could not verify human check. Please try again.", code="turnstile_failed") from exc

    if not data.get("success"):
        log.info("Turnstile rejected submission: %s", data.get("error-codes"))
        raise Forbidden("Human verification failed. Please try again.", code="turnstile_failed")
