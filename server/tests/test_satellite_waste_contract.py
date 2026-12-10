import json
import os
from pathlib import Path

import fetch_models
import numpy as np
import pytest

from app.ml import satellite_waste_contract as contract

MANIFEST = json.loads(fetch_models.MANIFEST.read_text(encoding="utf-8"))
MODEL_DIR = Path(os.environ.get("MODEL_DIR") or fetch_models.DEFAULT_DEST)


def valid_tile(seed=0):
    rng = np.random.default_rng(seed)
    return rng.uniform(0.0, 0.4, contract.INPUT_SHAPE).astype(np.float32)


# --- the constants agree with each other and with models.json -------------------------------------------------------


def test_band_and_asset_lists_line_up():
    assert len(contract.BANDS) == len(contract.EARTH_SEARCH_ASSETS) == 11
    assert contract.INPUT_SHAPE == (1, 11, 224, 224)
    assert contract.OUTPUT_SHAPE == (1, 5, 224, 224)


def test_models_json_describes_the_same_contract():
    segformer = MANIFEST["models"]["satellite-waste/segformer_b0"]
    assert "1x11x224x224" in segformer["input"] and "1x5x224x224" in segformer["output"]
    assert all(band in segformer["input"] for band in contract.BANDS)
    assert all(label in segformer["output"] for label in contract.CLASSES)
    # the fallback promises the same input and output
    assert MANIFEST["models"]["satellite-waste/unet_r34"]["input"].startswith("same as")
    assert MANIFEST["models"]["satellite-waste/unet_r34"]["output"].startswith("same as")


def test_every_finding_class_has_a_rule_and_a_visibility():
    for label in contract.FINDING_CLASSES:
        assert label in contract.CLASSES
        assert label in contract.DEFAULT_THRESHOLDS and label in contract.SHOWN_BY_DEFAULT
    assert contract.SHOWN_BY_DEFAULT["oil"] is False


def test_water_hyacinth_lakes_are_not_masked_out():
    assert 6 not in contract.SCL_DROP  # SCL water: a hyacinth-covered lake does not read as water


# --- tile checks ------------------------------------------------------------------------------------------------------


def test_a_good_tile_passes():
    assert contract.check_tile(valid_tile()).dtype == np.float32


@pytest.mark.parametrize(
    "bad, message",
    [
        (np.zeros((11, 224, 224), np.float32), "shape"),
        (np.zeros((1, 10, 224, 224), np.float32), "shape"),
        (np.zeros(contract.INPUT_SHAPE, np.uint16), "floating-point"),
        (np.full(contract.INPUT_SHAPE, np.nan, np.float32), "NaN"),
        (np.full(contract.INPUT_SHAPE, 2.0, np.float32), "clip"),
        (np.full(contract.INPUT_SHAPE, -0.5, np.float32), "clip"),
    ],
)
def test_a_bad_tile_is_refused_with_a_reason(bad, message):
    with pytest.raises(ValueError, match=message):
        contract.check_tile(bad)


def test_softmax_gives_probabilities():
    logits = np.random.default_rng(1).normal(size=contract.OUTPUT_SHAPE).astype(np.float32)
    proba = contract.softmax(logits)
    assert proba.shape == contract.OUTPUT_SHAPE[1:]
    assert np.allclose(proba.sum(axis=0), 1.0, atol=1e-5)
    assert proba.min() >= 0.0


# --- the real model files ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module", params=["segformer_b0", "unet_r34"])
def session(request):
    ort = pytest.importorskip("onnxruntime")
    path = MODEL_DIR / "satellite-waste" / request.param / f"{request.param}.onnx"
    if not path.is_file():
        pytest.skip(f"{path} is missing: run python3 ml/fetch_models.py --from-local <checkout>")
    return ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])


def test_the_onnx_input_and_output_match_the_contract(session):
    (model_input,) = session.get_inputs()
    (model_output,) = session.get_outputs()
    assert model_input.name == contract.INPUT_NAME and tuple(model_input.shape) == contract.INPUT_SHAPE
    assert model_output.name == contract.OUTPUT_NAME and tuple(model_output.shape) == contract.OUTPUT_SHAPE


def test_the_model_scores_a_tile_into_probabilities(session):
    tile = contract.check_tile(valid_tile())
    (logits,) = session.run([contract.OUTPUT_NAME], {contract.INPUT_NAME: tile})
    assert logits.shape == contract.OUTPUT_SHAPE and np.isfinite(logits).all()
    proba = contract.softmax(logits)
    assert np.allclose(proba.sum(axis=0), 1.0, atol=1e-4)
    # same tile, same answer
    (again,) = session.run([contract.OUTPUT_NAME], {contract.INPUT_NAME: tile})
    assert np.allclose(logits, again, atol=1e-4)


def test_the_model_normalises_by_itself(session):
    """A plain 0.05 reflectance everywhere must not produce NaN: a model missing its built-in scaling would drift."""
    flat = np.full(contract.INPUT_SHAPE, 0.05, np.float32)
    (logits,) = session.run([contract.OUTPUT_NAME], {contract.INPUT_NAME: flat})
    assert np.isfinite(logits).all()
