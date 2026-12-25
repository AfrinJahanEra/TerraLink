"""Shapes drawn on the map. The browser sends an outline as [lat, lon] points; PostGIS wants lon lat."""

import math
import re
import unicodedata

from shapely.geometry import Polygon

from app.core.errors import Invalid

SATELLITE_MIN_HA = 1  # below this a lake is only a few 10 m satellite pixels wide
MIN_OUTLINE_HA = 0.01
# Bangladesh with a margin: south, west, north, east. An outline outside it is a slip (the wrong place on the map, or
# latitude and longitude swapped), and would be measured against satellite scenes of somewhere else.
BANGLADESH_BOX = (20.4, 88.0, 26.8, 92.9)


def outline_polygon(points: list[list[float]], holes: list[list[list[float]]] | None = None) -> Polygon:
    """The outline (and any islands inside it) as a valid polygon, or 422 with the dialog's own words."""
    if len(points) < 3:
        raise Invalid("Click at least three points on the map around the water.", code="outline_too_short")
    south, west, north, east = BANGLADESH_BOX
    every_point = [*points, *(point for hole in holes or [] for point in hole)]
    if any(not (south <= lat <= north and west <= lon <= east) for lat, lon in every_point):
        raise Invalid(
            "This outline is outside Bangladesh. Check the place on the map: latitude comes first, then longitude.",
            code="outline_outside_bangladesh",
        )
    ring = [(lon, lat) for lat, lon in points]
    polygon = Polygon(ring, [[(lon, lat) for lat, lon in hole] for hole in holes or [] if len(hole) >= 3])
    if not polygon.is_valid:
        raise Invalid("The outline crosses itself; redraw it.", code="outline_crosses_itself")
    return polygon


def centre_and_box(points: list[list[float]]) -> tuple[list[float], list[float]]:
    """The mean of the points as [lat, lon] and the bounding box as [south, west, north, east], as outlineGeometry()
    in the browser works them out, so a lake's pin does not move when the server takes over."""
    lats = [lat for lat, _ in points]
    lons = [lon for _, lon in points]
    centre = [round(sum(lats) / len(lats), 6), round(sum(lons) / len(lons), 6)]
    return centre, [min(lats), min(lons), max(lats), max(lons)]


def image_box(box: list[float]) -> list[float]:
    """The 3:2 window around a lake used by every image crop: [west, south, east, north] (imageBox in pilotSites.js)."""
    south, west, north, east = box
    centre_lat, centre_lon = (south + north) / 2, (west + east) / 2
    cos = math.cos(math.radians(centre_lat))
    width = (east - west) * cos
    half_height = max((north - south) * 0.7, width * 0.7 / 1.5)
    half_width = half_height * 1.5 / cos
    return [
        round(v, 5)
        for v in (centre_lon - half_width, centre_lat - half_height, centre_lon + half_width, centre_lat + half_height)
    ]


def slugify(name: str) -> str:
    """Lower-case, non-letters to '-', as addSite does."""
    folded = unicodedata.normalize("NFKD", name.lower())
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-") or "site"


def to_wkt(polygon: Polygon) -> str:
    return polygon.wkt
