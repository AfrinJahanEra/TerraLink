"""Database access for satellite_waste_detections and satellite_observations.waste_summary."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from app.ml.satellite_waste_contract import Finding
from app.schemas.satellite_waste import WasteDetectionOut

SELECT_DETECTION = """
select d.id, d.site_id, s.name as site_name, d.observation_id, d.class as waste_class,
       ST_AsGeoJSON(d.geometry)::json as geometry, d.area_m2::float8 as area_m2,
       d.pixel_count, d.mean_prob::float8 as mean_prob, d.max_prob::float8 as max_prob,
       d.model_version, d.status, m.name as reviewed_by, d.reviewed_at, d.review_note,
       d.task_id, d.created_at
from satellite_waste_detections d
join sites s on s.id = d.site_id
left join team_members m on m.id = d.reviewed_by
"""


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return json.loads(value)
    return dict(value) if value else {}


def to_detection(row) -> WasteDetectionOut:
    return WasteDetectionOut(
        id=row["id"],
        site_id=row["site_id"],
        site_name=row["site_name"],
        observation_id=row["observation_id"],
        waste_class=row["waste_class"],
        geometry=_as_dict(row["geometry"]),
        area_m2=row["area_m2"],
        pixel_count=row["pixel_count"],
        mean_prob=row["mean_prob"],
        max_prob=row["max_prob"],
        model_version=row["model_version"],
        status=row["status"],
        reviewed_by=row["reviewed_by"],
        reviewed_at=row["reviewed_at"],
        review_note=row["review_note"],
        task_id=row["task_id"],
        created_at=row["created_at"],
    )


class SatelliteWasteRepository:
    def __init__(self, db):
        self.db = db

    async def get_observation_scan_context(self, observation_id: UUID):
        """Returns the observation, scene metadata and site_id needed to run a waste scan."""
        return await self.db.fetchrow(
            """select o.id as observation_id, o.site_id, o.method,
                      sc.stac_id, sc.captured_at, sc.cloud_cover, sc.reflectance_offset, sc.properties
               from satellite_observations o
               join satellite_scenes sc on sc.id = o.scene_id
               where o.id = $1""",
            observation_id,
        )

    async def replace_for_observation(
        self,
        *,
        site_id: str,
        observation_id: UUID,
        findings: list[Finding],
        model_version: str,
        summary: dict[str, Any],
    ) -> list[UUID]:
        """Store findings and summary for one observation (idempotent on retries for unreviewed findings)."""
        await self.db.execute(
            "delete from satellite_waste_detections where observation_id = $1 and status = 'new' and task_id is null",
            observation_id,
        )
        ids: list[UUID] = []
        for f in findings:
            det_id = await self.db.fetchval(
                """insert into satellite_waste_detections (
                     site_id, observation_id, class, geometry, area_m2, pixel_count,
                     mean_prob, max_prob, model_version
                   )
                   values ($1, $2, $3, ST_SetSRID(ST_GeomFromGeoJSON($4), 4326), $5, $6, $7, $8, $9)
                   returning id""",
                site_id,
                observation_id,
                f.label,
                json.dumps(f.geometry),
                f.area_m2,
                f.pixel_count,
                f.mean_prob,
                f.max_prob,
                model_version,
            )
            ids.append(det_id)

        await self.db.execute(
            "update satellite_observations set waste_summary = $2::jsonb where id = $1",
            observation_id,
            json.dumps(summary),
        )
        return ids

    async def get(self, detection_id: UUID) -> WasteDetectionOut | None:
        row = await self.db.fetchrow(SELECT_DETECTION + " where d.id = $1", detection_id)
        return to_detection(row) if row else None

    async def lock(self, detection_id: UUID):
        return await self.db.fetchrow(
            "select id, site_id, status, task_id from satellite_waste_detections where id = $1 for update",
            detection_id,
        )

    async def list_for_site(self, site_id: str, *, include_oil: bool = False) -> list[WasteDetectionOut]:
        oil_clause = "" if include_oil else " and d.class <> 'oil'"
        rows = await self.db.fetch(
            SELECT_DETECTION + f" where d.site_id = $1{oil_clause} order by d.created_at desc, d.id desc",
            site_id,
        )
        return [to_detection(r) for r in rows]

    async def latest_summary(self, site_id: str) -> dict[str, Any] | None:
        raw = await self.db.fetchval(
            """select o.waste_summary
               from satellite_observations o
               join satellite_scenes sc on sc.id = o.scene_id
               where o.site_id = $1 and o.waste_summary is not null
               order by sc.captured_at desc, o.created_at desc
               limit 1""",
            site_id,
        )
        if raw is None:
            return None
        return _as_dict(raw)

    async def list_new_for_inbox(self) -> list[WasteDetectionOut]:
        """Unreviewed findings shown in the manager's bell (oil is hidden by default per §4c)."""
        rows = await self.db.fetch(
            SELECT_DETECTION + " where d.status = 'new' and d.class <> 'oil' order by d.created_at desc, d.id desc"
        )
        return [to_detection(r) for r in rows]

    async def review(
        self,
        detection_id: UUID,
        *,
        status: str,
        reviewed_by: UUID,
        review_note: str | None,
    ) -> None:
        await self.db.execute(
            """update satellite_waste_detections
               set status = $2, reviewed_by = $3, reviewed_at = now(), review_note = $4
               where id = $1""",
            detection_id,
            status,
            reviewed_by,
            review_note,
        )

    async def link_task(self, detection_id: UUID, task_id: str, by: UUID) -> None:
        """Ties the finding to its task. Acting on a finding confirms it, so a finding that was still new becomes
        confirmed by `by` (the table requires a reviewer for any status but new)."""
        await self.db.execute(
            """update satellite_waste_detections
               set task_id = $2,
                   status = 'confirmed',
                   reviewed_by = coalesce(reviewed_by, $3),
                   reviewed_at = coalesce(reviewed_at, now()),
                   review_note = coalesce(review_note, 'Confirmed by creating a task')
               where id = $1""",
            detection_id,
            task_id,
            by,
        )
