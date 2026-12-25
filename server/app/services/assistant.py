"""AI Assistant orchestration: PII redaction, Gemini planning, SQL guard, isolated DB execution & formatting (§4d)."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import asyncpg

from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.integrations.gemini import AssistantPlan, AssistantPlanner, GeminiAssistantClient
from app.integrations.ollama import OllamaAssistantClient
from app.repositories.assistant import AssistantRepository, execute_as_assistant
from app.schemas.assistant import AskIn, AskOut, ConversationOut, TableData
from app.schemas.documents import DocumentAnswer
from app.schemas.team import Member
from app.services.assistant_format import build_formatted_answer
from app.services.assistant_guard import SqlGuardError, validate_and_rewrite_sql
from app.services.assistant_privacy import redact_question
from app.services.documents import DocumentsService

log = logging.getLogger("terralink.assistant")

RATE_LIMIT_MAX = 20
RATE_LIMIT_WINDOW_SECONDS = 60.0

QueryExecutor = Callable[[Member, str, dict[str, str]], Awaitable[list[dict[str, Any]]]]


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"


class _MemberRateLimiter:
    """In-memory per-member sliding-window rate limiter to protect the shared free Gemini quota."""

    def __init__(self, max_requests: int = RATE_LIMIT_MAX, window_seconds: float = RATE_LIMIT_WINDOW_SECONDS):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[UUID, deque[float]] = {}

    def check(self, member_id: UUID, now: float | None = None) -> None:
        ts = time.monotonic() if now is None else now
        bucket = self._buckets.setdefault(member_id, deque())
        cutoff = ts - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            raise RateLimited("Too many questions in a minute. Wait a moment and try again.")
        bucket.append(ts)


_DEFAULT_LIMITER = _MemberRateLimiter()

ACCESS_BY_ROLE = {
    "admin": "members",
    "manager": "confidential",
    "coordinator": "personal",
}


class AssistantService:
    def __init__(
        self,
        pool: asyncpg.Pool,
        settings: Settings,
        *,
        planner: AssistantPlanner | None = None,
        local_planner: AssistantPlanner | None = None,
        executor: QueryExecutor | None = None,
        rate_limiter: _MemberRateLimiter | None = None,
        documents: DocumentsService | None = None,
    ):
        self.pool = pool
        self.documents = documents
        self.settings = settings
        # Gemini, with every key in turn. When it fails, the local model on Ollama (OLLAMA_URL), and when that fails
        # too, the rule-based helper in the browser.
        self.planner = planner if planner is not None else GeminiAssistantClient.from_settings(settings)
        self.local_planner = (
            local_planner if local_planner is not None else OllamaAssistantClient.from_settings(settings)
        )
        self._executor = executor
        self._limiter = rate_limiter or _DEFAULT_LIMITER

    async def _run_query(self, member: Member, sql: str, params: dict[str, str]) -> list[dict[str, Any]]:
        if self._executor is not None:
            return await self._executor(member, sql, params)
        return await execute_as_assistant(
            self.pool,
            owner_url=self.settings.database_url,
            assistant_password=self.settings.assistant_db_password,
            member=member,
            sql=sql,
            params=params,
        )

    def _fallback_response(self, reason: str) -> AskOut:
        return AskOut(
            title="Using local assistant",
            lines=[reason],
            display="refusal",
            access="public",
            fallback=True,
            processed_by_google=False,
        )

    async def get_conversation(self, member: Member, conversation_id: UUID) -> ConversationOut:
        conv = await AssistantRepository(self.pool).get_conversation(conversation_id, member.id)
        if conv is None:
            raise NotFound("No such conversation.")
        return conv

    async def ask(self, member: Member, data: AskIn) -> AskOut:
        self._limiter.check(member.id)

        no_planner = self.planner is None and self.local_planner is None
        if no_planner or (self._executor is None and not (self.settings.assistant_db_password or "").strip()):
            return self._fallback_response("The cloud assistant is not configured on this server.")

        repo = AssistantRepository(self.pool)
        conv_id = data.conversation_id
        if conv_id is not None:
            existing = await repo.get_conversation(conv_id, member.id)
            if existing is None:
                raise NotFound("No such conversation.")
            history = await repo.history_questions_and_sql(conv_id)
        else:
            conv_id = await repo.create_conversation(member.id, data.question.strip()[:80])
            history = []

        known_people = await repo.known_pii()
        redacted = redact_question(data.question.strip(), known_people)
        param_names = list(redacted.params.keys())

        # Also redact earlier history questions just in case a name was added later.
        safe_history = [
            {"question": redact_question(h["question"], known_people).text, "sql": h.get("sql", "")} for h in history
        ]

        planned = await self._plan_safely(
            role=member.app_role or "coordinator",
            redacted_question=redacted.text,
            param_names=param_names,
            history=safe_history,
        )
        if planned is None:
            return self._fallback_response("The AI service is temporarily unavailable.")
        plan, by_google = planned

        doc_query = plan.doc_query.strip() if self.documents is not None else ""
        if not plan.sql.strip() and doc_query:
            # A question for the documents alone. If the model also declined a records part, say so beside the answer.
            # The document search itself runs on Gemini, so Google processes the question whoever planned it.
            document = await self._answer_from_documents(redacted.text, doc_query)
            declined = plan.refusal.strip()
            await repo.add_message(conv_id, role="user", content=redacted.text)
            await repo.add_message(conv_id, role="assistant", content=document.text, sql=None, row_count=None)
            return AskOut(
                conversation_id=conv_id,
                title=plan.title or "From the documents",
                lines=[declined] if declined else [],
                access="denied" if declined else "public",
                display="document",
                document=document,
                processed_by_google=True,
            )
        if plan.refusal.strip() or not plan.sql.strip():
            refusal_text = plan.refusal.strip() or "I cannot answer that from your TerraLink access."
            await repo.add_message(conv_id, role="user", content=redacted.text)
            await repo.add_message(conv_id, role="assistant", content=refusal_text, sql=None, row_count=0)
            return AskOut(
                conversation_id=conv_id,
                title=plan.title or "Not available",
                lines=[refusal_text],
                access="denied",
                display="refusal",
                row_count=0,
                processed_by_google=by_google,
            )

        rows, executed_sql, repaired_by_google = await self._execute_with_single_repair(
            member=member,
            plan=plan,
            redacted_question=redacted.text,
            params=redacted.params,
            history=safe_history,
        )
        by_google = by_google or repaired_by_google
        if rows is None or executed_sql is None:
            return self._fallback_response("Could not build a valid query for that question.")

        document = await self._answer_from_documents(redacted.text, doc_query) if doc_query else None
        formatted = build_formatted_answer(
            title=plan.title or "Answer",
            answer_template=plan.answer,
            empty_answer=plan.empty_answer,
            display=plan.display,
            columns=plan.columns,
            rows=rows,
        )
        await repo.add_message(conv_id, role="user", content=redacted.text)
        await repo.add_message(
            conv_id,
            role="assistant",
            content=formatted["lines"][0] if formatted["lines"] else formatted["title"],
            sql=executed_sql,
            row_count=len(rows),
        )
        return AskOut(
            conversation_id=conv_id,
            title=formatted["title"],
            lines=formatted["lines"],
            bullets=formatted["bullets"],
            table=TableData(**formatted["table"]) if formatted["table"] else None,
            sources=formatted["sources"],
            access=ACCESS_BY_ROLE.get(member.app_role or "", "public"),
            display=formatted["display"],
            row_count=len(rows),
            processed_by_google=by_google or document is not None,
            document=document,
        )

    async def _answer_from_documents(self, question: str, search_text: str) -> DocumentAnswer:
        """What the public documents say. Only the redacted question and passages of public documents leave the server:
        no row of the database ever goes into this call, and none steers it. A failure never loses the records answer."""
        assert self.documents is not None
        try:
            return await self.documents.answer(question, search_text)
        except Exception as exc:
            log.warning("Document answer failed (%s): %s", type(exc).__name__, exc)
            return DocumentAnswer(text="The document search is temporarily unavailable.", found=False)

    async def _plan_safely(
        self,
        *,
        role: str,
        redacted_question: str,
        param_names: list[str],
        history: list[dict[str, str]],
        repair_error_type: str | None = None,
        previous_sql: str | None = None,
    ) -> tuple[AssistantPlan, bool] | None:
        """The plan and whether Gemini (Google) made it. Gemini first; when it fails, the local model. None: neither."""
        for planner, by_google, name in ((self.planner, True, "Gemini"), (self.local_planner, False, "Local model")):
            if planner is None:
                continue
            try:
                plan = await asyncio.to_thread(
                    planner.plan,
                    role=role,
                    redacted_question=redacted_question,
                    param_names=param_names,
                    history=history,
                    repair_error_type=repair_error_type,
                    previous_sql=previous_sql,
                )
            except Exception as exc:
                log.warning("%s assistant call failed (%s): %s", name, type(exc).__name__, exc)
                continue
            if not by_google:
                log.info("The local model (%s) answered the assistant question", self.settings.ollama_model)
            return plan, by_google
        return None

    async def _execute_with_single_repair(
        self,
        *,
        member: Member,
        plan: AssistantPlan,
        redacted_question: str,
        params: dict[str, str],
        history: list[dict[str, str]],
    ) -> tuple[list[dict[str, Any]] | None, str | None, bool]:
        """The rows and the SQL that ran (None, None when no attempt worked), and whether Gemini wrote the repair."""
        role = member.app_role or "coordinator"
        current_sql = plan.sql
        repaired_by_google = False

        for attempt in range(2):
            try:
                safe_sql = validate_and_rewrite_sql(current_sql, role)
                rows = await self._run_query(member, safe_sql, params)
                return rows, safe_sql, repaired_by_google
            except SqlGuardError as exc:
                error_category = exc.category
                log.warning("Assistant SQL guard rejected attempt %s (%s)", attempt + 1, error_category)
            except Exception as exc:
                # Never send raw Postgres messages to Gemini: they can quote stored values (§4d).
                error_category = type(exc).__name__
                log.warning("Assistant SQL execution failed on attempt %s (%s): %s", attempt + 1, error_category, exc)

            if attempt == 1:
                return None, None, repaired_by_google

            planned = await self._plan_safely(
                role=role,
                redacted_question=redacted_question,
                param_names=list(params.keys()),
                history=history,
                repair_error_type=error_category,
                previous_sql=current_sql,
            )
            if planned is None:
                return None, None, repaired_by_google
            repaired, repaired_by_google = planned
            if not repaired.sql.strip() or repaired.refusal.strip():
                return None, None, repaired_by_google
            current_sql = repaired.sql

        return None, None, repaired_by_google
