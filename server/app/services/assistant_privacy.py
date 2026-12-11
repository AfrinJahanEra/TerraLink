"""PII redaction before sending questions to Gemini (BACKEND_PLAN.md §4d).

Replaces known team members' and reporters' names, emails and phone numbers — plus any free-form
email or phone number patterns — with typed SQL parameter placeholders (`:person_1`, `:email_1`,
`:phone_1`). The server binds the real values as Postgres parameters when executing the query, so
personal details never leave the server.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Matches Bangladesh mobile numbers (+8801..., 8801..., 01...) and general 9–15 digit phone numbers.
PHONE_RE = re.compile(r"(?<!\w)(?:\+?880|0)1[3-9]\d{8}(?!\w)|(?<!\w)\+?\d[\d\s-]{8,14}\d(?!\w)")


@dataclass(frozen=True)
class RedactedQuestion:
    text: str
    params: dict[str, str]


def redact_question(question: str, known_people: list[dict[str, str | None]] | None = None) -> RedactedQuestion:
    """Replace names, emails and phone numbers in `question` with `:person_N` / `:email_N` / `:phone_N`."""
    text = question
    params: dict[str, str] = {}
    counters = {"person": 0, "email": 0, "phone": 0}
    seen_values: dict[tuple[str, str], str] = {}

    def placeholder_for(kind: str, real_value: str) -> str:
        key = (kind, real_value.lower())
        if key in seen_values:
            return seen_values[key]
        counters[kind] += 1
        token = f":{kind}_{counters[kind]}"
        seen_values[key] = token
        params[token] = real_value
        return token

    # 1. Replace raw emails first so emails containing a person's name become :email_N, not partial :person_N.
    def _sub_email(match: re.Match) -> str:
        return placeholder_for("email", match.group(0))

    text = EMAIL_RE.sub(_sub_email, text)

    # 2. Replace phone numbers.
    def _sub_phone(match: re.Match) -> str:
        return placeholder_for("phone", match.group(0).strip())

    text = PHONE_RE.sub(_sub_phone, text)

    # 3. Replace known people's emails, phones, full names, and distinctive first/last name tokens (longest first).
    name_candidates: list[str] = []
    for person in known_people or []:
        for field, kind in (("email", "email"), ("contact", "phone")):
            val = (person.get(field) or "").strip()
            if val and len(val) >= 4:
                pattern = re.compile(re.escape(val), re.IGNORECASE)
                if pattern.search(text):
                    tok = placeholder_for(kind, val)
                    text = pattern.sub(tok, text)
        full_name = (person.get("name") or "").strip()
        if full_name:
            name_candidates.append(full_name)
            for part in full_name.split():
                if len(part) >= 3:
                    name_candidates.append(part)

    # Sort longest first so "Nusrat Jahan" matches before "Nusrat".
    for name in sorted(set(name_candidates), key=len, reverse=True):
        pattern = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.IGNORECASE)
        if pattern.search(text):
            tok = placeholder_for("person", name)
            text = pattern.sub(tok, text)

    return RedactedQuestion(text=text, params=params)
