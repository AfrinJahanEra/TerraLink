"""The FastAPI application. Run it with: uvicorn app.main:app --reload"""

import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import ServiceUnavailable, register_error_handlers
from app.core.hardening import IpRateLimiter, client_ip
from app.core.logging import configure_logging
from app.core.security import TokenVerifier
from app.db.pool import create_pool
from app.integrations.embeddings import GeminiEmbedder
from app.integrations.gemini_docs import GeminiDocumentAnswerer
from app.integrations.gemini_graph import GeminiGraphExtractor
from app.integrations.openrouter_vision import OpenRouterWasteVerifier
from app.integrations.storage import DiskStorage
from app.integrations.supabase_auth import SupabaseAuthAdmin
from app.mcp.server import build_mcp
from app.ml.waste_detector import DetectorUnavailable, WasteDetector

API_VERSION = "0.1.0"
MAX_JSON_BYTES = 1_000_000  # one megabyte of JSON; photos and PDFs are multipart uploads with their own caps
log = logging.getLogger("terralink.api")


def create_app(settings: Settings | None = None, pool: asyncpg.Pool | None = None) -> FastAPI:
    """`pool` lets tests hand in their own connection pool; otherwise one is opened when the server starts."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        opened = None
        if app.state.pool is None:
            opened = app.state.pool = await create_pool(settings)
        if app.state.detector is None:
            try:
                app.state.detector = WasteDetector.load(settings.waste_model_path, settings.waste_threshold)
                log.info("Waste detector loaded (%s)", app.state.detector.version)
            except DetectorUnavailable as error:
                # The rest of the API works; residents are told the photo check is not set up (run `make models`).
                log.warning("%s", error.message)
        if app.state.vision_verifier is not None:
            log.info("OpenRouter vision fallback enabled (%s)", ", ".join(app.state.vision_verifier.models))
        if settings.turnstile_secret:
            # The web app shows the box only when built with the matching VITE_TURNSTILE_SITE_KEY. Without it every
            # public report, join and volunteer sign-up is refused, so say so once at start-up.
            log.info(
                "Turnstile is on: new reports, joining a report and volunteer sign-ups need a token, so the web app "
                "must be built with VITE_TURNSTILE_SITE_KEY or those requests are refused."
            )
        async with app.state.mcp.session_manager.run():  # the MCP server at /mcp (docs/MCP.md)
            yield
        if app.state.vision_verifier is not None:
            await app.state.vision_verifier.close()
        await app.state.verifier.close()
        await app.state.auth_admin.close()
        if opened:
            await opened.close()

    # The interactive pages list every route, admin ones included, so they are off in production unless asked for.
    # Everything inside the server that needs the schema calls app.openapi() directly and is not affected.
    show_api_docs = settings.expose_api_docs or not settings.is_production
    app = FastAPI(
        title="TerraLink API",
        version=API_VERSION,
        lifespan=lifespan,
        docs_url="/docs" if show_api_docs else None,
        redoc_url="/redoc" if show_api_docs else None,
        openapi_url="/openapi.json" if show_api_docs else None,
    )
    configure_logging(json_logs=settings.is_production)
    app.state.settings = settings
    app.state.pool = pool
    app.state.storage = DiskStorage(settings.storage_dir)
    app.state.detector = None  # loaded when the server starts; tests put their own here
    app.state.vision_verifier = OpenRouterWasteVerifier.from_settings(settings)
    app.state.embedder = GeminiEmbedder.from_settings(settings)  # None without GEMINI_API_KEY
    app.state.doc_answerer = GeminiDocumentAnswerer.from_settings(settings)
    app.state.doc_graph = GeminiGraphExtractor.from_settings(settings)
    app.state.verifier = TokenVerifier(settings)
    app.state.auth_admin = SupabaseAuthAdmin(settings)
    app.state.public_limiter = IpRateLimiter()
    register_error_handlers(app)

    @app.middleware("http")
    async def request_logging_and_headers(request: Request, call_next):
        req_id = (request.headers.get("x-request-id") or "").strip() or uuid4().hex[:16]
        started = time.perf_counter()
        # No form or comment is anywhere near this size, so a bigger JSON body is a mistake or an attack. Uploads are
        # multipart (photos 10 MB, PDFs 25 MB, capped where they are read) and are not affected.
        declared = request.headers.get("content-length", "")
        if "json" in request.headers.get("content-type", "") and declared.isdigit() and int(declared) > MAX_JSON_BYTES:
            response = JSONResponse(
                status_code=413,
                content={
                    "error": {"code": "too_large", "message": "That request is too large to send.", "details": None}
                },
            )
        else:
            response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = req_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if settings.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        log.info(
            "%s %s -> %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={
                "request_id": req_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
                "client_ip": client_ip(request),
            },
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
        # The browser may only read these cross-origin; /workspace polls with ETag and If-None-Match.
        expose_headers=["ETag"],
        allow_credentials=False,  # the browser sends a bearer token, never cookies
    )
    app.include_router(api_router, prefix="/api/v1")
    app.state.mcp = build_mcp(app)

    @app.get("/health", tags=["health"])
    async def health() -> dict:
        """Is the process up? Does not touch the database; /ready does."""
        return {"status": "ok", "version": API_VERSION}

    @app.get("/ready", tags=["health"])
    async def ready(request: Request) -> dict:
        """Can it reach the database? Used by Docker's health check, so the worker starts after the API is usable."""
        try:
            await request.app.state.pool.fetchval("select 1")
        except Exception as error:  # no pool yet, or the database is down
            raise ServiceUnavailable("The database is not reachable.") from error
        return {"status": "ready"}

    return app


app = create_app()
