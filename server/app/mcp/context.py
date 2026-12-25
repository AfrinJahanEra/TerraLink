"""What every MCP tool call goes through: who is calling, may they, and one audit line (docs/MCP.md).

The web API checks permissions in its routes (api/deps.py). MCP tools call the services directly, so each tool runs
inside `tool_call(...)`, which makes the same check with the same table (core/permissions.py) before the tool body
runs. The services keep their own "own work only" rules (a coordinator sees only their own tasks), so those apply here
without being repeated.
"""

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from app.core.errors import AppError, Forbidden
from app.core.permissions import can
from app.mcp import audit
from app.repositories.team import TeamRepository
from app.schemas.team import Member
from app.services.auth import require_team_member
from app.services.expenses import ExpensesService
from app.services.reports import ReportsService
from app.services.satellite import SatelliteService
from app.services.satellite_waste import SatelliteWasteService
from app.services.sites import SitesService
from app.services.tasks import TasksService

NOT_SIGNED_IN = "Connect with a TerraLink access key (Settings → Access keys)."
NO_PERMISSION = "Your TerraLink role can't see this. Ask your project manager if you need it."
DATABASE_DOWN = "TerraLink's database is not reachable right now. Try again in a moment."


class Services:
    """The services the tools may use: the same ones the web API uses, made for one call."""

    def __init__(self, pool, storage=None):
        self.team = TeamRepository(pool)
        self.sites = SitesService(pool)
        self.tasks = TasksService(pool)
        self.expenses = ExpensesService(pool)
        self.satellite = SatelliteService(pool, storage)
        self.waste = SatelliteWasteService(pool)
        self.reports = ReportsService(pool)


@dataclass(frozen=True)
class Call:
    """One tool call: the signed-in member, the key they used, and the services."""

    member: Member
    key_id: UUID
    services: Services


def _access_token(ctx: Context):
    request = ctx.request_context.request if ctx else None
    user = request.scope.get("user") if request is not None else None
    return getattr(user, "access_token", None)


class ToolRunner:
    """Builds `Call`s. `services` makes the Services for one call; tests hand in fakes."""

    def __init__(self, services: Callable[[], Services | None]):
        self._services = services

    @asynccontextmanager
    async def call(self, ctx: Context, tool: str, permission: str) -> AsyncIterator[Call]:
        started = time.perf_counter()
        member_id = key_id = None
        outcome = "ok"
        try:
            token = _access_token(ctx)
            if token is None or not token.subject:
                raise ToolError(NOT_SIGNED_IN)
            services = self._services()
            if services is None:
                raise ToolError(DATABASE_DOWN)
            member_id, key_id = UUID(token.subject), UUID(token.client_id)
            # Read the team row again on every call, so a role change or a deactivation counts at once.
            try:
                member = require_team_member(await services.team.by_id(member_id))
            except Forbidden as error:
                raise ToolError(error.message) from error
            if not can(member.app_role, permission):
                raise ToolError(NO_PERMISSION)
            try:
                yield Call(member=member, key_id=key_id, services=services)
            except AppError as error:
                # Services raise plain-language errors ("No such water body."); pass the words on, nothing else.
                raise ToolError(error.message) from error
        except ToolError:
            outcome = "refused"
            raise
        except Exception:
            outcome = "failed"
            raise
        finally:
            audit.record(tool, member_id, key_id, outcome, (time.perf_counter() - started) * 1000)
