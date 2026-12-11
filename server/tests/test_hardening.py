"""Tests for Phase 8 hardening: rate limits, Cloudflare Turnstile, magic bytes, JSON logging & PII redaction."""

from __future__ import annotations

import io
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from PIL import Image

from app.core.config import Settings
from app.core.errors import Forbidden
from app.core.hardening import TURNSTILE_HEADER, IpRateLimiter, RateLimited, client_ip, verify_turnstile
from app.core.logging import JsonFormatter, redact_pii
from app.main import create_app
from app.services.images import has_valid_magic_bytes

# ---------------------------------------------------------------------------
# 1. Magic-byte upload validation
# ---------------------------------------------------------------------------


def _encode_image(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format=fmt)
    return buf.getvalue()


def test_has_valid_magic_bytes_accepts_jpeg_png_webp_and_rejects_others():
    assert has_valid_magic_bytes(_encode_image("JPEG")) is True
    assert has_valid_magic_bytes(_encode_image("PNG")) is True
    assert has_valid_magic_bytes(_encode_image("WEBP")) is True

    assert has_valid_magic_bytes(b"") is False
    assert has_valid_magic_bytes(b"<html><body>not an image</body></html>") is False
    assert has_valid_magic_bytes(b"%PDF-1.7\n1 0 obj\n") is False
    assert has_valid_magic_bytes(b"MZ\x90\x00" + b"\x00" * 32) is False
    assert has_valid_magic_bytes(_encode_image("GIF")) is False


# ---------------------------------------------------------------------------
# 2. IP rate limiter & proxy IP extraction
# ---------------------------------------------------------------------------


def test_ip_rate_limiter_enforces_window_and_isolates_ips():
    limiter = IpRateLimiter()
    limiter.check("public_submit", "1.2.3.4", limit=2, window_seconds=60.0, now=100.0)
    limiter.check("public_submit", "1.2.3.4", limit=2, window_seconds=60.0, now=110.0)

    with pytest.raises(RateLimited) as exc:
        limiter.check("public_submit", "1.2.3.4", limit=2, window_seconds=60.0, now=120.0)
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) == 40

    # Different IP is unaffected
    limiter.check("public_submit", "5.6.7.8", limit=2, window_seconds=60.0, now=120.0)

    # Once first timestamp ages out (> 60s), original IP is allowed again
    limiter.check("public_submit", "1.2.3.4", limit=2, window_seconds=60.0, now=161.0)


def test_client_ip_prefers_cloudflare_then_xff_then_socket():
    req_cf = SimpleNamespace(
        headers={"cf-connecting-ip": "203.0.113.9", "x-forwarded-for": "10.0.0.1, 10.0.0.2"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert client_ip(req_cf) == "203.0.113.9"

    req_xff = SimpleNamespace(
        headers={"x-forwarded-for": "198.51.100.4, 10.0.0.2"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert client_ip(req_xff) == "198.51.100.4"

    req_direct = SimpleNamespace(headers={}, client=SimpleNamespace(host="192.0.2.5"))
    assert client_ip(req_direct) == "192.0.2.5"


# ---------------------------------------------------------------------------
# 3. Cloudflare Turnstile verification
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_turnstile_skipped_without_secret_and_enforced_with_secret():
    # Empty secret -> local dev skip
    await verify_turnstile(None, secret="")

    # Missing token with secret set -> 403
    with pytest.raises(Forbidden) as exc:
        await verify_turnstile("", secret="secret-key")
    assert exc.value.code == "turnstile_failed"

    # Valid siteverify response -> passes
    ok_client = AsyncMock()
    ok_client.post.return_value = SimpleNamespace(status_code=200, json=lambda: {"success": True})
    await verify_turnstile("valid-token", secret="secret-key", remote_ip="203.0.113.1", http_client=ok_client)
    ok_client.post.assert_awaited_once()

    # Rejected token -> 403
    bad_client = AsyncMock()
    bad_client.post.return_value = SimpleNamespace(
        status_code=200, json=lambda: {"success": False, "error-codes": ["invalid-input-response"]}
    )
    with pytest.raises(Forbidden) as exc:
        await verify_turnstile("bad-token", secret="secret-key", http_client=bad_client)
    assert exc.value.code == "turnstile_failed"

    # Network failure -> 403
    err_client = AsyncMock()
    err_client.post.side_effect = httpx.ConnectError("network down")
    with pytest.raises(Forbidden) as exc:
        await verify_turnstile("tok", secret="secret-key", http_client=err_client)
    assert exc.value.code == "turnstile_failed"


# ---------------------------------------------------------------------------
# 4. Structured JSON logging & PII redaction
# ---------------------------------------------------------------------------


def test_redact_pii_and_json_formatter_scrub_sensitive_data():
    raw = (
        "Reporter nusrat@terralink.org phone +8801712345678 and 01999887766 "
        "sent Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3OCJ9.sig12345678 "
        "with password=mySecret123 api_key=AIzaSy12345"
    )
    scrubbed = redact_pii(raw)
    for leaked in ("nusrat@terralink.org", "01712345678", "01999887766", "eyJhbGci", "mySecret123", "AIzaSy12345"):
        assert leaked not in scrubbed
    assert "[REDACTED_EMAIL]" in scrubbed
    assert "[REDACTED_PHONE]" in scrubbed
    assert "Bearer [REDACTED]" in scrubbed
    assert "password=[REDACTED]" in scrubbed
    assert "api_key=[REDACTED]" in scrubbed

    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="terralink.api",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Failed login for %s with token=%s",
        args=("admin@iut-dhaka.edu", "secret_tok_999"),
        exc_info=None,
    )
    record.request_id = "req-123"
    record.status = 403
    parsed = json.loads(formatter.format(record))
    assert parsed["level"] == "INFO"
    assert parsed["request_id"] == "req-123"
    assert parsed["status"] == 403
    assert "admin@iut-dhaka.edu" not in parsed["message"]
    assert "secret_tok_999" not in parsed["message"]


# ---------------------------------------------------------------------------
# 5. Security headers & public endpoint integration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_security_headers_turnstile_and_public_rate_limit():
    app = create_app(settings=Settings(turnstile_secret="test-turnstile-secret"))
    app.state.pool = AsyncMock()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Health endpoint returns security headers + X-Request-ID
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.headers["X-Content-Type-Options"] == "nosniff"
        assert health.headers["X-Frame-Options"] == "DENY"
        assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert health.headers["X-Request-ID"]

        # Public report submission without Turnstile header -> 403 turnstile_failed
        resp = await client.post(
            "/api/v1/public/reports",
            json={
                "category": "waste_dumping",
                "description": "Plastic waste piled along the lake edge.",
                "latitude": 23.79,
                "longitude": 90.41,
                "observed_at": "2026-02-15",
                "photo_ids": [],
            },
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "turnstile_failed"

        # Public read rate limit triggers 429 when bucket is exhausted
        with patch("app.api.v1.routes.public.PUBLIC_READ_LIMIT", 1):
            with patch("app.api.v1.routes.public.SitesRepository.all", new=AsyncMock(return_value=[])):
                r1 = await client.get("/api/v1/public/sites", headers={TURNSTILE_HEADER: "unused"})
                r2 = await client.get("/api/v1/public/sites")
        assert r1.status_code == 200
        assert r2.status_code == 429
        assert "Retry-After" in r2.headers
