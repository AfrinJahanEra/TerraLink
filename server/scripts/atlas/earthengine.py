"""Country and Dhaka water history from Google Earth Engine.

Two sources, never mixed in one number:
- JRC Global Surface Water v1.4 (Landsat, 30 m), 1984 to 2021: its own yearly classes (permanent, seasonal) and
  monthly water.
- Dynamic World V1 (Sentinel-2, 10 m), 2016 onwards: one map per month (the most common label of the month's clear
  views), then the JRC rule on those monthly maps. A pixel is permanent water when it is water in every month it
  could be seen, seasonal when only in some.

Both are summed per district at 30 m, so the overlap years (2016 to 2021) show how far the two agree.
Earth Engine is billed in compute time (the Community tier has 150 EECU-hours a month). A whole-country year takes
longer than one interactive request may (about five minutes), so each year is summed region by region: 64 districts
and the Dhaka box, each a request of a few seconds. Finished years are cached, so a re-run costs nothing.
"""

from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

from scripts.atlas.common import DHAKA_BOX, DHAKA_ID, read_json, write_json

log = logging.getLogger("atlas.earthengine")

JRC_YEARLY = "JRC/GSW1_4/YearlyHistory"
JRC_MONTHLY = "JRC/GSW1_4/MonthlyHistory"
JRC_CHANGE = "JRC/GSW1_4/GlobalSurfaceWater"
DYNAMIC_WORLD = "GOOGLE/DYNAMICWORLD/V1"
# 1984 starts in March and is mostly gaps, so the series starts in 1985.
JRC_YEARS = list(range(1985, 2022))
SCALE_M = 30
MONTHS = [f"{number:02d}" for number in range(1, 13)]
# Classes in the Dhaka frames: 1 seasonal water, 2 permanent water, 3 no data that year.
FRAME_PALETTE = ["7dd3fc", "1d4ed8", "cbd5e1"]
# Transitions 1984-2021: 1 water lost, 2 water gained, 3 permanent water became seasonal.
CHANGE_PALETTE = ["f97316", "06b6d4", "fdba74"]
FRAME_PIXELS = 900

SOURCES = {
    "jrc": {
        "label": "JRC Global Surface Water v1.4 (Landsat 5, 7 and 8)",
        "short": "Landsat · JRC",
        "resolutionM": 30,
        "credit": "EC JRC / Google: Pekel et al. (2016), Nature 540",
        "license": "Copernicus programme, free use with attribution",
    },
    "dw": {
        "label": "Dynamic World V1 (Sentinel-2)",
        "short": "Sentinel-2 · Dynamic World",
        "resolutionM": 10,
        "credit": "Dynamic World V1, Google and World Resources Institute: Brown et al. (2022), Scientific Data 9",
        "license": "CC BY 4.0",
    },
}


def initialize(key_file: Path, project: str):
    import ee

    email = json.loads(key_file.read_text(encoding="utf-8"))["client_email"]
    ee.Initialize(ee.ServiceAccountCredentials(email, str(key_file)), project=project)
    return ee


def regions(ee, stats_features: list[dict[str, Any]]) -> dict[str, Any]:
    """{id: ee.Geometry} for the 64 districts plus the Dhaka city box."""
    west, south, east, north = DHAKA_BOX
    shapes = {f["properties"]["id"]: ee.Geometry(f["geometry"]) for f in stats_features}
    shapes[DHAKA_ID] = ee.Geometry.Rectangle([west, south, east, north], None, False)
    return shapes


def _km2(ee, mask):
    return mask.unmask(0).multiply(ee.Image.pixelArea()).divide(1e6)


