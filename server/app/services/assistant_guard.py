"""AST SQL guard for the AI assistant (BACKEND_PLAN.md §4d, layer 4).

The general checks are done by `safe-sql-mcp`, the package behind our reusable safe-sql MCP server
(github.com/AfrinJahanEra/mcp-servers, servers/safe-sql), with a policy made here for the caller's role:
- exactly one SELECT statement (no DDL/DML/COPY/SET/CALL/DO/UNION-escape);
- only allow-listed SQL functions (no set_config, query_to_xml, pg_*, dblink, lo_*);
- LIMIT <= 200 (appended if missing, clamped if larger).

TerraLink's own table rule stays here, with its own error categories (the assistant sends the category, never the
message, back to Gemini for one repair):
- only views in the `assistant` schema that the caller's role is allowed to see, always written as assistant.<view>;
- no system schemas (pg_catalog, information_schema, public, auth, storage, assistant_internal).
"""

from __future__ import annotations

from functools import cache

import sqlglot
from safe_sql_mcp.guard import SqlRefused, check_sql
from safe_sql_mcp.policy import Policy, TablePolicy
from sqlglot import exp

MAX_LIMIT = 200
SCHEMA = "assistant"

ROLE_VIEWS: dict[str, frozenset[str]] = {
    "admin": frozenset({"members", "account_events"}),
    "manager": frozenset(
        {
            "members",
            "sites",
            "site_budgets",
            "tasks",
            "expenses",
            "reports",
            "meetings",
            "comparisons",
            "satellite_waste",
        }
    ),
    "coordinator": frozenset({"members", "sites", "tasks", "expenses", "reports", "meetings"}),
}

VIEW_SCHEMAS: dict[str, str] = {
    "members": "assistant.members(id, name, initials, email, job_title, app_role, can_sign_in, deactivated, availability, capacity, manager_id)",
    "account_events": "assistant.account_events(id, member_id, member_name, action, actor_name, at)",
    "sites": "assistant.sites(id, name, location, type, area_ha, status, public_group, open_reports, review_note)",
    "site_budgets": "assistant.site_budgets(site_id, site_name, location, planned, actual, remaining, over_budget, task_count)",
    "tasks": "assistant.tasks(id, title, site_id, site_name, report_id, origin, assignee_id, assignee_name, due_date, priority, status, overdue, estimated_cost, budget, actual_cost, remaining_budget, completed_at, created_at)",
    "expenses": "assistant.expenses(id, task_id, site_id, site_name, category, amount, expense_date, description, approval_status, auto_approved, topup_amount, created_at)",
    "reports": "assistant.reports(id, site_id, site_name, category, description, observed_at, status, stage, resolved, submitted_via, reporter_name, reporter_email, reporter_contact, created_at)",
    "meetings": "assistant.meetings(id, title, meeting_date, start_time, duration_minutes, site_id, task_id, status, created_at)",
    "comparisons": "assistant.comparisons(id, site_id, site_name, delta_m2, percent, uncertainty_m2, verdict, reliable, season_gap_days, saved_at)",
    "satellite_waste": "assistant.satellite_waste(id, site_id, site_name, waste_class, area_m2, pixel_count, mean_prob, status, task_id, created_at)",
}

# Safe, read-only SQL functions allowed in generated queries.
ALLOWED_FUNCTIONS: frozenset[str] = frozenset(
    {
        "abs",
        "array_agg",
        "avg",
        "bool_and",
        "bool_or",
        "btrim",
        "cast",
        "ceil",
        "ceiling",
        "char_length",
        "coalesce",
        "concat",
        "concat_ws",
        "count",
        "current_date",
        "current_timestamp",
        "date_part",
        "date_trunc",
        "extract",
        "floor",
        "greatest",
        "initcap",
        "least",
        "left",
        "length",
        "lower",
        "ltrim",
        "max",
        "min",
        "now",
        "nullif",
        "replace",
        "right",
        "round",
        "rtrim",
        "split_part",
        "string_agg",
        "substr",
        "substring",
        "sum",
        "to_char",
        "trim",
        "upper",
    }
)

# sqlglot reads five of the functions above under its own names, which are what the check sees. Without these, every
# query using them was refused. They are the same functions, and the SQL that runs keeps the Postgres name.
SQLGLOT_NAMES: dict[str, str] = {
    "bool_and": "logical_and",
    "bool_or": "logical_or",
    "date_trunc": "timestamp_trunc",
    "string_agg": "group_concat",
    "to_char": "time_to_str",
}
ALLOWED_FUNCTIONS = ALLOWED_FUNCTIONS | frozenset(SQLGLOT_NAMES.values())


class SqlGuardError(ValueError):
    """Raised when generated SQL violates any assistant safety rule."""

    def __init__(self, category: str, message: str):
        super().__init__(message)
        self.category = category


def schema_prompt_for_role(role: str) -> str:
    """Return ONLY the assistant views visible to `role`, so the model never knows about forbidden tables."""
    views = sorted(ROLE_VIEWS.get(role, frozenset()))
    return "\n".join(f"- {VIEW_SCHEMAS[v]}" for v in views)


# safe-sql's names for what it refuses, where TerraLink's names differ.
_CATEGORIES = {"empty": "empty_sql", "forbidden_table": "forbidden_schema"}


@cache
def _policy(role: str, max_limit: int) -> Policy:
    """safe-sql's policy for one role: the assistant views it may read, the functions above and the row limit."""
    tables = {f"{SCHEMA}.{view}": TablePolicy(name=f"{SCHEMA}.{view}") for view in sorted(ROLE_VIEWS[role])}
    return Policy(dialect="postgres", tables=tables, functions=ALLOWED_FUNCTIONS, max_rows=max_limit)


def _check_tables(sql: str, role: str, allowed_views: frozenset[str]) -> None:
    """TerraLink's table rule: every table is assistant.<a view this role may see>, or a CTE of the query."""
    tree = sqlglot.parse_one(sql, read="postgres")
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE) if cte.alias_or_name}
    for table in tree.find_all(exp.Table):
        schema = (table.db or "").lower()
        name = (table.name or "").lower()
        if table.catalog:
            raise SqlGuardError("forbidden_schema", "Cross-database references are not allowed.")
        if not schema and name in cte_names:
            continue
        if schema != SCHEMA:
            raise SqlGuardError("forbidden_schema", f"Schema '{schema or 'public'}' is not allowed; use 'assistant'.")
        if name not in allowed_views:
            raise SqlGuardError("forbidden_view", f"View 'assistant.{name}' is not accessible to role '{role}'.")


def validate_and_rewrite_sql(sql: str, role: str, *, max_limit: int = MAX_LIMIT) -> str:
    """Parse, validate and enforce LIMIT <= max_limit on a single read-only PostgreSQL SELECT."""
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        raise SqlGuardError("empty_sql", "Query is empty.")

    allowed_views = ROLE_VIEWS.get(role)
    if not allowed_views:
        raise SqlGuardError("forbidden_role", f"Unknown role: {role}")

    try:
        checked = check_sql(cleaned, _policy(role, max_limit))
    except SqlRefused as refused:
        if refused.category in ("forbidden_table", "forbidden_function"):
            # Tables are judged before functions, so a query with both problems is refused for its table.
            _check_tables(cleaned, role, allowed_views)
        raise SqlGuardError(_CATEGORIES.get(refused.category, refused.category), refused.message) from refused

    # safe-sql would read a bare `tasks` as assistant.tasks; TerraLink asks for the schema to be written out.
    _check_tables(cleaned, role, allowed_views)
    return checked.sql
