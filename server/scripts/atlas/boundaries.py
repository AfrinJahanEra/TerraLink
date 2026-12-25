"""Bangladesh's 64 districts, from geoBoundaries (BBS and OCHA ROAP, CC BY 3.0 IGO).

One simplification serves both the statistics and the map, so a district's water and its area use the same shape.
`coverage_simplify` moves shared borders together, so neighbouring districts never gain gaps or overlaps.
"""

from __future__ import annotations

from typing import Any

import httpx
import shapely
from pyproj import Geod
from shapely.geometry import MultiPolygon, Polygon, mapping, shape

from scripts.atlas.common import slug

API = "https://www.geoboundaries.org/api/current/gbOpen/BGD/ADM2/"
CREDIT = "Boundaries: geoBoundaries, from BBS and OCHA ROAP (CC BY 3.0 IGO)"
# About 200 m. The country map is roughly 800 px across 5 degrees, so a pixel is about 700 m.
STATS_TOLERANCE_DEG = 0.002
# The drawn map is simplified further (about 600 m, still under a pixel) and rounded to about 110 m. Islands smaller
# than MIN_DRAWN_PART_KM2 are left off the drawing (they would be a dot), but they still count in the statistics.
DRAWN_TOLERANCE_DEG = 0.006
MIN_DRAWN_PART_KM2 = 2.0
DRAWN_DIGITS = 3

_GEOD = Geod(ellps="WGS84")


def area_km2(geometry: Polygon | MultiPolygon) -> float:
    area, _ = _GEOD.geometry_area_perimeter(geometry)
    return abs(area) / 1e6


def fetch() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The simplified ADM2 GeoJSON features and the release metadata."""
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        meta = client.get(API).raise_for_status().json()
        features = client.get(meta["simplifiedGeometryGeoJSON"]).raise_for_status().json()["features"]
    if len(features) != 64:
        raise ValueError(f"Expected 64 districts, got {len(features)}.")
    return features, meta


def _parts(geometry) -> list[Polygon]:
    if isinstance(geometry, Polygon):
        return [geometry]
    if isinstance(geometry, MultiPolygon):
        return list(geometry.geoms)
    return [part for part in getattr(geometry, "geoms", []) if isinstance(part, Polygon)]


def _round_ring(coords, digits: int) -> list[list[float]]:
    ring = []
    for x, y, *_ in coords:
        point = [round(x, digits), round(y, digits)]
        if not ring or ring[-1] != point:
            ring.append(point)
    return ring


def _drawn(geometry, digits: int = DRAWN_DIGITS) -> dict[str, Any] | None:
    """The shape for the map: tiny islands left out and coordinates rounded (about 11 m)."""
    polygons = []
    for part in _parts(geometry):
        if area_km2(part) < MIN_DRAWN_PART_KM2:
            continue
        exterior = _round_ring(part.exterior.coords, digits)
        if len(exterior) < 4:
            continue
        holes = [ring for ring in (_round_ring(hole.coords, digits) for hole in part.interiors) if len(ring) >= 4]
        polygons.append([exterior, *holes])
    if not polygons:
        return None
    return {"type": "Polygon", "coordinates": polygons[0]} if len(polygons) == 1 else {
        "type": "MultiPolygon", "coordinates": polygons,
    }  # fmt: skip


def build(features: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Returns (drawn features for the map, statistics features with the full simplified shapes)."""
    names = [feature["properties"]["shapeName"] for feature in features]
    ids = [slug(name) for name in names]
    if len(set(ids)) != len(ids):
        raise ValueError("Two districts would get the same id.")
    geometries = [shapely.make_valid(shape(feature["geometry"])) for feature in features]
    simplified = shapely.coverage_simplify(geometries, STATS_TOLERANCE_DEG)
    drawing = shapely.coverage_simplify(simplified, DRAWN_TOLERANCE_DEG)

    drawn, stats = [], []
    for district_id, name, geometry, sketch in sorted(zip(ids, names, simplified, drawing, strict=True)):
        largest = max(_parts(geometry), key=lambda part: part.area)
        label = largest.representative_point()  # always inside, unlike a centroid of a curved district
        properties = {
            "id": district_id,
            "name": name,
            "areaKm2": round(area_km2(geometry), 1),
            "label": [round(label.x, 4), round(label.y, 4)],
        }
        outline = _drawn(sketch)
        if outline is None:
            raise ValueError(f"{name} has no part large enough to draw.")
        drawn.append({"type": "Feature", "properties": properties, "geometry": outline})
        stats.append({"type": "Feature", "properties": {"id": district_id}, "geometry": mapping(geometry)})
    return drawn, stats


def collection(features: list[dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "source": {
            "credit": CREDIT,
            "license": meta.get("boundaryLicense"),
            "release": meta.get("boundaryID"),
            "url": meta.get("licenseSource"),
        },
        "features": features,
    }
