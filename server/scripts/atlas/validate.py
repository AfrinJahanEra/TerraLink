"""Checks on the atlas files before the app reads them. Returns a list of problems; empty means fine.

A missing file is not a problem here (the page says that part is not built yet); a file that is there must be whole.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from scripts.atlas.common import read_json

# Pixel areas on a 30 m grid against a district's polygon area: a little over 100% is rounding at the border.
AREA_SLACK = 1.03


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def _districts(path: Path, problems: list[str]) -> dict[str, float]:
    data = read_json(path)
    features = data.get("features", [])
    if len(features) != 64:
        problems.append(f"districts.geojson has {len(features)} districts, not 64.")
    areas = {}
    for feature in features:
        props = feature.get("properties", {})
        if feature.get("geometry", {}).get("type") not in ("Polygon", "MultiPolygon"):
            problems.append(f"district {props.get('id')} has no polygon.")
        if not _number(props.get("areaKm2")) or props["areaKm2"] <= 0:
            problems.append(f"district {props.get('id')} has no area.")
        label = props.get("label") or []
        if len(label) != 2 or not (88 <= label[0] <= 93 and 20 <= label[1] <= 27):
            problems.append(f"district {props.get('id')} has its label outside Bangladesh.")
        areas[props.get("id")] = props.get("areaKm2", 0)
    return areas


def _series(name: str, years: list[int], series: dict, area: float | None, problems: list[str]) -> None:
    for band in ("permanent", "seasonal", "noData"):
        values = series.get(band, [])
        if len(values) != len(years) or not all(_number(v) for v in values):
            problems.append(f"{name} {band}: expected {len(years)} non-negative numbers.")
            return
    # A record that covers only part of the district (Landsat's yearly layer) says how much in `extent`.
    extent = series.get("extent")
    if extent is not None and (len(extent) != len(years) or not all(_number(v) for v in extent)):
        problems.append(f"{name} extent: expected {len(years)} non-negative numbers.")
        return
    for index, year in enumerate(years):
        limit = extent[index] if extent is not None else area
        if limit is None:
            continue
        total = series["permanent"][index] + series["seasonal"][index] + series["noData"][index]
        if total > limit * AREA_SLACK + 0.01:
            where = "the area the record covers" if extent is not None else "the district"
            problems.append(f"{name} {year}: water and no-data add up to more than {where}.")


def _country(out: Path, areas: dict[str, float], problems: list[str]) -> None:
    country = read_json(out / "country.json")
    years = country.get("years", {})
    if set(country.get("districts", {})) != set(areas):
        problems.append("country.json does not list the same districts as districts.geojson.")
    for district_id, data in country.get("districts", {}).items():
        for source in ("jrc", "dw"):
            _series(f"{district_id} {source}", years.get(source, []), data.get(source, {}), areas.get(district_id),
                    problems)  # fmt: skip
        change = data.get("change", {})
        if not all(_number(change.get(key)) for key in ("lost", "gained", "toSeasonal")):
            problems.append(f"{district_id}: change figures are missing.")
    monthly_path = out / "country-monthly.json"
    if monthly_path.is_file():
        monthly = read_json(monthly_path)
        for district_id, data in monthly.get("districts", {}).items():
            for source in ("jrc", "dw"):
                for key in ("w", "n"):
                    rows = data.get(source, {}).get(key, [])
                    if len(rows) != len(years.get(source, [])) or any(
                        len(row) != 12 or not all(_number(v) for v in row) for row in rows
                    ):
                        problems.append(f"{district_id} {source} monthly {key}: expected 12 numbers a year.")


def _lakes(out: Path, problems: list[str]) -> None:
    data = read_json(out / "lakes.json")
    months = data.get("months", [])
    for lake_id, lake in data.get("lakes", {}).items():
        if not lake.get("measurable"):
            continue
        records = lake.get("months", [])
        if [record.get("m") for record in records] != months:
            problems.append(f"lakes.json {lake_id}: months are not in order or some are missing.")
        for record in records:
            if record.get("status") != "measured":
                continue
            if not (_number(record.get("waterHa")) and _number(record.get("uncertaintyHa"))):
                problems.append(f"{lake_id} {record.get('m')}: water figures are missing.")
            elif record["waterHa"] > lake["areaHa"] * 1.5:
                problems.append(f"{lake_id} {record['m']}: more water than the lake can hold.")
            waste = record.get("waste") or {}
            for key in ("debris", "floatingVegetation"):
                if key in waste and not (_number(waste[key]) and waste[key] <= 1):
                    problems.append(f"{lake_id} {record['m']}: {key} share is not between 0 and 1.")


def validate(out: Path) -> list[str]:
    problems: list[str] = []
    areas = _districts(out / "districts.geojson", problems) if (out / "districts.geojson").is_file() else {}
    if (out / "country.json").is_file():
        if not areas:
            problems.append("country.json needs districts.geojson.")
        else:
            _country(out, areas, problems)
    if (out / "lakes.json").is_file():
        _lakes(out, problems)
    if (out / "dhaka.json").is_file():
        dhaka = read_json(out / "dhaka.json")
        for source, years in dhaka.get("frames", {}).items():
            if source in ("jrc", "dw"):
                missing = [y for y in years if not (out / "dhaka" / f"{source}-{y}.png").is_file()]
                if missing:
                    problems.append(f"dhaka frames missing for {source}: {missing}")
    return problems
