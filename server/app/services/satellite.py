"""Satellite water-change orchestration: observation jobs, composites, comparisons and monthly monitoring (§4b)."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import asyncpg

from app.core.clock import today_in_dhaka
from app.core.errors import Invalid, NotFound
from app.integrations.dynamic_world import DynamicWorldEstimator, DynamicWorldResult, apply_dynamic_world
from app.integrations.satellite import (
    BUFFER_METERS,
    METHOD_COMPOSITE,
    METHOD_SINGLE,
    METHOD_SOURCE,
    MIN_RELIABLE_AREA_HA,
    NDWI_THRESHOLD,
    RENDER_HEIGHT,
    RENDER_WIDTH,
    SceneAnalysis,
    SceneCandidate,
    SceneRaster,
    analyse_scene,
    compare_observations,
    composite_rasters,
    find_scenes,
    read_scene,
    render_images,
)
from app.integrations.storage import Storage
from app.repositories.jobs import Job, JobsRepository
from app.repositories.media import MediaRepository
from app.repositories.satellite import SatelliteRepository
from app.repositories.sites import SitesRepository
from app.schemas.satellite import (
    ComparisonCreateIn,
    ComparisonOut,
    JobStatusOut,
    ObservationJobOut,
    ObservationOut,
    ObservationRequestIn,
)
from app.schemas.sites import SiteOut
from app.schemas.team import Member

log = logging.getLogger("terralink.satellite")

MEDIA_BUCKET = "media"
COMPOSITE_MAX_SCENES = 8
COMPOSITE_MAX_CLOUD = 20.0
WIDER_SUGGESTION_DAYS = 120


def _parse_iso_datetime(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def _measured(observation: ObservationOut) -> dict[str, Any]:
    """What compare_observations needs from a stored observation. How well the two water layers agree is only in the
    result payload, and leaving it out let old measurements report a loss that a new one would refuse to."""
    return {
        "water_area_m2": observation.water_area_m2,
        "uncertainty_m2": observation.uncertainty_m2,
        "quality": observation.quality,
        "acquired_at": observation.acquired_at,
        "agreement": observation.result.get("agreement"),
    }


def _site_image_box(site: SiteOut) -> list[float]:
    return site.image_box if site.image_box else site.bbox


def _observation_payload(
    *,
    site: SiteOut,
    scene: SceneCandidate,
    raster: SceneRaster,
    analysis: SceneAnalysis,
    method: str,
    rgb_media_id: UUID,
    mask_media_id: UUID,
    agreement: float,
    quality: str,
    dw_result: DynamicWorldResult | None = None,
    dw_agreement: float | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Result JSON stored in satellite_observations.result — mirrors observation.js observe() output."""
    payload: dict[str, Any] = {
        "id": f"{site.id}:{scene.id}",
        "siteId": site.id,
        "sceneId": scene.id,
        "acquiredAt": scene.acquired_at,
        "cloudCover": scene.cloud_cover,
        "source": METHOD_SOURCE,
        "method": method,
        "threshold": NDWI_THRESHOLD,
        "bufferMeters": BUFFER_METERS,
        "resolutionMeters": raster.resolution,
        "reflectanceOffset": analysis.reflectance_offset,
        "studyPixels": analysis.study_pixels,
        "validPercent": analysis.valid_percent,
        "waterAreaM2": analysis.water_area_m2,
        "uncertaintyM2": analysis.uncertainty_m2,
        "sclWaterAreaM2": analysis.scl_water_area_m2,
        "agreement": agreement,
        "edgePixels": analysis.edge_pixels,
        "quality": quality,
        "imageKeys": {"rgb": str(rgb_media_id), "mask": str(mask_media_id)},
    }
    if dw_result is not None:
        payload["dwWaterAreaM2"] = dw_result.water_area_m2
        payload["dwMeanWaterProb"] = dw_result.mean_water_prob
        payload["dwSceneCount"] = dw_result.scene_count
        payload["dwAgreement"] = dw_agreement
    if extra:
        payload.update(extra)
    return payload


