"""Month-by-month history of each pilot lake from Sentinel-2, with the app's own methods.

Water is the NDWI method the Compare page uses (app.integrations.satellite), so a month here and a comparison in the
app give the same area for the same scene. Floating debris and plants come from the satellite waste model the server
runs (app.ml.satellite_waste). No Earth Engine is needed.

Every lake-month is cached, so a later run only measures the months that are new.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from app.integrations import satellite as sat
from app.ml import satellite_waste as sw
from app.ml.satellite_waste_contract import EARTH_SEARCH_ASSETS
from scripts.atlas.common import ATLAS_VERSION, image_box, month_range, read_json, rounded, write_json

log = logging.getLogger("atlas.lakes")

# A month's waste shares are kept only when this much of the lake could be seen (the app's "limited" threshold).
MIN_WASTE_USABLE_PERCENT = 60.0
# A lake is followed from space only when NDWI water and ESA's own water layer usually agree (the app's quality bar)
# and most clear months are of full quality. Narrow, tree-shaded or algae-green lakes fail this: their water cannot be
# told from the banks at 10 m, so their figures are kept but never shown as findings.
MIN_LAKE_AGREEMENT = 0.75
MIN_SUITABLE_SHARE = 0.5
# The clearest few scenes of a month are tried before it is called cloudy.
SCENES_TRIED = 4
SHOWN_CLASSES = ("debris", "floating_vegetation")  # oil needs a much higher bar and is hidden in the app too


def _retry(action: Callable[[], Any], tries: int = 3) -> Any:
    for attempt in range(tries):
        try:
            return action()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    return None


def search_month(month: str, bbox: list[float]) -> list[dict[str, Any]]:
    """Sentinel-2 L2A items over `bbox` ([west, south, east, north]) acquired in `month`."""
    from pystac_client import Client

    first, after = month_range(month)
    search = Client.open(sat.STAC_URL).search(
        collections=[sat.STAC_COLLECTION],
        bbox=bbox,
        datetime=f"{first}T00:00:00Z/{after}T00:00:00Z",
        max_items=200,
        limit=100,
    )
    return [item.to_dict() for item in search.items()]


def visible_percent(lake: dict, scl: np.ndarray, usable: np.ndarray, grid: dict) -> float:
    """Share of the lake (inside its outline, 10 m in from the shore) that the waste model could see.

    The whole lake is the same mask with every pixel marked clear. SCL 4 (vegetation) is used for that, because the
    mask drops class 0 (no data) like cloud."""
    whole = sw.build_lake_mask(lake["ring"], lake["holes"], np.full_like(scl, 4), **grid)
    return 100.0 * np.count_nonzero(usable & whole) / max(1, np.count_nonzero(whole))


def lake_reliability(records: list[dict]) -> dict[str, Any]:
    """Whether a lake's water can be followed from space at all (see MIN_LAKE_AGREEMENT)."""
    measured = [record for record in records if record.get("status") == "measured"]
    if not measured:
        return {"reliable": False, "agreement": None, "suitableShare": 0.0}
    agreement = float(np.median([record["agreement"] for record in measured]))
    suitable = sum(record["quality"] == "suitable" for record in measured) / len(measured)
    reliable = agreement >= MIN_LAKE_AGREEMENT and suitable >= MIN_SUITABLE_SHARE
    return {"reliable": reliable, "agreement": agreement, "suitableShare": suitable}


def _waste(scene: sat.SceneCandidate, lake: dict, box: list[float], raster: sat.SceneRaster, segmenter) -> dict:
    raw, meta = sat.read_scene_bands(scene, box, list(EARTH_SEARCH_ASSETS))
    if raw.shape[1:] != raster.scl.shape:
        raise ValueError("The waste bands and the cloud map did not line up.")
    grid = {"origin_x": meta["origin_x"], "origin_y": meta["origin_y"], "resolution": meta["resolution"],
            "epsg": meta["epsg"]}  # fmt: skip
    usable = sw.build_lake_mask(lake["ring"], lake["holes"], raster.scl, **grid)
    usable_percent = visible_percent(lake, raster.scl, usable, grid)
    if usable_percent < MIN_WASTE_USABLE_PERCENT:
        return {"usablePct": usable_percent}
    proba = sw.tile_and_score(segmenter, sw.preprocess_bands(raw, raster.offset))
    findings, summary = sw.extract_findings_and_summary(proba, usable, model_version=segmenter.model_version, **grid)
    shown = [finding for finding in findings if finding.label in SHOWN_CLASSES]
    return {
        "usablePct": usable_percent,
        "debris": summary["shares"]["debris"],
        "floatingVegetation": summary["shares"]["floating_vegetation"],
        "findings": [
            {"c": f.label, "areaM2": f.area_m2, "p": f.mean_prob, "g": f.geometry["coordinates"]} for f in shown
        ],
    }


def measure(lake_id: str, lake: dict, month: str, items: list[dict], segmenter) -> dict[str, Any]:
    """One lake in one month: the clearest scene of that month where the lake can be seen."""
    target = f"{month}-15"
    ranked = [scene for scene in sat.rank_scenes(items, lake["ring"], target) if scene.acquired_at[:7] == month]
    if not ranked:
        return {"m": month, "status": "no_scene"}
    box = image_box(lake["bbox"])
    for scene in ranked[:SCENES_TRIED]:
        raster = _retry(lambda scene=scene: sat.read_scene(scene, box))
        analysis = sat.analyse_scene(raster, lake["ring"], lake["holes"])
        if analysis.quality == "unavailable":
            continue
        record = {
            "m": month,
            "status": "measured",
            "date": scene.acquired_at[:10],
            "scene": scene.id,
            "cloudPct": scene.cloud_cover,
            "validPct": analysis.valid_percent,
            "quality": analysis.quality,
            "waterHa": analysis.water_area_m2 / 1e4,
            "uncertaintyHa": analysis.uncertainty_m2 / 1e4,
            "agreement": analysis.agreement,
        }
        if segmenter is not None:
            record["waste"] = _retry(lambda scene=scene, raster=raster: _waste(scene, lake, box, raster, segmenter))
        return record
    return {"m": month, "status": "cloudy", "tried": min(len(ranked), SCENES_TRIED)}


