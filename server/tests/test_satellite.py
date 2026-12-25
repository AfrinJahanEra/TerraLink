"""Unit, JS-parity, service and API tests for Phase 5a satellite water-change analysis."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
import numpy as np
import pytest
from PIL import Image

from app.core.errors import Invalid, NotFound
from app.core.security import Identity
from app.integrations.satellite import (
    METHOD_COMPOSITE,
    METHOD_SINGLE,
    RENDER_HEIGHT,
    RENDER_WIDTH,
    SceneCandidate,
    SceneRaster,
    analyse_scene,
    compare_observations,
    composite_rasters,
    detect_offset,
    distance_to_ring,
    inside_ring,
    quality_for,
    rank_scenes,
    render_images,
    season_gap,
    utm_transformer,
)
from app.integrations.storage import DiskStorage
from app.main import create_app
from app.repositories.jobs import Job
from app.schemas.satellite import ComparisonCreateIn, ComparisonOut, ObservationOut, ObservationRequestIn
from app.schemas.sites import SiteOut
from app.schemas.team import Member
from app.services.satellite import SatelliteService, _same_day_previous_year
from app.worker import pool_handlers

REPO = Path(__file__).resolve().parents[2]
SENTINEL_JS = REPO / "app" / "src" / "features" / "compare" / "services" / "sentinel.js"
OBSERVATIONS_JS = Path(__file__).resolve().parents[2] / "app/src/domain/observations.js"
OBSERVATIONS_JS = REPO / "app" / "src" / "domain" / "observations.js"

# A ~200 m x 200 m square in Dhaka (UTM zone 46N, EPSG:32646), in [lat, lon] order.
EPSG = 32646
SQUARE_ORIGIN_X = 235000.0
SQUARE_ORIGIN_Y = 2635000.0


def _utm_to_latlon_ring(utm_points: list[tuple[float, float]]) -> list[list[float]]:
    from pyproj import Transformer

    inv = Transformer.from_crs(f"EPSG:{EPSG}", "EPSG:4326", always_xy=True)
    ring = []
    for x, y in utm_points:
        lon, lat = inv.transform(x, y)
        ring.append([lat, lon])
    return ring


def _make_site(
    *,
    site_id: str = "gulshan-lake",
    area_ha: float = 4.0,
    with_hole: bool = False,
) -> SiteOut:
    # 200 m x 200 m square from x=[235050..235250], y=[2634750..2634950]
    outline = _utm_to_latlon_ring(
        [
            (235050.0, 2634950.0),
            (235250.0, 2634950.0),
            (235250.0, 2634750.0),
            (235050.0, 2634750.0),
        ]
    )
    holes = []
    if with_hole:
        holes.append(
            _utm_to_latlon_ring(
                [
                    (235120.0, 2634880.0),
                    (235180.0, 2634880.0),
                    (235180.0, 2634820.0),
                    (235120.0, 2634820.0),
                ]
            )
        )
    lons = [p[1] for p in outline]
    lats = [p[0] for p in outline]
    bbox = [min(lons), min(lats), max(lons), max(lats)]
    image_box = [min(lons) - 0.0005, min(lats) - 0.0005, max(lons) + 0.0005, max(lats) + 0.0005]
    return SiteOut(
        id=site_id,
        name="Gulshan Lake",
        name_bn=None,
        location="Dhaka",
        type="lake",
        authority=["RAJUK"],
        area_ha=area_ha,
        status="needs_review",
        public_group="attention",
        open_reports=0,
        review_note=None,
        boundary_source="OSM",
        boundary_verified=True,
        is_custom=False,
        planned_budget=0.0,
        bbox=bbox,
        image_box=image_box,
        center=[(min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2],
        outline=outline,
        holes=holes,
        decision=None,
    )


def _make_raster(
    *,
    width: int = 30,
    height: int = 30,
    green_val: int = 800,
    nir_val: int = 200,
    scl_val: int = 6,
    offset: float = 0.0,
) -> SceneRaster:
    return SceneRaster(
        epsg=EPSG,
        origin_x=SQUARE_ORIGIN_X,
        origin_y=SQUARE_ORIGIN_Y,
        resolution=10.0,
        width=width,
        height=height,
        green=np.full((height, width), green_val, dtype=np.uint16),
        nir=np.full((height, width), nir_val, dtype=np.uint16),
        scl=np.full((height, width), scl_val, dtype=np.uint8),
        rgb=np.full((3, height, width), 120, dtype=np.uint8),
        scale=0.0001,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# 1. Pure math, geometry and ranking edge cases
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("valid_pct", "expected"),
    [
        (0.0, "unavailable"),
        (59.9, "unavailable"),
        (60.0, "limited"),
        (89.9, "limited"),
        (90.0, "suitable"),
        (100.0, "suitable"),
    ],
)
def test_quality_for_boundaries(valid_pct: float, expected: str):
    assert quality_for(valid_pct) == expected


def test_detect_offset_handles_harmonised_unharmonised_and_empty():
    assert detect_offset(np.zeros(500, dtype=np.uint16)) == 0.0
    assert detect_offset(np.full(500, 999, dtype=np.uint16)) == 0.0
    assert detect_offset(np.full(500, 1000, dtype=np.uint16)) == -0.1
    assert detect_offset(np.full(500, 1450, dtype=np.uint16)) == -0.1

    # 1st percentile is below 1000 even if 95% of pixels are >= 1000
    arr = np.full(500, 1500, dtype=np.uint16)
    arr[0] = 300
    arr[5] = 400  # 2 out of 100 sampled pixels < 1000 -> index 1 is 400 < 1000
    assert detect_offset(arr) == 0.0


def test_inside_ring_and_distance_to_ring():
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert inside_ring(5.0, 5.0, square) is True
    assert inside_ring(15.0, 5.0, square) is False
    assert inside_ring(5.0, 5.0, [(0.0, 0.0), (1.0, 1.0)]) is False

    assert distance_to_ring(5.0, 0.0, square) == pytest.approx(0.0)
    assert distance_to_ring(13.0, 4.0, square) == pytest.approx(3.0)
    assert distance_to_ring(13.0, 14.0, square) == pytest.approx(5.0)


def test_rank_scenes_filters_footprint_and_sorts_clear_first():
    outline = [[23.79, 90.41], [23.79, 90.42], [23.80, 90.42], [23.80, 90.41]]
    full_fp = [[[90.0, 23.0], [91.0, 23.0], [91.0, 24.0], [90.0, 24.0], [90.0, 23.0]]]
    partial_fp = [[[90.0, 23.0], [90.415, 23.0], [90.415, 24.0], [90.0, 24.0], [90.0, 23.0]]]

    features = [
        {
            "id": "partial-footprint",
            "geometry": {"type": "Polygon", "coordinates": partial_fp},
            "properties": {"datetime": "2026-02-15T04:30:00Z", "eo:cloud_cover": 0.0, "proj:epsg": 32646},
            "assets": {},
        },
        {
            "id": "cloudy-same-day",
            "geometry": {"type": "Polygon", "coordinates": full_fp},
            "properties": {"datetime": "2026-02-15T04:30:00Z", "eo:cloud_cover": 55.0, "proj:epsg": 32646},
            "assets": {},
        },
        {
            "id": "clear-3-days-away",
            "geometry": {"type": "Polygon", "coordinates": full_fp},
            "properties": {"datetime": "2026-02-18T04:30:00Z", "eo:cloud_cover": 18.0, "proj:code": "EPSG:32646"},
            "assets": {"green": {"href": "https://example.com/g.tif"}},
        },
        {
            "id": "clear-1-day-away",
            "geometry": {"type": "Polygon", "coordinates": full_fp},
            "properties": {"datetime": "2026-02-14T04:30:00Z", "eo:cloud_cover": 19.5, "proj:epsg": 32646},
            "assets": {},
        },
        {
            "id": "cloudy-no-cc",
            "geometry": {"type": "Polygon", "coordinates": full_fp},
            "properties": {"datetime": "2026-02-15T04:30:00Z", "proj:epsg": 32646},
            "assets": {},
        },
    ]

    ranked = rank_scenes(features, outline, "2026-02-15")
    assert [s.id for s in ranked] == ["clear-1-day-away", "clear-3-days-away", "cloudy-same-day", "cloudy-no-cc"]
    assert ranked[1].epsg == 32646
    assert ranked[1].assets == {"green": "https://example.com/g.tif"}


# ---------------------------------------------------------------------------
# 2. analyse_scene edge cases
# ---------------------------------------------------------------------------


def test_analyse_scene_pure_water_and_land_edge_uncertainty():
    site = _make_site()
    raster = _make_raster(green_val=900, nir_val=200, scl_val=6)
    full = analyse_scene(raster, site.outline)

    assert full.study_pixels > 400  # 20x20 interior + 10 m buffer ring
    assert full.valid_pixels == full.study_pixels
    assert full.valid_percent == 100.0
    assert full.water_pixels == full.study_pixels
    assert full.edge_pixels == 0
    assert full.uncertainty_m2 == 0
    assert full.agreement == 1.0
    assert full.quality == "suitable"

    # Turn right half of the raster into valid land (nir > green, scl = 4 vegetation)
    raster.green[:, 15:] = 300
    raster.nir[:, 15:] = 1200
    raster.scl[:, 15:] = 4
    half = analyse_scene(raster, site.outline)

    assert half.water_pixels < full.water_pixels
    assert half.edge_pixels > 0
    assert half.uncertainty_m2 == half.edge_pixels * 50
    assert half.quality == "suitable"


def test_analyse_scene_handles_holes_invalid_scl_zero_dn_and_agreement_downgrade():
    site = _make_site(with_hole=True)
    site_no_hole = _make_site(with_hole=False)
    raster = _make_raster(green_val=900, nir_val=200, scl_val=6)

    with_hole = analyse_scene(raster, site.outline, site.holes)
    without_hole = analyse_scene(raster, site_no_hole.outline)
    # 60 m x 60 m hole removes ~36 pixels from the study area
    assert with_hole.study_pixels < without_hole.study_pixels - 20

    # Mark SCL as vegetation (4) everywhere while NDWI still sees water -> agreement = 0.0 -> downgrades to 'unavailable'
    raster_disagree = _make_raster(green_val=900, nir_val=200, scl_val=4)
    disagree = analyse_scene(raster_disagree, site_no_hole.outline)
    assert disagree.valid_percent == 100.0
    assert disagree.agreement == 0.0
    assert disagree.quality == "unavailable"

    # Mark half the raster as cloud (SCL=9) and zero DN -> valid_percent < 60 -> 'unavailable'
    raster_cloudy = _make_raster(green_val=900, nir_val=200, scl_val=6)
    raster_cloudy.scl[:18, :] = 9
    raster_cloudy.green[18:20, :] = 0
    cloudy = analyse_scene(raster_cloudy, site_no_hole.outline)
    assert cloudy.quality == "unavailable"
    assert cloudy.valid_percent < 60.0


def test_analyse_scene_offset_equivalence_and_zero_denominator():
    site = _make_site()
    harmonised = _make_raster(green_val=800, nir_val=200, scl_val=6, offset=0.0)
    unharmonised = _make_raster(green_val=1800, nir_val=1200, scl_val=6, offset=-0.1)

    a = analyse_scene(harmonised, site.outline)
    b = analyse_scene(unharmonised, site.outline)
    assert a.water_pixels == b.water_pixels
    assert a.water_area_m2 == b.water_area_m2
    assert b.reflectance_offset == -0.1

    # green_ref + nir_ref == 0 when green=1000, nir=1000, offset=-0.1 -> NDWI = -1 (land), no ZeroDivisionError
    zero_sum = _make_raster(green_val=1000, nir_val=1000, scl_val=5, offset=-0.1)
    c = analyse_scene(zero_sum, site.outline)
    assert c.water_pixels == 0
    assert c.valid_pixels == c.study_pixels


def test_analyse_scene_empty_study_area():
    site = _make_site()
    # Shift raster far away so zero pixels fall inside the site outline
    far_raster = SceneRaster(
        epsg=EPSG,
        origin_x=SQUARE_ORIGIN_X + 50000.0,
        origin_y=SQUARE_ORIGIN_Y + 50000.0,
        resolution=10.0,
        width=10,
        height=10,
        green=np.full((10, 10), 800, dtype=np.uint16),
        nir=np.full((10, 10), 200, dtype=np.uint16),
        scl=np.full((10, 10), 6, dtype=np.uint8),
        rgb=np.full((3, 10, 10), 100, dtype=np.uint8),
    )
    res = analyse_scene(far_raster, site.outline)
    assert res.study_pixels == 0
    assert res.valid_percent == 0.0
    assert res.agreement == 1.0
    assert res.quality == "unavailable"


# ---------------------------------------------------------------------------
# 3. Same-season composites & image rendering
# ---------------------------------------------------------------------------


def test_composite_rasters_recovers_cloudy_pixels_and_harmonises_offsets():
    with pytest.raises(ValueError, match="At least one"):
        composite_rasters([])

    # Scene 1: top half cloudy (SCL=9), bottom half water with offset -0.1
    s1 = _make_raster(width=10, height=10, green_val=1900, nir_val=1200, scl_val=6, offset=-0.1)
    s1.scl[:5, :] = 9

    # Scene 2: top half clear water (offset 0.0), bottom half cloudy (SCL=8)
    s2 = _make_raster(width=10, height=10, green_val=900, nir_val=200, scl_val=6, offset=0.0)
    s2.scl[5:, :] = 8

    # Pixel (0, 0) invalid in both scenes -> stays invalid in composite
    s2.scl[0, 0] = 0

    merged = composite_rasters([s1, s2])
    assert merged.offset == 0.0
    assert merged.scl[0, 0] == 0
    assert merged.green[0, 0] == 0
    assert merged.scl[2, 2] == 6
    assert merged.scl[7, 7] == 6
    assert merged.green[7, 7] == pytest.approx(900.0, abs=1.0)
    assert merged.nir[7, 7] == pytest.approx(200.0, abs=1.0)


def test_render_images_produces_valid_jpeg_and_rgba_mask():
    site = _make_site()
    raster = _make_raster(green_val=900, nir_val=200, scl_val=6)
    raster.scl[:10, :] = 9  # invalid band at top
    analysis = analyse_scene(raster, site.outline)

    rgb_bytes, mask_bytes = render_images(raster, analysis.classes, site.image_box)

    rgb_img = Image.open(io.BytesIO(rgb_bytes))
    assert rgb_img.format == "JPEG"
    assert rgb_img.size == (RENDER_WIDTH, RENDER_HEIGHT)

    mask_img = Image.open(io.BytesIO(mask_bytes))
    assert mask_img.format == "PNG"
    assert mask_img.mode == "RGBA"
    assert mask_img.size == (RENDER_WIDTH, RENDER_HEIGHT)

    mask_arr = np.asarray(mask_img)
    # Confirm water colour (6, 182, 212, 150) and invalid colour (100, 116, 139, 170) appear
    has_water = np.any(np.all(mask_arr == np.array([6, 182, 212, 150], dtype=np.uint8), axis=-1))
    has_invalid = np.any(np.all(mask_arr == np.array([100, 116, 139, 170], dtype=np.uint8), axis=-1))
    assert has_water
    assert has_invalid


# ---------------------------------------------------------------------------
# 4. compare_observations & season_gap edge cases
# ---------------------------------------------------------------------------


def test_season_gap_wraps_around_year_boundary():
    assert season_gap("2025-12-28T04:00:00Z", "2026-01-05T04:00:00Z") == 8
    assert season_gap("2025-02-15T04:00:00Z", "2026-02-15T04:00:00Z") == 0


def test_compare_observations_verdicts_and_warnings():
    base_earlier = {
        "water_area_m2": 50000,
        "uncertainty_m2": 1000,
        "quality": "suitable",
        "acquired_at": "2025-02-15T04:00:00Z",
    }
    base_later = {
        "water_area_m2": 42000,
        "uncertainty_m2": 1000,
        "quality": "suitable",
        "acquired_at": "2026-02-16T04:00:00Z",
    }

    # Reliable decrease
    dec = compare_observations(base_earlier, base_later, area_ha=6.0)
    assert dec.verdict == "decrease"
    assert dec.reliable is True
    assert dec.delta_m2 == -8000
    assert dec.percent == pytest.approx(-16.0)
    assert dec.uncertainty_m2 == 1414
    assert dec.warnings == []

    # Reliable increase
    inc = compare_observations(base_later, base_earlier, area_ha=6.0)
    assert inc.verdict == "increase"
    assert inc.reliable is True

    # Within uncertainty (exact boundary |delta| == uncertainty)
    within = compare_observations(
        {**base_earlier, "water_area_m2": 50000, "uncertainty_m2": 600},
        {**base_later, "water_area_m2": 49000, "uncertainty_m2": 800},
        area_ha=6.0,
    )
    assert within.uncertainty_m2 == 1000
    assert within.verdict == "within_uncertainty"
    assert within.reliable is True

    # Site under 1 ha -> not_reliable
    small = compare_observations(base_earlier, base_later, area_ha=0.6)
    assert small.verdict == "not_reliable"
    assert small.reliable is False
    assert len(small.warnings) == 1

    # Unavailable observation -> not_reliable
    unavail = compare_observations({**base_earlier, "quality": "unavailable"}, base_later, area_ha=6.0)
    assert unavail.verdict == "not_reliable"
    assert unavail.reliable is False

    # Limited quality + large season gap -> verdict kept, reliable=False, both warnings present
    seasonal = compare_observations(
        {**base_earlier, "quality": "limited", "acquired_at": "2025-02-15T04:00:00Z"},
        {**base_later, "acquired_at": "2025-08-15T04:00:00Z"},
        area_ha=6.0,
    )
    assert seasonal.verdict == "decrease"
    assert seasonal.reliable is False
    assert len(seasonal.warnings) == 2

    # Earlier water_area_m2 == 0 -> percent is None
    zero_earlier = compare_observations({**base_earlier, "water_area_m2": 0}, base_later, area_ha=6.0)
    assert zero_earlier.percent is None


# ---------------------------------------------------------------------------
# 5. Direct JS parity test against app/src/features/compare/services/sentinel.js
# ---------------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_python_matches_js_sentinel_exactly():
    """Runs the real JS analyseScene & compareObservations in Node and checks exact parity with Python."""
    site = _make_site(with_hole=True)
    raster = _make_raster(width=30, height=30, green_val=900, nir_val=200, scl_val=6, offset=-0.1)
    # Mix land, cloud and zero-DN pixels to exercise every branch
    raster.green[:, 16:] = 1200
    raster.nir[:, 16:] = 1900
    raster.scl[:, 16:] = 4
    raster.scl[:8, :8] = 9
    raster.green[10, 10] = 0

    py_analysis = analyse_scene(raster, site.outline, site.holes)

    to_utm = utm_transformer(EPSG)
    outline_utm = [list(to_utm.transform(lon, lat)) for lat, lon in site.outline]
    holes_utm = [[list(to_utm.transform(lon, lat)) for lat, lon in h] for h in site.holes]

    # Run a tiny inline ESM script that executes the exact JS functions without needing geotiff/proj4
    # by injecting a tiny stub for toUtm that maps the pre-projected coordinates.
    js_script = f"""
