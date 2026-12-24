"""Sentinel-2 water-change analysis (BACKEND_PLAN.md §4b).

A direct Python port of app/src/domain/observations.js, app/src/features/compare/services/sentinel.js and
observation.js, plus same-season dry-season composites (`ndwi-composite-v1`) and a reusable windowed COG
reader that Phase 6's satellite waste model also uses.
"""

from __future__ import annotations

import io
import math
import warnings
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
from PIL import Image
from pyproj import Transformer

STAC_URL = "https://earth-search.aws.element84.com/v1"
STAC_COLLECTION = "sentinel-2-l2a"

METHOD_SINGLE = "ndwi-b03-b08-v1"
METHOD_COMPOSITE = "ndwi-composite-v1"
METHOD_LABEL = "NDWI = (Green − NIR) / (Green + NIR), Sentinel-2 L2A bands B03 and B08 at 10 m"
METHOD_SOURCE = "Copernicus Sentinel-2 L2A, via Earth Search (Element 84) on AWS"

NDWI_THRESHOLD = 0.0
BUFFER_METERS = 10.0
PIXEL_AREA_M2 = 100
REFLECTANCE_SCALE = 0.0001

QUALITY_SUITABLE_MIN = 90.0
QUALITY_LIMITED_MIN = 60.0
MIN_SUITABLE_AGREEMENT = 0.75
MIN_USABLE_AGREEMENT = 0.5
MIN_RELIABLE_AREA_HA = 1.0
MAX_SEASON_GAP_DAYS = 45

RENDER_WIDTH = 720
RENDER_HEIGHT = 480

# Scene classification classes that cannot be trusted: no data, saturated, cloud shadow, cloud, cirrus, snow.
INVALID_SCL = frozenset({0, 1, 3, 8, 9, 10, 11})
INVALID_SCL_ARRAY = np.array(sorted(INVALID_SCL), dtype=np.uint8)


def _js_round(value: float) -> int:
    """JavaScript Math.round() semantics (half towards +infinity) for exact parity on .5 ties."""
    return int(math.floor(value + 0.5))


def quality_for(valid_percent: float) -> str:
    if valid_percent >= QUALITY_SUITABLE_MIN:
        return "suitable"
    if valid_percent >= QUALITY_LIMITED_MIN:
        return "limited"
    return "unavailable"


def utm_transformer(epsg: int) -> Transformer:
    """WGS84 (lon, lat) -> UTM (x, y) metres."""
    return Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)


def inside_ring(x: float, y: float, ring: list[tuple[float, float]] | list[list[float]]) -> bool:
    """Ray-casting point-in-polygon check matching sentinel.js insideRing()."""
    n = len(ring)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > y) != (yj > y)) and x < ((xj - xi) * (y - yi)) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _inside_ring_grid(xs: np.ndarray, ys: np.ndarray, ring: list[tuple[float, float]]) -> np.ndarray:
    """Vectorized ray-casting point-in-polygon over a 2D (height, width) coordinate grid."""
    n = len(ring)
    inside = np.zeros(xs.shape, dtype=bool)
    if n < 3:
        return inside
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        cond = (yi > ys) != (yj > ys)
        if np.any(cond):
            denom = yj - yi
            cross_x = ((xj - xi) * (ys - yi)) / denom + xi
            inside ^= cond & (xs < cross_x)
        j = i
    return inside


def distance_to_ring(x: float, y: float, ring: list[tuple[float, float]] | list[list[float]]) -> float:
    """Minimum Euclidean distance from (x, y) to any segment of the closed ring."""
    n = len(ring)
    if n == 0:
        return math.inf
    best = math.inf
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        dx = bx - ax
        dy = by - ay
        denom = dx * dx + dy * dy or 1.0
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / denom))
        dist = math.hypot(x - (ax + t * dx), y - (ay + t * dy))
        if dist < best:
            best = dist
    return best


