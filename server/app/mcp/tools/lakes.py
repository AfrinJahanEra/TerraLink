"""get_lake_info: the water bodies TerraLink watches, the same list the manager's Lakes page shows."""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from app.mcp.context import ToolRunner
from app.mcp.lookup import find_lake
from app.mcp.schemas import Decision, Lake, LakeInfo
from app.mcp.tools.base import plural, read_only, taka
from app.schemas.sites import Point, SiteOut

NAME = "get_lake_info"
PERMISSION = "sites.view"
TITLE = "Lake information"

DESCRIPTION = (
    "List the lakes, ponds, canals and wetlands TerraLink watches in Bangladesh, or give the details of one. "
    "Each has its status, area in hectares, open residents' reports, planned budget and the manager's latest decision. "
    "Ask for one lake by id or name to also get its outline as GeoJSON."
)


def _ring(points: list[Point]) -> list[list[float]]:
    """TerraLink keeps [lat, lon]; GeoJSON wants [lon, lat] and a ring that ends where it starts."""
    ring = [[lon, lat] for lat, lon in points]
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return ring


def to_lake(site: SiteOut, *, with_outline: bool = False) -> Lake:
    outline = None
    if with_outline and site.outline:
        outline = {"type": "Polygon", "coordinates": [_ring(site.outline), *(_ring(hole) for hole in site.holes)]}
    decision = site.decision
    return Lake(
        id=site.id,
        name=site.name,
        name_bn=site.name_bn,
        location=site.location,
        type=site.type,
        area_ha=round(site.area_ha, 2),
        status=site.status,
        open_reports=site.open_reports,
        planned_budget_bdt=site.planned_budget,
        review_note=site.review_note,
        latest_decision=Decision(status=decision.status, note=decision.note, decided_at=decision.decided_at)
        if decision
        else None,
        center_lat_lon=list(site.center),
        outline_geojson=outline,
    )


def _summary(lakes: list[Lake]) -> str:
    if len(lakes) == 1:
        lake = lakes[0]
        return (
            f"{lake.name} ({lake.location}) is a {lake.type} of {lake.area_ha} ha. Status: {lake.status}. "
            f"{plural(lake.open_reports, 'open report')}. Planned budget {taka(lake.planned_budget_bdt)}."
        )
    review = sum(1 for lake in lakes if lake.status == "needs_review")
    reports = sum(lake.open_reports for lake in lakes)
    every = plural(len(lakes), "water body", "water bodies")
    return f"{every}; {review} need review; {plural(reports, 'open report')}."


def register(server: MCPServer, runner: ToolRunner) -> None:
    @server.tool(name=NAME, title=TITLE, description=DESCRIPTION, annotations=read_only(TITLE))
    async def get_lake_info(
        ctx: Context,
        lake: Annotated[
            str | None, Field(description="A lake's id or name, e.g. 'Gulshan Lake'. Leave out to list them all.")
        ] = None,
    ) -> LakeInfo:
        async with runner.call(ctx, NAME, PERMISSION) as call:
            if lake:
                lakes = [to_lake(await find_lake(call.services.sites, lake), with_outline=True)]
            else:
                lakes = [to_lake(site) for site in await call.services.sites.list()]
            return LakeInfo(summary=_summary(lakes), count=len(lakes), lakes=lakes)