def jrc_year(ee, year: int):
    """Bands: permanent, seasonal, noData, extent (yearly) and w01..w12 / n01..n12 (monthly water and no data), km2."""
    yearly = ee.ImageCollection(JRC_YEARLY).filter(ee.Filter.eq("year", year)).first().select("waterClass")
    # The yearly layer covers only the places that have ever held water; land that never has is masked out. So "no
    # data" (class 0) must be judged against that covered area, which is the `extent` band, not the whole district.
    bands = [
        _km2(ee, yearly.eq(3)).rename("permanent"),
        _km2(ee, yearly.eq(2)).rename("seasonal"),
        _km2(ee, yearly.eq(0)).rename("noData"),
        _km2(ee, yearly.mask()).rename("extent"),
    ]
    monthly = ee.ImageCollection(JRC_MONTHLY).filter(ee.Filter.eq("year", year))
    for month in MONTHS:
        image = monthly.filter(ee.Filter.eq("month", int(month))).first().select("water")
        bands += [_km2(ee, image.eq(2)).rename(f"w{month}"), _km2(ee, image.eq(0)).rename(f"n{month}")]
    return ee.Image.cat(bands)


def _dw_months(ee, year: int, area):
    """For each month: (water, seen) 0/1 images from the most common Dynamic World label of the month."""
    collection = ee.ImageCollection(DYNAMIC_WORLD).filterBounds(area).select("label").map(lambda i: i.toByte())
    # A month with no clear view at all would reduce to an image without bands; this fully masked image keeps one.
    nothing = ee.Image.constant(0).toByte().rename("label").updateMask(ee.Image.constant(0))
    out = []
    for month in MONTHS:
        start = ee.Date.fromYMD(year, int(month), 1)
        views = collection.filterDate(start, start.advance(1, "month")).merge(ee.ImageCollection([nothing]))
        mode = views.reduce(ee.Reducer.mode())
        out.append((mode.eq(0).unmask(0), mode.gte(0).unmask(0)))
    return out


def dw_year(ee, year: int, area):
    months = _dw_months(ee, year, area)
    water_months = ee.Image.cat([water for water, _ in months]).reduce(ee.Reducer.sum())
    seen_months = ee.Image.cat([seen for _, seen in months]).reduce(ee.Reducer.sum())
    bands = [
        _km2(ee, seen_months.gt(0).And(water_months.eq(seen_months))).rename("permanent"),
        _km2(ee, water_months.gt(0).And(water_months.lt(seen_months))).rename("seasonal"),
        _km2(ee, seen_months.eq(0)).rename("noData"),
    ]
    for month, (water, seen) in zip(MONTHS, months, strict=True):
        bands += [_km2(ee, water).rename(f"w{month}"), _km2(ee, seen.Not()).rename(f"n{month}")]
    return ee.Image.cat(bands)


def change_image(ee):
    transition = ee.Image(JRC_CHANGE).select("transition")
    lost = transition.eq(3).Or(transition.eq(6))
    gained = transition.eq(2).Or(transition.eq(5))
    to_seasonal = transition.eq(8)
    return lost, gained, to_seasonal


def reduce_region(ee, image, geometry, tries: int = 4) -> dict[str, float]:
    """Sums every band of `image` over one region at 30 m. Retried, since busy servers answer 429 now and then."""
    for attempt in range(tries):
        try:
            values = image.reduceRegion(
                reducer=ee.Reducer.sum(), geometry=geometry, scale=SCALE_M, maxPixels=1e11, tileScale=4
            ).getInfo()
            return {band: float(value or 0.0) for band, value in values.items()}
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(10 * (attempt + 1))
    return {}


