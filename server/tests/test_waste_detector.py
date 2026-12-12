"""The phone-photo detector: the rules that turn the model's raw numbers into a verdict, then the real model itself."""

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.core.config import Settings
from app.ml.waste_detector import (
    CLASSES,
    DetectorUnavailable,
    WasteDetector,
    coverage_percent,
    decode,
    describe,
    severity_for,
)
from app.services.waste import summarize

THRESHOLD = 0.214
LOGIT_OFF = -9.0


def outputs(*queries):
    """Raw model outputs for 300 queries, almost all "no object". Each query is (class name, score, cx, cy, w, h)."""
    dets = np.zeros((300, 4), dtype=np.float32)
    logits = np.full((300, 6), LOGIT_OFF, dtype=np.float32)
    logits[:, 5] = 5.0  # "no object"
    for n, (name, score, *box) in enumerate(queries):
        dets[n] = box
        logits[n, :5] = LOGIT_OFF
        logits[n, 5] = LOGIT_OFF
        logits[n, CLASSES.index(name)] = float(np.log(score / (1 - score)))
    return dets, logits


def test_a_confident_waste_box_is_kept_and_converted_to_a_top_left_box():
    dets, logits = outputs(("plastic", 0.8, 0.5, 0.5, 0.4, 0.2))
    [found] = decode(dets, logits, THRESHOLD)
    assert found["label"] == "Plastic and packaging" and found["confidence"] == 0.8
    assert found["box"] == {"x": 0.3, "y": 0.4, "w": 0.4, "h": 0.2}


def test_natural_scenes_are_never_waste_however_sure_the_model_is():
    dets, logits = outputs(("natural", 0.97, 0.5, 0.5, 0.9, 0.9))
    assert decode(dets, logits, THRESHOLD) == []


def test_below_the_threshold_nothing_is_reported_and_at_it_something_is():
    assert decode(*outputs(("paper", 0.2, 0.5, 0.5, 0.3, 0.3)), THRESHOLD) == []
    assert len(decode(*outputs(("paper", 0.22, 0.5, 0.5, 0.3, 0.3)), THRESHOLD)) == 1


def test_a_query_counts_once_under_its_best_class_and_loses_to_a_stronger_natural_score():
    dets, logits = outputs(("plastic", 0.5, 0.5, 0.5, 0.3, 0.3))
    logits[0, CLASSES.index("natural")] = float(np.log(0.9 / 0.1))  # the same box looks more like plants
    assert decode(dets, logits, THRESHOLD) == []


def test_boxes_are_clipped_to_the_photo_and_slivers_are_dropped():
    dets, logits = outputs(("other_waste", 0.7, 0.95, 0.5, 0.3, 0.4), ("plastic", 0.7, 0.5, 0.5, 0.003, 0.5))
    [found] = decode(dets, logits, THRESHOLD)
    assert found["box"]["x"] + found["box"]["w"] == pytest.approx(1.0) and found["label"] == "Mixed solid waste"


def test_the_strongest_box_comes_first():
    dets, logits = outputs(("plastic", 0.4, 0.2, 0.2, 0.1, 0.1), ("paper", 0.9, 0.7, 0.7, 0.1, 0.1))
    assert [d["klass"] for d in decode(dets, logits, THRESHOLD)] == ["paper", "plastic"]


def test_overlapping_boxes_are_counted_once_in_the_coverage():
    whole = {"x": 0.0, "y": 0.0, "w": 0.5, "h": 0.5}
    assert coverage_percent([whole]) == 25
    assert coverage_percent([whole, whole, {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2}]) == 25
    assert coverage_percent([{"x": 0, "y": 0, "w": 1, "h": 1}]) == 100
    assert coverage_percent([]) == 0


@pytest.mark.parametrize(
    "count, coverage, expected",
    [(1, 3, "low"), (2, 3, "medium"), (1, 10, "medium"), (1, 24, "medium"), (1, 25, "high"), (3, 1, "high")],
)
def test_severity_follows_the_rules_the_prototype_used(count, coverage, expected):
    assert severity_for(count, coverage) == expected


def test_a_photo_with_waste_is_described_like_the_prototype_described_it():
    found = decode(*outputs(("plastic", 0.8, 0.3, 0.3, 0.2, 0.2), ("paper", 0.6, 0.7, 0.7, 0.2, 0.2)), THRESHOLD)
    result = describe(found, 0.8, model_version="abc")
    assert result["hasWaste"] and result["severity"] == "medium" and result["coverage"] == 8
    assert result["types"] == ["Plastic and packaging", "Paper and cardboard"] and result["confidence"] == 0.8
    assert (
        result["summary"] == "2 waste areas detected covering about 8% of the photo. Main type: plastic and packaging."
    )
    assert result["recommendation"] == "Verify on site and plan a cleanup in the next field round."
    assert all("klass" not in d for d in result["detections"]) and result["analysedAt"].endswith("Z")


