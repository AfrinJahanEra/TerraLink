"""Collects the routers under /api/v1. Each resource gets one module in routes/ and is included here."""

from fastapi import APIRouter

from app.api.v1.routes import me

api_router = APIRouter()

api_router.include_router(me.router)
