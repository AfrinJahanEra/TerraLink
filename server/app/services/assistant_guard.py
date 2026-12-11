"""AST SQL guard for the AI assistant (BACKEND_PLAN.md §4d, layer 4).

Enforces:
- exactly one SELECT statement (no DDL/DML/COPY/SET/CALL/DO/UNION-escape);
- only views in the `assistant` schema that the caller's role is allowed to see;
- only allow-listed SQL functions (no set_config, query_to_xml, pg_*, dblink, lo_*);
- no system schemas (pg_catalog, information_schema, public, auth, storage, assistant_internal);
- LIMIT <= 200 (appended if missing, clamped if larger).
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

MAX_LIMIT = 200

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

# SQL expressions that are syntax constructs rather than callable functions in Postgres.
_SYNTAX_FUNC_NODES = (
    exp.And,
    exp.Or,
    exp.Not,
    exp.EQ,
    exp.NEQ,
    exp.GT,
    exp.GTE,
    exp.LT,
    exp.LTE,
    exp.In,
    exp.Is,
    exp.Between,
    exp.Like,
    exp.ILike,
    exp.Add,
    exp.Sub,
    exp.Mul,
    exp.Div,
    exp.Mod,
    exp.Neg,
    exp.Case,
    exp.If,
    exp.Cast,
    exp.TryCast,
    exp.Paren,
    exp.Bracket,
    exp.DPipe,
    exp.AtTimeZone,
    exp.Interval,
    exp.Exists,
    exp.Any,
    exp.All,
    exp.Distinct,
    exp.Filter,
    exp.WithinGroup,
    exp.Window,
    exp.Order,
    exp.Ordered,
    exp.Anonymous,
)


class SqlGuardError(ValueError):
    """Raised when generated SQL violates any assistant safety rule."""

    def __init__(self, category: str, message: str):
        super().__init__(message)
        self.category = category


def schema_prompt_for_role(role: str) -> str:
    """Return ONLY the assistant views visible to `role`, so the model never knows about forbidden tables."""
    views = sorted(ROLE_VIEWS.get(role, frozenset()))
    return "\n".join(f"- {VIEW_SCHEMAS[v]}" for v in views)


def validate_and_rewrite_sql(sql: str, role: str, *, max_limit: int = MAX_LIMIT) -> str:
    """Parse, validate and enforce LIMIT <= max_limit on a single read-only PostgreSQL SELECT."""
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        raise SqlGuardError("empty_sql", "Query is empty.")

    allowed_views = ROLE_VIEWS.get(role)
    if not allowed_views:
        raise SqlGuardError("forbidden_role", f"Unknown role: {role}")

    try:
        statements = sqlglot.parse(cleaned, read="postgres")
    except Exception as exc:
        raise SqlGuardError("parse_error", f"Could not parse SQL: {exc}") from exc

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise SqlGuardError("multiple_statements", "Only a single SELECT statement is allowed.")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SqlGuardError("not_select", "Only SELECT queries are allowed.")

    # Refuse SELECT INTO, FOR UPDATE / locking clauses, or any DML/DDL embedded anywhere in the AST.
    for forbidden in (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Alter,
        exp.Create,
        exp.Command,
        exp.Into,
        exp.Lock,
    ):
        if next(tree.find_all(forbidden), None) is not None:
            raise SqlGuardError("forbidden_clause", f"Clause {forbidden.__name__} is not allowed.")

    # Collect CTE names so references to CTEs are allowed alongside assistant.<view>.
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE) if cte.alias_or_name}

    # Check every table reference.
    tables = list(tree.find_all(exp.Table))
    if not tables:
        raise SqlGuardError("no_table", "Query must read from an assistant view.")

    for table in tables:
        schema = (table.db or "").lower()
        name = (table.name or "").lower()
        catalog = (table.catalog or "").lower()

        if catalog:
            raise SqlGuardError("forbidden_schema", "Cross-database references are not allowed.")
        if not schema and name in cte_names:
            continue
        if schema != "assistant":
            raise SqlGuardError("forbidden_schema", f"Schema '{schema or 'public'}' is not allowed; use 'assistant'.")
        if name not in allowed_views:
            raise SqlGuardError("forbidden_view", f"View 'assistant.{name}' is not accessible to role '{role}'.")

    # Check every function call (both named sqlglot Func nodes and Anonymous functions).
    for node in tree.walk():
        if isinstance(node, exp.Anonymous):
            fn_name = (node.name or "").lower()
            if fn_name.startswith("pg_") or fn_name not in ALLOWED_FUNCTIONS:
                raise SqlGuardError("forbidden_function", f"Function '{fn_name}' is not allowed.")
        elif isinstance(node, exp.Func) and not isinstance(node, _SYNTAX_FUNC_NODES):
            fn_name = (node.sql_name() or "").lower()
            if fn_name.startswith("pg_") or fn_name not in ALLOWED_FUNCTIONS:
                raise SqlGuardError("forbidden_function", f"Function '{fn_name}' is not allowed.")

    # Enforce LIMIT <= max_limit on the outermost query.
    limit_expr = tree.args.get("limit")
    if limit_expr is None:
        tree = tree.limit(max_limit)
    else:
        val_node = limit_expr.expression
        if isinstance(val_node, exp.Literal) and val_node.is_int:
            if int(val_node.this) > max_limit or int(val_node.this) < 0:
                tree = tree.limit(max_limit)
        else:
            # Non-literal limit (e.g. LIMIT ALL) -> force max_limit.
            tree = tree.limit(max_limit)

    return tree.sql(dialect="postgres")
