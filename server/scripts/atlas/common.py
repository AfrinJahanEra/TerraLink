"""Pieces every part of the water atlas pipeline shares: where files go, the lakes, months, and writing JSON.

The atlas is a set of static files in app/public/atlas, so the public page works on Vercel with no server at all.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Any

SERVER = Path(__file__).resolve().parents[2]
REPO = SERVER.parent
DEFAULT_OUT = REPO / "app" / "public" / "atlas"
DEFAULT_CACHE = SERVER / ".cache" / "atlas"
WATER_BODIES_JS = REPO / "app" / "src" / "data" / "waterBodies.js"

# The part of Dhaka the city view shows: the five pilot lakes, the Turag to the west, the Balu to the east and the
# Buriganga to the south. [west, south, east, north] in degrees.
DHAKA_BOX = (90.30, 23.65, 90.53, 23.90)
DHAKA_ID = "dhaka-core"

ATLAS_VERSION = 1


def load_lakes(path: Path = WATER_BODIES_JS) -> dict[str, dict[str, Any]]:
    """The pilot lakes exactly as the app draws them (app/src/data/waterBodies.js holds one JSON object)."""
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("{") : text.rindex("}") + 1])


def image_box(bbox: list[float]) -> list[float]:
    """The 3:2 box around a lake that the app crops every image to (imageBox() in app/src/data/pilotSites.js).

    `bbox` is [south, west, north, east]; the result is [west, south, east, north]."""
    south, west, north, east = bbox
    center_lat = (south + north) / 2
    center_lon = (west + east) / 2
    cos_lat = math.cos(math.radians(center_lat))
    width = (east - west) * cos_lat
    half_height = max((north - south) * 0.7, (width * 0.7) / 1.5)
    half_width = (half_height * 1.5) / cos_lat
    return [
        round(center_lon - half_width, 5),
        round(center_lat - half_height, 5),
        round(center_lon + half_width, 5),
        round(center_lat + half_height, 5),
    ]


def months_between(first: str, last: str) -> list[str]:
    """Every month from `first` to `last` inclusive, as YYYY-MM."""
    year, month = (int(part) for part in first.split("-"))
    end = tuple(int(part) for part in last.split("-"))
    if (year, month) > end:
        raise ValueError(f"{first} is after {last}.")
    months = []
    while (year, month) <= end:
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def month_range(month: str) -> tuple[str, str]:
    """First day of the month and first day of the next one (the end is exclusive)."""
    year, number = (int(part) for part in month.split("-"))
    after = f"{year + 1:04d}-01-01" if number == 12 else f"{year:04d}-{number + 1:02d}-01"
    return f"{year:04d}-{number:02d}-01", after


def last_complete_month(today: date) -> str:
    year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return f"{year:04d}-{month:02d}"


def slug(name: str) -> str:
    """Cox's Bazar -> coxs-bazar."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def rounded(value: Any, digits: int) -> Any:
    """Round every float in a nested structure, so the files stay small and diffs stay readable."""
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else round(value, digits)
    if isinstance(value, dict):
        return {key: rounded(item, digits) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(item, digits) for item in value]
    return value


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
