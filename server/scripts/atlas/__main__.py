"""Build the water atlas files in app/public/atlas. Run from server/:

    uv run --no-project --python 3.12 --with-requirements requirements.txt -- python -m scripts.atlas all

Steps (each can run on its own):
    boundaries   districts.geojson: the 64 districts
    lakes        lakes.json and lakes/<id>.json: each pilot lake month by month from Sentinel-2 (no Earth Engine)
    country      country.json, country-monthly.json: water per district, year by year and month by month
    dhaka        dhaka.json and dhaka/*.png: the city's water map for every year
    validate     check the files the app reads

Earth Engine uses GEE_PROJECT and GEE_SERVICE_ACCOUNT_JSON (environment first, then server/.env). The satellite waste
model is read from MODEL_DIR (default server/models). Results are cached in server/.cache/atlas, so a re-run only
fetches what is new: run `lakes` monthly and `country` / `dhaka` once a year.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from shapely.geometry import box as shapely_box

from scripts.atlas import boundaries
from scripts.atlas.common import (
    ATLAS_VERSION,
    DEFAULT_CACHE,
    DEFAULT_OUT,
    DHAKA_BOX,
    DHAKA_ID,
    SERVER,
    last_complete_month,
    load_lakes,
    months_between,
    read_json,
    rounded,
    write_json,
)
from scripts.atlas.validate import validate

log = logging.getLogger("atlas")
FIRST_LAKE_MONTH = "2017-01"
DW_YEARS = list(range(2016, 2026))  # full years only


def setting(name: str) -> str:
    if os.environ.get(name):
        return os.environ[name].strip()
    env = SERVER / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip("\"'")
    return ""


def stats_districts(out: Path, cache: Path) -> list[dict]:
    """The statistics shapes, built the same way as the drawn ones (cached with them)."""
    path = cache / "districts-stats.geojson"
    if not path.is_file() or not (out / "districts.geojson").is_file():
        run_boundaries(out, cache)
    return read_json(path)["features"]


def run_boundaries(out: Path, cache: Path) -> None:
    features, meta = boundaries.fetch()
    drawn, stats = boundaries.build(features)
    write_json(out / "districts.geojson", boundaries.collection(drawn, meta))
    write_json(cache / "districts-stats.geojson", {"type": "FeatureCollection", "features": stats})
    log.info("districts.geojson: %d districts", len(drawn))


def run_lakes(out: Path, cache: Path, last: str, workers: int, refresh: bool) -> None:
    from app.core.config import Settings
    from app.ml.satellite_waste import OnnxSatelliteWasteSegmenter
    from scripts.atlas import lakes as lake_history

    settings = Settings(_env_file=None, model_dir=Path(setting("MODEL_DIR") or SERVER / "models"))
    segmenter = OnnxSatelliteWasteSegmenter.from_settings(settings)
    if segmenter is None:
        log.warning("Satellite waste model not found under %s: lakes get water only.", settings.model_dir)
    lakes = load_lakes()
    months = months_between(FIRST_LAKE_MONTH, last)
    results = lake_history.run(lakes, months, cache / "lakes", segmenter, workers=workers, refresh=refresh)
    summary, findings = lake_history.outputs(lakes, months, results, segmenter.model_version if segmenter else None)
    write_json(out / "lakes.json", summary)
    for lake_id, data in findings.items():
        write_json(out / "lakes" / f"{lake_id}.json", data)


def earth_engine():
    from scripts.atlas.earthengine import initialize

    key, project = setting("GEE_SERVICE_ACCOUNT_JSON"), setting("GEE_PROJECT")
    if not key or not project or not Path(key).is_file():
        sys.exit("Set GEE_PROJECT and GEE_SERVICE_ACCOUNT_JSON (a key file that exists) in server/.env.")
    return initialize(Path(key), project)


def _series(stats: dict[int, dict], years: list[int], region: str) -> dict:
    bands = (
        ("permanent", "seasonal", "noData", "extent")
        if "extent" in stats[years[0]][region]
        else ("permanent", "seasonal", "noData")
    )
    yearly = {band: [stats[year][region][band] for year in years] for band in bands}
    monthly = {
        "w": [[stats[year][region][f"w{m:02d}"] for m in range(1, 13)] for year in years],
        "n": [[stats[year][region][f"n{m:02d}"] for m in range(1, 13)] for year in years],
    }
    return yearly, monthly


def run_country(out: Path, cache: Path, workers: int) -> None:
    from scripts.atlas import earthengine as gee

    ee = earth_engine()
    districts = stats_districts(out, cache)
    shapes = gee.regions(ee, districts)
    jrc = gee.yearly_stats(ee, shapes, "jrc", gee.JRC_YEARS, cache, workers)
    dw = gee.yearly_stats(ee, shapes, "dw", DW_YEARS, cache, workers)
    change = gee.change_stats(ee, shapes, cache, workers)

    ids = [feature["properties"]["id"] for feature in districts]
    yearly, monthly = {}, {}
    for region in [*ids, DHAKA_ID]:
        jrc_y, jrc_m = _series(jrc, gee.JRC_YEARS, region)
        dw_y, dw_m = _series(dw, DW_YEARS, region)
        yearly[region] = {"jrc": jrc_y, "dw": dw_y, "change": change[region]}
        monthly[region] = {"jrc": jrc_m, "dw": dw_m}

    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    years = {"jrc": gee.JRC_YEARS, "dw": DW_YEARS}
    sources = {key: {**value, "years": [years[key][0], years[key][-1]]} for key, value in gee.SOURCES.items()}
    common = {"version": ATLAS_VERSION, "generatedAt": stamp, "units": "km2", "scaleM": gee.SCALE_M, "years": years}
    write_json(out / "country.json", rounded({
        **common, "sources": sources, "change": {"from": 1984, "to": 2021},
        "districts": {key: yearly[key] for key in ids},
    }, 3))  # fmt: skip
    write_json(out / "country-monthly.json", rounded({**common, "districts": {key: monthly[key] for key in ids}}, 3))
    dhaka = read_json(out / "dhaka.json") if (out / "dhaka.json").is_file() else {}
    write_json(out / "dhaka.json", rounded({
        **dhaka, **common, "box": list(DHAKA_BOX), "areaKm2": round(boundaries.area_km2(shapely_box(*DHAKA_BOX)), 1),
        "sources": sources,
        "stats": yearly[DHAKA_ID], "monthly": monthly[DHAKA_ID],
    }, 3))  # fmt: skip


def run_dhaka(out: Path, refresh: bool) -> None:
    from scripts.atlas import earthengine as gee

    ee = earth_engine()
    gee.dhaka_frames(ee, out, gee.JRC_YEARS, DW_YEARS, refresh=refresh)
    dhaka = read_json(out / "dhaka.json") if (out / "dhaka.json").is_file() else {}
    dhaka.update({
        "box": list(DHAKA_BOX),
        "frames": {"jrc": gee.JRC_YEARS, "dw": DW_YEARS, "pattern": "dhaka/{source}-{year}.png",
                   "change": "dhaka/change-1984-2021.png", "crs": "EPSG:3857"},
        "classes": {"frame": ["Seasonal water", "Permanent water", "No clear view that year"],
                    "frameColors": [f"#{c}" for c in gee.FRAME_PALETTE],
                    "change": ["Water lost", "Water gained", "Became seasonal"],
                    "changeColors": [f"#{c}" for c in gee.CHANGE_PALETTE]},
    })  # fmt: skip
    write_json(out / "dhaka.json", dhaka)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.atlas", description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=["boundaries", "lakes", "country", "dhaka", "validate", "all"])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--last-month", default=last_complete_month(date.today()), help="YYYY-MM, default last month")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--refresh", action="store_true", help="measure again even what is cached")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")

    steps = ["boundaries", "lakes", "country", "dhaka"] if args.step == "all" else [args.step]
    for step in steps:
        if step == "boundaries":
            run_boundaries(args.out, args.cache)
        elif step == "lakes":
            run_lakes(args.out, args.cache, args.last_month, args.workers, args.refresh)
        elif step == "country":
            run_country(args.out, args.cache, min(args.workers, 12))
        elif step == "dhaka":
            run_dhaka(args.out, args.refresh)
    problems = validate(args.out)
    for problem in problems:
        log.error("%s", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