def _per_region(ee, build, shapes: dict[str, Any], workers: int) -> dict[str, dict[str, float]]:
    """{region id: sums} with `build(geometry)` giving the image to sum over that region."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {key: pool.submit(reduce_region, ee, build(geometry), geometry) for key, geometry in shapes.items()}
        return {key: future.result() for key, future in futures.items()}


def yearly_stats(ee, shapes, source: str, years: list[int], cache: Path, workers: int = 8):
    """{year: {region id: {band: km2}}}; one year at a time, each region in parallel. Cached per year."""
    folder = cache / "earthengine" / source
    for year in years:
        path = folder / f"{year}.json"
        if path.is_file():
            continue
        started = time.monotonic()
        if source == "jrc":
            image = jrc_year(ee, year)
            result = _per_region(ee, lambda _geometry, image=image: image, shapes, workers)
        else:
            result = _per_region(ee, lambda geometry, year=year: dw_year(ee, year, geometry), shapes, workers)
        write_json(path, result)
        log.info("%s %d: %d regions in %.0f s", source, year, len(result), time.monotonic() - started)
    return {year: read_json(folder / f"{year}.json") for year in years}


def change_stats(ee, shapes, cache: Path, workers: int = 8) -> dict[str, dict[str, float]]:
    path = cache / "earthengine" / "change.json"
    if not path.is_file():
        lost, gained, to_seasonal = change_image(ee)
        bands = [_km2(ee, lost).rename("lost"), _km2(ee, gained).rename("gained")]
        image = ee.Image.cat([*bands, _km2(ee, to_seasonal).rename("toSeasonal")])
        write_json(path, _per_region(ee, lambda _geometry: image, shapes, workers))
    return read_json(path)


def _with_backoff(action, tries: int = 6):
    """Runs `action`, waiting longer after each refusal (Earth Engine answers 429 to many requests at once)."""
    for attempt in range(tries):
        try:
            return action()
        except Exception as error:
            if attempt == tries - 1:
                raise
            log.info("retrying after %r", error)
            time.sleep(15 * (attempt + 1))


def _download_png(url: str, path: Path) -> None:
    def fetch():
        with httpx.Client(timeout=300, follow_redirects=True) as client:
            return client.get(url).raise_for_status()

    response = _with_backoff(fetch)
    if not response.content.startswith(b"\x89PNG"):
        raise ValueError(f"Earth Engine did not return a PNG for {path.name}.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)


def _thumbnail(ee, image, path: Path, palette: list[str]) -> None:
    west, south, east, north = DHAKA_BOX
    region = ee.Geometry.Rectangle([west, south, east, north], None, False)
    visual = image.visualize(min=1, max=len(palette), palette=palette)
    url = _with_backoff(
        lambda: visual.getThumbURL({"region": region, "dimensions": FRAME_PIXELS, "crs": "EPSG:3857", "format": "png"})
    )
    _download_png(url, path)


def dhaka_frames(ee, out: Path, jrc_years: list[int], dw_years: list[int], *, refresh: bool = False) -> None:
    """One transparent PNG per year and source over DHAKA_BOX, in Web Mercator so Leaflet can lay it on the map."""
    west, south, east, north = DHAKA_BOX
    area = ee.Geometry.Rectangle([west, south, east, north], None, False)

    def frame(source: str, year: int) -> None:
        path = out / "dhaka" / f"{source}-{year}.png"
        if path.is_file() and not refresh:
            return
        if source == "jrc":
            image = ee.ImageCollection(JRC_YEARLY).filter(ee.Filter.eq("year", year)).first().select("waterClass")
            classes = image.eq(2).multiply(1).add(image.eq(3).multiply(2)).add(image.eq(0).multiply(3))
        else:
            months = _dw_months(ee, year, area)
            water = ee.Image.cat([w for w, _ in months]).reduce(ee.Reducer.sum())
            seen = ee.Image.cat([s for _, s in months]).reduce(ee.Reducer.sum())
            permanent = seen.gt(0).And(water.eq(seen))
            seasonal = water.gt(0).And(water.lt(seen))
            classes = seasonal.multiply(1).add(permanent.multiply(2)).add(seen.eq(0).multiply(3))
        _thumbnail(ee, classes.selfMask().reproject(crs="EPSG:3857", scale=SCALE_M), path, FRAME_PALETTE)
        log.info("frame %s %d", source, year)

    jobs = [("jrc", year) for year in jrc_years] + [("dw", year) for year in dw_years]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda job: frame(*job), jobs))

    change = out / "dhaka" / "change-1984-2021.png"
    if refresh or not change.is_file():
        lost, gained, to_seasonal = change_image(ee)
        classes = lost.multiply(1).add(gained.multiply(2)).add(to_seasonal.multiply(3))
        _thumbnail(ee, classes.selfMask().reproject(crs="EPSG:3857", scale=SCALE_M), change, CHANGE_PALETTE)
