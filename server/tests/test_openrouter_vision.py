"""Unit tests for the OpenRouter free-tier vision fallback and the hybrid MediaService scan cascade."""

from __future__ import annotations

import base64
import io
import json
from contextlib import asynccontextmanager

import httpx
import pytest
from PIL import Image

from app.core.config import Settings
from app.integrations.openrouter_vision import (
    MAX_IMAGE_EDGE,
    OpenRouterWasteVerifier,
    encode_image_data_url,
    parse_verdict,
)
from app.integrations.storage import DiskStorage
from app.ml.waste_detector import Scan, annotate, describe
from app.services.media import MediaService


def _jpeg_bytes(colour: str = "blue", size: tuple[int, int] = (160, 120)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "JPEG")
    return out.getvalue()


def test_from_settings_is_disabled_without_api_key():
    disabled = Settings(_env_file=None, openrouter_api_key="")
    assert OpenRouterWasteVerifier.from_settings(disabled) is None

    enabled = Settings(_env_file=None, openrouter_api_key="or-key-123")
    verifier = OpenRouterWasteVerifier.from_settings(enabled)
    assert verifier is not None
    assert verifier.models == [
        "nvidia/nemotron-3.5-super-vl:free",
        "google/gemma-4-31b-it:free",
        "openrouter/free",
    ]


def test_encode_image_data_url_downscales_large_images():
    large = Image.new("RGB", (2400, 1200), "green")
    url = encode_image_data_url(large)
    assert url.startswith("data:image/jpeg;base64,")
    raw = base64.b64decode(url.split(",", 1)[1])
    decoded = Image.open(io.BytesIO(raw))
    assert decoded.format == "JPEG"
    assert max(decoded.size) == MAX_IMAGE_EDGE


def test_parse_verdict_accepts_fenced_and_multipart_responses():
    payload = {
        "has_waste": True,
        "confidence": 0.88,
        "severity": "medium",
        "coverage_percent": 15,
        "waste_types": ["plastic", "other_waste"],
        "reason": "Plastic bottles and bags are scattered along the muddy shoreline.",
    }
    fenced = f"```json\n{json.dumps(payload)}\n```"
    assert parse_verdict(fenced).has_waste is True

    parts = [{"type": "text", "text": f"Here is the result:\n{json.dumps(payload)}"}]
    parsed = parse_verdict(parts)
    assert parsed.confidence == 0.88 and parsed.waste_types == ["plastic", "other_waste"]


async def test_verify_sends_model_fallback_chain_and_maps_positive_verdict():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "google/gemma-4-31b-it:free",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "has_waste": True,
                                    "confidence": 0.86,
                                    "severity": "high",
                                    "coverage_percent": 30,
                                    "waste_types": ["plastic", "paper"],
                                    "reason": "Dense plastic bottles and wrappers cover the canal bank.",
                                }
                            )
                        }
                    }
                ],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = OpenRouterWasteVerifier(
        api_key="test-key",
        models=["nvidia/nemotron-3.5-super-vl:free", "google/gemma-4-31b-it:free", "openrouter/free"],
        min_confidence=0.75,
        client=client,
    )
    result = await verifier.verify(Image.new("RGB", (320, 240), "blue"))
    await client.aclose()

    assert captured["headers"]["authorization"] == "Bearer test-key"
    assert captured["headers"]["x-title"] == "TerraLink"
    assert captured["body"]["model"] == "nvidia/nemotron-3.5-super-vl:free"
    assert captured["body"]["models"] == [
        "nvidia/nemotron-3.5-super-vl:free",
        "google/gemma-4-31b-it:free",
        "openrouter/free",
    ]
    assert captured["body"]["response_format"] == {"type": "json_object"}

    assert result is not None
    assert result["hasWaste"] is True
    assert result["detections"] == []
    assert result["confidence"] == 0.86
    assert result["severity"] == "high"
    assert result["coverage"] == 30
    assert result["types"] == ["Plastic and packaging", "Paper and cardboard"]
    assert result["modelVersion"] == "openrouter:google/gemma-4-31b-it:free"
    assert result["summary"] == "Dense plastic bottles and wrappers cover the canal bank."
    assert result["recommendation"].startswith("Create a cleanup task")


@pytest.mark.parametrize(
    "payload",
    [
        {
            "has_waste": False,
            "confidence": 0.95,
            "severity": None,
            "coverage_percent": 0,
            "waste_types": [],
            "reason": "Clean pond.",
        },
        {
            "has_waste": True,
            "confidence": 0.62,
            "severity": "low",
            "coverage_percent": 5,
            "waste_types": ["plastic"],
            "reason": "Uncertain floating debris.",
        },
    ],
)
async def test_verify_ignores_clean_or_low_confidence_verdicts(payload):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = OpenRouterWasteVerifier(
        api_key="test-key",
        models=["nvidia/nemotron-3.5-super-vl:free"],
        min_confidence=0.75,
        client=client,
    )
    assert await verifier.verify(Image.new("RGB", (120, 120), "green")) is None
    await client.aclose()


