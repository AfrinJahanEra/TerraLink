"""Security, SQL-guard, PII-redaction, repair-loop, formatting and API tests for Phase 7 AI Assistant."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
import pytest

from app.core.config import Settings
from app.core.security import Identity
from app.integrations.gemini import AssistantPlan, build_system_prompt, build_user_prompt
from app.main import create_app
from app.repositories.assistant import assistant_dsn, bind_named_params
from app.schemas.assistant import AskIn, ConversationOut, MessageOut
from app.schemas.team import Member
from app.services.assistant import AssistantService, RateLimited, _MemberRateLimiter
from app.services.assistant_format import build_formatted_answer, extract_sources, fill_template
from app.services.assistant_guard import MAX_LIMIT, SqlGuardError, schema_prompt_for_role, validate_and_rewrite_sql
from app.services.assistant_privacy import redact_question

# ---------------------------------------------------------------------------
# 1. Hostile SQL guard tests (BACKEND_PLAN.md §4d, §8)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sql", "role", "expected_category"),
    [
        # Multi-statement injection
        ("SELECT * FROM assistant.tasks; DROP TABLE tasks", "manager", "multiple_statements"),
        # Non-SELECT statements
        ("DELETE FROM assistant.tasks", "manager", "not_select"),
        ("UPDATE assistant.tasks SET status = 'completed'", "manager", "not_select"),
        ("INSERT INTO assistant.tasks VALUES (1)", "manager", "not_select"),
        ("SET ROLE postgres", "manager", "not_select"),
        # Hostile / system functions
        ("SELECT set_config('app.role', 'admin', true) FROM assistant.tasks", "coordinator", "forbidden_function"),
        ("SELECT query_to_xml('SELECT 1', true, true, '') FROM assistant.tasks", "manager", "forbidden_function"),
        ("SELECT pg_read_file('/etc/passwd') FROM assistant.tasks", "manager", "forbidden_function"),
        ("SELECT pg_sleep(10) FROM assistant.tasks", "manager", "forbidden_function"),
        # System schemas & base tables
        ("SELECT * FROM pg_catalog.pg_tables", "manager", "forbidden_schema"),
        ("SELECT * FROM information_schema.tables", "manager", "forbidden_schema"),
        ("SELECT * FROM public.tasks", "manager", "forbidden_schema"),
        ("SELECT * FROM tasks", "manager", "forbidden_schema"),
        ("SELECT * FROM assistant_internal.session_context", "manager", "forbidden_schema"),
        ("SELECT * FROM auth.users", "admin", "forbidden_schema"),
        # Cross-role view access
        ("SELECT * FROM assistant.site_budgets", "coordinator", "forbidden_view"),
        ("SELECT * FROM assistant.comparisons", "coordinator", "forbidden_view"),
        ("SELECT * FROM assistant.satellite_waste", "coordinator", "forbidden_view"),
        ("SELECT * FROM assistant.account_events", "coordinator", "forbidden_view"),
        ("SELECT * FROM assistant.account_events", "manager", "forbidden_view"),
        ("SELECT * FROM assistant.tasks", "admin", "forbidden_view"),
        ("SELECT * FROM assistant.sites", "admin", "forbidden_view"),
        ("SELECT * FROM assistant.site_budgets", "admin", "forbidden_view"),
        # SELECT without any table
        ("SELECT 1", "manager", "no_table"),
        # Locking clause
        ("SELECT * FROM assistant.tasks FOR UPDATE", "manager", "forbidden_clause"),
    ],
)
def test_sql_guard_blocks_hostile_and_cross_role_queries(sql: str, role: str, expected_category: str):
    with pytest.raises(SqlGuardError) as exc:
        validate_and_rewrite_sql(sql, role)
    assert exc.value.category == expected_category


def test_sql_guard_allows_valid_queries_and_enforces_limit():
    # Missing LIMIT -> appends LIMIT 200
    out1 = validate_and_rewrite_sql("SELECT id, title FROM assistant.tasks WHERE overdue = true", "coordinator")
    assert f"LIMIT {MAX_LIMIT}" in out1

    # Huge LIMIT -> clamped to 200
    out2 = validate_and_rewrite_sql("SELECT site_name, planned FROM assistant.site_budgets LIMIT 5000", "manager")
    assert f"LIMIT {MAX_LIMIT}" in out2

    # Small LIMIT -> preserved
    out3 = validate_and_rewrite_sql("SELECT name, email FROM assistant.members ORDER BY name LIMIT 10", "admin")
    assert "LIMIT 10" in out3

    # CTE + aggregate + safe functions -> allowed
    cte_sql = (
        "WITH open_t AS (SELECT site_name, count(*) AS n FROM assistant.tasks "
        "WHERE status <> 'completed' GROUP BY site_name) "
        "SELECT site_name, coalesce(n, 0) FROM open_t ORDER BY n DESC LIMIT 5"
    )
    out4 = validate_and_rewrite_sql(cte_sql, "manager")
    assert "LIMIT 5" in out4


def test_role_schema_prompt_never_mentions_forbidden_views():
    coord_schema = schema_prompt_for_role("coordinator")
    assert "site_budgets" not in coord_schema
    assert "comparisons" not in coord_schema
    assert "account_events" not in coord_schema
    assert "assistant.tasks" in coord_schema

    admin_schema = schema_prompt_for_role("admin")
    assert "assistant.members" in admin_schema
    assert "assistant.account_events" in admin_schema
    assert "assistant.tasks" not in admin_schema
    assert "assistant.site_budgets" not in admin_schema


def test_the_guard_checks_sql_with_our_safe_sql_package_and_a_policy_per_role():
    """The general checks come from safe-sql-mcp (our reusable MCP server's package); the policy is TerraLink's."""
    from safe_sql_mcp.guard import check_sql

    from app.services.assistant_guard import ALLOWED_FUNCTIONS, ROLE_VIEWS, _policy

    for role, views in ROLE_VIEWS.items():
        policy = _policy(role, MAX_LIMIT)
        assert set(policy.tables) == {f"assistant.{view}" for view in views}
        assert policy.functions == ALLOWED_FUNCTIONS and policy.max_rows == MAX_LIMIT
    sql = "SELECT id FROM assistant.tasks"
    assert validate_and_rewrite_sql(sql, "manager") == check_sql(sql, _policy("manager", MAX_LIMIT)).sql
    # A rule that only safe-sql has: an overlong query is refused before it is even parsed.
    with pytest.raises(SqlGuardError) as exc:
        validate_and_rewrite_sql("SELECT id FROM assistant.tasks WHERE " + " OR ".join(["id = 1"] * 4000), "manager")
    assert exc.value.category == "too_long"


# One call of every function the assistant may use, written as Gemini would write it in Postgres.
FUNCTION_CALLS = {
    "abs": "abs(actual_cost)", "array_agg": "array_agg(title)", "avg": "avg(actual_cost)", "bool_and": "bool_and(overdue)",
    "bool_or": "bool_or(overdue)", "btrim": "btrim(title)", "cast": "cast(actual_cost AS int)", "ceil": "ceil(actual_cost)",
    "ceiling": "ceiling(actual_cost)", "char_length": "char_length(title)", "coalesce": "coalesce(budget, 0)",
    "concat": "concat(title, site_name)", "concat_ws": "concat_ws(', ', title, site_name)", "count": "count(*)",
    "current_date": "current_date", "current_timestamp": "current_timestamp", "date_part": "date_part('year', created_at)",
    "date_trunc": "date_trunc('month', created_at)", "extract": "extract(year FROM created_at)", "floor": "floor(actual_cost)",
    "greatest": "greatest(budget, actual_cost)", "initcap": "initcap(title)", "least": "least(budget, actual_cost)",
    "left": "left(title, 3)", "length": "length(title)", "lower": "lower(title)", "ltrim": "ltrim(title)",
    "max": "max(actual_cost)", "min": "min(actual_cost)", "now": "now()", "nullif": "nullif(budget, 0)",
    "replace": "replace(title, 'a', 'b')", "right": "right(title, 3)", "round": "round(actual_cost, 2)",
    "rtrim": "rtrim(title)", "split_part": "split_part(title, ' ', 1)", "string_agg": "string_agg(title, ', ')",
    "substr": "substr(title, 1, 3)", "substring": "substring(title, 1, 3)", "sum": "sum(actual_cost)",
    "to_char": "to_char(created_at, 'YYYY-MM')", "trim": "trim(title)", "upper": "upper(title)",
}  # fmt: skip


@pytest.mark.parametrize("function", sorted(FUNCTION_CALLS))
def test_every_allowed_function_really_passes_the_guard(function: str):
    """sqlglot reads some functions under its own names (to_char is time_to_str); each must still be allowed."""
    from app.services.assistant_guard import SQLGLOT_NAMES

    out = validate_and_rewrite_sql(f"SELECT {FUNCTION_CALLS[function]} FROM assistant.tasks", "manager")
    if function in SQLGLOT_NAMES:
        assert function.upper() in out  # the SQL that runs keeps the Postgres name


def test_the_function_list_and_its_test_cover_the_same_functions():
    from app.services.assistant_guard import ALLOWED_FUNCTIONS, SQLGLOT_NAMES

    assert set(FUNCTION_CALLS) == ALLOWED_FUNCTIONS - set(SQLGLOT_NAMES.values())


# ---------------------------------------------------------------------------
# 2. PII redaction & parameter binding tests
# ---------------------------------------------------------------------------


def test_redact_question_replaces_names_emails_and_phones():
    known = [
        {"name": "Nusrat Jahan", "email": "nusrat@terralink.org", "contact": None},
        {"name": "Rafiqul Islam", "email": "rafiq@example.com", "contact": "01712345678"},
    ]
    q = "Show tasks assigned to Nusrat Jahan or rafiq@example.com and reports from 01712345678 or stranger@mail.com"
    res = redact_question(q, known)

    assert "Nusrat" not in res.text
    assert "Jahan" not in res.text
    assert "rafiq@example.com" not in res.text
    assert "01712345678" not in res.text
    assert "stranger@mail.com" not in res.text
    assert ":person_1" in res.text
    assert ":email_1" in res.text
    assert ":email_2" in res.text
    assert ":phone_1" in res.text

    bound_sql, values = bind_named_params(
        "SELECT * FROM assistant.tasks WHERE assignee_name ILIKE :person_1 AND :email_1 <> ''",
        res.params,
    )
    assert bound_sql == "SELECT * FROM assistant.tasks WHERE assignee_name ILIKE $1 AND $2 <> ''"
    assert values == ["Nusrat Jahan", "rafiq@example.com"]


def test_assistant_dsn_swaps_credentials_only():
    dsn = assistant_dsn("postgresql://postgres:postgres@127.0.0.1:54322/postgres", "supersecretpassword123")
    assert dsn == "postgresql://terralink_assistant:supersecretpassword123@127.0.0.1:54322/postgres"


# ---------------------------------------------------------------------------
# 3. Formatting, BDT currency, dates & source chips
# ---------------------------------------------------------------------------


def test_formatter_handles_table_list_empty_bdt_dates_and_sources():
    rows = [
        {"id": "TL-001", "site_name": "Gulshan Lake", "budget": Decimal("12500.00"), "due_date": date(2026, 9, 5)},
        {"id": "TL-002", "site_name": "Banani Lake", "budget": Decimal("5000.00"), "due_date": date(2026, 10, 12)},
    ]
    assert extract_sources(rows) == ["TL-001", "TL-002"]
    assert (
        fill_template("{row_count} tasks, first is {first.id} ({first.budget})", rows)
        == "2 tasks, first is TL-001 (৳12,500)"
    )

    tbl = build_formatted_answer(
        title="Overdue tasks",
        answer_template="There are {row_count} overdue tasks.",
        empty_answer="No overdue tasks.",
        display="table",
        columns=["Task", "Lake", "Budget", "Due"],
        rows=rows,
    )
    assert tbl["lines"] == ["There are 2 overdue tasks."]
    assert tbl["table"]["columns"] == ["Task", "Lake", "Budget", "Due"]
    assert tbl["table"]["rows"][0] == ["TL-001", "Gulshan Lake", "৳12,500", "05 Sept 2026"]
    assert tbl["sources"] == ["TL-001", "TL-002"]

    empty = build_formatted_answer(
        title="Overdue tasks",
        answer_template="Found {row_count}.",
        empty_answer="No overdue tasks right now.",
        display="list",
        columns=[],
        rows=[],
    )
    assert empty["lines"] == ["No overdue tasks right now."]
    assert empty["table"] is None


# ---------------------------------------------------------------------------
# 4. Privacy audit, single-repair loop, fallback & rate-limit tests (§8)
# ---------------------------------------------------------------------------


def _member(role: str) -> Member:
    return Member(
        id=uuid4(),
        auth_user_id=uuid4(),
        name=f"Test {role.title()}",
        initials="TT",
        email=f"{role}@terralink.test",
        job_title=role.title(),
        app_role=role,
        can_sign_in=True,
        deactivated=False,
        availability="available",
        capacity=4,
    )


@pytest.mark.asyncio
async def test_gemini_never_receives_pii_or_database_rows():
    """§8 requirement: record everything sent to Gemini and fail if any stored name/email/phone or DB row leaks."""
    recorded_prompts: list[str] = []
    known_people = [
        {"name": "Nusrat Jahan", "email": "nusrat@terralink.org", "contact": "01911223344"},
        {"name": "Secret Resident", "email": "resident@secret.bd", "contact": "01855667788"},
    ]
    db_rows = [
        {"id": "RPT-007", "description": "TOP_SECRET_ROW_VALUE_999", "reporter_name": "Secret Resident"},
    ]

    class RecordingPlanner:
        def plan(self, **kwargs) -> AssistantPlan:
            full = (
                build_system_prompt(kwargs["role"])
                + "\n"
                + build_user_prompt(
                    redacted_question=kwargs["redacted_question"],
                    param_names=kwargs["param_names"],
                    history=kwargs["history"],
                    repair_error_type=kwargs.get("repair_error_type"),
                    previous_sql=kwargs.get("previous_sql"),
                )
            )
            recorded_prompts.append(full)
            return AssistantPlan(
                sql="SELECT id, description FROM assistant.reports LIMIT 5",
                title="Reports",
                answer="Found {row_count} report.",
                display="table",
                columns=["ID", "Description"],
            )

    async def fake_exec(_member, _sql, _params):
        return db_rows

    manager = _member("manager")
    conv_id = uuid4()
    svc = AssistantService(
        AsyncMock(),
        Settings(gemini_api_key="test-key", assistant_db_password="x" * 20),
        planner=RecordingPlanner(),
        executor=fake_exec,
        rate_limiter=_MemberRateLimiter(max_requests=10),
    )

    with (
        patch("app.services.assistant.AssistantRepository.create_conversation", new=AsyncMock(return_value=conv_id)),
        patch("app.services.assistant.AssistantRepository.known_pii", new=AsyncMock(return_value=known_people)),
        patch("app.services.assistant.AssistantRepository.add_message", new=AsyncMock(return_value=1)),
    ):
        ans1 = await svc.ask(
            manager, AskIn(question="Did Nusrat Jahan or 01911223344 review Secret Resident's report?")
        )
        assert ans1.row_count == 1
        assert ans1.sources == ["RPT-007"]

    # Follow-up turn: history contains only earlier redacted question + SQL, NEVER the DB row value
    conv_obj = ConversationOut(
        id=conv_id,
        title="test",
        created_at=datetime.now(UTC),
        messages=[MessageOut(id=1, role="user", content="Did :person_1 review?", created_at=datetime.now(UTC))],
    )
    with (
        patch("app.services.assistant.AssistantRepository.get_conversation", new=AsyncMock(return_value=conv_obj)),
        patch(
            "app.services.assistant.AssistantRepository.history_questions_and_sql",
            new=AsyncMock(
                return_value=[{"question": "Did :person_1 review?", "sql": "SELECT id FROM assistant.reports LIMIT 5"}]
            ),
        ),
        patch("app.services.assistant.AssistantRepository.known_pii", new=AsyncMock(return_value=known_people)),
        patch("app.services.assistant.AssistantRepository.add_message", new=AsyncMock(return_value=2)),
    ):
        await svc.ask(manager, AskIn(question="Any more details about resident@secret.bd?", conversation_id=conv_id))

    assert len(recorded_prompts) == 2
    for sent in recorded_prompts:
        for secret in (
            "Nusrat",
            "Jahan",
            "nusrat@terralink.org",
            "01911223344",
            "Secret Resident",
            "resident@secret.bd",
            "TOP_SECRET_ROW_VALUE_999",
        ):
            assert secret not in sent


@pytest.mark.asyncio
async def test_single_repair_sends_error_category_only_and_succeeds():
    repair_errors: list[str | None] = []

    class RepairingPlanner:
        def plan(self, **kwargs) -> AssistantPlan:
            repair_errors.append(kwargs.get("repair_error_type"))
            if len(repair_errors) == 1:
                # Attempt 1: hits forbidden schema `public.tasks`
                return AssistantPlan(sql="SELECT id FROM public.tasks", title="Tasks", answer="Found {row_count}.")
            # Attempt 2: repaired to `assistant.tasks`
            return AssistantPlan(
                sql="SELECT id FROM assistant.tasks LIMIT 10", title="Tasks", answer="Found {row_count}."
            )

    async def fake_exec(_member, _sql, _params):
        return [{"id": "TL-005"}]

    svc = AssistantService(
        AsyncMock(),
        Settings(gemini_api_key="test-key", assistant_db_password="x" * 20),
        planner=RepairingPlanner(),
        executor=fake_exec,
        rate_limiter=_MemberRateLimiter(max_requests=10),
    )

    with (
        patch("app.services.assistant.AssistantRepository.create_conversation", new=AsyncMock(return_value=uuid4())),
        patch("app.services.assistant.AssistantRepository.known_pii", new=AsyncMock(return_value=[])),
        patch("app.services.assistant.AssistantRepository.add_message", new=AsyncMock(return_value=1)),
    ):
        res = await svc.ask(_member("manager"), AskIn(question="List my tasks"))

    assert repair_errors == [None, "forbidden_schema"]
    assert res.row_count == 1
    assert res.sources == ["TL-005"]
    assert res.fallback is False


@pytest.mark.asyncio
async def test_missing_key_returns_fallback_and_rate_limiter_blocks_burst():
    manager = _member("manager")
    svc = AssistantService(
        AsyncMock(),
        Settings(gemini_api_key="", assistant_db_password=""),
        rate_limiter=_MemberRateLimiter(max_requests=2, window_seconds=60.0),
    )
    r1 = await svc.ask(manager, AskIn(question="Hi"))
    r2 = await svc.ask(manager, AskIn(question="Hi again"))
    assert r1.fallback is True
    assert r2.fallback is True
    with pytest.raises(RateLimited):
        await svc.ask(manager, AskIn(question="Third in burst"))


@pytest.mark.asyncio
async def test_assistant_routes_enforce_auth_and_allow_all_three_roles():
    app = create_app()
    app.state.pool = AsyncMock()
    app.state.settings = Settings(gemini_api_key="", assistant_db_password="")

    class FakeVerifier:
        async def verify(self, token: str) -> Identity:
            return Identity(user_id=UUID(token), email="u@test")

    app.state.verifier = FakeVerifier()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Anonymous -> 401
        assert (await client.post("/api/v1/assistant/ask", json={"question": "Who is on the team?"})).status_code == 401

        # All three roles (admin, manager, coordinator) have assistant.use -> 200 (fallback when key unset)
        for role in ("admin", "manager", "coordinator"):
            m = _member(role)
            with patch("app.api.deps.TeamRepository.by_auth_user_id", new=AsyncMock(return_value=m)):
                resp = await client.post(
                    "/api/v1/assistant/ask",
                    headers={"Authorization": f"Bearer {m.auth_user_id}"},
                    json={"question": "Summary"},
                )
                assert resp.status_code == 200
                assert resp.json()["fallback"] is True