def _distance_to_ring_grid(xs: np.ndarray, ys: np.ndarray, ring: list[tuple[float, float]]) -> np.ndarray:
    """Vectorized minimum distance from each grid point to any edge of the closed ring."""
    n = len(ring)
    best = np.full(xs.shape, np.inf, dtype=np.float64)
    if n == 0:
        return best
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        dx = bx - ax
        dy = by - ay
        denom = dx * dx + dy * dy or 1.0
        t = np.clip(((xs - ax) * dx + (ys - ay) * dy) / denom, 0.0, 1.0)
        dist = np.hypot(xs - (ax + t * dx), ys - (ay + t * dy))
        best = np.minimum(best, dist)
    return best


def detect_offset(nir_band: np.ndarray) -> float:
    """Detect whether a Sentinel-2 L2A scene still carries the +1000 baseline 04.00 reflectance offset."""
    flat = np.asarray(nir_band).ravel()
    sampled = flat[::5]
    positive = sampled[sampled > 0]
    if positive.size == 0:
        return 0.0
    positive_sorted = np.sort(positive)
    idx = int(math.floor(positive_sorted.size * 0.01))
    floor_val = float(positive_sorted[idx])
    return -0.1 if floor_val >= 1000 else 0.0


@dataclass(frozen=True)
class SceneCandidate:
    id: str
    acquired_at: str
    cloud_cover: float | None
    days_from_target: int
    epsg: int
    properties: dict[str, Any]
    assets: dict[str, str]


@dataclass
class SceneRaster:
    epsg: int
    origin_x: float
    origin_y: float
    resolution: float
    width: int
    height: int
    green: np.ndarray  # shape (height, width), numeric
    nir: np.ndarray  # shape (height, width), numeric
    scl: np.ndarray  # shape (height, width), uint8
    rgb: np.ndarray  # shape (3, height, width), uint8
    scale: float = REFLECTANCE_SCALE
    offset: float = 0.0


@dataclass
class SceneAnalysis:
    classes: np.ndarray  # shape (height, width), uint8: 0 outside, 1 invalid, 2 land, 3 water
    study_pixels: int
    valid_pixels: int
    valid_percent: float
    water_pixels: int
    water_area_m2: int
    edge_pixels: int
    uncertainty_m2: int
    scl_water_area_m2: int
    agreement: float
    reflectance_offset: float
    quality: str


@dataclass(frozen=True)
class ComparisonResult:
    delta_m2: float
    percent: float | None
    uncertainty_m2: int
    verdict: str
    reliable: bool
    season_gap_days: int
    warnings: list[str]


def _day_number(iso_date: str) -> int:
    d = date.fromisoformat(iso_date[:10])
    return (d - date(1970, 1, 1)).days


def add_days(iso_date: str, days: int) -> str:
    return (date.fromisoformat(iso_date[:10]) + timedelta(days=days)).isoformat()


def _extract_epsg(properties: dict[str, Any]) -> int:
    if properties.get("proj:epsg") is not None:
        return int(properties["proj:epsg"])
    code = str(properties.get("proj:code") or "")
    if code.upper().startswith("EPSG:"):
        return int(code.split(":", 1)[1])
    raise ValueError("Scene is missing proj:epsg / proj:code metadata.")


def rank_scenes(features: list[dict[str, Any]], outline: list[list[float]], target_date: str) -> list[SceneCandidate]:
    """Filter STAC items whose footprint covers the entire site outline and rank clearest / closest first."""
    outline_lonlat = [(pt[1], pt[0]) for pt in outline]
    target_day = _day_number(target_date)
    candidates: list[SceneCandidate] = []

    for item in features:
        geom = item.get("geometry") or {}
        coords = geom.get("coordinates") or []
        if not coords or not coords[0]:
            continue
        footprint = coords[0]
        if not all(inside_ring(lon, lat, footprint) for lon, lat in outline_lonlat):
            continue
        props = item.get("properties") or {}
        acquired_at = props.get("datetime")
        if not acquired_at:
            continue
        try:
            epsg = _extract_epsg(props)
        except ValueError:
            continue
        cloud_raw = props.get("eo:cloud_cover")
        cloud_cover = float(cloud_raw) if cloud_raw is not None else None
        assets_raw = item.get("assets") or {}
        assets = {name: a["href"] for name, a in assets_raw.items() if isinstance(a, dict) and a.get("href")}
        candidates.append(
            SceneCandidate(
                id=str(item["id"]),
                acquired_at=str(acquired_at),
                cloud_cover=cloud_cover,
                days_from_target=abs(_day_number(str(acquired_at)) - target_day),
                epsg=epsg,
                properties=props,
                assets=assets,
            )
        )

    def sort_key(c: SceneCandidate) -> tuple[int, float]:
        cc = c.cloud_cover if c.cloud_cover is not None else 100.0
        clear = cc <= 20.0
        return (0, float(c.days_from_target)) if clear else (1, cc)

    candidates.sort(key=sort_key)
    return candidates