async def test_verify_defaults_empty_types_and_missing_severity():
    payload = {
        "has_waste": True,
        "confidence": 0.81,
        "severity": None,
        "coverage_percent": 14,
        "waste_types": [],
        "reason": "",
    }
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})
        )
    )
    verifier = OpenRouterWasteVerifier(api_key="k", models=["openrouter/free"], min_confidence=0.75, client=client)
    result = await verifier.verify(Image.new("RGB", (120, 120), "brown"))
    await client.aclose()

    assert result is not None
    assert result["types"] == ["Mixed solid waste"]
    assert result["severity"] == "medium"
    assert result["coverage"] == 14
    assert "mixed solid waste" in result["summary"].lower()


@pytest.mark.parametrize(
    "response_or_exc",
    [
        httpx.Response(429, json={"error": "rate_limited"}),
        httpx.Response(503, text="upstream down"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "not json at all"}}]}),
        httpx.ReadTimeout("timed out"),
    ],
)
async def test_verify_fails_safely_on_http_or_parse_errors(response_or_exc):
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(response_or_exc, Exception):
            raise response_or_exc
        return response_or_exc

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = OpenRouterWasteVerifier(api_key="k", models=["openrouter/free"], client=client)
    assert await verifier.verify(Image.new("RGB", (100, 100), "blue")) is None
    await client.aclose()


# --- MediaService hybrid cascade tests (no Postgres required) -----------------------------------------------------------


class _FakeConn:
    def __init__(self):
        self.executed: list[tuple[str, tuple]] = []

    @asynccontextmanager
    async def transaction(self):
        yield

    async def execute(self, sql: str, *args):
        self.executed.append((sql, args))


class _FakePool:
    def __init__(self):
        self.conn = _FakeConn()

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


class _StubDetector:
    def __init__(self, has_waste: bool):
        self.has_waste = has_waste

    def detect(self, image: Image.Image) -> Scan:
        if not self.has_waste:
            return Scan(result=describe([], 0.08, model_version="rfdetr123"), annotated_jpeg=None)
        box = {"label": "Plastic and packaging", "confidence": 0.82, "box": {"x": 0.1, "y": 0.1, "w": 0.3, "h": 0.3}}
        return Scan(
            result=describe([{**box, "klass": "plastic"}], 0.82, model_version="rfdetr123"),
            annotated_jpeg=annotate(image, [box]),
        )


class _SpyVerifier:
    def __init__(self, result: dict | None):
        self.result = result
        self.calls = 0

    async def verify(self, image: Image.Image) -> dict | None:
        self.calls += 1
        return self.result

    async def close(self) -> None:
        return None


async def test_cascade_skips_openrouter_when_rfdetr_already_detects_waste(tmp_path):
    verifier = _SpyVerifier(result={"hasWaste": True})
    service = MediaService(_FakePool(), DiskStorage(tmp_path), _StubDetector(has_waste=True), verifier)

    out = await service.scan_report_photo(_jpeg_bytes("red"))

    assert verifier.calls == 0
    assert out.analysis["hasWaste"] is True
    assert len(out.analysis["detections"]) == 1
    assert out.annotated_media_id is not None


async def test_cascade_overrides_rfdetr_miss_when_openrouter_confirms_waste(tmp_path):
    verified_result = {
        "model": "TerraLink waste detector + OpenRouter Vision (nvidia/nemotron-3.5-super-vl:free)",
        "modelVersion": "openrouter:nvidia/nemotron-3.5-super-vl:free",
        "analysedAt": "2026-12-12T10:00:00Z",
        "hasWaste": True,
        "confidence": 0.89,
        "detections": [],
        "coverage": 18,
        "severity": "medium",
        "types": ["Plastic and packaging"],
        "summary": "Plastic waste is visible along the shoreline.",
        "recommendation": "Verify on site and plan a cleanup in the next field round.",
    }
    verifier = _SpyVerifier(result=verified_result)
    service = MediaService(_FakePool(), DiskStorage(tmp_path), _StubDetector(has_waste=False), verifier)

    out = await service.scan_report_photo(_jpeg_bytes("blue"))

    assert verifier.calls == 1
    assert out.analysis["hasWaste"] is True
    assert out.analysis["detections"] == []
    assert out.analysis["severity"] == "medium"
    assert out.annotated_media_id is None


async def test_cascade_keeps_negative_when_openrouter_returns_none(tmp_path):
    verifier = _SpyVerifier(result=None)
    service = MediaService(_FakePool(), DiskStorage(tmp_path), _StubDetector(has_waste=False), verifier)

    out = await service.scan_report_photo(_jpeg_bytes("blue"))

    assert verifier.calls == 1
    assert out.analysis["hasWaste"] is False
    assert out.annotated_media_id is None
