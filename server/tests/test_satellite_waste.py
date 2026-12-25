"""Unit, masking, workflow, inbox and API tests for Phase 6 satellite waste detection."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import httpx
import numpy as np
import pytest

from app.core.config import Settings
from app.core.errors import Conflict, Invalid, NotFound
from app.core.security import Identity
from app.integrations.storage import DiskStorage
from app.main import create_app
from app.ml.satellite_waste import (
    OnnxSatelliteWasteSegmenter,
    build_lake_mask,
    extract_findings_and_summary,
    preprocess_bands,
    tile_and_score,
)
from app.ml.satellite_waste_contract import CLASSES, INPUT_SHAPE, OUTPUT_SHAPE, TILE
from app.schemas.satellite_waste import WasteDetectionOut, WasteReviewIn
from app.schemas.tasks import TaskIn
from app.schemas.team import Member
from app.services.inbox import build_groups
from app.services.satellite_waste import SatelliteWasteService
from app.services.tasks import TasksService
from app.worker import pool_handlers
from tests.test_satellite import EPSG, SQUARE_ORIGIN_X, SQUARE_ORIGIN_Y, _make_raster, _make_site

# ---------------------------------------------------------------------------
# 1. Preprocessing, tiling & ONNX wrapper edge cases
# ---------------------------------------------------------------------------


def test_preprocess_bands_scales_offsets_masks_nodata_and_clips():
    raw = np.full((11, 4, 4), 2000.0, dtype=np.float32)
    raw[0, 0, 0] = 0.0  # no-data -> 0.0 (NOT -0.1!)
    raw[1, 0, 1] = np.nan  # NaN -> 0.0
    raw[2, 0, 2] = 50000.0  # clipped to 1.5
    raw[3, 0, 3] = 50.0  # 0.005 - 0.1 = -0.095 (within [-0.1, 1.5])

    out = preprocess_bands(raw, offset=-0.1)
    assert out.dtype == np.float32
    assert out.shape == (11, 4, 4)
    assert out[0, 1, 1] == pytest.approx(0.1, abs=1e-5)
    assert out[0, 0, 0] == 0.0
    assert out[1, 0, 1] == 0.0
    assert out[2, 0, 2] == pytest.approx(1.5, abs=1e-5)
    assert out[3, 0, 3] == pytest.approx(-0.095, abs=1e-5)

    with pytest.raises(ValueError, match="Expected"):
        preprocess_bands(np.zeros((10, 4, 4), dtype=np.float32))


def test_tile_and_score_handles_small_and_overlapping_multi_tile_images():
    calls = 0

    class ConstSegmenter:
        model_version = "segformer_b0@v1"

        def predict_proba(self, tile: np.ndarray) -> np.ndarray:
            nonlocal calls
            calls += 1
            assert tile.shape == INPUT_SHAPE
            out = np.zeros((len(CLASSES), TILE, TILE), dtype=np.float32)
            # Class 1 (floating_vegetation) gets 0.8 in tile 1, 0.4 in subsequent tiles to test overlap averaging
            p = 0.8 if calls == 1 else 0.4
            out[1] = p
            out[3] = 1.0 - p
            return out

    # Small image (< 224x224): 1 tile, cropped back to (5, 40, 50)
    small = np.full((11, 40, 50), 0.1, dtype=np.float32)
    proba_small = tile_and_score(ConstSegmenter(), small)
    assert proba_small.shape == (len(CLASSES), 40, 50)
    assert calls == 1
    assert proba_small[1, 0, 0] == pytest.approx(0.8)

    # Multi-tile image (250x224 -> 2 overlapping tiles along rows: [0:224] and [26:250])
    calls = 0
    tall = np.full((11, 250, 224), 0.1, dtype=np.float32)
    proba_tall = tile_and_score(ConstSegmenter(), tall)
    assert proba_tall.shape == (len(CLASSES), 250, 224)
    assert calls == 2
    # Non-overlapping top -> 0.8; overlapping middle -> average (0.8 + 0.4) / 2 = 0.6; non-overlapping bottom -> 0.4
    assert proba_tall[1, 5, 10] == pytest.approx(0.8)
    assert proba_tall[1, 100, 10] == pytest.approx(0.6)
    assert proba_tall[1, 240, 10] == pytest.approx(0.4)


def test_onnx_segmenter_from_settings_missing_and_predict_with_fake_session(tmp_path: Path):
    assert OnnxSatelliteWasteSegmenter.from_settings(Settings(model_dir=tmp_path)) is None

    fake_session = MagicMock()
    logits = np.zeros(OUTPUT_SHAPE, dtype=np.float32)
    logits[0, 0, :, :] = 5.0  # debris dominant
    fake_session.run.return_value = [logits]

    seg = OnnxSatelliteWasteSegmenter(tmp_path / "segformer_b0.onnx", "segformer_b0", session=fake_session)
    assert seg.model_version == "segformer_b0@v1"
    proba = seg.predict_proba(np.full(INPUT_SHAPE, 0.1, dtype=np.float32))
    assert proba.shape == (len(CLASSES), TILE, TILE)
    assert proba[0, 0, 0] > 0.95


# ---------------------------------------------------------------------------
# 2. Lake masking (water hyacinth case!) and polygon extraction
# ---------------------------------------------------------------------------


def test_build_lake_mask_keeps_scl_vegetation_for_hyacinth_and_drops_clouds():
    site = _make_site(with_hole=True)
    # 30x30 grid at 10 m: lake is x=[235050..235250], y=[2634750..2634950] -> cols 5..25, rows 5..25
    # With 10 m inward buffer -> cols 6..24, rows 6..24
    scl = np.full((30, 30), 4, dtype=np.uint8)  # SCL=4 vegetation (water hyacinth!)
    scl[6:10, 6:10] = 9  # high-probability cloud -> must be dropped
    scl[10, 6] = 3  # cloud shadow -> must be dropped
    scl[11, 6] = 10  # thin cirrus -> must be dropped

    mask = build_lake_mask(
        site.outline,
        site.holes,
        scl,
        origin_x=SQUARE_ORIGIN_X,
        origin_y=SQUARE_ORIGIN_Y,
        resolution=10.0,
        epsg=EPSG,
    )

    # Interior vegetation pixels ARE kept (hyacinth case!)
    assert mask[7, 15] is np.True_
    # Cloud / shadow / cirrus pixels ARE dropped
    assert mask[7, 7] is np.False_
    assert mask[10, 6] is np.False_
    assert mask[11, 6] is np.False_
    # Rim pixels within 10 m of boundary are excluded by inward buffer
    assert mask[5, 15] is np.False_
    # Hole center (cols 12..18, rows 12..18) is excluded
    assert mask[15, 15] is np.False_


def test_extract_findings_and_summary_respects_min_pixels_and_oil_threshold():
    usable = np.zeros((20, 20), dtype=bool)
    usable[2:18, 2:18] = True  # 256 usable pixels

    proba = np.zeros((len(CLASSES), 20, 20), dtype=np.float32)
    proba[3] = 0.9  # default water
    proba[4] = 0.1

    # 1. Floating vegetation patch of 4 pixels (>= min_pixels=3) -> kept
    proba[:, 3:5, 3:5] = 0.0
    proba[1, 3:5, 3:5] = 0.85
    proba[3, 3:5, 3:5] = 0.15

    # 2. Debris patch of only 2 pixels (< min_pixels=3) -> filtered out
    proba[:, 8, 8:10] = 0.0
    proba[0, 8, 8:10] = 0.90
    proba[3, 8, 8:10] = 0.10

    # 3. Oil patch of 4 pixels with mean_prob = 0.65 (< 0.8 threshold) -> filtered out
    proba[:, 10:12, 3:5] = 0.0
    proba[2, 10:12, 3:5] = 0.65
    proba[3, 10:12, 3:5] = 0.35

    # 4. Oil patch of 4 pixels with mean_prob = 0.88 (>= 0.8 threshold) -> kept
    proba[:, 13:15, 13:15] = 0.0
    proba[2, 13:15, 13:15] = 0.88
    proba[3, 13:15, 13:15] = 0.12

    findings, summary = extract_findings_and_summary(
        proba,
        usable,
        origin_x=SQUARE_ORIGIN_X,
        origin_y=SQUARE_ORIGIN_Y,
        resolution=10.0,
        epsg=EPSG,
        model_version="segformer_b0@v1",
        min_pixels=3,
    )

    assert summary["modelVersion"] == "segformer_b0@v1"
    assert summary["usablePixels"] == 256
    assert sum(summary["shares"].values()) == pytest.approx(1.0, abs=0.01)

    labels = sorted(f.label for f in findings)
    assert labels == ["floating_vegetation", "oil"]
    veg = next(f for f in findings if f.label == "floating_vegetation")
    assert veg.pixel_count == 4
    assert veg.area_m2 == 400.0
    assert veg.mean_prob == pytest.approx(0.85, abs=1e-4)
    assert veg.geometry["type"] == "Polygon"
    # Coordinates must be in WGS84 (lon ~ 90.4, lat ~ 23.8)
    lon, lat = veg.geometry["coordinates"][0][0]
    assert 88.0 < lon < 92.0 and 22.0 < lat < 25.0


def test_extract_findings_empty_usable_mask():
    proba = np.zeros((len(CLASSES), 10, 10), dtype=np.float32)
    usable = np.zeros((10, 10), dtype=bool)
    findings, summary = extract_findings_and_summary(
        proba,
        usable,
        origin_x=SQUARE_ORIGIN_X,
        origin_y=SQUARE_ORIGIN_Y,
        resolution=10.0,
        epsg=EPSG,
        model_version="segformer_b0@v1",
    )
    assert findings == []
    assert summary["usablePixels"] == 0


# ---------------------------------------------------------------------------
# 3. Service, workflow, task linking, inbox & API permissions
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


@pytest.mark.asyncio
async def test_review_workflow_enforces_dismiss_note_and_single_review():
    manager = _member("manager")
    pool, _ = _fake_pool()
    svc = SatelliteWasteService(pool)
    det_id = uuid4()

    # Dismissing without a note -> 422 Invalid
    with pytest.raises(Invalid) as exc:
        await svc.review(manager, det_id, WasteReviewIn(status="dismissed", note="   "))
    assert exc.value.code == "note_needed"

    # Already reviewed -> 409 Conflict
    with patch(
        "app.services.satellite_waste.SatelliteWasteRepository.lock",
        new=AsyncMock(return_value={"id": det_id, "site_id": "gulshan-lake", "status": "confirmed", "task_id": None}),
    ):
        with pytest.raises(Conflict) as exc:
            await svc.review(manager, det_id, WasteReviewIn(status="dismissed", note="False alarm"))
        assert exc.value.code == "already_reviewed"

    # Missing detection -> 404 NotFound
    with patch("app.services.satellite_waste.SatelliteWasteRepository.lock", new=AsyncMock(return_value=None)):
        with pytest.raises(NotFound):
            await svc.review(manager, det_id, WasteReviewIn(status="confirmed"))


@pytest.mark.asyncio
async def test_scan_observation_skips_when_model_missing_or_site_too_small():
    pool, _ = _fake_pool()
    obs_id = uuid4()

    # No segmenter loaded -> skipped
    res_no_model = await SatelliteWasteService(pool, None).scan_observation(obs_id)
    assert res_no_model == {"status": "skipped", "reason": "model_not_installed"}

    # Site < 1 ha -> skipped
    small_site = _make_site(site_id="gol-talab", area_ha=0.6)
    ctx = {
        "observation_id": obs_id,
        "site_id": "gol-talab",
        "method": "ndwi-b03-b08-v1",
        "stac_id": "S2A_1",
        "captured_at": datetime(2026, 2, 15, tzinfo=UTC),
        "cloud_cover": 2.0,
        "reflectance_offset": 0.0,
        "properties": {"proj:epsg": EPSG, "_assets": {"green": "g"}},
    }
    dummy_seg = MagicMock(model_version="segformer_b0@v1")
    with (
        patch(
            "app.services.satellite_waste.SatelliteWasteRepository.get_observation_scan_context",
            new=AsyncMock(return_value=ctx),
        ),
        patch("app.services.satellite_waste.SitesRepository.get", new=AsyncMock(return_value=small_site)),
    ):
        res_small = await SatelliteWasteService(pool, dummy_seg).scan_observation(obs_id)
        assert res_small == {"status": "skipped", "reason": "site_below_min_area"}


@pytest.mark.asyncio
async def test_scan_observation_runs_end_to_end_with_mock_readers():
    pool, _ = _fake_pool()
    obs_id = uuid4()
    site = _make_site()
    raster = _make_raster(width=30, height=30, scl_val=4)  # hyacinth vegetation
    raw_bands = np.full((11, 30, 30), 1000.0, dtype=np.float32)
    meta = {
        "epsg": EPSG,
        "origin_x": SQUARE_ORIGIN_X,
        "origin_y": SQUARE_ORIGIN_Y,
        "resolution": 10.0,
        "width": 30,
        "height": 30,
    }
    ctx = {
        "observation_id": obs_id,
        "site_id": site.id,
        "method": "ndwi-b03-b08-v1",
        "stac_id": "S2A_1",
        "captured_at": datetime(2026, 2, 15, tzinfo=UTC),
        "cloud_cover": 2.0,
        "reflectance_offset": 0.0,
        "properties": {"proj:epsg": EPSG, "_assets": {"green": "g"}},
    }

    class HyacinthSegmenter:
        model_version = "segformer_b0@v1"

        def predict_proba(self, tile: np.ndarray) -> np.ndarray:
            out = np.zeros((len(CLASSES), TILE, TILE), dtype=np.float32)
            out[1] = 0.92  # floating_vegetation
            out[3] = 0.08
            return out

    svc = SatelliteWasteService(
        pool,
        HyacinthSegmenter(),
        bands_reader=lambda *_: (raw_bands, meta),
        scene_reader=lambda *_: raster,
    )

    with (
        patch(
            "app.services.satellite_waste.SatelliteWasteRepository.get_observation_scan_context",
            new=AsyncMock(return_value=ctx),
        ),
        patch("app.services.satellite_waste.SitesRepository.get", new=AsyncMock(return_value=site)),
        patch(
            "app.services.satellite_waste.SatelliteWasteRepository.replace_for_observation",
            new=AsyncMock(return_value=[uuid4()]),
        ) as replace_mock,
    ):
        res = await svc.scan_observation(obs_id)

    assert res["status"] == "done"
    assert res["findings_count"] == 1
    assert res["summary"]["shares"]["floating_vegetation"] == 1.0
    replace_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_task_from_satellite_finding_rejects_dismissed_and_links_valid():
    manager = _member("manager")
    coordinator = _member("coordinator")
    pool, conn = _fake_pool()
    det_id = uuid4()
    tasks_svc = TasksService(pool, today=date(2026, 2, 15))
    payload = TaskIn(
        title="Inspect floating hyacinth mat",
        site_id="gulshan-lake",
        satellite_detection_id=det_id,
        assignee_id=coordinator.id,
        due_date=date(2026, 2, 20),
    )

    # Dismissed finding -> 409 Conflict
    with (
        patch("app.services.tasks.TasksRepository.site_exists", new=AsyncMock(return_value=True)),
        patch("app.services.tasks.TeamRepository.by_id", new=AsyncMock(return_value=coordinator)),
        patch(
            "app.services.tasks.SatelliteWasteRepository.lock",
            new=AsyncMock(
                return_value={"id": det_id, "site_id": "gulshan-lake", "status": "dismissed", "task_id": None}
            ),
        ),
    ):
        with pytest.raises(Conflict) as exc:
            await tasks_svc.create_in(conn, manager, payload)
        assert exc.value.code == "finding_dismissed"

    # Confirmed finding -> inserts task with origin='satellite_waste' and links task_id back on detection
    with (
        patch("app.services.tasks.TasksRepository.site_exists", new=AsyncMock(return_value=True)),
        patch("app.services.tasks.TeamRepository.by_id", new=AsyncMock(return_value=coordinator)),
        patch(
            "app.services.tasks.SatelliteWasteRepository.lock",
            new=AsyncMock(
                return_value={"id": det_id, "site_id": "gulshan-lake", "status": "confirmed", "task_id": None}
            ),
        ),
        patch("app.services.tasks.TasksRepository.insert", new=AsyncMock(return_value="TL-099")) as insert_mock,
        patch("app.services.tasks.SatelliteWasteRepository.link_task", new=AsyncMock()) as link_mock,
        patch("app.services.tasks.TasksRepository.add_activity", new=AsyncMock()),
        patch("app.services.tasks.notify.task_assigned", new=AsyncMock()),
    ):
        task_id = await tasks_svc.create_in(conn, manager, payload)
        assert task_id == "TL-099"
        assert insert_mock.await_args.kwargs["origin"] == "satellite_waste"
        assert insert_mock.await_args.kwargs["satellite_detection_id"] == det_id
        link_mock.assert_awaited_once_with(det_id, "TL-099", manager.id)

    # A finding that already has a task cannot be given a second one.
    with (
        patch("app.services.tasks.TasksRepository.site_exists", new=AsyncMock(return_value=True)),
        patch("app.services.tasks.TeamRepository.by_id", new=AsyncMock(return_value=coordinator)),
        patch(
            "app.services.tasks.SatelliteWasteRepository.lock",
            new=AsyncMock(
                return_value={"id": det_id, "site_id": "gulshan-lake", "status": "confirmed", "task_id": "TL-050"}
            ),
        ),
    ):
        with pytest.raises(Conflict) as exc:
            await tasks_svc.create_in(conn, manager, payload)
        assert exc.value.code == "finding_has_task"


def test_inbox_includes_satellite_findings_for_manager_and_hides_oil():
    manager = _member("manager")
    coordinator = _member("coordinator")
    now = datetime.now(UTC)

    veg = WasteDetectionOut(
        id=uuid4(),
        site_id="gulshan-lake",
        site_name="Gulshan Lake",
        observation_id=uuid4(),
        waste_class="floating_vegetation",
        geometry={"type": "Polygon", "coordinates": []},
        area_m2=600.0,
        pixel_count=6,
        mean_prob=0.88,
        max_prob=0.95,
        model_version="segformer_b0@v1",
        status="new",
        created_at=now,
    )
    oil = WasteDetectionOut(
        id=uuid4(),
        site_id="gulshan-lake",
        site_name="Gulshan Lake",
        observation_id=uuid4(),
        waste_class="oil",
        geometry={"type": "Polygon", "coordinates": []},
        area_m2=500.0,
        pixel_count=5,
        mean_prob=0.85,
        max_prob=0.91,
        model_version="segformer_b0@v1",
        status="new",
        created_at=now,
    )

    mgr_groups = build_groups(manager, date(2026, 2, 15), [], [], [], [], {}, [veg, oil])
    sat_group = next((g for g in mgr_groups if g.id == "sat_waste"), None)
    assert sat_group is not None
    assert sat_group.label == "Satellite findings to check"
    assert len(sat_group.items) == 1  # oil is hidden by default

    coord_groups = build_groups(coordinator, date(2026, 2, 15), [], [], [], [], {}, [veg])
    assert all(g.id != "sat_waste" for g in coord_groups)


def test_worker_registers_satellite_waste_scan_handler(tmp_path: Path):
    pool, _ = _fake_pool()
    handlers = pool_handlers(pool, DiskStorage(tmp_path))
    assert "satellite_waste_scan" in handlers


@pytest.mark.asyncio
async def test_satellite_waste_routes_enforce_permissions():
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
        assert (await client.get("/api/v1/sites/gulshan-lake/satellite-waste")).status_code == 401
        assert (
            await client.post(f"/api/v1/satellite-waste/{uuid4()}/review", json={"status": "confirmed"})
        ).status_code == 401

        # Coordinator -> 403
        with patch("app.api.deps.TeamRepository.by_auth_user_id", new=AsyncMock(return_value=coordinator)):
            headers = {"Authorization": f"Bearer {coordinator.auth_user_id}"}
            assert (await client.get("/api/v1/sites/gulshan-lake/satellite-waste", headers=headers)).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/satellite-waste/{uuid4()}/review", headers=headers, json={"status": "confirmed"}
                )
            ).status_code == 403

        # Admin -> 403
        with patch("app.api.deps.TeamRepository.by_auth_user_id", new=AsyncMock(return_value=admin)):
            headers = {"Authorization": f"Bearer {admin.auth_user_id}"}
            assert (
                await client.post(
                    f"/api/v1/satellite-waste/{uuid4()}/review", headers=headers, json={"status": "confirmed"}
                )
            ).status_code == 403
