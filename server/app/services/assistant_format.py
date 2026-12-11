"""Format database rows into the structured answer layout returned by /assistant/ask (BACKEND_PLAN.md §4d).

The model never sees database rows; it supplies a template (`title`, `answer`, `empty_answer`, `display`,
`columns`) and this module fills placeholders, formats BDT amounts and Asia/Dhaka dates, and collects
record IDs (`TL-001`, `RPT-004`, `EXP-002`, `MTG-001`, `CMP-001`) as source chips.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.core.clock import DHAKA
from app.services.inbox import bdt, short_date

RECORD_ID_RE = re.compile(r"\b(?:TL|RPT|EXP|MTG|CMP)-\d{3,}\b")
PLACEHOLDER_RE = re.compile(r"\{(row_count|first\.[a-zA-Z0-9_]+)\}")
MONEY_COLUMNS = frozenset(
    {
        "planned",
        "actual",
        "remaining",
        "estimated_cost",
        "budget",
        "actual_cost",
        "remaining_budget",
        "amount",
        "topup_amount",
    }
)


def format_value(key: str, value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return short_date(value.astimezone(DHAKA).date())
    if isinstance(value, date):
        return short_date(value)
    if isinstance(value, (int, float, Decimal)):
        k = key.lower()
        if k in MONEY_COLUMNS or any(tok in k for tok in ("budget", "cost", "amount", "spent", "bdt")):
            return bdt(float(value))
        if isinstance(value, float) or isinstance(value, Decimal):
            num = float(value)
            return f"{int(num):,}" if num.is_integer() else f"{num:,.2f}"
        return f"{value:,}"
    return str(value)


def fill_template(template: str, rows: list[dict[str, Any]]) -> str:
    first = rows[0] if rows else {}

    def _replace(match: re.Match) -> str:
        token = match.group(1)
        if token == "row_count":
            return str(len(rows))
        col = token.split(".", 1)[1]
        if col in first:
            return format_value(col, first[col])
        return "—"

    return PLACEHOLDER_RE.sub(_replace, template)


def extract_sources(rows: list[dict[str, Any]], *, limit: int = 12) -> list[str]:
    seen: list[str] = []
    seen_set: set[str] = set()
    for row in rows:
        for val in row.values():
            if val is None:
                continue
            for found in RECORD_ID_RE.findall(str(val)):
                if found not in seen_set:
                    seen_set.add(found)
                    seen.append(found)
                    if len(seen) >= limit:
                        return seen
    return seen


def build_formatted_answer(
    *,
    title: str,
    answer_template: str,
    empty_answer: str,
    display: str,
    columns: list[str],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble the final AskOut-compatible answer payload from query rows."""
    sources = extract_sources(rows)
    if not rows:
        return {
            "title": title,
            "lines": [empty_answer or "No matching records were found."],
            "bullets": [],
            "table": None,
            "sources": [],
            "display": display,
        }

    lead = fill_template(answer_template, rows) if answer_template else f"Found {len(rows)} record(s)."
    lines = [lead]
    bullets: list[str] = []
    table: dict[str, Any] | None = None

    keys = list(rows[0].keys())
    col_labels = columns if len(columns) == len(keys) else [k.replace("_", " ").capitalize() for k in keys]

    if display == "table":
        table = {
            "columns": col_labels,
            "rows": [[format_value(k, r.get(k)) for k in keys] for r in rows],
        }
    elif display == "list":
        for r in rows[:20]:
            parts = [f"{format_value(k, r.get(k))}" for k in keys if r.get(k) is not None]
            bullets.append(" · ".join(parts))

    return {
        "title": title,
        "lines": lines,
        "bullets": bullets,
        "table": table,
        "sources": sources,
        "display": display,
    }
