"""A small model served by Ollama plans the assistant's query when every Gemini key has failed (ml/raw_model/README.md).

It keeps the Gemini planner's contract (app/integrations/gemini.py) and gets the same prompt: the role's view schema,
the redacted question, and earlier redacted questions with their SQL, never a database row. Nothing leaves the machine
Ollama runs on. Its plan goes through the same SQL guard and read-only login as Gemini's, so a weaker model can fail a
question but cannot see more than the role may. Ollama loads the model on the first request and unloads it after
KEEP_ALIVE without one.
"""

from __future__ import annotations

import json

import httpx

from app.core.config import Settings
from app.integrations.gemini import AssistantPlan, build_system_prompt, build_user_prompt

# How long Ollama keeps the model in memory after a question. Loading it again takes a few seconds.
KEEP_ALIVE = "10m"
CONNECT_TIMEOUT_SECONDS = 3.0  # Ollama not running: give up at once, so the browser's helper answers
MAX_REPLY_TOKENS = 512  # a plan is about 150; a model that rambles is cut off and its reply refused

EXAMPLE = {
    "sql": "SELECT count(*) AS reports FROM assistant.reports LIMIT 1",
    "title": "Reports",
    "answer": "There are {first.reports} reports.",
    "empty_answer": "No reports were found.",
    "display": "number",
    "columns": ["Reports"],
    "doc_query": "",
    "refusal": "",
}


def output_rules() -> str:
    """Gemini reads the field descriptions from the schema; a small model is told them in words, with an example."""
    lines = ["", "Reply with one JSON object and nothing else. Its fields:"]
    lines += [f"- {name}: {field.description}" for name, field in AssistantPlan.model_fields.items()]
    lines += [
        "In `answer`, {row_count} is how many rows came back, and {first.<column>} is one value of the first row only:",
        'for a list of tasks write "You have {row_count} tasks due this week.", never {first.id} as a count.',
        "Example of the shape (not of the answer):",
        json.dumps(EXAMPLE),
    ]
    return "\n".join(lines)


class OllamaAssistantClient:
    def __init__(
        self,
        *,
        url: str,
        model: str = "terralink-qwen",
        timeout: float = 180.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.url = url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._transport = transport

    @classmethod
    def from_settings(cls, settings: Settings) -> OllamaAssistantClient | None:
        url = (settings.ollama_url or "").strip()
        if not url:
            return None
        return cls(url=url, model=settings.ollama_model, timeout=settings.ollama_timeout_seconds)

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
        prompt = build_user_prompt(
            redacted_question=redacted_question,
            param_names=param_names,
            history=history,
            repair_error_type=repair_error_type,
            previous_sql=previous_sql,
        )
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": build_system_prompt(role) + output_rules()},
                {"role": "user", "content": prompt},
            ],
            # Plain JSON mode, checked by AssistantPlan below. Holding a 3B model to the full schema made it write an
            # endless title on a laptop processor (measured); in JSON mode it answers in 15 to 50 seconds.
            "format": "json",
            "stream": False,
            "keep_alive": KEEP_ALIVE,
            "options": {"temperature": 0, "num_predict": MAX_REPLY_TOKENS},
        }
        timeout = httpx.Timeout(self.timeout, connect=CONNECT_TIMEOUT_SECONDS)
        with httpx.Client(timeout=timeout, transport=self._transport) as http:
            response = http.post(f"{self.url}/api/chat", json=body)
        response.raise_for_status()
        plan = AssistantPlan.model_validate_json(response.json()["message"]["content"])
        if plan.doc_query.strip() and not plan.sql.strip():
            # A small model also "refuses" a documents question, which rule 6 of the prompt forbids (seen in testing).
            # Dropping that refusal shows nothing more: the document search only reads public documents.
            plan = plan.model_copy(update={"refusal": ""})
        return plan
