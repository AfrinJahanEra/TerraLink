"""Collects the routers under /api/v1. Each resource gets one module in routes/ and is included here."""

from fastapi import APIRouter

from app.api.v1.routes import accounts, expenses, me, public, reports, sites, tasks

api_router = APIRouter()

api_router.include_router(me.router)
api_router.include_router(accounts.router)
api_router.include_router(sites.router)
api_router.include_router(reports.router)
api_router.include_router(tasks.router)
api_router.include_router(expenses.router)
api_router.include_router(expenses.budget_router)
api_router.include_router(public.router)
