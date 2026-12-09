"""The FastAPI application. Run it with: uvicorn app.main:app --reload"""

from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import ServiceUnavailable, register_error_handlers
from app.core.security import TokenVerifier
from app.db.pool import create_pool
from app.integrations.supabase_auth import SupabaseAuthAdmin

API_VERSION = "0.1.0"


def create_app(settings: Settings | None = None, pool: asyncpg.Pool | None = None) -> FastAPI:
    """`pool` lets tests hand in their own connection pool; otherwise one is opened when the server starts."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        opened = None
        if app.state.pool is None:
            opened = app.state.pool = await create_pool(settings)
        yield
        await app.state.verifier.close()
        await app.state.auth_admin.close()
        if opened:
            await opened.close()

    app = FastAPI(title="TerraLink API", version=API_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.state.pool = pool
    app.state.verifier = TokenVerifier(settings)
    app.state.auth_admin = SupabaseAuthAdmin(settings)
    register_error_handlers(app)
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
