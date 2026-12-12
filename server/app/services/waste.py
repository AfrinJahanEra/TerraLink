"""What the photo scans say about a report, in the shape the pages read (`report.aiAnalysis`).

`summarize` is a port of summarizeAnalyses() in app/src/features/community/services/wasteDetection.js: one summary over a
report's photos, with each photo's own result under `photos`."""

import json
from datetime import UTC

from app.ml.waste_detector import SEVERITY_RECOMMENDATION

RANK = {"low": 1, "medium": 2, "high": 3}


def photo_result(row: dict, position: int) -> dict:
    """One scanned photo, as the pages expect it."""
    detections = row["detections"]
    if isinstance(detections, str):  # asyncpg hands back jsonb as text unless a codec is registered
        detections = json.loads(detections)
    return {
        "model": row["model"],
        "modelVersion": row["model_version"],
        "analysedAt": row["created_at"].astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "hasWaste": row["has_waste"],
        "confidence": round(float(row["score"]), 2),
        "detections": detections,
        "coverage": round(float(row["coverage"]) * 100),
        "severity": row["severity"],
        "types": list(row["types"]),
        "summary": row["summary"],
        "recommendation": row["recommendation"],
        "photoId": str(row["photo_id"]),
        "annotatedPhotoId": str(row["annotated_media_id"]) if row["annotated_media_id"] else None,
        "name": f"Photo {position}",
    }


def summarize(rows: list[dict]) -> dict | None:
    """One summary for a report's scanned photos, or None when none of them was scanned (a report entered by staff)."""
    if not rows:
        return None
    photos = [photo_result(row, n) for n, row in enumerate(rows, start=1)]
    positives = [p for p in photos if p["hasWaste"]]
    severity = max((p["severity"] for p in positives), key=lambda s: RANK.get(s, 0), default=None)
    regions = sum(len(p["detections"]) for p in positives)
    types = list(dict.fromkeys(t for p in positives for t in p["types"]))
    if positives:
        n = len(photos)
        main = f", mainly {', '.join(types).lower()}" if types else ""
        if regions:
            summary = (
                f"Waste detected in {len(positives)} of {n} {'photo' if n == 1 else 'photos'}: "
                f"{regions} {'area' if regions == 1 else 'areas'}{main}."
            )
        else:
            summary = f"Waste detected in {len(positives)} of {n} {'photo' if n == 1 else 'photos'}{main}."
    else:
        summary = "No visible waste was detected."
    return {
        "model": photos[0]["model"],
        "modelVersion": photos[0]["modelVersion"],
        "analysedAt": max(p["analysedAt"] for p in photos),
        "hasWaste": bool(positives),
        "severity": severity,
        "regions": regions,
        "confidence": max((p["confidence"] for p in positives), default=0),
        "types": types,
        "summary": summary,
        "recommendation": SEVERITY_RECOMMENDATION[severity] if severity else "",
        "photos": photos,
    }
