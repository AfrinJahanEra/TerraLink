"""The phone-photo waste detector: RF-DETR Nano, run with onnxruntime (BACKEND_PLAN.md §4a).

It answers one question about a resident's photo: is there waste in it, where, and how bad. The result has the same
shape as the browser's prototype `detectWaste()` produced, so the pages that show it (the scan window, the progress
report, the hotspot map, the Copilot) did not have to change.

The model, as read from the exported file: one input, `input` (1x3x384x384, ImageNet-normalised RGB, squashed to the
square). Two outputs for 300 queries: `dets` (centre x, centre y, width, height, all 0..1) and `labels` (6 logits). Five
classes at indexes 0 to 4, in the order of CLASSES, and index 5 is "no object". `natural` (plants, water) is a class the
model learns so that it can tell clutter from nature: it is never counted as waste."""

import hashlib
import io
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.core.errors import ServiceUnavailable

CLASSES = ("plastic", "metal_glass", "paper", "other_waste", "natural")
NOT_WASTE = "natural"
LABELS = {
    "plastic": "Plastic and packaging",
    "metal_glass": "Metal and glass",
    "paper": "Paper and cardboard",
    "other_waste": "Mixed solid waste",
}
INPUT_EDGE = 384
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
MODEL_NAME = "TerraLink waste detector (RF-DETR Nano)"
ANNOTATED_EDGE = 1280
WASTE_GREEN = "#22c55e"

# What each severity calls for. Ported from app/src/domain/waste.js, which the pages still read for the label.
SEVERITY_RECOMMENDATION = {
    "low": "Monitor the spot and include it in the next routine field visit.",
    "medium": "Verify on site and plan a cleanup in the next field round.",
    "high": "Create a cleanup task within 7 days and alert the site coordinator.",
}
NO_WASTE_SUMMARY = "No visible waste was detected in this photo."
NO_WASTE_ADVICE = "Take a closer photo of the waste itself so it can be detected."


class DetectorUnavailable(ServiceUnavailable):
    pass


@dataclass
class Scan:
    """One photo's result, in the browser's field names (camelCase) so it can be sent as it is."""

    result: dict
    annotated_jpeg: bytes | None


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def severity_for(count: int, coverage: int) -> str:
    if coverage >= 25 or count >= 3:
        return "high"
    if coverage >= 10 or count == 2:
        return "medium"
    return "low"


def coverage_percent(boxes: list[dict], grid: int = 100) -> int:
    """The share of the photo under any box, in whole percent. Boxes that overlap are counted once."""
    mask = np.zeros((grid, grid), dtype=bool)
    for b in boxes:
        x0, y0 = int(math.floor(b["x"] * grid)), int(math.floor(b["y"] * grid))
        x1, y1 = int(math.ceil((b["x"] + b["w"]) * grid)), int(math.ceil((b["y"] + b["h"]) * grid))
        mask[y0:y1, x0:x1] = True
    return int(round(mask.mean() * 100))


def decode(dets: np.ndarray, logits: np.ndarray, threshold: float) -> list[dict]:
    """Boxes of waste from one image's raw outputs: each query's best class, kept when it is waste and sure enough."""
    scores = sigmoid(logits[:, : len(CLASSES)])
    best = scores.argmax(axis=1)
    kept = []
    for query in np.flatnonzero(scores[np.arange(len(best)), best] >= threshold):
        name = CLASSES[best[query]]
        if name == NOT_WASTE:
            continue
        cx, cy, w, h = (float(v) for v in dets[query])
        x0, y0 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
        x1, y1 = min(1.0, cx + w / 2), min(1.0, cy + h / 2)
        if x1 - x0 <= 0.005 or y1 - y0 <= 0.005:  # a sliver is not an area of waste
            continue
        kept.append(
            {
                "label": LABELS[name],
                "klass": name,
                "confidence": round(float(scores[query, best[query]]), 2),
                "box": {"x": round(x0, 3), "y": round(y0, 3), "w": round(x1 - x0, 3), "h": round(y1 - y0, 3)},
            }
        )
    return sorted(kept, key=lambda d: -d["confidence"])