import {{ readFileSync }} from 'node:fs';
import * as observations from {json.dumps(OBSERVATIONS_JS.as_uri())};
const input = JSON.parse(readFileSync(0, 'utf8'));

// Extract pure functions straight from sentinel.js so we test the actual JS implementation
const src = readFileSync({json.dumps(str(SENTINEL_JS))}, 'utf8')
  .replace(/^import .*$/gm, '')
  .replace(/export function /g, 'function ')
  .replace(/export async function /g, 'async function ');

// What sentinel.js imports from observations.js is the real thing too, so the two sides cannot drift apart
const fn = new Function(
  ...Object.keys(observations),
  src + '\\nreturn {{ analyseScene, compareObservations, detectOffset, qualityFor }};'
);
const mod = fn(...Object.values(observations));

// Map [lon, lat] -> precomputed UTM so proj4 isn't needed in Node
const coordMap = new Map(input.coordMap.map(([k, v]) => [k, v]));
const raster = {{
  ...input.raster,
  toUtm: {{ forward: ([lon, lat]) => coordMap.get(`${{lon}},${{lat}}`) }},
}};
const analysis = mod.analyseScene(raster, input.site);
const comparison = mod.compareObservations(input.earlier, input.later, {{ areaHa: input.areaHa }});
const offset = mod.detectOffset(input.raster.nir);
console.log(JSON.stringify({{
  studyPixels: analysis.studyPixels,
  validPixels: analysis.validPixels,
  validPercent: analysis.validPercent,
  waterPixels: analysis.waterPixels,
  waterAreaM2: analysis.waterAreaM2,
  edgePixels: analysis.edgePixels,
  uncertaintyM2: analysis.uncertaintyM2,
  sclWaterAreaM2: analysis.sclWaterAreaM2,
  agreement: analysis.agreement,
  quality: analysis.quality,
  offset,
  comparison,
}}));
"""
    coord_map = []
    for ring, utm_ring in [(site.outline, outline_utm), *zip(site.holes, holes_utm, strict=True)]:
        for (lat, lon), utm_pt in zip(ring, utm_ring, strict=True):
            coord_map.append([f"{lon},{lat}", utm_pt])

    earlier = {"waterAreaM2": 50000, "uncertaintyM2": 1000, "quality": "suitable", "acquiredAt": "2025-02-15T04:00:00Z"}
    later = {"waterAreaM2": 42000, "uncertaintyM2": 1000, "quality": "suitable", "acquiredAt": "2026-02-16T04:00:00Z"}

    payload = {
        "coordMap": coord_map,
        "site": {"boundary": site.outline, "boundaryHoles": site.holes},
        "raster": {
            "originX": raster.origin_x,
            "originY": raster.origin_y,
            "resolution": raster.resolution,
            "width": raster.width,
            "height": raster.height,
            "green": raster.green.ravel().tolist(),
            "nir": raster.nir.ravel().tolist(),
            "scl": raster.scl.ravel().tolist(),
            "scale": raster.scale,
            "offset": raster.offset,
        },
        "earlier": earlier,
        "later": later,
        "areaHa": 6.0,
    }

    run = subprocess.run(
        ["node", "--input-type=module", "-e", js_script],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "TZ": "Asia/Dhaka"},
    )
    assert run.returncode == 0, run.stderr
    js_out = json.loads(run.stdout)

    assert py_analysis.study_pixels == js_out["studyPixels"]
    assert py_analysis.valid_pixels == js_out["validPixels"]
    assert py_analysis.valid_percent == js_out["validPercent"]
    assert py_analysis.water_pixels == js_out["waterPixels"]
    assert py_analysis.water_area_m2 == js_out["waterAreaM2"]
    assert py_analysis.edge_pixels == js_out["edgePixels"]
    assert py_analysis.uncertainty_m2 == js_out["uncertaintyM2"]
    assert py_analysis.scl_water_area_m2 == js_out["sclWaterAreaM2"]
    assert py_analysis.agreement == js_out["agreement"]
    assert py_analysis.quality == js_out["quality"]
    assert detect_offset(raster.nir) == js_out["offset"]

    py_comp = compare_observations(
        {"water_area_m2": 50000, "uncertainty_m2": 1000, "quality": "suitable", "acquired_at": "2025-02-15T04:00:00Z"},
        {"water_area_m2": 42000, "uncertainty_m2": 1000, "quality": "suitable", "acquired_at": "2026-02-16T04:00:00Z"},
        area_ha=6.0,
    )
    assert py_comp.delta_m2 == js_out["comparison"]["deltaM2"]
    assert py_comp.percent == pytest.approx(js_out["comparison"]["percent"])
    assert py_comp.uncertainty_m2 == js_out["comparison"]["uncertaintyM2"]
    assert py_comp.verdict == js_out["comparison"]["verdict"]
    assert py_comp.reliable == js_out["comparison"]["reliable"]
    assert py_comp.season_gap_days == js_out["comparison"]["seasonGapDays"]
    assert py_comp.warnings == js_out["comparison"]["warnings"]


# ---------------------------------------------------------------------------
# 6. Service, worker & API route tests
# ---------------------------------------------------------------------------


def _member(role: str) -> Member:
    return Member(
        id=uuid4(),
        auth_user_id=uuid4(),
        name=f"Test {role.title()}",
        initials="TT",
        email=f"{role}@terralink.test",
        job_title=role.title(),
        app_role=role,
        can_sign_in=True,
        deactivated=False,
        availability="available",
        capacity=4,
    )


def _obs(
    site_id: str = "gulshan-lake", *, area: float = 40000.0, acquired: str = "2026-02-15T04:00:00+00:00"
) -> ObservationOut:
    return ObservationOut(
        id=uuid4(),
        site_id=site_id,
        scene_id=uuid4(),
        stac_id="S2A_TEST_001",
        acquired_at=datetime.fromisoformat(acquired),
        cloud_cover=5.0,
        method=METHOD_SINGLE,
        water_area_m2=area,
        uncertainty_m2=500.0,
        valid_percent=98.0,
        quality="suitable",
        rgb_media_id=uuid4(),
        mask_media_id=uuid4(),
        result={"waterAreaM2": area},
        created_at=datetime.now(UTC),
    )


def _fake_pool():
    """Minimal asyncpg.Pool stand-in with an async context-manager acquire() + transaction()."""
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


@pytest.mark.asyncio
async def test_request_observation_returns_cached_or_enqueues_job():
    site = _make_site()
    cached_obs = _obs()
    manager = _member("manager")
    pool, _ = _fake_pool()
    svc = SatelliteService(pool)

    with (
        patch("app.services.satellite.SitesRepository.get", new=AsyncMock(return_value=site)),
        patch(
            "app.services.satellite.SatelliteRepository.find_observation_near", new=AsyncMock(return_value=cached_obs)
        ),
    ):
        out = await svc.request_observation(manager, ObservationRequestIn(site_id=site.id, date=date(2026, 2, 15)))
        assert out.status == "cached"
        assert out.observation == cached_obs

    with (
        patch("app.services.satellite.SitesRepository.get", new=AsyncMock(return_value=site)),
        patch(
            "app.services.satellite.SatelliteRepository.find_observation_near", new=AsyncMock(return_value=cached_obs)
        ),
        patch("app.services.satellite.JobsRepository.enqueue", new=AsyncMock(return_value=42)) as enqueue,
    ):
        out = await svc.request_observation(
            manager,
            ObservationRequestIn(site_id=site.id, date=date(2026, 2, 15), method=METHOD_COMPOSITE, force_refresh=True),
        )
        assert out.status == "queued"
        assert out.job_id == 42
        assert enqueue.await_args.args[0] == "satellite_composite"


@pytest.mark.asyncio
async def test_observe_site_no_scene_returns_120_day_suggestion():
    site = _make_site()
    pool, _ = _fake_pool()

    wider_scene = SceneCandidate(
        id="S2A_WIDER",
        acquired_at="2026-01-20T04:30:00Z",
        cloud_cover=8.0,
        days_from_target=26,
        epsg=EPSG,
        properties={},
        assets={},
    )

    def finder(_outline, _target_date, window_days):
        return [] if window_days <= 15 else [wider_scene]

    svc = SatelliteService(pool, scene_finder=finder)
    result = await svc.observe_site(site, "2026-02-15", 15)
    assert result == {"status": "none", "suggestion": {"date": "2026-01-20", "daysFromTarget": 26}}


@pytest.mark.asyncio
async def test_observe_site_stores_images_and_cleans_up_on_db_error(tmp_path: Path):
    site = _make_site()
    storage = DiskStorage(tmp_path)
    pool, _ = _fake_pool()
    scene = SceneCandidate(
        id="S2A_GOOD",
        acquired_at="2026-02-15T04:30:00Z",
        cloud_cover=4.0,
        days_from_target=0,
        epsg=EPSG,
        properties={"proj:epsg": EPSG},
        assets={"green": "g", "nir": "n", "visual": "v", "scl": "s"},
    )
    raster = _make_raster()
    svc = SatelliteService(pool, storage, scene_finder=lambda *_: [scene], scene_reader=lambda *_: raster)

    # Simulate DB failure after images are written -> files must be removed from storage
    with (
        patch("app.services.satellite.SatelliteRepository.find_cached_observation", new=AsyncMock(return_value=None)),
        patch("app.services.satellite.MediaRepository.insert", new=AsyncMock(return_value=None)),
        patch(
            "app.services.satellite.SatelliteRepository.upsert_scene",
            new=AsyncMock(side_effect=RuntimeError("db down")),
        ),
    ):
        with pytest.raises(RuntimeError, match="db down"):
            await svc.observe_site(site, "2026-02-15", 15)

    # No orphaned files left behind under media/
    leftover = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert leftover == []


@pytest.mark.asyncio
async def test_save_comparison_validates_inputs():
    manager = _member("manager")
    site = _make_site()
    obs_a = _obs("gulshan-lake", area=50000.0, acquired="2025-02-15T04:00:00+00:00")
    obs_b = _obs("other-lake", area=40000.0, acquired="2026-02-15T04:00:00+00:00")
    pool, _ = _fake_pool()
    svc = SatelliteService(pool)

    # Same observation ID
    with pytest.raises(Invalid) as exc:
        await svc.save_comparison(
            manager, ComparisonCreateIn(site_id=site.id, earlier_obs_id=obs_a.id, later_obs_id=obs_a.id)
        )
    assert exc.value.code == "same_observation"

    # Site mismatch
    with (
        patch("app.services.satellite.SitesRepository.get", new=AsyncMock(return_value=site)),
        patch("app.services.satellite.SatelliteRepository.get_observation", new=AsyncMock(side_effect=[obs_a, obs_b])),
    ):
        with pytest.raises(Invalid) as exc:
            await svc.save_comparison(
                manager, ComparisonCreateIn(site_id=site.id, earlier_obs_id=obs_a.id, later_obs_id=obs_b.id)
            )
        assert exc.value.code == "site_mismatch"

    # Missing observation -> 404
    with (
        patch("app.services.satellite.SitesRepository.get", new=AsyncMock(return_value=site)),
        patch("app.services.satellite.SatelliteRepository.get_observation", new=AsyncMock(side_effect=[obs_a, None])),
    ):
        with pytest.raises(NotFound):
            await svc.save_comparison(
                manager, ComparisonCreateIn(site_id=site.id, earlier_obs_id=obs_a.id, later_obs_id=uuid4())
            )


@pytest.mark.asyncio
@pytest.mark.parametrize(("agreement", "verdict"), [(0.2, "not_reliable"), (0.9, "decrease"), (None, "decrease")])
async def test_a_stored_measurement_with_disagreeing_layers_cannot_be_saved_as_a_loss(agreement, verdict):
    """An observation measured before the agreement rule still has a usable quality; only its result says they disagree."""
    site = _make_site()
    early = _obs("gulshan-lake", area=50000.0, acquired="2025-02-15T04:00:00+00:00")
    late = _obs("gulshan-lake", area=10000.0, acquired="2026-02-15T04:00:00+00:00")
    late = late.model_copy(update={"result": {**late.result, "agreement": agreement}})
    svc = SatelliteService(_fake_pool()[0])
    insert = AsyncMock(return_value="CMP-001")
    repo = "app.services.satellite.SatelliteRepository"
    with (
        patch("app.services.satellite.SitesRepository.get", new=AsyncMock(return_value=site)),
        patch(f"{repo}.get_observation", new=AsyncMock(side_effect=[early, late])),
        patch(f"{repo}.insert_comparison", new=insert),
        patch(f"{repo}.list_comparisons", new=AsyncMock(return_value=[SimpleNamespace(id="CMP-001")])),
    ):
        await svc.save_comparison(
            _member("manager"), ComparisonCreateIn(site_id=site.id, earlier_obs_id=early.id, later_obs_id=late.id)
        )
    assert insert.await_args.kwargs["comparison"].verdict == verdict


@pytest.mark.asyncio
async def test_monthly_monitoring_skips_small_sites_and_handles_leap_day():
    assert _same_day_previous_year(date(2028, 2, 29)) == date(2027, 2, 28)

    small_site = _make_site(site_id="gol-talab", area_ha=0.6)
    big_site = _make_site(site_id="gulshan-lake", area_ha=6.0)
    obs_early = _obs("gulshan-lake", area=50000.0, acquired="2025-02-15T04:00:00+00:00")
    obs_late = _obs("gulshan-lake", area=40000.0, acquired="2026-02-15T04:00:00+00:00")
    saved_comp = ComparisonOut(
        id="CMP-001",
        site_id="gulshan-lake",
        earlier_obs_id=obs_early.id,
        later_obs_id=obs_late.id,
        delta_m2=-10000.0,
        percent=-20.0,
        uncertainty_m2=707.0,
        verdict="decrease",
        reliable=True,
        season_gap_days=0,
        warnings=[],
        saved_by=None,
        saved_at=datetime.now(UTC),
    )

    pool, _ = _fake_pool()
    svc = SatelliteService(pool)

    async def fake_observe(site, target_date, _window_days):
        obs = obs_late if target_date.startswith("2026") else obs_early
        return {"status": "done", "observation_id": str(obs.id)}

    job = Job(
        id=1, type="monthly_monitoring", payload={"as_of": "2026-02-15", "window_days": 15}, attempts=1, max_attempts=3
    )
    with (
        patch("app.services.satellite.SitesRepository.all", new=AsyncMock(return_value=[small_site, big_site])),
        patch.object(svc, "observe_site", new=AsyncMock(side_effect=fake_observe)),
        patch.object(svc, "save_comparison", new=AsyncMock(return_value=saved_comp)) as save_mock,
    ):
        summary = await svc.run_monthly_monitoring(job)

    assert summary["checked"] == 1
    assert summary["skipped"] == ["gol-talab"]
    assert summary["comparisons_saved"] == ["CMP-001"]
    save_mock.assert_awaited_once()


def test_worker_registers_satellite_handlers(tmp_path: Path):
    pool, _ = _fake_pool()
    handlers = pool_handlers(pool, DiskStorage(tmp_path))
    assert "satellite_observe" in handlers
    assert "satellite_composite" in handlers
    assert "monthly_monitoring" in handlers


@pytest.mark.asyncio
async def test_satellite_routes_enforce_permissions():
    app = create_app()
    pool, _ = _fake_pool()
    app.state.pool = pool

    class FakeVerifier:
        async def verify(self, token: str) -> Identity:
            return Identity(user_id=UUID(token), email="u@test")

    app.state.verifier = FakeVerifier()

    coordinator = _member("coordinator")
    admin = _member("admin")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Anonymous -> 401
        r = await client.post("/api/v1/satellite/observations", json={"site_id": "gulshan-lake", "date": "2026-02-15"})
        assert r.status_code == 401

        # Coordinator -> 403 on measurement.run / measurement.save / sites.view
        with patch("app.api.deps.TeamRepository.by_auth_user_id", new=AsyncMock(return_value=coordinator)):
            headers = {"Authorization": f"Bearer {coordinator.auth_user_id}"}
            assert (
                await client.post(
                    "/api/v1/satellite/observations",
                    headers=headers,
                    json={"site_id": "gulshan-lake", "date": "2026-02-15"},
                )
            ).status_code == 403
            assert (await client.get("/api/v1/satellite/jobs/1", headers=headers)).status_code == 403
            assert (
                await client.post(
                    "/api/v1/satellite/comparisons",
                    headers=headers,
                    json={"site_id": "gulshan-lake", "earlier_obs_id": str(uuid4()), "later_obs_id": str(uuid4())},
                )
            ).status_code == 403
            assert (await client.get("/api/v1/sites/gulshan-lake/comparisons", headers=headers)).status_code == 403

        # Admin -> 403 on programme satellite endpoints
        with patch("app.api.deps.TeamRepository.by_auth_user_id", new=AsyncMock(return_value=admin)):
            headers = {"Authorization": f"Bearer {admin.auth_user_id}"}
            assert (
                await client.post(
                    "/api/v1/satellite/observations",
                    headers=headers,
                    json={"site_id": "gulshan-lake", "date": "2026-02-15"},
                )
            ).status_code == 403
