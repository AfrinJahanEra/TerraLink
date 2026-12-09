"""What the satellite waste model expects and returns. Phase 6 builds the scanner against this.

The numbers come from ml/satellite-waste/terralink_satellite_pipeline.py and ml/models.json. The tests in
tests/test_satellite_waste_contract.py run the real ONNX files against them, so a model that is retrained with a
different input or output fails the tests before it reaches the server. Prose version: docs/SATELLITE_WASTE_CONTRACT.md.
"""
from dataclasses import dataclass
from typing import Protocol

import numpy as np

# Input: one tile of Sentinel-2 L2A reflectance, bands in this order.
BANDS = ("B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
# The Earth Search (STAC) asset that holds each band, in the same order.
EARTH_SEARCH_ASSETS = (
    "coastal", "blue", "green", "red", "rededge1", "rededge2", "rededge3", "nir", "nir08", "swir16", "swir22",
)
TILE = 224            # pixels on a side; the ONNX input shape is fixed, so tiles are scored one at a time
TILE_OVERLAP = 32     # windows overlap by this many pixels and their probabilities are averaged
PIXEL_SIZE_M = 10     # every band is resampled to 10 m, so one pixel is 100 m2

INPUT_NAME = "x"
INPUT_SHAPE = (1, len(BANDS), TILE, TILE)
OUTPUT_NAME = "logits"
CLASSES = ("debris", "floating_vegetation", "oil", "water", "other")
OUTPUT_SHAPE = (1, len(CLASSES), TILE, TILE)

# Pixel values: reflectance = DN * DN_SCALE + offset. The offset is -0.1 only for scenes that are not harmonised
# (the same rule as detectOffset in app/src/features/compare/services/sentinel.js). No-data becomes 0, and values are
# clipped to this range. The model normalises by itself: never subtract a mean or divide by a deviation first.
DN_SCALE = 1e-4
HARMONISED_OFFSET = -0.1
REFLECTANCE_MIN = -0.1
REFLECTANCE_MAX = 1.5

# Scene classification (SCL) values that are not usable pixels: cloud shadow, medium and high cloud, thin cirrus.
# Do not mask to SCL water (6): a lake covered by water hyacinth reads as vegetation, which is what we want to find.
SCL_DROP = (3, 8, 9, 10)

# Classes that become findings, and the rule for each. None = the class with the highest probability wins.
FINDING_CLASSES = ("debris", "floating_vegetation", "oil")
DEFAULT_THRESHOLDS = {"debris": None, "floating_vegetation": None, "oil": 0.8}
# Oil was trained on sea spills and often fires on dark lake water, so it is stored but not shown until checked.
SHOWN_BY_DEFAULT = {"debris": True, "floating_vegetation": True, "oil": False}
MIN_PIXELS = 3        # smallest group of touching pixels that becomes a finding (300 m2); setting SAT_WASTE_MIN_PIXELS


@dataclass(frozen=True)
class Finding:
    """One group of touching pixels of a class, ready to become a satellite_waste_detections row."""

    label: str                 # one of FINDING_CLASSES
    geometry: dict             # GeoJSON Polygon, longitude/latitude (EPSG:4326)
    area_m2: float
    pixel_count: int
    mean_prob: float
    max_prob: float


class SatelliteWasteSegmenter(Protocol):
    """A model that turns one tile into per-class probabilities. SegFormer-B0 and U-Net R34 both fit it."""

    model_version: str         # for example "segformer_b0@v1"; stored with every finding

    def predict_proba(self, tile: np.ndarray) -> np.ndarray:
        """tile: float32 INPUT_SHAPE reflectance. Returns float32 (len(CLASSES), TILE, TILE) that sums to 1 per pixel."""
        ...


def check_tile(tile) -> np.ndarray:
    """Returns the tile as float32 if it fits the contract, else raises ValueError saying what is wrong."""
    array = np.asarray(tile)
    if array.shape != INPUT_SHAPE:
        raise ValueError(f"tile must have shape {INPUT_SHAPE}, got {array.shape}")
    if not np.issubdtype(array.dtype, np.floating):
        raise ValueError(f"tile must hold floating-point reflectance, got {array.dtype}")
    array = array.astype(np.float32, copy=False)
    if not np.isfinite(array).all():
        raise ValueError("tile has NaN or infinite values: turn no-data into 0 before scoring")
    if array.min() < REFLECTANCE_MIN or array.max() > REFLECTANCE_MAX:
        raise ValueError(f"tile values must be reflectance in {REFLECTANCE_MIN}..{REFLECTANCE_MAX}: clip them first")
    return array


def softmax(logits: np.ndarray) -> np.ndarray:
    """Probabilities over the class axis of a (1, classes, H, W) logits array; returns (classes, H, W)."""
    shifted = logits[0] - logits[0].max(axis=0, keepdims=True)
    exp = np.exp(shifted)
    return (exp / exp.sum(axis=0, keepdims=True)).astype(np.float32)
