"""get_satellite_analysis: the saved before/after Sentinel-2 water comparisons for one lake, as on its page."""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from app.mcp.context import ToolRunner
from app.mcp.lookup import find_lake
from app.mcp.schemas import Comparison, SatelliteAnalysis
from app.mcp.tools.base import hectares, read_only
from app.schemas.satellite import ComparisonOut

NAME = "get_satellite_analysis"
PERMISSION = "sites.view"
TITLE = "Satellite water analysis"
MOST = 50

DESCRIPTION = (
    "Satellite (Sentinel-2) measurements of open water at one lake: each saved comparison of two dates, with the "
    "water area at each, the change in hectares and percent, the measurement's uncertainty, a verdict, and warnings "
    "such as cloud or a big gap between seasons. Newest first. "
    "A change smaller than its uncertainty is not a real change."
)


def to_comparison(row: ComparisonOut) -> Comparison:
    return Comparison(
        id=row.id,
        earlier_date=row.earlier.acquired_at.date() if row.earlier else None,
        later_date=row.later.acquired_at.date() if row.later else None,
        earlier_water_ha=hectares(row.earlier.water_area_m2) if row.earlier else None,
        later_water_ha=hectares(row.later.water_area_m2) if row.later else None,
        change_ha=hectares(row.delta_m2),
        change_percent=None if row.percent is None else round(row.percent, 1),
        uncertainty_ha=hectares(row.uncertainty_m2),
        verdict=row.verdict,
        reliable=row.reliable,
        season_gap_days=row.season_gap_days,
        warnings=list(row.warnings),
        saved_at=row.saved_at,
    )


def _summary(name: str, comparisons: list[Comparison]) -> str:
    if not comparisons:
        return f"No satellite comparison has been saved for {name} yet. A manager runs one from the lake's page."
    latest = comparisons[0]
    span = f"{latest.earlier_date} to {latest.later_date}" if latest.earlier_date and latest.later_date else "latest"
    percent = f" ({latest.change_percent:+.1f}%)" if latest.change_percent is not None else ""
    trust = "reliable" if latest.reliable else "not reliable, see warnings"
    return (
        f"{name}, {span}: open water changed by {latest.change_ha:+.2f} ha{percent}, "
        f"uncertainty ±{latest.uncertainty_ha:.2f} ha. Verdict: {latest.verdict} ({trust})."
    )


def register(server: MCPServer, runner: ToolRunner) -> None:
    @server.tool(name=NAME, title=TITLE, description=DESCRIPTION, annotations=read_only(TITLE))
    async def get_satellite_analysis(
        ctx: Context,
        lake: Annotated[str, Field(description="The lake's id or name.")],
        limit: Annotated[int, Field(ge=1, le=MOST, description="How many comparisons, newest first.")] = 10,
    ) -> SatelliteAnalysis:
        async with runner.call(ctx, NAME, PERMISSION) as call:
            site = await find_lake(call.services.sites, lake)
            rows = await call.services.satellite.list_comparisons(site.id)
            rows = sorted(rows, key=lambda row: row.saved_at, reverse=True)[:limit]
            comparisons = [to_comparison(row) for row in rows]
            return SatelliteAnalysis(
                summary=_summary(site.name, comparisons),
                lake_id=site.id,
                lake_name=site.name,
                count=len(comparisons),
                comparisons=comparisons,
            )