def find_scenes(outline: list[list[float]], target_date: str, window_days: int) -> list[SceneCandidate]:
    """Query Earth Search STAC for Sentinel-2 L2A scenes covering `outline` within ±`window_days`."""
    from pystac_client import Client

    lons = [pt[1] for pt in outline]
    lats = [pt[0] for pt in outline]
    bbox = [min(lons), min(lats), max(lons), max(lats)]
    start = f"{add_days(target_date, -window_days)}T00:00:00Z"
    end = f"{add_days(target_date, window_days)}T23:59:59Z"

    client = Client.open(STAC_URL)
    search = client.search(
        collections=[STAC_COLLECTION],
        bbox=bbox,
        datetime=f"{start}/{end}",
        max_items=60,
        limit=60,
    )
    features = [item.to_dict() for item in search.items()]
    return rank_scenes(features, outline, target_date)


def _project_image_box(image_box: list[float], epsg: int) -> dict[str, float]:
    west, south, east, north = image_box
    to_utm = utm_transformer(epsg)
    corners = [to_utm.transform(lon, lat) for lon, lat in ((west, south), (west, north), (east, south), (east, north))]
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]
    return {"x_min": min(xs), "x_max": max(xs), "y_min": min(ys), "y_max": max(ys)}


def _read_cog_window(href: str, box: dict[str, float], indexes: list[int]) -> dict[str, Any]:
    """Windowed COG read matching sentinel.js readBand()."""
    import rasterio
    from rasterio.windows import Window

    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES"):
        with rasterio.open(href) as ds:
            origin_x = ds.transform.c
            origin_y = ds.transform.f
            res_x = ds.transform.a
            res_y = ds.transform.e
            col0 = max(math.floor((box["x_min"] - origin_x) / res_x), 0)
            col1 = min(math.ceil((box["x_max"] - origin_x) / res_x), ds.width)
            row0 = max(math.floor((box["y_max"] - origin_y) / res_y), 0)
            row1 = min(math.ceil((box["y_min"] - origin_y) / res_y), ds.height)
            if col1 <= col0 or row1 <= row0:
                raise ValueError("The scene does not cover this water body.")
            window = Window(col0, row0, col1 - col0, row1 - row0)
            data = ds.read(indexes, window=window)
            return {
                "data": data,
                "origin_x": origin_x + col0 * res_x,
                "origin_y": origin_y + row0 * res_y,
                "resolution": abs(res_x),
                "width": col1 - col0,
                "height": row1 - row0,
            }


def _resample_scl_to_fine(scl_band: np.ndarray, scl_meta: dict[str, Any], fine_meta: dict[str, Any]) -> np.ndarray:
    """Repeat 20 m SCL pixels onto the 10 m grid, matching sentinel.js lines 169-176."""
    h, w = fine_meta["height"], fine_meta["width"]
    rows = np.arange(h, dtype=np.float64)
    cols = np.arange(w, dtype=np.float64)
    y_centers = fine_meta["origin_y"] - (rows + 0.5) * fine_meta["resolution"]
    x_centers = fine_meta["origin_x"] + (cols + 0.5) * fine_meta["resolution"]
    s_rows = np.clip(
        np.floor((scl_meta["origin_y"] - y_centers) / scl_meta["resolution"]).astype(int),
        0,
        scl_meta["height"] - 1,
    )
    s_cols = np.clip(
        np.floor((x_centers - scl_meta["origin_x"]) / scl_meta["resolution"]).astype(int),
        0,
        scl_meta["width"] - 1,
    )
    return scl_band[np.ix_(s_rows, s_cols)].astype(np.uint8, copy=False)