def run(
    lakes: dict[str, dict],
    months: list[str],
    cache: Path,
    segmenter,
    *,
    workers: int = 6,
    refresh: bool = False,
) -> dict[str, dict[str, dict]]:
    """Measures every (lake, month) not cached yet. Returns {lake: {month: record}}."""
    measurable = {key: lake for key, lake in lakes.items() if lake["areaHa"] >= sat.MIN_RELIABLE_AREA_HA}
    todo = [
        (lake_id, month)
        for lake_id in measurable
        for month in months
        if refresh or not (cache / lake_id / f"{month}.json").is_file()
    ]
    log.info("%d lake-months to measure (%d cached)", len(todo), len(measurable) * len(months) - len(todo))

    west = min(lake["bbox"][1] for lake in measurable.values()) - 0.01
    south = min(lake["bbox"][0] for lake in measurable.values()) - 0.01
    east = max(lake["bbox"][3] for lake in measurable.values()) + 0.01
    north = max(lake["bbox"][2] for lake in measurable.values()) + 0.01
    items_by_month: dict[str, list[dict]] = {}
    lock = threading.Lock()

    def items_for(month: str) -> list[dict]:
        with lock:
            if month in items_by_month:
                return items_by_month[month]
        found = _retry(lambda: search_month(month, [west, south, east, north]))
        with lock:
            items_by_month[month] = found
        return found

    def job(lake_id: str, month: str) -> tuple[str, str]:
        record = measure(lake_id, measurable[lake_id], month, items_for(month), segmenter)
        write_json(cache / lake_id / f"{month}.json", rounded(record, 6))
        return lake_id, month

    failures = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(job, lake_id, month): (lake_id, month) for lake_id, month in todo}
        for done, future in enumerate(as_completed(futures), start=1):
            lake_id, month = futures[future]
            try:
                future.result()
            except Exception as error:  # one bad scene must not stop the other months
                failures.append((lake_id, month, repr(error)))
                log.warning("%s %s failed: %r", lake_id, month, error)
            if done % 20 == 0 or done == len(futures):
                log.info("measured %d of %d", done, len(futures))
    if failures:
        log.warning("%d lake-months failed and will be tried again next run", len(failures))

    return {
        lake_id: {
            month: read_json(cache / lake_id / f"{month}.json")
            for month in months
            if (cache / lake_id / f"{month}.json").is_file()
        }
        for lake_id in measurable
    }


def _shows_waste(record: dict, reliable: bool) -> bool:
    """Waste shares are shown only for a lake that can be followed, in a month of full quality that was seen well."""
    waste = record.get("waste") or {}
    return reliable and record.get("quality") == "suitable" and "debris" in waste


def _summary_record(record: dict, reliable: bool = True) -> dict:
    """A month without its finding shapes, for the summary file."""
    waste = record.get("waste") if _shows_waste(record, reliable) else None
    if waste is not None:
        waste = {key: value for key, value in waste.items() if key != "findings"}
        if "findings" in record["waste"]:
            counts = {name: 0 for name in SHOWN_CLASSES}
            for finding in record["waste"]["findings"]:
                counts[finding["c"]] += 1
            waste["counts"] = counts
    return {**{key: value for key, value in record.items() if key != "waste"}, **({"waste": waste} if waste else {})}


def outputs(lakes: dict[str, dict], months: list[str], results: dict[str, dict[str, dict]], model: str | None):
    """(lakes.json, {lake: findings file}) from the measured months."""
    summary = {
        "version": ATLAS_VERSION,
        "generatedAt": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "months": months,
        "method": {
            "water": "NDWI = (Green − NIR) / (Green + NIR) > 0 inside the mapped outline plus 10 m, Sentinel-2 L2A at "
            "10 m; the clearest scene of each month in which the lake can be seen",
            "waste": f"{model} satellite waste model, shares of the lake's usable pixels" if model else None,
            "minWasteUsablePct": MIN_WASTE_USABLE_PERCENT,
            "minLakeAgreement": MIN_LAKE_AGREEMENT,
            "minSuitableShare": MIN_SUITABLE_SHARE,
            "source": "Copernicus Sentinel-2 L2A via Earth Search (Element 84) on AWS",
        },
        "lakes": {},
    }
    findings = {}
    for lake_id, lake in lakes.items():
        measured = results.get(lake_id)
        entry = {"name": lake["name"], "areaHa": lake["areaHa"], "measurable": measured is not None}
        if measured is not None:
            check = lake_reliability(list(measured.values()))
            entry.update(check)
            entry["months"] = [
                _summary_record(measured[month], check["reliable"])
                if month in measured
                else {"m": month, "status": "missing"}
                for month in months
            ]
            findings[lake_id] = {
                "version": ATLAS_VERSION,
                "lake": lake_id,
                "months": {
                    month: record["waste"]["findings"]
                    for month, record in measured.items()
                    if _shows_waste(record, check["reliable"]) and record["waste"].get("findings")
                },
            }
        summary["lakes"][lake_id] = entry
    return rounded(summary, 4), {key: rounded(value, 5) for key, value in findings.items()}
