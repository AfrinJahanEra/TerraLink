"""Structured JSON logging with automatic PII and secret redaction (BACKEND_PLAN.md §8)."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?880|0)1[3-9]\d{8}(?!\w)")
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")
SECRET_KV_RE = re.compile(
    r"(?i)\b(password|passwd|secret|api_key|apikey|service_role_key|token)\s*[:=]\s*([^\s,;\"']+)"
)


def redact_pii(text: str) -> str:
    """Scrub emails, phone numbers, JWTs, Bearer tokens and secret key=value pairs from log text."""
    out = BEARER_RE.sub("Bearer [REDACTED]", text)
    out = JWT_RE.sub("[REDACTED_JWT]", out)
    out = SECRET_KV_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", out)
    out = EMAIL_RE.sub("[REDACTED_EMAIL]", out)
    out = PHONE_RE.sub("[REDACTED_PHONE]", out)
    return out


class JsonFormatter(logging.Formatter):
    """Single-line JSON log formatter with automatic PII/secret redaction."""

    EXTRA_KEYS = ("request_id", "method", "path", "status", "duration_ms", "client_ip")

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_pii(record.getMessage()),
        }
        for key in self.EXTRA_KEYS:
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val
        if record.exc_info:
            payload["exception"] = redact_pii(self.formatException(record.exc_info))
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_logging(*, json_logs: bool = True, level: int = logging.INFO) -> None:
    """Configure the `terralink` logger hierarchy with structured JSON output."""
    logger = logging.getLogger("terralink")
    logger.setLevel(level)
    handler = logging.StreamHandler()
    if json_logs:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.propagate = False
