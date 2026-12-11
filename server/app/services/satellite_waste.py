"""Satellite waste scanning and manager review workflow (BACKEND_PLAN.md §2a, §4c)."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from typing import Any
from uuid import UUID

import asyncpg
import numpy as np

from app.core.errors import Conflict, Invalid, NotFound
from app.integrations.satellite import (
    METHOD_COMPOSITE,
    MIN_RELIABLE_AREA_HA,
    SceneCandidate,
    SceneRaster,
    _extract_epsg,
    read_scene,
    read_scene_bands,
)
from app.ml.satellite_waste import (
    build_lake_mask,
    extract_findings_and_summary,
    preprocess_bands,
    tile_and_score,
)
from app.ml.satellite_waste_contract import (
    DEFAULT_THRESHOLDS,
    EARTH_SEARCH_ASSETS,
    MIN_PIXELS,
    SatelliteWasteSegmenter,
)
from app.repositories.jobs import Job
from app.repositories.satellite_waste import SatelliteWasteRepository
from app.repositories.sites import SitesRepository
from app.schemas.satellite_waste import SiteWasteOut, WasteDetectionOut, WasteReviewIn
from app.schemas.team import Member

log = logging.getLogger("terralink.satellite_waste")


class SatelliteWasteService:
    """Runs the SegFormer/U-Net waste scan on satellite observations and handles manager review."""

    def __init__(
        self,
        pool: asyncpg.Pool,
        segmenter: SatelliteWasteSegmenter | None = None,
        *,
        min_pixels: int = MIN_PIXELS,
        oil_threshold: float = 0.8,
        bands_reader: Callable[..., tuple[np.ndarray, dict[str, Any]]] = read_scene_bands,
        scene_reader: Callable[[SceneCandidate, list[float]], SceneRaster] = read_scene,
    ):
        self.pool = pool
        self.segmenter = segmenter
        self.min_pixels = min_pixels
        self.thresholds: dict[str, float | None] = {**DEFAULT_THRESHOLDS, "oil": oil_threshold}
        self._read_bands = bands_reader
        self._read_scene = scene_reader

    async def list_for_site(self, site_id: str, *, include_oil: bool = False) -> SiteWasteOut:
        if not await SitesRepository(self.pool).exists(site_id):
            raise NotFound("No such water body.")
        repo = SatelliteWasteRepository(self.pool)
        findings = await repo.list_for_site(site_id, include_oil=include_oil)
        summary = await repo.latest_summary(site_id)
        return SiteWasteOut(site_id=site_id, findings=findings, latest_summary=summary)

    async def review(self, member: Member, detection_id: UUID, data: WasteReviewIn) -> WasteDetectionOut:
        """Manager confirms or dismisses a satellite waste finding (§2a). Dismissing requires a note."""
        note = (data.note or "").strip() or None
        if data.status == "dismissed" and not note:
            raise Invalid("Add a note explaining why this finding was dismissed.", code="note_needed")

        async with self.pool.acquire() as connection, connection.transaction():
            repo = SatelliteWasteRepository(connection)
            row = await repo.lock(detection_id)
            if row is None:
                raise NotFound("No such satellite finding.")
            if row["status"] != "new":
                raise Conflict(
                    f"This finding has already been {row['status']}.",
                    code="already_reviewed",
                )
            await repo.review(detection_id, status=data.status, reviewed_by=member.id, review_note=note)

        updated = await SatelliteWasteRepository(self.pool).get(detection_id)
        assert updated is not None
        return updated

    async def scan_observation(self, observation_id: UUID) -> dict[str, Any]:
        """Run the satellite waste model on one observation and persist findings + waste_summary."""
        if self.segmenter is None:
            return {"status": "skipped", "reason": "model_not_installed"}

        repo = SatelliteWasteRepository(self.pool)
        ctx = await repo.get_observation_scan_context(observation_id)
        if ctx is None:
            raise NotFound(f"Observation '{observation_id}' not found.")
        if ctx["method"] == METHOD_COMPOSITE:
            return {"status": "skipped", "reason": "composite_observation"}

        site = await SitesRepository(self.pool).get(ctx["site_id"])
        if site is None:
            raise NotFound(f"Site '{ctx['site_id']}' not found.")
        if site.area_ha < MIN_RELIABLE_AREA_HA:
            return {"status": "skipped", "reason": "site_below_min_area"}

        raw_props = ctx["properties"]
        props = json.loads(raw_props) if isinstance(raw_props, str) else (dict(raw_props) if raw_props else {})
        assets = props.get("_assets") or {}
        if not assets:
            return {"status": "skipped", "reason": "scene_assets_missing"}

        epsg = _extract_epsg(props)
        scene = SceneCandidate(
            id=ctx["stac_id"],
            acquired_at=ctx["captured_at"].isoformat(),
            cloud_cover=ctx["cloud_cover"],
            days_from_target=0,
            epsg=epsg,
            properties=props,
            assets=assets,
        )
        image_box = site.image_box if site.image_box else site.bbox
        offset = float(ctx["reflectance_offset"] or 0.0)

        raw_bands, meta = await asyncio.to_thread(self._read_bands, scene, image_box, list(EARTH_SEARCH_ASSETS))
        scl_raster = await asyncio.to_thread(self._read_scene, scene, image_box)
        reflectance = await asyncio.to_thread(preprocess_bands, raw_bands, offset)
        proba = await asyncio.to_thread(tile_and_score, self.segmenter, reflectance)
        usable_mask = await asyncio.to_thread(
            build_lake_mask,
            site.outline,
            site.holes,
            scl_raster.scl,
            origin_x=meta["origin_x"],
            origin_y=meta["origin_y"],
            resolution=meta["resolution"],
            epsg=meta["epsg"],
        )
        findings, summary = await asyncio.to_thread(
            extract_findings_and_summary,
            proba,
            usable_mask,
            origin_x=meta["origin_x"],
            origin_y=meta["origin_y"],
            resolution=meta["resolution"],
            epsg=meta["epsg"],
            model_version=self.segmenter.model_version,
            min_pixels=self.min_pixels,
            thresholds=self.thresholds,
        )

        async with self.pool.acquire() as connection, connection.transaction():
            ids = await SatelliteWasteRepository(connection).replace_for_observation(
                site_id=site.id,
                observation_id=observation_id,
                findings=findings,
                model_version=self.segmenter.model_version,
                summary=summary,
            )

        return {
            "status": "done",
            "observation_id": str(observation_id),
            "site_id": site.id,
            "findings_count": len(ids),
            "summary": summary,
        }

    async def run_scan_job(self, job: Job) -> dict[str, Any]:
        return await self.scan_observation(UUID(job.payload["observation_id"]))
