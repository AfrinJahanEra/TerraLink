"""Public endpoint hardening: IP rate limiting and Cloudflare Turnstile verification (BACKEND_PLAN.md §8)."""

from __future__ import annotations

import logging
import math
import time
from collections import deque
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


def client_ip(request: Request) -> str:
    """Best-effort client IP behind Cloudflare Tunnel / reverse proxies."""
    cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf_ip:
        return cf_ip
    forwarded = (request.headers.get("x-forwarded-for") or "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class IpRateLimiter:
    """In-memory per-(bucket, IP) sliding-window rate limiter for public endpoints."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = {}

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
        key = (bucket, ip)
        q = self._hits.setdefault(key, deque())
        cutoff = ts - window_seconds
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= limit:
            retry_after = math.ceil((q[0] + window_seconds) - ts)
            raise RateLimited(retry_after=max(1, retry_after))
        q.append(ts)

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