class SatelliteService:
    """Runs or enqueues Sentinel-2 observations, stores their images, and saves comparisons."""

    def __init__(
        self,
        pool: asyncpg.Pool,
        storage: Storage | None = None,
        *,
        scene_finder: Callable[[list[list[float]], str, int], list[SceneCandidate]] = find_scenes,
        scene_reader: Callable[[SceneCandidate, list[float]], SceneRaster] = read_scene,
        dw_estimator: DynamicWorldEstimator | None = None,
    ):
        self.pool = pool
        self.storage = storage
        self._find_scenes = scene_finder
        self._read_scene = scene_reader
        self._dw_estimator = dw_estimator

    async def request_observation(self, member: Member, req: ObservationRequestIn) -> ObservationJobOut:
        """Returns a cached observation if one already covers the window, otherwise enqueues a background job."""
        site = await SitesRepository(self.pool).get(req.site_id)
        if site is None:
            raise NotFound("No such water body.")

        repo = SatelliteRepository(self.pool)
        if not req.force_refresh:
            cached = await repo.find_observation_near(req.site_id, req.date, req.window_days, req.method)
            if cached is not None:
                return ObservationJobOut(status="cached", observation=cached)

        job_type = "satellite_composite" if req.method == METHOD_COMPOSITE else "satellite_observe"
        payload = {
            "site_id": req.site_id,
            "date": req.date.isoformat(),
            "window_days": req.window_days,
            "method": req.method,
            "requested_by": str(member.id),
        }
        job_id = await JobsRepository(self.pool).enqueue(job_type, payload)
        return ObservationJobOut(status="queued", job_id=job_id)

    async def get_job(self, job_id: int) -> JobStatusOut:
        job = await SatelliteRepository(self.pool).get_job(job_id)
        if job is None:
            raise NotFound("No such satellite job.")
        return job

    async def get_observation(self, observation_id: UUID) -> ObservationOut:
        obs = await SatelliteRepository(self.pool).get_observation(observation_id)
        if obs is None:
            raise NotFound("No such observation.")
        return obs

    async def save_comparison(self, member: Member | None, req: ComparisonCreateIn) -> ComparisonOut:
        """Computes and persists a comparison between two observations of the same water body."""
        if req.earlier_obs_id == req.later_obs_id:
            raise Invalid("Pick two different observations to compare.", code="same_observation")

        site = await SitesRepository(self.pool).get(req.site_id)
        if site is None:
            raise NotFound("No such water body.")

        repo = SatelliteRepository(self.pool)
        earlier = await repo.get_observation(req.earlier_obs_id)
        later = await repo.get_observation(req.later_obs_id)
        if earlier is None or later is None:
            raise NotFound("One or both observations could not be found.")
        if earlier.site_id != req.site_id or later.site_id != req.site_id:
            raise Invalid("Both observations must belong to the selected water body.", code="site_mismatch")

        result = compare_observations(
            _measured(earlier),
            _measured(later),
            site.area_ha,
        )

        saved_by = member.id if member else None
        comp_id = await repo.insert_comparison(
            site_id=req.site_id,
            earlier_obs_id=earlier.id,
            later_obs_id=later.id,
            comparison=result,
            saved_by=saved_by,
        )
        saved = await repo.list_comparisons(req.site_id)
        match = next((c for c in saved if c.id == comp_id), None)
        assert match is not None
        return match

    async def list_comparisons(self, site_id: str) -> list[ComparisonOut]:
        if not await SitesRepository(self.pool).exists(site_id):
            raise NotFound("No such water body.")
        return await SatelliteRepository(self.pool).list_comparisons(site_id)

    async def _store_rendered_images(
        self,
        connection,
        rgb_bytes: bytes,
        mask_bytes: bytes,
        *,
        uploaded_by: UUID | None,
    ) -> tuple[UUID, UUID, list[str]]:
        if self.storage is None:
            raise RuntimeError("Storage is required to save satellite images.")
        media_repo = MediaRepository(connection)
        rgb_id = uuid4()
        mask_id = uuid4()
        rgb_path = f"sat_rgb/{rgb_id}.jpg"
        mask_path = f"sat_mask/{mask_id}.png"
        written: list[str] = []

        await self.storage.put(MEDIA_BUCKET, rgb_path, rgb_bytes)
        written.append(rgb_path)
        await self.storage.put(MEDIA_BUCKET, mask_path, mask_bytes)
        written.append(mask_path)

        await media_repo.insert(
            rgb_id,
            bucket=MEDIA_BUCKET,
            path=rgb_path,
            kind="sat_rgb",
            mime="image/jpeg",
            size=len(rgb_bytes),
            sha256=hashlib.sha256(rgb_bytes).hexdigest(),
            width=RENDER_WIDTH,
            height=RENDER_HEIGHT,
            exif_lat=None,
            exif_lon=None,
            uploaded_by=uploaded_by,
        )
        await media_repo.insert(
            mask_id,
            bucket=MEDIA_BUCKET,
            path=mask_path,
            kind="sat_mask",
            mime="image/png",
            size=len(mask_bytes),
            sha256=hashlib.sha256(mask_bytes).hexdigest(),
            width=RENDER_WIDTH,
            height=RENDER_HEIGHT,
            exif_lat=None,
            exif_lon=None,
            uploaded_by=uploaded_by,
        )
        return rgb_id, mask_id, written

    async def _estimate_dynamic_world(
        self,
        site: SiteOut,
        target_date: str,
        window_days: int,
    ) -> DynamicWorldResult | None:
        if self._dw_estimator is None:
            return None
        try:
            return await asyncio.to_thread(
                self._dw_estimator.estimate_water_area,
                site.outline,
                site.holes,
                target_date,
                window_days,
            )
        except Exception as exc:
            log.warning("Dynamic World estimate failed for %s (%s): %s", site.id, target_date, exc)
            return None

    async def _persist_observation(
        self,
        *,
        site: SiteOut,
        scene: SceneCandidate,
        raster: SceneRaster,
        analysis: SceneAnalysis,
        method: str,
        rgb_bytes: bytes,
        mask_bytes: bytes,
        created_by: UUID | None,
        dw_result: DynamicWorldResult | None = None,
        extra: dict[str, Any] | None = None,
    ) -> ObservationOut:
        dw_area = dw_result.water_area_m2 if dw_result is not None else None
        agreement, dw_agreement, quality = apply_dynamic_world(analysis, dw_area)
        written: list[str] = []
        try:
            async with self.pool.acquire() as connection, connection.transaction():
                rgb_id, mask_id, written = await self._store_rendered_images(
                    connection, rgb_bytes, mask_bytes, uploaded_by=created_by
                )
                sat_repo = SatelliteRepository(connection)
                scene_props = {**(scene.properties or {}), **({"_assets": scene.assets} if scene.assets else {})}
                scene_uuid = await sat_repo.upsert_scene(
                    site_id=site.id,
                    stac_id=scene.id,
                    captured_at=_parse_iso_datetime(scene.acquired_at),
                    cloud_cover=scene.cloud_cover,
                    reflectance_offset=analysis.reflectance_offset,
                    properties=scene_props,
                )
                result_json = _observation_payload(
                    site=site,
                    scene=scene,
                    raster=raster,
                    analysis=analysis,
                    method=method,
                    rgb_media_id=rgb_id,
                    mask_media_id=mask_id,
                    agreement=agreement,
                    quality=quality,
                    dw_result=dw_result,
                    dw_agreement=dw_agreement,
                    extra=extra,
                )
                obs = await sat_repo.upsert_observation(
                    site_id=site.id,
                    scene_id=scene_uuid,
                    method=method,
                    water_area_m2=analysis.water_area_m2,
                    uncertainty_m2=analysis.uncertainty_m2,
                    valid_percent=analysis.valid_percent,
                    quality=quality,
                    dw_water_area_m2=dw_area,
                    rgb_media_id=rgb_id,
                    mask_media_id=mask_id,
                    result=result_json,
                    created_by=created_by,
                )
                sites_repo = SitesRepository(connection)
                await sites_repo.attach_media(rgb_id, "satellite_observations", str(obs.id))
                await sites_repo.attach_media(mask_id, "satellite_observations", str(obs.id))
                if method == METHOD_SINGLE and site.area_ha >= MIN_RELIABLE_AREA_HA:
                    await JobsRepository(connection).enqueue("satellite_waste_scan", {"observation_id": str(obs.id)})
                return obs
        except Exception:
            if written and self.storage is not None:
                await self.storage.remove(MEDIA_BUCKET, written)
            raise

    async def observe_site(
        self,
        site: SiteOut,
        target_date: str,
        window_days: int,
        *,
        requested_by: UUID | None = None,
    ) -> dict[str, Any]:
        """Find, read, analyse and persist the clearest single Sentinel-2 scene near `target_date`."""
        scenes = await asyncio.to_thread(self._find_scenes, site.outline, target_date, window_days)
        if not scenes:
            try:
                wider = await asyncio.to_thread(self._find_scenes, site.outline, target_date, WIDER_SUGGESTION_DAYS)
            except Exception:
                wider = []
            nearest = min(wider, key=lambda s: s.days_from_target) if wider else None
            suggestion = (
                {"date": nearest.acquired_at[:10], "daysFromTarget": nearest.days_from_target} if nearest else None
            )
            return {"status": "none", "suggestion": suggestion}

        scene = scenes[0]
        cached = await SatelliteRepository(self.pool).find_cached_observation(site.id, scene.id, METHOD_SINGLE)
        if cached is not None:
            return {
                "status": "done",
                "from_cache": True,
                "observation_id": str(cached.id),
                "observation": cached.model_dump(mode="json"),
            }

        image_box = _site_image_box(site)
        raster = await asyncio.to_thread(self._read_scene, scene, image_box)
        analysis = await asyncio.to_thread(analyse_scene, raster, site.outline, site.holes)
        rgb_bytes, mask_bytes = await asyncio.to_thread(render_images, raster, analysis.classes, image_box)
        dw_result = await self._estimate_dynamic_world(site, scene.acquired_at[:10], window_days)

        obs = await self._persist_observation(
            site=site,
            scene=scene,
            raster=raster,
            analysis=analysis,
            method=METHOD_SINGLE,
            rgb_bytes=rgb_bytes,
            mask_bytes=mask_bytes,
            created_by=requested_by,
            dw_result=dw_result,
        )
        return {
            "status": "done",
            "from_cache": False,
            "observation_id": str(obs.id),
            "observation": obs.model_dump(mode="json"),
        }

    async def observe_composite(
        self,
        site: SiteOut,
        target_date: str,
        window_days: int = 45,
        *,
        requested_by: UUID | None = None,
    ) -> dict[str, Any]:
        """Build a same-season median composite (`ndwi-composite-v1`) from clear scenes around `target_date`."""
        scenes = await asyncio.to_thread(self._find_scenes, site.outline, target_date, window_days)
        clear = [s for s in scenes if (s.cloud_cover if s.cloud_cover is not None else 100.0) <= COMPOSITE_MAX_CLOUD]
        picked = (clear or scenes)[:COMPOSITE_MAX_SCENES]
        if not picked:
            return {"status": "none", "suggestion": None}

        year = date.fromisoformat(target_date[:10]).year
        composite_stac_id = f"composite:{year}:{target_date[:10]}:w{window_days}"
        cached = await SatelliteRepository(self.pool).find_cached_observation(
            site.id, composite_stac_id, METHOD_COMPOSITE
        )
        if cached is not None:
            return {
                "status": "done",
                "from_cache": True,
                "observation_id": str(cached.id),
                "observation": cached.model_dump(mode="json"),
            }

        image_box = _site_image_box(site)
        rasters = [await asyncio.to_thread(self._read_scene, s, image_box) for s in picked]
        merged = await asyncio.to_thread(composite_rasters, rasters)
        analysis = await asyncio.to_thread(analyse_scene, merged, site.outline, site.holes)
        rgb_bytes, mask_bytes = await asyncio.to_thread(render_images, merged, analysis.classes, image_box)
        dw_result = await self._estimate_dynamic_world(site, target_date[:10], window_days)

        anchor = picked[0]
        synthetic_scene = SceneCandidate(
            id=composite_stac_id,
            acquired_at=anchor.acquired_at,
            cloud_cover=anchor.cloud_cover,
            days_from_target=anchor.days_from_target,
            epsg=anchor.epsg,
            properties={"composite_scene_ids": [s.id for s in picked], "scene_count": len(picked)},
            assets={},
        )
        obs = await self._persist_observation(
            site=site,
            scene=synthetic_scene,
            raster=merged,
            analysis=analysis,
            method=METHOD_COMPOSITE,
            rgb_bytes=rgb_bytes,
            mask_bytes=mask_bytes,
            created_by=requested_by,
            dw_result=dw_result,
            extra={"sceneCount": len(picked), "sceneIds": [s.id for s in picked]},
        )
        return {
            "status": "done",
            "from_cache": False,
            "observation_id": str(obs.id),
            "observation": obs.model_dump(mode="json"),
        }

    async def run_observation_job(self, job: Job) -> dict[str, Any]:
        payload = job.payload
        site = await SitesRepository(self.pool).get(payload["site_id"])
        if site is None:
            raise NotFound(f"Site '{payload['site_id']}' not found.")
        requested_by = UUID(payload["requested_by"]) if payload.get("requested_by") else None
        window_days = int(payload.get("window_days", 15))
        if job.type == "satellite_composite" or payload.get("method") == METHOD_COMPOSITE:
            return await self.observe_composite(site, payload["date"], window_days, requested_by=requested_by)
        return await self.observe_site(site, payload["date"], window_days, requested_by=requested_by)

    async def run_monthly_monitoring(self, job: Job) -> dict[str, Any]:
        """Compare each eligible site against the same window one year earlier.

        When a reliable decrease is saved to `comparisons`, the `v_sites` view automatically moves the lake
        back to `needs_review` (even if an older manager decision existed).
        """
        payload = job.payload or {}
        as_of = date.fromisoformat(payload["as_of"]) if payload.get("as_of") else today_in_dhaka()
        window_days = int(payload.get("window_days", 15))
        earlier_date = _same_day_previous_year(as_of)

        sites = await SitesRepository(self.pool).all()
        checked = 0
        saved: list[str] = []
        skipped: list[str] = []

        for site in sites:
            if site.area_ha < MIN_RELIABLE_AREA_HA:
                skipped.append(site.id)
                continue
            checked += 1
            later_res = await self.observe_site(site, as_of.isoformat(), window_days)
            earlier_res = await self.observe_site(site, earlier_date.isoformat(), window_days)
            if later_res.get("status") != "done" or earlier_res.get("status") != "done":
                skipped.append(site.id)
                continue
            earlier_id = UUID(earlier_res["observation_id"])
            later_id = UUID(later_res["observation_id"])
            if earlier_id == later_id:
                skipped.append(site.id)
                continue
            comp = await self.save_comparison(
                None,
                ComparisonCreateIn(site_id=site.id, earlier_obs_id=earlier_id, later_obs_id=later_id),
            )
            saved.append(comp.id)

        return {
            "as_of": as_of.isoformat(),
            "earlier_date": earlier_date.isoformat(),
            "checked": checked,
            "comparisons_saved": saved,
            "skipped": skipped,
        }


def _same_day_previous_year(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:
        # Feb 29 -> Feb 28 in a non-leap year.
        return d.replace(year=d.year - 1, day=28)
