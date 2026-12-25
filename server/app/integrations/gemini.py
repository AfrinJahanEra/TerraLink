"""Gemini text-to-SQL adapter using `google-genai` structured JSON output (BACKEND_PLAN.md §4d).

Privacy contract:
- Never receives database rows or unredacted personal names/emails/phones.
- Receives only: the role's allowed `assistant.*` view schema, the redacted question, prior redacted
  user questions + their SQL (never prior results), and on a single repair attempt, the error category only.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.integrations.gemini_keys import GeminiKeys
from app.services.assistant_guard import schema_prompt_for_role

log = logging.getLogger("terralink.gemini")


class AssistantPlan(BaseModel):
    sql: str = Field(default="", description="A single PostgreSQL SELECT over assistant.* views, or empty if refused.")
    title: str = Field(default="Answer", description="Short heading in the user's language.")
    answer: str = Field(
        default="",
        description="Summary sentence in the user's language using {row_count} or {first.<col>} placeholders only.",
    )
    empty_answer: str = Field(
        default="No matching records were found.",
        description="Sentence in the user's language when the query returns zero rows.",
    )
    display: Literal["number", "list", "table"] = Field(
        default="table", description="How to show the rows: number (one value), list (one column) or table."
    )
    columns: list[str] = Field(
        default_factory=list,
        description="Human-readable column headers matching the SELECT list.",
    )
    doc_query: str = Field(
        default="",
        description=(
            "A short search phrase, in the question's own language, when the question asks what a law, rule, official "
            "guide or report says, or wants background about wetlands. Empty when the question is only about "
            "TerraLink's own records."
        ),
    )
    refusal: str = Field(
        default="",
        description="Non-empty explanation if the question asks for data outside this role or outside TerraLink.",
    )


class AssistantPlanner(Protocol):
    def plan(
        self,
        *,
        role: str,
        redacted_question: str,
        param_names: list[str],
        history: list[dict[str, str]],
        repair_error_type: str | None = None,
        previous_sql: str | None = None,
    ) -> AssistantPlan: ...


def build_system_prompt(role: str) -> str:
    views = schema_prompt_for_role(role)
    return (
        "You are TerraLink's database query planner for a signed-in user.\n"
        f"Caller role: {role}.\n"
        "You may ONLY write a single read-only PostgreSQL SELECT over these views (all in schema `assistant`):\n"
        f"{views}\n\n"
        "Rules:\n"
        "1. Answer in the same language as the user (English, Bangla, or Banglish).\n"
        "2. If the question asks for data not in the views above (for example budgets for a coordinator, "
        "account events for a manager, or tasks for an admin), set `sql` to empty string and explain in `refusal`.\n"
        "3. Use placeholders like :person_1, :email_1, :phone_1 directly inside ILIKE or = comparisons when present.\n"
        "4. Never invent numbers. Use `{row_count}` and `{first.<column_name>}` in `answer`.\n"
        "5. Always include LIMIT 200 or smaller. Only use standard SQL aggregate/string/date functions.\n"
        "6. DOCUMENTS. TerraLink also keeps a library of public documents (laws, official guides, open reports), which "
        "the server searches for you. If the question asks what a law, rule, guide, policy or report says, or asks "
        "for background knowledge about wetlands, set `doc_query` to a short search phrase in the question's own "
        "language and leave `sql` empty. If it needs both TerraLink records and the documents, fill both. Never put "
        "TerraLink data or names in `doc_query`. Do not refuse a documents question: `refusal` is only for TerraLink "
        "data this role cannot see.\n"
    )


def build_user_prompt(
    *,
    redacted_question: str,
    param_names: list[str],
    history: list[dict[str, str]],
    repair_error_type: str | None = None,
    previous_sql: str | None = None,
) -> str:
    parts: list[str] = []
    if history:
        parts.append("Earlier turns (questions and SQL only, no results):")
        for turn in history[-5:]:
            q = turn.get("question", "")
            s = turn.get("sql", "")
            parts.append(f"- Q: {q}" + (f" | SQL: {s}" if s else ""))
    parts.append(f"Question: {redacted_question}")
    if param_names:
        parts.append(f"Available query parameters: {', '.join(param_names)}")
    if repair_error_type:
        parts.append(
            f"Your previous SQL failed validation/execution with error category '{repair_error_type}'. "
            f"Previous SQL: {previous_sql or ''}. Return a corrected single SELECT over the allowed views."
        )
    return "\n".join(parts)


class GeminiAssistantClient:
    """Calls Gemini via `google-genai` with structured JSON output (`AssistantPlan`), trying each key in turn."""

    def __init__(
        self,
        *,
        api_key: str | Sequence[str],
        model: str = "gemini-3.5-flash-lite",
        client: Any = None,
        make_client: Callable[[str], Any] | None = None,
    ):
        self.model = model
        self._keys = GeminiKeys(api_key, model=model, client=client, make_client=make_client)

    @classmethod
    def from_settings(cls, settings: Settings) -> GeminiAssistantClient | None:
        keys = settings.gemini_api_key_chain
        return cls(api_key=keys, model=settings.gemini_model) if keys else None

    def plan(
        self,
        *,
        role: str,
        redacted_question: str,
        param_names: list[str],
        history: list[dict[str, str]],
        repair_error_type: str | None = None,
        previous_sql: str | None = None,
    ) -> AssistantPlan:
        from google.genai import types

        prompt = build_user_prompt(
            redacted_question=redacted_question,
            param_names=param_names,
            history=history,
            repair_error_type=repair_error_type,
            previous_sql=previous_sql,
        )
        config = types.GenerateContentConfig(
            system_instruction=build_system_prompt(role),
            response_mime_type="application/json",
            response_schema=AssistantPlan,
            temperature=0.0,
        )
        response = self._keys.call(
            lambda client: client.models.generate_content(model=self.model, contents=prompt, config=config)
        )
        if getattr(response, "parsed", None) is not None and isinstance(response.parsed, AssistantPlan):
            return response.parsed
        return AssistantPlan.model_validate_json(response.text)


class MessageWriter(Protocol):
    def write(self, *, system: str, prompt: str) -> str: ...


class GeminiMessageWriter:
    """Writes one short plain-text message (such as a WhatsApp reply to a resident) from facts given in the prompt.

    Same privacy contract as the assistant: callers pass report facts only, never names, phone numbers or emails.
    """

    def __init__(
        self,
        *,
        api_key: str | Sequence[str],
        model: str = "gemini-3.5-flash-lite",
        client: Any = None,
        make_client: Callable[[str], Any] | None = None,
    ):
        self.model = model
        self._keys = GeminiKeys(api_key, model=model, client=client, make_client=make_client)

    @classmethod
    def from_settings(cls, settings: Settings) -> GeminiMessageWriter | None:
        keys = settings.gemini_api_key_chain
        return cls(api_key=keys, model=settings.gemini_model) if keys else None

    def write(self, *, system: str, prompt: str) -> str:
        from google.genai import types

        config = types.GenerateContentConfig(system_instruction=system, temperature=0.4, max_output_tokens=400)
        response = self._keys.call(
            lambda client: client.models.generate_content(model=self.model, contents=prompt, config=config)
        )
        return (response.text or "").strip()
