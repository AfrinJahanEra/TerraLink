"""Dynamic World third water-area estimate via Google Earth Engine (BACKEND_PLAN.md §4b, phase 5b).

Uses a service account (`GEE_PROJECT` + `GEE_SERVICE_ACCOUNT_JSON`) to query `GOOGLE/DYNAMICWORLD/V1`
over the same site outline and date window as Sentinel-2 NDWI. When Earth Engine is not configured,
`GeeDynamicWorldEstimator.from_settings()` returns None so Sentinel-2 NDWI continues to work unchanged.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.core.config import Settings
from app.integrations.satellite import SceneAnalysis, _js_round, add_days

log = logging.getLogger("terralink.dynamic_world")

DYNAMIC_WORLD_COLLECTION = "GOOGLE/DYNAMICWORLD/V1"
DYNAMIC_WORLD_SCALE_M = 10
AGREEMENT_MIN_SUITABLE = 0.75


@dataclass(frozen=True)
class DynamicWorldResult:
    water_area_m2: float
    mean_water_prob: float
    scene_count: int


class DynamicWorldEstimator(Protocol):
    def estimate_water_area(
        self,
        outline: list[list[float]],
        holes: list[list[list[float]]],
        target_date: str,
        window_days: int,
    ) -> DynamicWorldResult | None: ...


def to_geojson_rings(
    outline: list[list[float]],
    holes: list[list[list[float]]] | None = None,
) -> list[list[list[float]]]:
    """Convert [lat, lon] site rings to closed GeoJSON [lon, lat] rings for Earth Engine."""

    def close_ring(ring: list[list[float]]) -> list[list[float]]:
        coords = [[float(lon), float(lat)] for lat, lon in ring]
        if coords and coords[0] != coords[-1]:
            coords.append(coords[0])
        return coords

    rings = [close_ring(outline)]
    for hole in holes or []:
        if len(hole) >= 3:
            rings.append(close_ring(hole))
    return rings


def _pairwise_agreement(a: float, b: float) -> float:
    larger = max(a, b)
    if larger <= 0:
        return 1.0
    return min(a, b) / larger


def combine_agreement(
    ndwi_area_m2: float,
    scl_area_m2: float,
    dw_area_m2: float | None,
) -> tuple[float, float | None]:
    """Combine NDWI vs ESA SCL agreement with NDWI vs Dynamic World agreement when DW is available."""
    scl_agree = _pairwise_agreement(ndwi_area_m2, scl_area_m2)
    if dw_area_m2 is None:
        return _js_round(scl_agree * 100.0) / 100.0, None
    dw_agree = _pairwise_agreement(ndwi_area_m2, dw_area_m2)
    combined = min(scl_agree, dw_agree)
    return _js_round(combined * 100.0) / 100.0, _js_round(dw_agree * 100.0) / 100.0


def apply_dynamic_world(
    analysis: SceneAnalysis,
    dw_water_area_m2: float | None,
) -> tuple[float, float | None, str]:
    """Recompute agreement and quality with Dynamic World included.

    When DW is None, returns the original agreement and quality unchanged.
    """
    agreement, dw_agreement = combine_agreement(
        float(analysis.water_area_m2),
        float(analysis.scl_water_area_m2),
        dw_water_area_m2,
    )
    quality = analysis.quality
    if quality == "suitable" and agreement < AGREEMENT_MIN_SUITABLE:
        quality = "limited"
    return agreement, dw_agreement, quality


class GeeDynamicWorldEstimator:
    """Queries GOOGLE/DYNAMICWORLD/V1 in Earth Engine using a service-account JSON key file."""

    def __init__(
        self,
        *,
        project: str,
        service_account_email: str,
        key_file: Path,
        ee_module: Any = None,
    ):
        self.project = project
        self.service_account_email = service_account_email
        self.key_file = key_file
        self._ee = ee_module
        self._initialized = False
        self._lock = threading.Lock()

    @classmethod
    def from_settings(cls, settings: Settings) -> GeeDynamicWorldEstimator | None:
        """Build an estimator when GEE_PROJECT and GEE_SERVICE_ACCOUNT_JSON are configured, else None."""
        project = (settings.gee_project or "").strip()
        key_raw = (settings.gee_service_account_json or "").strip()
        if not project or not key_raw:
            return None

        key_path = Path(key_raw)
        if not key_path.is_file():
            log.warning("GEE_SERVICE_ACCOUNT_JSON does not exist (%s); Dynamic World disabled.", key_path)
            return None

        try:
            data = json.loads(key_path.read_text(encoding="utf-8"))
            email = str(data.get("client_email") or "").strip()
        except Exception as exc:
            log.warning("Could not read GEE service account key (%s): %s; Dynamic World disabled.", key_path, exc)
            return None

        if not email:
            log.warning("GEE service account key (%s) is missing client_email; Dynamic World disabled.", key_path)
            return None

        return cls(project=project, service_account_email=email, key_file=key_path)

    def _ensure_initialized(self) -> Any:
        with self._lock:
            ee = self._ee
            if ee is None:
                import ee as ee_pkg

                ee = ee_pkg
                self._ee = ee
            if not self._initialized:
                credentials = ee.ServiceAccountCredentials(self.service_account_email, str(self.key_file))
                ee.Initialize(credentials=credentials, project=self.project)
                self._initialized = True
            return ee

    def estimate_water_area(
        self,
        outline: list[list[float]],
        holes: list[list[list[float]]],
        target_date: str,
        window_days: int,
    ) -> DynamicWorldResult | None:
        """Return mean water-probability area (m²) inside the site outline over ±window_days."""
        ee = self._ensure_initialized()
        geom = ee.Geometry.Polygon(to_geojson_rings(outline, holes))

        start = add_days(target_date, -window_days)
        # Earth Engine filterDate end is exclusive, so add 1 day to include target_date + window_days.
        end = add_days(target_date, window_days + 1)

        collection = ee.ImageCollection(DYNAMIC_WORLD_COLLECTION).filterBounds(geom).filterDate(start, end)
        count = int(collection.size().getInfo() or 0)
        if count <= 0:
            return None

        mean_water = collection.select("water").mean()
        stats = (
            mean_water.reduceRegion(
                reducer=ee.Reducer.mean(),
                geometry=geom,
                scale=DYNAMIC_WORLD_SCALE_M,
                maxPixels=1_000_000_000,
            ).getInfo()
            or {}
        )
        raw_prob = stats.get("water")
        if raw_prob is None:
            return None

        mean_prob = max(0.0, min(1.0, float(raw_prob)))
        area_m2 = float(geom.area(maxError=1).getInfo() or 0.0)
        water_area_m2 = round(mean_prob * area_m2, 1)
        return DynamicWorldResult(
            water_area_m2=water_area_m2,
            mean_water_prob=round(mean_prob, 4),
            scene_count=count,
        )