def test_a_tiny_item_still_shows_at_least_one_percent():
    found = decode(*outputs(("plastic", 0.7, 0.4, 0.7, 0.044, 0.034)), THRESHOLD)
    assert describe(found, 0.7, model_version="abc")["coverage"] == 1


def test_a_photo_without_waste_says_how_sure_it_is_and_what_to_do():
    result = describe([], 0.04, model_version="abc")
    assert result["hasWaste"] is False and result["confidence"] == 0.96 and result["severity"] is None
    assert result["detections"] == [] and result["summary"] == "No visible waste was detected in this photo."
    assert result["recommendation"].startswith("Take a closer photo")


def row(has_waste, severity, types, n_boxes=1, number=1):
    from datetime import UTC, datetime

    return {
        "photo_id": f"00000000-0000-4000-8000-00000000000{number}", "annotated_media_id": None, "model": "m",
        "model_version": "v", "has_waste": has_waste, "score": 0.7, "detections": [{"label": "x"}] * n_boxes,
        "coverage": 0.1, "severity": severity, "types": types, "summary": "s", "recommendation": "r",
        "created_at": datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
    }  # fmt: skip


def test_a_reports_photos_are_summed_up_with_the_worst_severity():
    summary = summarize(
        [row(True, "low", ["Plastic and packaging"], 2, 1), row(True, "high", ["Paper and cardboard"], 1, 2),
         row(False, None, [], 0, 3)]
    )  # fmt: skip
    assert summary["hasWaste"] and summary["severity"] == "high" and summary["regions"] == 3
    assert (
        summary["summary"]
        == "Waste detected in 2 of 3 photos: 3 areas, mainly plastic and packaging, paper and cardboard."
    )
    assert [p["name"] for p in summary["photos"]] == ["Photo 1", "Photo 2", "Photo 3"]
    assert summary["photos"][0]["coverage"] == 10 and summary["recommendation"].startswith("Create a cleanup task")


def test_nothing_scanned_means_no_summary_and_nothing_found_says_so():
    assert summarize([]) is None
    clean = summarize([row(False, None, [])])
    assert (
        clean["hasWaste"] is False
        and clean["summary"] == "No visible waste was detected."
        and clean["severity"] is None
    )


def test_scene_level_positive_without_boxes_does_not_say_zero_areas():
    summary = summarize([row(True, "medium", ["Plastic and packaging"], n_boxes=0, number=1)])
    assert summary["hasWaste"] is True
    assert summary["regions"] == 0
    assert summary["severity"] == "medium"
    assert summary["summary"] == "Waste detected in 1 of 1 photo, mainly plastic and packaging."


def test_missing_weights_are_reported_in_plain_words(tmp_path):
    with pytest.raises(DetectorUnavailable) as unavailable:
        WasteDetector.load(tmp_path / "nothing.onnx", THRESHOLD)
    assert unavailable.value.code == "detector_missing" and "make models" in unavailable.value.message


# --- the real model -----------------------------------------------------------------------------------------------------

DEMOS = Path(__file__).resolve().parents[2] / "app" / "src" / "assets" / "demo-waste"
WEIGHTS = Settings(_env_file=None).waste_model_path
real = pytest.mark.skipif(
    not (WEIGHTS.is_file() and DEMOS.is_dir()), reason="the downloaded waste model or the demo photos are missing"
)


@pytest.fixture(scope="module")
def detector():
    return WasteDetector.load(WEIGHTS, THRESHOLD)


def scan(detector, name):
    return detector.detect(Image.open(DEMOS / name).convert("RGB"))


@real
@pytest.mark.parametrize("name", ["bd-clean-gulshan-lake.png", "bd-clean-hatirjheel.png"])
def test_the_real_model_finds_no_waste_on_clean_lakes(detector, name):
    result = scan(detector, name)
    assert result.result["hasWaste"] is False and result.annotated_jpeg is None


@real
@pytest.mark.parametrize(
    "name",
    [
        "bd-waste-dumping-site-sylhet.png",
        "bd-waste-plastic-floating-buriganga.png",
        "bd-waste-street-garbage-dhaka.png",
    ],
)
def test_the_real_model_finds_the_waste_and_draws_it(detector, name):
    result = scan(detector, name)
    assert result.result["hasWaste"] and result.result["detections"] and result.result["severity"]
    assert Image.open(io.BytesIO(result.annotated_jpeg)).format == "JPEG"
    assert result.result["modelVersion"] == detector.version and len(detector.version) == 12
