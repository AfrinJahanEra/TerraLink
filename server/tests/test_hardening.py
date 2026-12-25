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


def _request(headers: dict, host: str | None, **settings) -> SimpleNamespace:
    """A stand-in for a Starlette request whose app carries settings (client_ip reads them from app.state)."""
    state = SimpleNamespace(settings=SimpleNamespace(**settings))
    return SimpleNamespace(
        headers=headers,
        client=SimpleNamespace(host=host) if host else None,
        app=SimpleNamespace(state=state),
    )


def test_client_ip_ignores_headers_a_client_can_forge_by_default():
    # Nothing is trusted unless an operator names a header: a made-up CF-Connecting-IP must not give a fresh bucket.
    forged = {"cf-connecting-ip": "203.0.113.9", "x-forwarded-for": "10.0.0.1, 10.0.0.2"}
    assert client_ip(_request(forged, "192.0.2.5")) == "192.0.2.5"
    assert client_ip(_request({}, None)) == "unknown"
    # A request object that has no app (as in older tests) is still handled.
    assert client_ip(SimpleNamespace(headers=forged, client=SimpleNamespace(host="192.0.2.7"))) == "192.0.2.7"


def test_client_ip_trusts_only_the_header_an_operator_names():
    behind_cloudflare = {"client_ip_header": "cf-connecting-ip", "client_ip_hops": 1}
    both = {"cf-connecting-ip": "203.0.113.9", "x-forwarded-for": "198.51.100.4"}
    assert client_ip(_request(both, "127.0.0.1", **behind_cloudflare)) == "203.0.113.9"
    # The header is named but absent (a direct call): fall back to the socket, never to another header.
    assert client_ip(_request({"x-forwarded-for": "198.51.100.4"}, "127.0.0.1", **behind_cloudflare)) == "127.0.0.1"

    # Behind one proxy of ours, the right-most X-Forwarded-For entry is what that proxy saw; the rest is client input.
    behind_caddy = {"client_ip_header": "X-Forwarded-For", "client_ip_hops": 1}
    spoofed = {"x-forwarded-for": "1.1.1.1, 2.2.2.2, 198.51.100.4"}
    assert client_ip(_request(spoofed, "10.0.0.2", **behind_caddy)) == "198.51.100.4"
    two_hops = {"client_ip_header": "x-forwarded-for", "client_ip_hops": 2}
    assert client_ip(_request(spoofed, "10.0.0.2", **two_hops)) == "2.2.2.2"
    # A value longer than any address cannot be used to bloat the limiter's keys.
    assert len(client_ip(_request({"cf-connecting-ip": "9" * 500}, "127.0.0.1", **behind_cloudflare))) <= 64


def test_ip_rate_limiter_forgets_quiet_addresses_and_caps_its_size():
    limiter = IpRateLimiter()
    # A flood of different made-up addresses...
    for number in range(limiter.SWEEP_EVERY):
        limiter.check("public_submit", f"198.51.100.{number}", limit=5, window_seconds=60.0, now=100.0)
    assert len(limiter._hits) == limiter.SWEEP_EVERY
    # ...is cleared once their window has passed, the next time the limiter sweeps.
    for number in range(limiter.SWEEP_EVERY):
        limiter.check("public_submit", "203.0.113.1", limit=10_000, window_seconds=60.0, now=1000.0 + number)
    assert len(limiter._hits) == 1

    capped = IpRateLimiter()
    capped.MAX_KEYS = 100
    for number in range(400):
        capped.check("public_submit", f"address-{number}", limit=5, window_seconds=60.0, now=100.0)
    assert len(capped._hits) <= 100 + capped.SWEEP_EVERY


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


# ---------------------------------------------------------------------------
# 6. Body size, production headers and the interactive API pages
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_oversized_json_body_is_refused_with_the_error_envelope():
    app = create_app(settings=Settings())
    app.state.pool = AsyncMock()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        big = await client.post(
            "/api/v1/public/reports",
            content=b'{"description": "' + b"x" * 1_100_000 + b'"}',
            headers={"content-type": "application/json"},
        )
        assert big.status_code == 413
        assert big.json()["error"]["code"] == "too_large"
        assert big.headers["X-Request-ID"]
        # A normal-sized body still reaches the route (here it fails validation, which is a 4xx but not 413).
        small = await client.post("/api/v1/public/reports", json={"description": "x"})
        assert small.status_code != 413


@pytest.mark.asyncio
async def test_production_hides_the_api_pages_and_sends_hsts_while_local_keeps_them():
    production = Settings(app_env="production", supabase_service_role_key="service", supabase_anon_key="anon")
    app = create_app(settings=production)
    app.state.pool = AsyncMock()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert (await client.get(path)).status_code == 404
        health = await client.get("/health")
        assert "max-age" in health.headers["Strict-Transport-Security"]
    # The server's own docs page still builds the API list from the schema.
    assert app.openapi()["paths"]

    opted_in = Settings(
        app_env="production", supabase_service_role_key="service", supabase_anon_key="anon", expose_api_docs=True
    )
    shown = create_app(settings=opted_in)
    shown.state.pool = AsyncMock()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=shown), base_url="http://test") as client:
        assert (await client.get("/openapi.json")).status_code == 200

    local = create_app(settings=Settings())
    local.state.pool = AsyncMock()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=local), base_url="http://test") as client:
        assert (await client.get("/docs")).status_code == 200
        assert "Strict-Transport-Security" not in (await client.get("/health")).headers
