"""Database access for assistant conversations, PII lookup and isolated `terralink_assistant` query execution."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

import asyncpg

from app.schemas.assistant import ConversationOut, MessageOut
from app.schemas.team import Member

ASSISTANT_ROLE = "terralink_assistant"
SESSION_TTL_SECONDS = 30
NAMED_PARAM_RE = re.compile(r":((?:person|email|phone)_\d+)\b")


def assistant_dsn(owner_url: str, password: str) -> str:
    """Build a Postgres DSN using the same host/port/db as `owner_url` but logging in as `terralink_assistant`."""
    parts = urlsplit(owner_url)
    host = parts.hostname or "127.0.0.1"
    port = f":{parts.port}" if parts.port else ""
    netloc = f"{ASSISTANT_ROLE}:{password}@{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def bind_named_params(sql: str, params: dict[str, str]) -> tuple[str, list[str]]:
    """Replace `:person_1`, `:email_1`, `:phone_1` with `$1`, `$2`, ... and return ordered parameter values."""
    ordered: list[str] = []
    token_to_pos: dict[str, int] = {}

    def _replace(match: re.Match) -> str:
        token = f":{match.group(1)}"
        if token not in params:
            # Leave unknown placeholder alone so Postgres rejects it safely rather than interpolating.
            return match.group(0)
        if token not in token_to_pos:
            ordered.append(params[token])
            token_to_pos[token] = len(ordered)
        return f"${token_to_pos[token]}"

    bound_sql = NAMED_PARAM_RE.sub(_replace, sql)
    return bound_sql, ordered


class AssistantRepository:
    def __init__(self, db):
        self.db = db

    async def create_conversation(self, member_id: UUID, title: str | None = None) -> UUID:
        return await self.db.fetchval(
            "insert into assistant_conversations (member_id, title) values ($1, $2) returning id",
            member_id,
            title,
        )

    async def get_conversation(self, conversation_id: UUID, member_id: UUID) -> ConversationOut | None:
        conv = await self.db.fetchrow(
            "select id, title, created_at from assistant_conversations where id = $1 and member_id = $2",
            conversation_id,
            member_id,
        )
        if conv is None:
            return None
        rows = await self.db.fetch(
            """select id, role, content, sql, row_count, created_at
               from assistant_messages
               where conversation_id = $1
               order by id asc""",
            conversation_id,
        )
        return ConversationOut(
            id=conv["id"],
            title=conv["title"],
            created_at=conv["created_at"],
            messages=[
                MessageOut(
                    id=r["id"],
                    role=r["role"],
                    content=r["content"],
                    sql=r["sql"],
                    row_count=r["row_count"],
                    created_at=r["created_at"],
                )
                for r in rows
            ],
        )

    async def add_message(
        self,
        conversation_id: UUID,
        *,
        role: str,
        content: str,
        sql: str | None = None,
        row_count: int | None = None,
    ) -> int:
        return await self.db.fetchval(
            """insert into assistant_messages (conversation_id, role, content, sql, row_count)
               values ($1, $2, $3, $4, $5)
               returning id""",
            conversation_id,
            role,
            content,
            sql,
            row_count,
        )

    async def history_questions_and_sql(self, conversation_id: UUID, *, limit: int = 5) -> list[dict[str, str]]:
        """Returns earlier user questions and the SQL that ran — NEVER database result rows."""
        rows = await self.db.fetch(
            """select role, content, sql
               from assistant_messages
               where conversation_id = $1
               order by id asc""",
            conversation_id,
        )
        turns: list[dict[str, str]] = []
        pending_q: str | None = None
        for r in rows:
            if r["role"] == "user":
                pending_q = r["content"]
            elif r["role"] == "assistant" and pending_q is not None:
                turns.append({"question": pending_q, "sql": r["sql"] or ""})
                pending_q = None
        return turns[-limit:]

    async def known_pii(self) -> list[dict[str, str | None]]:
        """Team member and reporter names/emails/contacts for server-side PII redaction before Gemini."""
        members = await self.db.fetch("select name, email from team_members")
        reporters = await self.db.fetch(
            """select distinct reporter_name as name, reporter_email as email, reporter_contact as contact
               from community_reports
               where reporter_name is not null or reporter_email is not null or reporter_contact is not null"""
        )
        people: list[dict[str, str | None]] = [{"name": r["name"], "email": r["email"], "contact": None} for r in members]
        people.extend(
            {"name": r["name"], "email": r["email"], "contact": r["contact"]}
            for r in reporters
        )
        return people


async def execute_as_assistant(
    owner_pool: asyncpg.Pool,
    *,
    owner_url: str,
    assistant_password: str,
    member: Member,
    sql: str,
    params: dict[str, str],
) -> list[dict[str, Any]]:
    """Run a validated SELECT as `terralink_assistant` with caller identity bound by `pg_backend_pid()`."""
    bound_sql, values = bind_named_params(sql, params)
    dsn = assistant_dsn(owner_url, assistant_password)
    conn = await asyncpg.connect(dsn, timeout=5.0)
    pid: int | None = None
    try:
        pid = int(await conn.fetchval("select pg_backend_pid()"))
        expires = datetime.now(UTC) + timedelta(seconds=SESSION_TTL_SECONDS)
        await owner_pool.execute(
            """insert into assistant_internal.session_context (backend_pid, member_id, app_role, expires_at)
               values ($1, $2, $3, $4)
               on conflict (backend_pid) do update set
                 member_id = excluded.member_id,
                 app_role = excluded.app_role,
                 expires_at = excluded.expires_at""",
            pid,
            member.id,
            member.app_role,
            expires,
        )
        async with conn.transaction(readonly=True):
            rows = await conn.fetch(bound_sql, *values, timeout=5.0)
        return [dict(r) for r in rows]
    finally:
        if pid is not None:
            try:
                await owner_pool.execute("delete from assistant_internal.session_context where backend_pid = $1", pid)
            except Exception:
                pass
        await conn.close()
