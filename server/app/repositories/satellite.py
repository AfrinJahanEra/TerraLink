"""Database access for satellite_scenes, satellite_observations, comparisons and satellite job status."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any
from uuid import UUID

from app.integrations.satellite import ComparisonResult
from app.schemas.satellite import ComparisonOut, JobStatusOut, ObservationOut

SELECT_OBSERVATION = """
select o.id, o.site_id, o.scene_id, sc.stac_id, sc.captured_at as acquired_at, sc.cloud_cover,
       o.method, o.water_area_m2::float8 as water_area_m2, o.uncertainty_m2::float8 as uncertainty_m2,
       o.valid_percent::float8 as valid_percent, o.quality,
       o.dw_water_area_m2::float8 as dw_water_area_m2, o.rgb_media_id, o.mask_media_id,
       o.result, o.created_at
from satellite_observations o
join satellite_scenes sc on sc.id = o.scene_id
"""


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return json.loads(value)
    return dict(value) if value else {}


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, str):
        return json.loads(value)
    return list(value) if value else []


def to_observation(row) -> ObservationOut:
    return ObservationOut(
        id=row["id"],
        site_id=row["site_id"],
        scene_id=row["scene_id"],
        stac_id=row["stac_id"],
        acquired_at=row["acquired_at"],
        cloud_cover=row["cloud_cover"],
        method=row["method"],
        water_area_m2=row["water_area_m2"],
        uncertainty_m2=row["uncertainty_m2"],
        valid_percent=row["valid_percent"],
        quality=row["quality"],
        dw_water_area_m2=row["dw_water_area_m2"],
        rgb_media_id=row["rgb_media_id"],
        mask_media_id=row["mask_media_id"],
        result=_as_dict(row["result"]),
        created_at=row["created_at"],
    )


class SatelliteRepository:
    def __init__(self, db):
        self.db = db

    async def upsert_scene(
        self,
        *,
        site_id: str,
        stac_id: str,
        captured_at: datetime,
        cloud_cover: float | None,
        reflectance_offset: float,
        properties: dict[str, Any] | None,
    ) -> UUID:
        return await self.db.fetchval(
            """insert into satellite_scenes (site_id, stac_id, captured_at, cloud_cover, reflectance_offset, properties)
               values ($1, $2, $3, $4, $5, $6::jsonb)
               on conflict (site_id, stac_id) do update set
                 cloud_cover = excluded.cloud_cover,
                 reflectance_offset = excluded.reflectance_offset,
                 properties = coalesce(excluded.properties, satellite_scenes.properties)
               returning id""",
            site_id,
            stac_id,
            captured_at,
            cloud_cover,
            reflectance_offset,
            json.dumps(properties) if properties is not None else None,
        )

    async def get_observation(self, observation_id: UUID) -> ObservationOut | None:
        row = await self.db.fetchrow(SELECT_OBSERVATION + " where o.id = $1", observation_id)
        return to_observation(row) if row else None

    async def find_cached_observation(self, site_id: str, stac_id: str, method: str) -> ObservationOut | None:
        row = await self.db.fetchrow(
            SELECT_OBSERVATION + " where o.site_id = $1 and sc.stac_id = $2 and o.method = $3",
            site_id,
            stac_id,
            method,
        )
        return to_observation(row) if row else None

    async def find_observation_near(
        self,
        site_id: str,
        target_date: date,
        window_days: int,
        method: str,
    ) -> ObservationOut | None:
        """Returns the closest cached observation for (site_id, method) within ±window_days of target_date."""
        row = await self.db.fetchrow(
            SELECT_OBSERVATION
            + """ where o.site_id = $1 and o.method = $4
                  and sc.captured_at::date between ($2::date - $3 * interval '1 day')
                                               and ($2::date + $3 * interval '1 day')
                  order by (coalesce(sc.cloud_cover, 100) <= 20) desc,
                           abs(sc.captured_at::date - $2::date) asc,
                           coalesce(sc.cloud_cover, 100) asc
                  limit 1""",
            site_id,
            target_date,
            window_days,
            method,
        )
        return to_observation(row) if row else None

    async def upsert_observation(
        self,
        *,
        site_id: str,
        scene_id: UUID,
        method: str,
        water_area_m2: float,
        uncertainty_m2: float,
        valid_percent: float,
        quality: str,
        rgb_media_id: UUID | None,
        mask_media_id: UUID | None,
        result: dict[str, Any],
        created_by: UUID | None,
        dw_water_area_m2: float | None = None,
    ) -> ObservationOut:
        obs_id = await self.db.fetchval(
            """insert into satellite_observations (
                 site_id, scene_id, method, water_area_m2, uncertainty_m2, valid_percent, quality,
                 dw_water_area_m2, rgb_media_id, mask_media_id, result, created_by
               )
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, $12)
               on conflict (site_id, scene_id, method) do update set
                 water_area_m2 = excluded.water_area_m2,
                 uncertainty_m2 = excluded.uncertainty_m2,
                 valid_percent = excluded.valid_percent,
                 quality = excluded.quality,
                 dw_water_area_m2 = coalesce(excluded.dw_water_area_m2, satellite_observations.dw_water_area_m2),
                 rgb_media_id = coalesce(excluded.rgb_media_id, satellite_observations.rgb_media_id),
                 mask_media_id = coalesce(excluded.mask_media_id, satellite_observations.mask_media_id),
                 result = excluded.result
               returning id""",
            site_id,
            scene_id,
            method,
            water_area_m2,
            uncertainty_m2,
            valid_percent,
            quality,
            dw_water_area_m2,
            rgb_media_id,
            mask_media_id,
            json.dumps(result),
            created_by,
        )
        obs = await self.get_observation(obs_id)
        assert obs is not None
        return obs

    async def insert_comparison(
        self,
        *,
        site_id: str,
        earlier_obs_id: UUID,
        later_obs_id: UUID,
        comparison: ComparisonResult,
        saved_by: UUID | None,
    ) -> str:
        return await self.db.fetchval(
            """insert into comparisons (
                 site_id, earlier_obs, later_obs, delta_m2, percent, uncertainty_m2,
                 verdict, reliable, season_gap_days, warnings, saved_by
               )
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11)
               returning id""",
            site_id,
            earlier_obs_id,
            later_obs_id,
            comparison.delta_m2,
            comparison.percent,
            comparison.uncertainty_m2,
            comparison.verdict,
            comparison.reliable,
            comparison.season_gap_days,
            json.dumps(comparison.warnings),
            saved_by,
        )

    async def list_comparisons(self, site_id: str | None = None) -> list[ComparisonOut]:
        where = " where c.site_id = $1" if site_id is not None else ""
        args = (site_id,) if site_id is not None else ()
        rows = await self.db.fetch(
            f"""select c.id, c.site_id, c.earlier_obs, c.later_obs,
                       c.delta_m2::float8 as delta_m2, c.percent,
                       c.uncertainty_m2::float8 as uncertainty_m2,
                       c.verdict, c.reliable, c.season_gap_days, c.warnings,
                       m.name as saved_by, c.saved_at
                from comparisons c
                left join team_members m on m.id = c.saved_by
                {where}
                order by c.saved_at desc, c.id desc""",
            *args,
        )
        obs_ids = list({r["earlier_obs"] for r in rows} | {r["later_obs"] for r in rows})
        obs_map: dict[UUID, ObservationOut] = {}
        if obs_ids:
            obs_rows = await self.db.fetch(SELECT_OBSERVATION + " where o.id = any($1)", obs_ids)
            obs_map = {r["id"]: to_observation(r) for r in obs_rows}

        return [
            ComparisonOut(
                id=r["id"],
                site_id=r["site_id"],
                earlier_obs_id=r["earlier_obs"],
                later_obs_id=r["later_obs"],
                delta_m2=r["delta_m2"],
                percent=r["percent"],
                uncertainty_m2=r["uncertainty_m2"],
                verdict=r["verdict"],
                reliable=r["reliable"],
                season_gap_days=r["season_gap_days"],
                warnings=_as_list(r["warnings"]),
                saved_by=r["saved_by"],
                saved_at=r["saved_at"],
                earlier=obs_map.get(r["earlier_obs"]),
                later=obs_map.get(r["later_obs"]),
            )
            for r in rows
        ]

    async def get_job(self, job_id: int) -> JobStatusOut | None:
        row = await self.db.fetchrow(
            "select id, type, status, attempts, result, error, created_at, finished_at from jobs where id = $1",
            job_id,
        )
        if not row:
            return None
        raw_result = row["result"]
        parsed_result = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
        return JobStatusOut(
            id=row["id"],
            type=row["type"],
            status=row["status"],
            attempts=row["attempts"],
            result=parsed_result,
            error=row["error"],
            created_at=row["created_at"],
            finished_at=row["finished_at"],
        )
