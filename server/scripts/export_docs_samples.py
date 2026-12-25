#!/usr/bin/env python3
"""Run the real waste detector on the demo's sample photos and save what it found, for the /docs page's walk-through.

    cd server && python -m scripts.export_docs_samples                 # weights from MODEL_DIR (make models)
    cd server && python -m scripts.export_docs_samples --model PATH    # or a model.onnx somewhere else

Writes app/src/features/docs/pipelineSamples.json (the detector's own result for each photo, its version, threshold and
the time it took) and, in app/public/docs/pipeline/, each photo at 960 px and the 384 x 384 square the model is given.
The page shows these as saved results with their date: nothing on it is drawn by hand. The photos are from Wikimedia
Commons under CC BY-SA (app/src/assets/demo-waste/CREDITS.md); the credit travels with each one.
"""

import argparse
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image, ImageOps

from app.core.config import get_settings
from app.ml.waste_detector import INPUT_EDGE, MODEL_NAME, WasteDetector

ROOT = Path(__file__).resolve().parents[2]
PHOTOS = ROOT / "app" / "src" / "assets" / "demo-waste"
TARGET = ROOT / "app" / "src" / "features" / "docs" / "pipelineSamples.json"
IMAGES = ROOT / "app" / "public" / "docs" / "pipeline"

SAMPLES = [
    {
        "id": "buriganga-plastic",
        "file": "bd-waste-plastic-floating-buriganga.png",
        "title": "Floating plastic, Buriganga River",
        "credit": "Photo by A S M Jobaer, CC BY-SA 4.0, via Wikimedia Commons",
    },
    {
        "id": "dhaka-street-garbage",
        "file": "bd-waste-street-garbage-dhaka.png",
        "title": "Roadside garbage, Dhaka",
        "credit": "Photo by Aashaa, CC BY-SA 3.0, via Wikimedia Commons",
    },
    {
        "id": "hatirjheel-clean",
        "file": "bd-clean-hatirjheel.png",
        "title": "Hatirjheel, a clean shore",
        "credit": "Photo by Tawkir.ahmad, CC BY-SA 4.0, via Wikimedia Commons",
    },
]
KEEP = ("hasWaste", "confidence", "detections", "coverage", "severity", "types", "summary", "recommendation")


def timed(detector: WasteDetector, image: Image.Image, runs: int = 5) -> tuple[dict, int]:
    detector.detect(image)  # the first run pays for warming up; it is not counted
    times, result = [], None
    for _ in range(runs):
        started = time.perf_counter()
        result = detector.detect(image).result
        times.append((time.perf_counter() - started) * 1000)
    return result, round(statistics.median(times))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", type=Path, default=None, help="model.onnx (default: the one in MODEL_DIR)")
    args = parser.parse_args()
    settings = get_settings()
    detector = WasteDetector.load(args.model or settings.waste_model_path, settings.waste_threshold)
    IMAGES.mkdir(parents=True, exist_ok=True)

    samples = []
    for sample in SAMPLES:
        image = ImageOps.exif_transpose(Image.open(PHOTOS / sample["file"])).convert("RGB")
        result, ms = timed(detector, image)
        shown = image.copy()
        shown.thumbnail((960, 960), Image.LANCZOS)
        shown.save(IMAGES / f"{sample['id']}.jpg", "JPEG", quality=82)
        squared = image.resize((INPUT_EDGE, INPUT_EDGE), Image.BILINEAR)
        squared.save(IMAGES / f"{sample['id']}-input.jpg", "JPEG", quality=82)
        samples.append(
            {
                "id": sample["id"],
                "title": sample["title"],
                "credit": sample["credit"],
                "image": f"/docs/pipeline/{sample['id']}.jpg",
                "input": f"/docs/pipeline/{sample['id']}-input.jpg",
                "width": shown.width,
                "height": shown.height,
                "ms": ms,
                "result": {key: result[key] for key in KEEP},
            }
        )
        found = "waste" if result["hasWaste"] else "no waste"
        print(f"{sample['id']}: {found}, {len(result['detections'])} boxes, {ms} ms")

    out = {
        "about": "Written by server/scripts/export_docs_samples.py from the real waste detector. Do not edit.",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "model": MODEL_NAME,
        "model_version": detector.version,
        "threshold": detector.threshold,
        "input_edge": INPUT_EDGE,
        "samples": samples,
    }
    TARGET.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {len(samples)} samples to {TARGET}")


if __name__ == "__main__":
    main()