def describe(detections: list[dict], best_waste_score: float, *, model_version: str) -> dict:
    """The result object the pages read, from the kept boxes."""
    stamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    base = {"model": MODEL_NAME, "modelVersion": model_version, "analysedAt": stamp}
    if not detections:
        return {
            **base,
            "hasWaste": False,
            # How sure it is that there is none: the strongest waste score it saw, turned around.
            "confidence": round(1 - best_waste_score, 2),
            "detections": [],
            "coverage": 0,
            "severity": None,
            "types": [],
            "summary": NO_WASTE_SUMMARY,
            "recommendation": NO_WASTE_ADVICE,
        }
    # A small item is still waste: "found waste covering 0%" would read as a contradiction, so it shows at least 1%.
    coverage = max(1, coverage_percent([d["box"] for d in detections]))
    severity = severity_for(len(detections), coverage)
    types = list(dict.fromkeys(d["label"] for d in detections))
    n = len(detections)
    return {
        **base,
        "hasWaste": True,
        "confidence": max(d["confidence"] for d in detections),
        "detections": [{k: v for k, v in d.items() if k != "klass"} for d in detections],
        "coverage": coverage,
        "severity": severity,
        "types": types,
        "summary": f"{n} waste {'area' if n == 1 else 'areas'} detected covering about {coverage}% of the photo. "
        f"Main type: {types[0].lower()}.",
        "recommendation": SEVERITY_RECOMMENDATION[severity],
    }


def annotate(image: Image.Image, detections: list[dict]) -> bytes:
    """The photo with a green box and label on each detection, as a JPEG."""
    picture = image.copy()
    picture.thumbnail((ANNOTATED_EDGE, ANNOTATED_EDGE), Image.LANCZOS)
    draw = ImageDraw.Draw(picture)
    width, height = picture.size
    font = ImageFont.load_default(size=max(14, width // 45))
    line = max(2, width // 320)
    for d in detections:
        b = d["box"]
        left, top = b["x"] * width, b["y"] * height
        draw.rectangle(
            [left, top, (b["x"] + b["w"]) * width, (b["y"] + b["h"]) * height], outline=WASTE_GREEN, width=line
        )
        text = f"{d['label']} {round(d['confidence'] * 100)}%"
        pad = 3
        _, _, text_w, text_h = draw.textbbox((0, 0), text, font=font)
        label_top = max(0.0, top - text_h - 2 * pad)
        draw.rectangle([left, label_top, left + text_w + 2 * pad, label_top + text_h + 2 * pad], fill=WASTE_GREEN)
        draw.text((left + pad, label_top + pad), text, fill="#052e16", font=font)
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=85)
    return out.getvalue()


class WasteDetector:
    def __init__(self, session, *, threshold: float, version: str):
        self.session = session
        self.threshold = threshold
        self.version = version

    @classmethod
    def load(cls, path: Path, threshold: float) -> "WasteDetector":
        """Raises DetectorUnavailable when the weights are missing (downloaded, not in git: run `make models`)."""
        path = Path(path)
        if not path.is_file():
            raise DetectorUnavailable(
                "The photo check is not set up on this server. Run `make models` to download the waste detector.",
                code="detector_missing",
            )
        import onnxruntime as ort  # imported here so the rest of the API starts without it

        session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        version = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        return cls(session, threshold=threshold, version=version)

    def detect(self, image: Image.Image) -> Scan:
        """Blocking (about 0.2 s on a CPU): call it from a worker thread."""
        squared = image.convert("RGB").resize((INPUT_EDGE, INPUT_EDGE), Image.BILINEAR)
        pixels = (np.asarray(squared, dtype=np.float32) / 255.0 - MEAN) / STD
        dets, labels = self.session.run(None, {"input": pixels.transpose(2, 0, 1)[None]})
        found = decode(dets[0], labels[0], self.threshold)
        strongest = float(sigmoid(labels[0][:, : len(CLASSES) - 1]).max())
        result = describe(found, strongest, model_version=self.version)
        return Scan(result=result, annotated_jpeg=annotate(image, found) if found else None)
