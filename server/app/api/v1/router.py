"""Collects the routers under /api/v1. Each resource gets one module in routes/ and is included here."""

from fastapi import APIRouter

from app.api.v1.routes import (
    access_keys,
    accounts,
    assistant,
    docs,
    documents,
    expenses,
    me,
    media,
    meetings,
    public,
    reports,
    satellite,
    satellite_waste,
    sites,
    tasks,
    team,
    volunteers,
    workspace,
)

api_router = APIRouter()

api_router.include_router(me.router)
api_router.include_router(access_keys.router)
api_router.include_router(accounts.router)
api_router.include_router(sites.router)
api_router.include_router(satellite.router)
api_router.include_router(satellite.site_comparisons_router)
api_router.include_router(satellite_waste.site_waste_router)
api_router.include_router(satellite_waste.waste_router)
api_router.include_router(assistant.router)
api_router.include_router(docs.admin_router)
api_router.include_router(docs.public_router)
api_router.include_router(documents.router)
api_router.include_router(documents.admin_router)
api_router.include_router(reports.router)
api_router.include_router(media.router)
api_router.include_router(tasks.router)
api_router.include_router(expenses.router)
api_router.include_router(expenses.budget_router)
api_router.include_router(team.router)
api_router.include_router(meetings.router)
api_router.include_router(volunteers.me_router)
api_router.include_router(volunteers.admin_router)
api_router.include_router(volunteers.manager_router)
api_router.include_router(workspace.router)
api_router.include_router(public.router)
