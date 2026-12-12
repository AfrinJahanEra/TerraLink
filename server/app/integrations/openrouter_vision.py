"""OpenRouter free-tier vision fallback for phone-photo waste detection.

Called only when the local RF-DETR Nano detector finds no waste, so real waste photos that RF-DETR misses
(wide shots, murky water, sewage/oil, occluded heaps) get a second check without adding latency or API
cost to the photos RF-DETR already catches.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

import httpx
from PIL import Image
from pydantic import BaseModel, Field, ValidationError

from app.core.config import Settings
from app.ml.waste_detector import LABELS, SEVERITY_RECOMMENDATION

log = logging.getLogger("terralink.openrouter_vision")

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_IMAGE_EDGE = 1024
JPEG_QUALITY = 80
MODEL_LABEL_PREFIX = "TerraLink waste detector + OpenRouter Vision"

SYSTEM_PROMPT = (
    "You are a strict environmental waste verification classifier for TerraLink, a wetland and waterway "
    "monitoring platform. A fast local object detector found no waste in this photo; you are the second-stage "
    "check to prevent missed waste reports without triggering false alarms.\n\n"
    "Count ONLY visible human-made waste or pollution: plastic bottles/bags/wrappers, styrofoam, metal cans, "
    "glass, paper/cardboard litter, dumped household/construction/industrial garbage heaps, sewage discharge, "
    "or oil/chemical slicks on water or banks.\n"
    "Do NOT count natural scenes or normal objects as waste: clean water, muddy water, water hyacinth, algae, "
    "fallen leaves, driftwood, rocks, soil, shadows, reflections, boats, docks, buildings, or indoor/meme/"
    "screenshot images.\n\n"
    "Return ONLY a valid JSON object matching this exact schema (no markdown, no extra text):\n"
    "{\n"
    '  "has_waste": boolean,\n'
    '  "confidence": number between 0.0 and 1.0,\n'
    '  "severity": "low" | "medium" | "high" | null,\n'
    '  "coverage_percent": integer between 0 and 100,\n'
    '  "waste_types": array of values from ["plastic", "metal_glass", "paper", "other_waste"],\n'
    '  "reason": short single sentence describing the visible waste or why the scene is clean\n'
    "}"
)

USER_PROMPT = (
    "Inspect this photo carefully. Is there visible human-made solid waste or water pollution? "
    "Respond strictly with the JSON object."
)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class VisionWasteVerdict(BaseModel):
    has_waste: bool
    confidence: float = Field(ge=0.0, le=1.0)
    severity: Literal["low", "medium", "high"] | None = None
    coverage_percent: int = Field(default=0, ge=0, le=100)
    waste_types: list[Literal["plastic", "metal_glass", "paper", "other_waste"]] = Field(default_factory=list)
    reason: str = ""


class WasteVisionVerifier(Protocol):
    async def verify(self, image: Image.Image) -> dict[str, Any] | None: ...
    async def close(self) -> None: ...


def encode_image_data_url(image: Image.Image) -> str:
    """Downscale to a sensible edge and return a base64 JPEG data URL for OpenRouter vision models."""
    picture = image.convert("RGB")
    picture.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE), Image.LANCZOS)
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=JPEG_QUALITY)
    encoded = base64.b64encode(out.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text"]
        return "\n".join(parts).strip()
    return ""


def parse_verdict(raw_content: Any) -> VisionWasteVerdict:
    """Extract and validate a JSON verdict even if a free model wraps it in markdown fences."""
    text = _extract_text(raw_content)
    if not text:
        raise ValueError("Empty vision response content.")
    cleaned = _FENCE_RE.sub("", text).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        data = json.loads(cleaned[start : end + 1])
    return VisionWasteVerdict.model_validate(data)


def _severity_from_coverage(coverage: int) -> str:
    if coverage >= 25:
        return "high"
    if coverage >= 10:
        return "medium"
    return "low"


def verdict_to_result(
    verdict: VisionWasteVerdict,
    *,
    served_model: str,
    min_confidence: float,
) -> dict[str, Any] | None:
    """Convert a confident positive VLM verdict into TerraLink's camelCase waste analysis shape."""
    if not verdict.has_waste or verdict.confidence < min_confidence:
        return None

    coverage = max(1, min(100, verdict.coverage_percent or 5))
    severity = verdict.severity or _severity_from_coverage(coverage)
    types = list(dict.fromkeys(LABELS[k] for k in verdict.waste_types if k in LABELS))
    if not types:
        types = [LABELS["other_waste"]]

    summary = verdict.reason.strip()
    if not summary:
        summary = f"Waste verified by AI vision covering about {coverage}% of the photo. Main type: {types[0].lower()}."

    stamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    return {
        "model": f"{MODEL_LABEL_PREFIX} ({served_model})",
        "modelVersion": f"openrouter:{served_model}",
        "analysedAt": stamp,
        "hasWaste": True,
        "confidence": round(float(verdict.confidence), 2),
        "detections": [],
        "coverage": coverage,
        "severity": severity,
        "types": types,
        "summary": summary,
        "recommendation": SEVERITY_RECOMMENDATION[severity],
    }


class OpenRouterWasteVerifier:
    """Calls OpenRouter's free-tier vision models with automatic model fallback and fail-safe degradation."""

    def __init__(
        self,
        *,
        api_key: str,
        models: list[str],
        min_confidence: float = 0.75,
        timeout_seconds: float = 8.0,
        app_url: str = "http://localhost:5173",
        client: httpx.AsyncClient | None = None,
    ):
        self.api_key = api_key
        self.models = list(models)
        self.min_confidence = min_confidence
        self.timeout_seconds = timeout_seconds
        self.app_url = app_url
        self._owns_client = client is None
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> OpenRouterWasteVerifier | None:
        key = (settings.openrouter_api_key or "").strip()
        models = settings.openrouter_waste_model_chain
        if not key or not models:
            return None
        return cls(
            api_key=key,
            models=models,
            min_confidence=settings.openrouter_waste_min_confidence,
            timeout_seconds=settings.openrouter_waste_timeout_seconds,
            app_url=settings.app_url,
        )

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout_seconds)
        return self._client

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    def build_payload(self, data_url: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.models[0],
            "temperature": 0.0,
            "max_tokens": 300,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": USER_PROMPT},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
        }
        if len(self.models) > 1:
            payload["models"] = self.models
        return payload

    async def verify(self, image: Image.Image) -> dict[str, Any] | None:
        """Return a positive TerraLink analysis dict when waste is confirmed, or None otherwise."""
        data_url = encode_image_data_url(image)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.app_url,
            "X-Title": "TerraLink",
        }
        try:
            response = await self._get_client().post(
                OPENROUTER_CHAT_URL,
                headers=headers,
                json=self.build_payload(data_url),
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            body = response.json()
            choices = body.get("choices") or []
            if not choices:
                log.warning("OpenRouter vision returned no choices")
                return None
            content = choices[0].get("message", {}).get("content")
            verdict = parse_verdict(content)
            served_model = str(body.get("model") or self.models[0])
            return verdict_to_result(verdict, served_model=served_model, min_confidence=self.min_confidence)
        except (httpx.HTTPError, ValueError, ValidationError, KeyError, TypeError) as exc:
            log.warning("OpenRouter vision fallback skipped (%s): %s", type(exc).__name__, exc)
            return None
