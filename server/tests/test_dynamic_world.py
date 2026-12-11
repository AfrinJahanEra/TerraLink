"""Unit and edge-case tests for Phase 5b Dynamic World (Google Earth Engine) integration."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import numpy as np
import pytest

from app.core.config import Settings
from app.integrations.dynamic_world import (
    DYNAMIC_WORLD_COLLECTION,
    DynamicWorldResult,
    GeeDynamicWorldEstimator,
    apply_dynamic_world,
    combine_agreement,
    to_geojson_rings,
)
from app.integrations.satellite import SceneAnalysis, SceneCandidate, SceneRaster
from app.integrations.storage import DiskStorage
from app.schemas.satellite import ObservationOut
from app.services.satellite import SatelliteService
from tests.test_satellite import EPSG, _make_raster, _make_site


def _analysis(
    *,
    water_area_m2: int = 40000,
    scl_water_area_m2: int = 38000,
    agreement: float = 0.95,
    quality: str = "suitable",
) -> SceneAnalysis:
    return SceneAnalysis(
        classes=np.zeros((10, 10), dtype=np.uint8),
        study_pixels=400,
        valid_pixels=400,
        valid_percent=100.0,
        water_pixels=water_area_m2 // 100,
        water_area_m2=water_area_m2,
        edge_pixels=20,
        uncertainty_m2=1000,
        scl_water_area_m2=scl_water_area_m2,
        agreement=agreement,
        reflectance_offset=0.0,
        quality=quality,
    )


# ---------------------------------------------------------------------------
# 1. Geometry conversion & agreement math
# ---------------------------------------------------------------------------


def test_to_geojson_rings_flips_latlon_closes_ring_and_skips_degenerate_holes():
    outline = [[23.79, 90.41], [23.79, 90.42], [23.80, 90.42]]
    closed_hole = [[23.792, 90.412], [23.792, 90.414], [23.794, 90.414], [23.792, 90.412]]
    degenerate_hole = [[23.795, 90.415], [23.796, 90.416]]

    rings = to_geojson_rings(outline, [closed_hole, degenerate_hole])
    assert len(rings) == 2
    assert rings[0] == [[90.41, 23.79], [90.42, 23.79], [90.42, 23.80], [90.41, 23.79]]
    # Already closed hole should not get a duplicate closing vertex
    assert len(rings[1]) == 4
    assert rings[1][0] == rings[1][-1]


def test_combine_agreement_and_apply_dynamic_world_edge_cases():
    # None leaves SCL agreement and quality unchanged
    a = _analysis(water_area_m2=40000, scl_water_area_m2=38000, agreement=0.95, quality="suitable")
    agree, dw_agree, qual = apply_dynamic_world(a, None)
    assert agree == 0.95
    assert dw_agree is None
    assert qual == "suitable"

    # High DW agreement (>= 0.75, exact boundary 30000/40000 = 0.75) stays suitable
    agree, dw_agree, qual = apply_dynamic_world(a, 30000.0)
    assert agree == 0.75
    assert dw_agree == 0.75
    assert qual == "suitable"

    # Low DW agreement (< 0.75) downgrades suitable -> limited
    agree, dw_agree, qual = apply_dynamic_world(a, 20000.0)
    assert agree == 0.5
    assert dw_agree == 0.5
    assert qual == "limited"

    # Already unavailable stays unavailable even if DW agrees 100%
    unavail = _analysis(water_area_m2=40000, scl_water_area_m2=40000, agreement=1.0, quality="unavailable")
    agree, dw_agree, qual = apply_dynamic_world(unavail, 40000.0)
    assert agree == 1.0
    assert dw_agree == 1.0
    assert qual == "unavailable"

    # Both NDWI and DW == 0 -> agreement == 1.0
    assert combine_agreement(0.0, 0.0, 0.0) == (1.0, 1.0)

    # NDWI > 0 and DW == 0 -> dw_agreement == 0.0 -> downgrades to limited
    agree, dw_agree, qual = apply_dynamic_world(a, 0.0)
    assert agree == 0.0
    assert dw_agree == 0.0
    assert qual == "limited"


# ---------------------------------------------------------------------------
# 2. Configuration & GeeDynamicWorldEstimator.from_settings
# ---------------------------------------------------------------------------


def test_from_settings_handles_missing_invalid_and_valid_credentials(tmp_path: Path):
    # Empty settings -> None
    assert GeeDynamicWorldEstimator.from_settings(Settings(gee_project="", gee_service_account_json="")) is None
    assert GeeDynamicWorldEstimator.from_settings(Settings(gee_project="proj-1", gee_service_account_json="")) is None

    # Non-existent key file -> None
    missing = tmp_path / "nope.json"
    assert (
        GeeDynamicWorldEstimator.from_settings(Settings(gee_project="proj-1", gee_service_account_json=str(missing)))
        is None
    )

    # Invalid JSON -> None
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    assert (
        GeeDynamicWorldEstimator.from_settings(Settings(gee_project="proj-1", gee_service_account_json=str(bad_json)))
        is None
    )

    # Missing client_email -> None
    no_email = tmp_path / "no_email.json"
    no_email.write_text(json.dumps({"type": "service_account"}), encoding="utf-8")
    assert (
        GeeDynamicWorldEstimator.from_settings(Settings(gee_project="proj-1", gee_service_account_json=str(no_email)))
        is None
    )

    # Valid key file -> configured estimator
    good = tmp_path / "sa.json"
    good.write_text(json.dumps({"client_email": "ee@proj-1.iam.gserviceaccount.com"}), encoding="utf-8")
    est = GeeDynamicWorldEstimator.from_settings(Settings(gee_project="proj-1", gee_service_account_json=str(good)))
    assert est is not None
    assert est.project == "proj-1"
    assert est.service_account_email == "ee@proj-1.iam.gserviceaccount.com"
    assert est.key_file == good


# ---------------------------------------------------------------------------
# 3. GeeDynamicWorldEstimator.estimate_water_area with mocked `ee`
# ---------------------------------------------------------------------------


def _mock_ee(*, scene_count: int = 3, water_prob: float | None = 0.72, geom_area_m2: float = 50000.0):
    ee = MagicMock()
    geom = MagicMock()
    geom.area.return_value.getInfo.return_value = geom_area_m2
    ee.Geometry.Polygon.return_value = geom

    coll = MagicMock()
    coll.filterBounds.return_value = coll
    coll.filterDate.return_value = coll
    coll.size.return_value.getInfo.return_value = scene_count

    mean_img = MagicMock()
    mean_img.reduceRegion.return_value.getInfo.return_value = {} if water_prob is None else {"water": water_prob}
    coll.select.return_value.mean.return_value = mean_img
    ee.ImageCollection.return_value = coll
    return ee, coll


def test_estimate_water_area_happy_path_and_single_init(tmp_path: Path):
    ee, coll = _mock_ee(scene_count=4, water_prob=0.8, geom_area_m2=50000.0)
    est = GeeDynamicWorldEstimator(
        project="terralink-ee",
        service_account_email="ee@terralink.iam.gserviceaccount.com",
        key_file=tmp_path / "sa.json",
        ee_module=ee,
    )
    site = _make_site()

    res1 = est.estimate_water_area(site.outline, site.holes, "2026-02-15", 15)
    res2 = est.estimate_water_area(site.outline, site.holes, "2026-02-15", 15)

    assert res1 == DynamicWorldResult(water_area_m2=40000.0, mean_water_prob=0.8, scene_count=4)
    assert res2 == res1
    # Initialized only once across both calls
    ee.Initialize.assert_called_once()
    ee.ImageCollection.assert_called_with(DYNAMIC_WORLD_COLLECTION)
    # Exclusive end date = 2026-02-15 + 15 + 1 = 2026-03-03
    coll.filterDate.assert_called_with("2026-01-31", "2026-03-03")


def test_estimate_water_area_empty_collection_null_stats_and_clamping(tmp_path: Path):
    site = _make_site()

    # Empty collection -> None
    ee_empty, _ = _mock_ee(scene_count=0)
    est_empty = GeeDynamicWorldEstimator(
        project="p", service_account_email="a@b", key_file=tmp_path / "k.json", ee_module=ee_empty
    )
    assert est_empty.estimate_water_area(site.outline, site.holes, "2026-02-15", 15) is None

    # Null reducer output -> None
    ee_null, _ = _mock_ee(scene_count=2, water_prob=None)
    est_null = GeeDynamicWorldEstimator(
        project="p", service_account_email="a@b", key_file=tmp_path / "k.json", ee_module=ee_null
    )
    assert est_null.estimate_water_area(site.outline, site.holes, "2026-02-15", 15) is None

    # Probability slightly > 1.0 gets clamped to 1.0
    ee_over, _ = _mock_ee(scene_count=2, water_prob=1.05, geom_area_m2=25000.0)
    est_over = GeeDynamicWorldEstimator(
        project="p", service_account_email="a@b", key_file=tmp_path / "k.json", ee_module=ee_over
    )
    res = est_over.estimate_water_area(site.outline, site.holes, "2026-02-15", 15)
    assert res == DynamicWorldResult(water_area_m2=25000.0, mean_water_prob=1.0, scene_count=2)


# ---------------------------------------------------------------------------
# 4. SatelliteService integration with DynamicWorldEstimator
# ---------------------------------------------------------------------------


def _fake_pool():
    conn = AsyncMock()

    @asynccontextmanager
    async def tx():
        yield

    conn.transaction = tx

    class Pool:
        @asynccontextmanager
        async def acquire(self):
            yield conn

    return Pool(), conn


def _capture_obs_upsert(**kwargs) -> ObservationOut:
    return ObservationOut(
        id=uuid4(),
        site_id=kwargs["site_id"],
        scene_id=kwargs["scene_id"],
        stac_id="S2A_TEST",
        acquired_at=datetime(2026, 2, 15, 4, 30, tzinfo=UTC),
        cloud_cover=4.0,
        method=kwargs["method"],
        water_area_m2=kwargs["water_area_m2"],
        uncertainty_m2=kwargs["uncertainty_m2"],
        valid_percent=kwargs["valid_percent"],
        quality=kwargs["quality"],
        dw_water_area_m2=kwargs.get("dw_water_area_m2"),
        rgb_media_id=kwargs["rgb_media_id"],
        mask_media_id=kwargs["mask_media_id"],
        result=kwargs["result"],
        created_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_observe_site_persists_dw_and_downgrades_quality_on_disagreement(tmp_path: Path):
    site = _make_site()
    storage = DiskStorage(tmp_path)
    pool, _ = _fake_pool()
    scene = SceneCandidate(
        id="S2A_DW_TEST",
        acquired_at="2026-02-15T04:30:00Z",
        cloud_cover=4.0,
        days_from_target=0,
        epsg=EPSG,
        properties={"proj:epsg": EPSG},
        assets={"green": "g", "nir": "n", "visual": "v", "scl": "s"},
    )
    raster: SceneRaster = _make_raster(green_val=900, nir_val=200, scl_val=6)

    # DW estimates a tiny water area (1000 m²) while NDWI + SCL see ~48000 m² -> agreement drops below 0.75 -> 'limited'
    dw_stub = SimpleNamespace(
        estimate_water_area=lambda *_: DynamicWorldResult(water_area_m2=1000.0, mean_water_prob=0.02, scene_count=3)
    )
    svc = SatelliteService(
        pool,
        storage,
        scene_finder=lambda *_: [scene],
        scene_reader=lambda *_: raster,
        dw_estimator=dw_stub,
    )

    with (
        patch("app.services.satellite.SatelliteRepository.find_cached_observation", new=AsyncMock(return_value=None)),
        patch("app.services.satellite.MediaRepository.insert", new=AsyncMock(return_value=None)),
        patch("app.services.satellite.SatelliteRepository.upsert_scene", new=AsyncMock(return_value=uuid4())),
        patch(
            "app.services.satellite.SatelliteRepository.upsert_observation",
            new=AsyncMock(side_effect=_capture_obs_upsert),
        ),
        patch("app.services.satellite.SitesRepository.attach_media", new=AsyncMock(return_value=None)),
    ):
        outcome = await svc.observe_site(site, "2026-02-15", 15)

    assert outcome["status"] == "done"
    obs = outcome["observation"]
    assert obs["dw_water_area_m2"] == 1000.0
    assert obs["quality"] == "limited"
    assert obs["result"]["dwWaterAreaM2"] == 1000.0
    assert obs["result"]["dwMeanWaterProb"] == 0.02
    assert obs["result"]["dwSceneCount"] == 3
    assert obs["result"]["dwAgreement"] < 0.1


@pytest.mark.asyncio
async def test_observe_site_survives_gee_outage_gracefully(tmp_path: Path):
    site = _make_site()
    storage = DiskStorage(tmp_path)
    pool, _ = _fake_pool()
    scene = SceneCandidate(
        id="S2A_DW_FAIL",
        acquired_at="2026-02-15T04:30:00Z",
        cloud_cover=4.0,
        days_from_target=0,
        epsg=EPSG,
        properties={"proj:epsg": EPSG},
        assets={"green": "g", "nir": "n", "visual": "v", "scl": "s"},
    )
    raster = _make_raster(green_val=900, nir_val=200, scl_val=6)

    def boom(*_):
        raise RuntimeError("Earth Engine quota exceeded")

    svc = SatelliteService(
        pool,
        storage,
        scene_finder=lambda *_: [scene],
        scene_reader=lambda *_: raster,
        dw_estimator=SimpleNamespace(estimate_water_area=boom),
    )

    with (
        patch("app.services.satellite.SatelliteRepository.find_cached_observation", new=AsyncMock(return_value=None)),
        patch("app.services.satellite.MediaRepository.insert", new=AsyncMock(return_value=None)),
        patch("app.services.satellite.SatelliteRepository.upsert_scene", new=AsyncMock(return_value=uuid4())),
        patch(
            "app.services.satellite.SatelliteRepository.upsert_observation",
            new=AsyncMock(side_effect=_capture_obs_upsert),
        ),
        patch("app.services.satellite.SitesRepository.attach_media", new=AsyncMock(return_value=None)),
    ):
        outcome = await svc.observe_site(site, "2026-02-15", 15)

    assert outcome["status"] == "done"
    obs = outcome["observation"]
    assert obs["dw_water_area_m2"] is None
    assert obs["quality"] == "suitable"
    assert "dwWaterAreaM2" not in obs["result"]
