"""Satellite waste segmentation (BACKEND_PLAN.md §4c, phase 6).

Runs SegFormer-B0 (or U-Net ResNet-34 as a drop-in fallback) over 11 Sentinel-2 L2A bands at 10 m,
tiles into overlapping 224x224 windows, masks to the lake outline (keeping SCL vegetation for water
hyacinth), and turns touching waste pixels into GeoJSON findings + per-class summary shares.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import Transformer
from rasterio.features import shapes
from rasterio.transform import Affine
from shapely import transform as shapely_transform
from shapely.geometry import Polygon, mapping, shape

from app.core.config import Settings
from app.integrations.satellite import _inside_ring_grid, utm_transformer
from app.ml.satellite_waste_contract import (
    BANDS,
    CLASSES,
    DEFAULT_THRESHOLDS,
    DN_SCALE,
    FINDING_CLASSES,
    INPUT_NAME,
    MIN_PIXELS,
    OUTPUT_NAME,
    PIXEL_SIZE_M,
    REFLECTANCE_MAX,
    REFLECTANCE_MIN,
    SCL_DROP,
    TILE,
    TILE_OVERLAP,
    Finding,
    SatelliteWasteSegmenter,
    check_tile,
    softmax,
)

log = logging.getLogger("terralink.ml.satellite_waste")

INWARD_BUFFER_M = 10.0
PIXEL_AREA_M2 = float(PIXEL_SIZE_M * PIXEL_SIZE_M)
SCL_DROP_ARRAY = np.array(sorted({0, *SCL_DROP}), dtype=np.uint8)


class OnnxSatelliteWasteSegmenter:
    """Runs segformer_b0.onnx or unet_r34.onnx with onnxruntime on CPU."""

    def __init__(self, model_path: Path, model_name: str = "segformer_b0", *, session: Any = None):
        self.model_path = Path(model_path)
        self.model_name = model_name
        self.model_version = f"{model_name}@v1"
        if session is not None:
            self._session = session
        else:
            import onnxruntime as ort

            self._session = ort.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])

    @classmethod
    def from_settings(cls, settings: Settings) -> OnnxSatelliteWasteSegmenter | None:
        path = settings.sat_waste_model_path
        if not path.is_file():
            log.info("Satellite waste weights not found at %s; satellite waste scan disabled.", path)
            return None
        try:
            return cls(path, settings.sat_waste_model)
        except Exception as exc:
            log.warning("Could not load satellite waste model %s: %s", path, exc)
            return None

    def predict_proba(self, tile: np.ndarray) -> np.ndarray:
        """Score a single (1, 11, 224, 224) float32 reflectance tile -> (5, 224, 224) probabilities."""
        checked = check_tile(tile)
        (logits,) = self._session.run([OUTPUT_NAME], {INPUT_NAME: checked})
        return softmax(logits)


def preprocess_bands(raw_bands: np.ndarray, offset: float = 0.0) -> np.ndarray:
    """Convert raw 11-band Sentinel-2 L2A DN (11, H, W) to clipped float32 reflectance.

    Normalisation (mean/std) is built into the ONNX model, so this function must never normalise.
    No-data (DN == 0 or non-finite) becomes 0.0; values are clipped to [-0.1, 1.5].
    """
    arr = np.asarray(raw_bands, dtype=np.float32)
    if arr.ndim != 3 or arr.shape[0] != len(BANDS):
        raise ValueError(f"Expected ({len(BANDS)}, H, W) bands, got {arr.shape}")

    nodata = (~np.isfinite(arr)) | (arr == 0.0)
    reflectance = arr * np.float32(DN_SCALE) + np.float32(offset)
    reflectance = np.where(nodata, np.float32(0.0), reflectance)
    return np.clip(reflectance, np.float32(REFLECTANCE_MIN), np.float32(REFLECTANCE_MAX)).astype(np.float32, copy=False)


def _tile_starts(length: int, tile: int = TILE, overlap: int = TILE_OVERLAP) -> list[int]:
    if length <= tile:
        return [0]
    stride = tile - overlap
    starts = list(range(0, length - tile, stride))
    last = length - tile
    if not starts or starts[-1] != last:
        starts.append(last)
    return starts


def tile_and_score(segmenter: SatelliteWasteSegmenter, reflectance: np.ndarray) -> np.ndarray:
    """Score a (11, H, W) reflectance array using overlapping 224x224 windows, averaging overlaps."""
    if reflectance.ndim != 3 or reflectance.shape[0] != len(BANDS):
        raise ValueError(f"Expected ({len(BANDS)}, H, W) reflectance, got {reflectance.shape}")

    _, height, width = reflectance.shape
    num_classes = len(CLASSES)
    prob_sum = np.zeros((num_classes, height, width), dtype=np.float64)
    counts = np.zeros((height, width), dtype=np.float64)

    row_starts = _tile_starts(height)
    col_starts = _tile_starts(width)

    for r0 in row_starts:
        r1 = min(r0 + TILE, height)
        rh = r1 - r0
        for c0 in col_starts:
            c1 = min(c0 + TILE, width)
            cw = c1 - c0

            window = np.zeros((1, len(BANDS), TILE, TILE), dtype=np.float32)
            window[0, :, :rh, :cw] = reflectance[:, r0:r1, c0:c1]

            proba = segmenter.predict_proba(window)
            prob_sum[:, r0:r1, c0:c1] += proba[:, :rh, :cw]
            counts[r0:r1, c0:c1] += 1.0

    return (prob_sum / np.maximum(counts, 1.0)).astype(np.float32)


def build_lake_mask(
    outline: list[list[float]],
    holes: list[list[list[float]]] | None,
    scl: np.ndarray,
    *,
    origin_x: float,
    origin_y: float,
    resolution: float,
    epsg: int,
) -> np.ndarray:
    """Usable pixels inside the lake outline (buffered 10 m inward), dropping cloud/shadow/cirrus/no-data.

    Does NOT mask to SCL water (class 6): a lake covered by water hyacinth is classified as vegetation
    by SCL, and floating_vegetation must still see it.
    """
    h, w = scl.shape
    to_utm = utm_transformer(epsg)
    outline_utm = [to_utm.transform(lon, lat) for lat, lon in outline]
    holes_utm = [[to_utm.transform(lon, lat) for lat, lon in ring] for ring in (holes or [])]

    poly = Polygon(outline_utm, holes_utm)
    if not poly.is_valid:
        poly = poly.buffer(0)
    shrunk = poly.buffer(-INWARD_BUFFER_M)
    target_geom = shrunk if not shrunk.is_empty else poly

    xs = origin_x + (np.arange(w, dtype=np.float64) + 0.5) * resolution
    ys = origin_y - (np.arange(h, dtype=np.float64) + 0.5) * resolution
    grid_x, grid_y = np.meshgrid(xs, ys)

    # Rasterize the (possibly MultiPolygon after inward buffer) target geometry.
    inside = np.zeros((h, w), dtype=bool)
    geoms = list(target_geom.geoms) if target_geom.geom_type == "MultiPolygon" else [target_geom]
    for g in geoms:
        if g.is_empty or g.geom_type != "Polygon":
            continue
        ext = list(g.exterior.coords)[:-1]
        part = _inside_ring_grid(grid_x, grid_y, ext)
        for interior in g.interiors:
            part &= ~_inside_ring_grid(grid_x, grid_y, list(interior.coords)[:-1])
        inside |= part

    scl_arr = np.asarray(scl, dtype=np.uint8)
    clear_scl = ~np.isin(scl_arr, SCL_DROP_ARRAY)
    return inside & clear_scl


def extract_findings_and_summary(
    proba: np.ndarray,
    usable_mask: np.ndarray,
    *,
    origin_x: float,
    origin_y: float,
    resolution: float,
    epsg: int,
    model_version: str,
    min_pixels: int = MIN_PIXELS,
    thresholds: dict[str, float | None] | None = None,
) -> tuple[list[Finding], dict[str, Any]]:
    """Group touching waste pixels into GeoJSON findings and compute per-class usable-pixel shares."""
    active_thresholds = dict(DEFAULT_THRESHOLDS)
    if thresholds:
        active_thresholds.update(thresholds)

    usable_count = int(np.count_nonzero(usable_mask))
    if usable_count == 0:
        summary = {
            "modelVersion": model_version,
            "usablePixels": 0,
            "shares": {cls: 0.0 for cls in CLASSES},
        }
        return [], summary

    pred = np.argmax(proba, axis=0)
    shares: dict[str, float] = {}
    for idx, cls_name in enumerate(CLASSES):
        cnt = int(np.count_nonzero(usable_mask & (pred == idx)))
        shares[cls_name] = round(cnt / usable_count, 4)

    summary = {
        "modelVersion": model_version,
        "usablePixels": usable_count,
        "shares": shares,
    }

    transform = Affine(resolution, 0.0, origin_x, 0.0, -resolution, origin_y)
    to_wgs84 = Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True).transform
    findings: list[Finding] = []

    for label in FINDING_CLASSES:
        cls_idx = CLASSES.index(label)
        threshold = active_thresholds.get(label)
        cls_proba = proba[cls_idx]

        # Candidate pixels: argmax == class (and for thresholded classes like oil, still group argmax pixels
        # and filter groups by mean_prob >= threshold, matching §4c).
        cls_mask = usable_mask & (pred == cls_idx)
        if not np.any(cls_mask):
            continue

        binary = cls_mask.astype(np.uint8)
        for geom_utm_dict, val in shapes(binary, mask=binary == 1, connectivity=8, transform=transform):
            if val != 1:
                continue
            poly_utm = shape(geom_utm_dict)
            if poly_utm.is_empty:
                continue

            # Identify exact pixels belonging to this polygon via its bounding box in pixel space.
            minx, miny, maxx, maxy = poly_utm.bounds
            c0 = max(0, int(np.floor((minx - origin_x) / resolution)))
            c1 = min(proba.shape[2], int(np.ceil((maxx - origin_x) / resolution)))
            r0 = max(0, int(np.floor((origin_y - maxy) / resolution)))
            r1 = min(proba.shape[1], int(np.ceil((origin_y - miny) / resolution)))

            sub_mask = cls_mask[r0:r1, c0:c1]
            sub_h, sub_w = sub_mask.shape
            if sub_h == 0 or sub_w == 0:
                continue

            xs = origin_x + (np.arange(c0, c1, dtype=np.float64) + 0.5) * resolution
            ys = origin_y - (np.arange(r0, r1, dtype=np.float64) + 0.5) * resolution
            gx, gy = np.meshgrid(xs, ys)
            ext = list(poly_utm.exterior.coords)[:-1]
            in_poly = _inside_ring_grid(gx, gy, ext)
            for interior in poly_utm.interiors:
                in_poly &= ~_inside_ring_grid(gx, gy, list(interior.coords)[:-1])

            group_mask = sub_mask & in_poly
            pixel_count = int(np.count_nonzero(group_mask))
            if pixel_count < min_pixels:
                continue

            group_probs = cls_proba[r0:r1, c0:c1][group_mask]
            mean_prob = float(np.mean(group_probs))
            max_prob = float(np.max(group_probs))
            if threshold is not None and mean_prob < threshold:
                continue

            poly_wgs84 = shapely_transform(poly_utm, lambda xy: np.column_stack(to_wgs84(xy[:, 0], xy[:, 1])))
            findings.append(
                Finding(
                    label=label,
                    geometry=mapping(poly_wgs84),
                    area_m2=round(pixel_count * PIXEL_AREA_M2, 1),
                    pixel_count=pixel_count,
                    mean_prob=round(mean_prob, 4),
                    max_prob=round(max_prob, 4),
                )
            )

    return findings, summary