def read_scene(scene: SceneCandidate, image_box: list[float]) -> SceneRaster:
    """Read green, nir, visual RGB and SCL for the area around a site."""
    for required in ("green", "nir", "visual", "scl"):
        if required not in scene.assets:
            raise ValueError(f"Scene {scene.id} is missing required asset '{required}'.")

    box = _project_image_box(image_box, scene.epsg)
    green = _read_cog_window(scene.assets["green"], box, [1])
    nir = _read_cog_window(scene.assets["nir"], box, [1])
    tci = _read_cog_window(scene.assets["visual"], box, [1, 2, 3])
    scl = _read_cog_window(scene.assets["scl"], box, [1])

    if nir["width"] != green["width"] or tci["width"] != green["width"]:
        raise ValueError("The bands of this scene did not line up.")
    if nir["height"] != green["height"] or tci["height"] != green["height"]:
        raise ValueError("The bands of this scene did not line up.")

    scl_fine = _resample_scl_to_fine(scl["data"][0], scl, green)
    nir_band = nir["data"][0]
    offset = detect_offset(nir_band)

    return SceneRaster(
        epsg=scene.epsg,
        origin_x=green["origin_x"],
        origin_y=green["origin_y"],
        resolution=green["resolution"],
        width=green["width"],
        height=green["height"],
        green=green["data"][0],
        nir=nir_band,
        scl=scl_fine,
        rgb=tci["data"].astype(np.uint8, copy=False),
        scale=REFLECTANCE_SCALE,
        offset=offset,
    )


