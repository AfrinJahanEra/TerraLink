"""The assistant's database login (BACKEND_PLAN.md §4d): it exists, signs in read-only once given a password,
and can only SELECT from the role-filtered views in the `assistant` schema — never base tables or writes."""

import asyncpg
import pytest

from app.db import assistant_login
from tests.db.conftest import URL

PASSWORD = "test-only-assistant-password"
# Reference tables PostGIS opens to everyone. They hold coordinate systems and column names, nothing of ours.
POSTGIS = {"spatial_ref_sys", "geometry_columns", "geography_columns"}
ASSISTANT_VIEWS = {
    "members",
    "account_events",
    "sites",
    "site_budgets",
    "tasks",
    "expenses",
    "reports",
    "meetings",
    "comparisons",
    "satellite_waste",
}


async def test_the_role_can_only_select_assistant_views_and_write_nothing(db):
    readable = await db.fetch(
        """select n.nspname, c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where c.relkind in ('r', 'v', 'm', 'p', 'f')
             and n.nspname not in ('pg_catalog', 'information_schema') and n.nspname not like 'pg\\_%'
             and has_schema_privilege('terralink_assistant', n.oid, 'usage')
             and has_table_privilege('terralink_assistant', c.oid, 'select')"""
    )
    assert {(row["nspname"], row["relname"]) for row in readable} <= (
        {("assistant", name) for name in ASSISTANT_VIEWS}
        | {("extensions", name) for name in POSTGIS}
        | {("public", name) for name in POSTGIS}
    )

    writable = await db.fetch(
        """select n.nspname, c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
           where c.relkind in ('r', 'v', 'm', 'p', 'f')
             and n.nspname not in ('pg_catalog', 'information_schema') and n.nspname not like 'pg\\_%'
             and has_schema_privilege('terralink_assistant', n.oid, 'usage')
             and has_table_privilege('terralink_assistant', c.oid, 'insert,update,delete')"""
    )
    assert writable == []

    for schema in ("public", "auth", "extensions", "assistant", "assistant_internal"):
        assert not await db.fetchval("select has_schema_privilege('terralink_assistant', $1, 'create')", schema)


async def test_once_given_a_password_it_signs_in_read_only_and_cannot_step_up():
    owner = await asyncpg.connect(URL)
    try:
        await assistant_login.set_password(URL, PASSWORD)
        assistant = await asyncpg.connect(URL, user="terralink_assistant", password=PASSWORD)
        try:
            assert await assistant.fetchval("show default_transaction_read_only") == "on"
            assert await assistant.fetchval("show statement_timeout") == "5s"
            for statement in (
                "select * from team_members",
                "select * from assistant_internal.session_context",
                "select query_to_xml('select * from team_members', true, true, '')",
                "set role postgres",
                "select set_config('role', 'postgres', true)",
            ):
                with pytest.raises(asyncpg.InsufficientPrivilegeError):
                    await assistant.execute(statement)
            # Without a session_context row, even assistant.* views return zero rows.
            assert await assistant.fetch("select * from assistant.members") == []
        finally:
            await assistant.close()
    finally:
        # Roles outlive a test's transaction: put it back as the migration left it.
        await owner.execute("alter role terralink_assistant nologin password null")
        await owner.close()


async def test_a_short_password_is_refused_before_connecting():
    with pytest.raises(ValueError, match="at least 16"):
        await assistant_login.set_password("postgresql://nobody@127.0.0.1:1/none", "short")
