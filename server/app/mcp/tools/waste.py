"""get_waste_detection: what the waste checks found at one lake: satellite findings and AI checks of residents' photos.

Satellite findings are on the lake's page (sites.view). Photo checks come from residents' reports, which only a role
with community.view sees in the app, so they are added only for such a role. Neither carries who reported anything.
"""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field

from app.core.permissions import can
from app.mcp.context import ToolRunner
from app.mcp.lookup import find_lake
from app.mcp.schemas import PhotoCheck, SatelliteFinding, WasteDetection
from app.mcp.tools.base import plural, read_only
from app.schemas.reports import StaffReportOut
from app.schemas.satellite_waste import WasteDetectionOut

NAME = "get_waste_detection"
PERMISSION = "sites.view"
TITLE = "Waste detection"
PHOTO_PERMISSION = "community.view"
MOST = 50

DESCRIPTION = (
    "Waste found at one lake. Satellite findings: patches of floating debris or vegetation seen from Sentinel-2, "
    "with their area and whether the manager confirmed or dismissed them. Photo checks: what the AI found in photos "
    "residents sent with their reports (waste or not, how bad, what kind). Newest first. "
    "No reporter details are included."
)


def to_finding(row: WasteDetectionOut) -> SatelliteFinding:
    return SatelliteFinding(
        id=str(row.id),
        waste_class=row.waste_class,
        area_m2=round(row.area_m2, 1),
        mean_probability=round(row.mean_prob, 3),
        status=row.status,
        task_id=row.task_id,
        found_at=row.created_at,
    )


def to_photo_check(report: StaffReportOut, scan: dict) -> PhotoCheck:
    # Only the AI's own words and numbers: the report's description is the resident's free text and is left out.
    return PhotoCheck(
        report_id=report.id,
        category=report.category,
        observed_on=report.observed_at,
        stage=report.stage,
        has_waste=bool(scan.get("hasWaste")),
        severity=scan.get("severity"),
        confidence=round(float(scan.get("confidence") or 0), 3),
        waste_types=list(scan.get("types") or []),
        ai_summary=scan.get("summary") or "",
        recommendation=scan.get("recommendation") or "",
    )


def _summary(name: str, findings: list[SatelliteFinding], checks: list[PhotoCheck] | None) -> str:
    confirmed = sum(1 for f in findings if f.status == "confirmed")
    parts = [f"{name}: {plural(len(findings), 'satellite finding')} ({confirmed} confirmed by the manager)"]
    if checks is not None:
        dirty = sum(1 for c in checks if c.has_waste)
        parts.append(f"{plural(len(checks), 'resident photo check')}, waste seen in {dirty}")
    return "; ".join(parts) + "."


def register(server: MCPServer, runner: ToolRunner) -> None:
    @server.tool(name=NAME, title=TITLE, description=DESCRIPTION, annotations=read_only(TITLE))
    async def get_waste_detection(
        ctx: Context,
        lake: Annotated[str, Field(description="The lake's id or name.")],
        include_oil: Annotated[
            bool, Field(description="Also show possible oil slicks. Off by default, as on the lake's page.")
        ] = False,
    ) -> WasteDetection:
        async with runner.call(ctx, NAME, PERMISSION) as call:
            site = await find_lake(call.services.sites, lake)
            found = await call.services.waste.list_for_site(site.id, include_oil=include_oil)
            rows = sorted(found.findings, key=lambda row: row.created_at, reverse=True)[:MOST]
            findings = [to_finding(row) for row in rows]
            checks = None
            if can(call.member.app_role, PHOTO_PERMISSION):
                scanned = [pair for pair in await call.services.reports.photo_checks_for_site(site.id) if pair[1]]
                scanned.sort(key=lambda pair: pair[0].observed_at, reverse=True)
                checks = [to_photo_check(report, scan) for report, scan in scanned[:MOST]]
            return WasteDetection(
                summary=_summary(site.name, findings, checks),
                lake_id=site.id,
                lake_name=site.name,
                satellite_findings=findings,
                photo_checks=checks or [],
            )
