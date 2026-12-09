"""The FastAPI application. Run it with: uvicorn app.main:app --reload"""

from fastapi import FastAPI

from app.api.v1.router import api_router

API_VERSION = "0.1.0"


def create_app() -> FastAPI:
    app = FastAPI(title="TerraLink API", version=API_VERSION)
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/health", tags=["health"])
    async def health() -> dict:
        """Is the process up? Does not touch the database; /api/v1/ready (later) does."""
        return {"status": "ok", "version": API_VERSION}

    return app


app = create_app()