def read_scene_bands(
    scene: SceneCandidate,
    image_box: list[float],
    asset_names: list[str],
    *,
    target_resolution: float = 10.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Read arbitrary Sentinel-2 bands resampled bilinearly onto a common 10 m grid (reused by Phase 6 waste model)."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import Window

    box = _project_image_box(image_box, scene.epsg)
    ref = _read_cog_window(scene.assets["green"], box, [1])
    out_h, out_w = ref["height"], ref["width"]
    bands: list[np.ndarray] = []

    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES"):
        for name in asset_names:
            href = scene.assets.get(name)
            if not href:
                raise ValueError(f"Scene {scene.id} is missing asset '{name}'.")
            with rasterio.open(href) as ds:
                origin_x, origin_y = ds.transform.c, ds.transform.f
                res_x, res_y = ds.transform.a, ds.transform.e
                col0 = max(math.floor((box["x_min"] - origin_x) / res_x), 0)
                col1 = min(math.ceil((box["x_max"] - origin_x) / res_x), ds.width)
                row0 = max(math.floor((box["y_max"] - origin_y) / res_y), 0)
                row1 = min(math.ceil((box["y_min"] - origin_y) / res_y), ds.height)
                window = Window(col0, row0, col1 - col0, row1 - row0)
                arr = ds.read(1, window=window, out_shape=(out_h, out_w), resampling=Resampling.bilinear)
                bands.append(arr.astype(np.float32))

    meta = {
        "epsg": scene.epsg,
        "origin_x": ref["origin_x"],
        "origin_y": ref["origin_y"],
        "resolution": target_resolution,
        "width": out_w,
        "height": out_h,
    }
    return np.stack(bands, axis=0), meta


def analyse_scene(
    raster: SceneRaster,
    outline: list[list[float]],
    holes: list[list[list[float]]] | None = None,
) -> SceneAnalysis:
    """Classify water inside `outline` (+10 m buffer, minus `holes`), matching sentinel.js analyseScene()."""
    to_utm = utm_transformer(raster.epsg)
    outline_utm = [to_utm.transform(lon, lat) for lat, lon in outline]
    holes_utm = [[to_utm.transform(lon, lat) for lat, lon in ring] for ring in (holes or [])]

    h, w, res = raster.height, raster.width, raster.resolution
    xs = raster.origin_x + (np.arange(w, dtype=np.float64) + 0.5) * res
    ys = raster.origin_y - (np.arange(h, dtype=np.float64) + 0.5) * res
    grid_x, grid_y = np.meshgrid(xs, ys)

    inside = _inside_ring_grid(grid_x, grid_y, outline_utm)
    for hole in holes_utm:
        inside &= ~_inside_ring_grid(grid_x, grid_y, hole)

    near_edge = np.zeros((h, w), dtype=bool)
    outside = ~inside
    if np.any(outside):
        dists = _distance_to_ring_grid(grid_x, grid_y, outline_utm)
        near_edge = outside & (dists <= BUFFER_METERS)

    in_study = inside | near_edge
    study = int(np.count_nonzero(in_study))

    green_raw = np.asarray(raster.green, dtype=np.float64)
    nir_raw = np.asarray(raster.nir, dtype=np.float64)
    scl = np.asarray(raster.scl, dtype=np.uint8)

    invalid_scl_mask = np.isin(scl, INVALID_SCL_ARRAY)
    invalid = in_study & ((green_raw == 0) | (nir_raw == 0) | invalid_scl_mask)
    valid_mask = in_study & ~invalid
    valid = int(np.count_nonzero(valid_mask))
    scl_water = int(np.count_nonzero(valid_mask & (scl == 6)))

    green_ref = green_raw * raster.scale + raster.offset
    nir_ref = nir_raw * raster.scale + raster.offset
    denom = green_ref + nir_ref
    ndwi = np.where(denom == 0.0, -1.0, (green_ref - nir_ref) / np.where(denom == 0.0, 1.0, denom))

    water_mask = valid_mask & (ndwi > NDWI_THRESHOLD)
    land_mask = valid_mask & ~water_mask

    classes = np.zeros((h, w), dtype=np.uint8)
    classes[invalid] = 1
    classes[land_mask] = 2
    classes[water_mask] = 3

    water = int(np.count_nonzero(water_mask))

    # Edge pixels: water pixels (3) with at least one 4-neighbour equal to valid land (2).
    if water > 0:
        padded = np.pad(classes, 1, mode="constant", constant_values=0)
        touches_land = (
            (padded[1:-1, :-2] == 2) | (padded[1:-1, 2:] == 2) | (padded[:-2, 1:-1] == 2) | (padded[2:, 1:-1] == 2)
        )
        edge = int(np.count_nonzero(water_mask & touches_land))
    else:
        edge = 0

    valid_percent_raw = (valid / study) * 100.0 if study else 0.0
    larger = max(water, scl_water)
    agreement_raw = (min(water, scl_water) / larger) if larger else 1.0

    quality = quality_for(valid_percent_raw)
    if larger > 0 and agreement_raw < MIN_USABLE_AGREEMENT:
        quality = "unavailable"
    elif quality == "suitable" and agreement_raw < MIN_SUITABLE_AGREEMENT:
        quality = "limited"

    return SceneAnalysis(
        classes=classes,
        study_pixels=study,
        valid_pixels=valid,
        valid_percent=_js_round(valid_percent_raw * 10.0) / 10.0,
        water_pixels=water,
        water_area_m2=water * PIXEL_AREA_M2,
        edge_pixels=edge,
        uncertainty_m2=_js_round(edge * PIXEL_AREA_M2 * 0.5),
        scl_water_area_m2=scl_water * PIXEL_AREA_M2,
        agreement=_js_round(agreement_raw * 100.0) / 100.0,
        reflectance_offset=raster.offset,
        quality=quality,
    )


def composite_rasters(rasters: list[SceneRaster]) -> SceneRaster:
    """Build a per-pixel median composite across clear scenes in the same season (`ndwi-composite-v1`).

    Each scene's reflectance offset is applied before taking the median, then converted back to
    offset-free DN space (`offset = 0.0`) so `analyse_scene()` works identically on single scenes and composites.
    """
    if not rasters:
        raise ValueError("At least one scene raster is required to build a composite.")
    ref = rasters[0]
    h, w = ref.height, ref.width

    green_stack = np.full((len(rasters), h, w), np.nan, dtype=np.float64)
    nir_stack = np.full((len(rasters), h, w), np.nan, dtype=np.float64)
    rgb_stack = np.full((len(rasters), 3, h, w), np.nan, dtype=np.float64)
    scl_water_votes = np.zeros((h, w), dtype=np.int32)
    valid_counts = np.zeros((h, w), dtype=np.int32)

    for idx, r in enumerate(rasters):
        if r.height != h or r.width != w:
            continue
        g = np.asarray(r.green, dtype=np.float64)
        n = np.asarray(r.nir, dtype=np.float64)
        scl = np.asarray(r.scl, dtype=np.uint8)
        ok = (g > 0) & (n > 0) & ~np.isin(scl, INVALID_SCL_ARRAY)

        # Harmonise to reflectance before median so mixed-baseline scenes combine cleanly.
        g_ref = g * r.scale + r.offset
        n_ref = n * r.scale + r.offset
        green_stack[idx] = np.where(ok, g_ref, np.nan)
        nir_stack[idx] = np.where(ok, n_ref, np.nan)
        for c in range(3):
            rgb_stack[idx, c] = np.where(ok, r.rgb[c].astype(np.float64), np.nan)
        scl_water_votes += (ok & (scl == 6)).astype(np.int32)
        valid_counts += ok.astype(np.int32)

    has_valid = valid_counts > 0
    # Suppress all-NaN slice warnings on pixels that were cloudy in every scene.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        g_med = np.nanmedian(green_stack, axis=0)
        n_med = np.nanmedian(nir_stack, axis=0)
        rgb_med = np.nanmedian(rgb_stack, axis=0)

    # Convert harmonised reflectance back to positive DN (scale = 0.0001, offset = 0.0).
    green_dn = np.where(has_valid, np.maximum(np.round(g_med / REFLECTANCE_SCALE), 1.0), 0.0).astype(np.float64)
    nir_dn = np.where(has_valid, np.maximum(np.round(n_med / REFLECTANCE_SCALE), 1.0), 0.0).astype(np.float64)
    rgb_out = np.where(np.isnan(rgb_med), 0.0, np.clip(np.round(rgb_med), 0, 255)).astype(np.uint8)

    # SCL: 0 if no valid scene covered the pixel, 6 (water) if majority said water, else 5 (bare/land).
    scl_out = np.zeros((h, w), dtype=np.uint8)
    scl_out[has_valid] = 5
    scl_out[has_valid & (scl_water_votes * 2 >= valid_counts)] = 6

    return SceneRaster(
        epsg=ref.epsg,
        origin_x=ref.origin_x,
        origin_y=ref.origin_y,
        resolution=ref.resolution,
        width=w,
        height=h,
        green=green_dn,
        nir=nir_dn,
        scl=scl_out,
        rgb=rgb_out,
        scale=REFLECTANCE_SCALE,
        offset=0.0,
    )


def render_images(raster: SceneRaster, classes: np.ndarray, image_box: list[float]) -> tuple[bytes, bytes]:
    """Render true-colour JPEG and RGBA water-mask PNG over `image_box` (720×480), matching observation.js."""
    west, south, east, north = image_box
    to_utm = utm_transformer(raster.epsg)
    ul = to_utm.transform(west, north)
    ur = to_utm.transform(east, north)
    ll = to_utm.transform(west, south)
    lr = to_utm.transform(east, south)

    fx = (np.arange(RENDER_WIDTH, dtype=np.float64) + 0.5) / RENDER_WIDTH
    fy = (np.arange(RENDER_HEIGHT, dtype=np.float64) + 0.5) / RENDER_HEIGHT
    fx_grid, fy_grid = np.meshgrid(fx, fy)

    top_x = (1.0 - fx_grid) * ul[0] + fx_grid * ur[0]
    bot_x = (1.0 - fx_grid) * ll[0] + fx_grid * lr[0]
    top_y = (1.0 - fx_grid) * ul[1] + fx_grid * ur[1]
    bot_y = (1.0 - fx_grid) * ll[1] + fx_grid * lr[1]
    ux = (1.0 - fy_grid) * top_x + fy_grid * bot_x
    uy = (1.0 - fy_grid) * top_y + fy_grid * bot_y

    cols = np.floor((ux - raster.origin_x) / raster.resolution).astype(np.int64)
    rows = np.floor((raster.origin_y - uy) / raster.resolution).astype(np.int64)
    in_bounds = (cols >= 0) & (rows >= 0) & (cols < raster.width) & (rows < raster.height)

    safe_cols = np.clip(cols, 0, max(raster.width - 1, 0))
    safe_rows = np.clip(rows, 0, max(raster.height - 1, 0))

    rgb_img = np.zeros((RENDER_HEIGHT, RENDER_WIDTH, 3), dtype=np.uint8)
    for c in range(3):
        rgb_img[:, :, c] = np.where(in_bounds, raster.rgb[c][safe_rows, safe_cols], 0)

    sampled_cls = np.where(in_bounds, classes[safe_rows, safe_cols], 0)
    mask_img = np.zeros((RENDER_HEIGHT, RENDER_WIDTH, 4), dtype=np.uint8)
    water_px = sampled_cls == 3
    invalid_px = sampled_cls == 1
    mask_img[water_px] = (6, 182, 212, 150)
    mask_img[invalid_px] = (100, 116, 139, 170)

    rgb_buf = io.BytesIO()
    Image.fromarray(rgb_img, mode="RGB").save(rgb_buf, format="JPEG", quality=88)

    mask_buf = io.BytesIO()
    Image.fromarray(mask_img, mode="RGBA").save(mask_buf, format="PNG")

    return rgb_buf.getvalue(), mask_buf.getvalue()


def season_gap(iso_a: str | datetime, iso_b: str | datetime) -> int:
    """Distance between two dates on the calendar year, ignoring the year, in days (0 to 182)."""

    def day_of_year(val: str | datetime) -> int:
        if isinstance(val, datetime):
            d = val.date()
        else:
            d = date.fromisoformat(str(val)[:10])
        return d.timetuple().tm_yday

    gap = abs(day_of_year(iso_a) - day_of_year(iso_b))
    return min(gap, 365 - gap)


def compare_observations(
    earlier: dict[str, Any],
    later: dict[str, Any],
    area_ha: float,
) -> ComparisonResult:
    """Turn two observations into a measured difference with an honest verdict, matching sentinel.js."""
    too_small = area_ha < MIN_RELIABLE_AREA_HA
    severe_disagreement = (
        (earlier.get("agreement") is not None and float(earlier["agreement"]) < MIN_USABLE_AGREEMENT)
        or (later.get("agreement") is not None and float(later["agreement"]) < MIN_USABLE_AGREEMENT)
    )
    both_usable = earlier["quality"] != "unavailable" and later["quality"] != "unavailable" and not severe_disagreement
    delta_m2 = float(later["water_area_m2"]) - float(earlier["water_area_m2"])
    uncertainty_m2 = _js_round(math.hypot(float(earlier["uncertainty_m2"]), float(later["uncertainty_m2"])))
    earlier_area = float(earlier["water_area_m2"])
    percent = (delta_m2 / earlier_area) * 100.0 if earlier_area > 0 else None
    gap_days = season_gap(earlier["acquired_at"], later["acquired_at"])

    warnings: list[str] = []
    if too_small:
        warnings.append(
            "This water body is under one hectare, so only a few 10 m pixels fall inside it. "
            "The numbers are not reliable."
        )
    if severe_disagreement:
        warnings.append(
            "NDWI and ESA's water layer strongly disagree on at least one image (under 50% agreement), "
            "which happens on narrow tree-lined or algae-covered lakes. The change is not reported."
        )
    if gap_days > MAX_SEASON_GAP_DAYS:
        warnings.append(
            f"The two dates are {gap_days} days apart in the seasonal cycle. "
            "Water level changes with the monsoon, so this is not a like-for-like comparison."
        )
    if not severe_disagreement and (earlier["quality"] == "limited" or later["quality"] == "limited"):
        warnings.append(
            "At least one image is of limited quality: a share of pixels is unusable because of cloud "
            "or missing data, or the two water estimates disagree."
        )

    if not both_usable or too_small:
        verdict = "not_reliable"
    elif abs(delta_m2) <= uncertainty_m2:
        verdict = "within_uncertainty"
    else:
        verdict = "decrease" if delta_m2 < 0 else "increase"

    reliable = (
        verdict != "not_reliable"
        and earlier["quality"] == "suitable"
        and later["quality"] == "suitable"
        and gap_days <= MAX_SEASON_GAP_DAYS
    )

    return ComparisonResult(
        delta_m2=delta_m2,
        percent=percent,
        uncertainty_m2=uncertainty_m2,
        verdict=verdict,
        reliable=reliable,
        season_gap_days=gap_days,
        warnings=warnings,
    )
