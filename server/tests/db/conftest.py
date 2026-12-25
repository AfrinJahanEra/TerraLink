"""Tests in this folder run against a real Postgres with every migration applied.

    bash scripts/with_test_db.sh python -m pytest -q tests/db

Without TEST_DATABASE_URL (that script sets it) they skip, so a plain `pytest` still works without Docker.
Each test runs inside a transaction that is rolled back, so tests never see each other's rows.
"""

import os
from uuid import uuid4

import asyncpg
import httpx
import pytest
import pytest_asyncio

URL = os.environ.get("TEST_DATABASE_URL")

SQUARE = "POLYGON((90.40 23.80, 90.41 23.80, 90.41 23.81, 90.40 23.81, 90.40 23.80))"


def pytest_collection_modifyitems(config, items):
    if URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL is not set: run bash scripts/with_test_db.sh python -m pytest")
    for item in items:
        if "/tests/db/" in str(item.fspath).replace("\\", "/"):  # Windows paths use backslashes
            item.add_marker(skip)


@pytest_asyncio.fixture
async def db():
    connection = await asyncpg.connect(URL)
    transaction = connection.transaction()
    await transaction.start()
    try:
        yield connection
    finally:
        await transaction.rollback()
        await connection.close()


async def fails(connection, sql, *args, constraint=None, kind=asyncpg.CheckViolationError):
    """Runs a statement that must be refused; checks which rule refused it. Uses a savepoint so the test can carry on."""
    with pytest.raises(kind) as caught:
        async with connection.transaction():
            await connection.execute(sql, *args)
    if constraint:
        assert caught.value.constraint_name == constraint, caught.value
    return caught.value


# --- small builders, so each test says only what matters to it ---------------------------------------------------------


async def make_member(db, name="Nusrat Jahan", email=None, role="manager", can_sign_in=False, **extra):
    email = email or f"{name.split()[0].lower()}@example.org"
    return await db.fetchval(
        """insert into team_members (name, initials, email, job_title, app_role, can_sign_in, capacity)
           values ($1, $2, $3, $4, $5, $6, $7) returning id""",
        name,
        "".join(part[0] for part in name.split())[:3].upper(),
        email,
        extra.get("job_title", "Project Manager" if role == "manager" else "Field Coordinator"),
        role,
        can_sign_in,
        extra.get("capacity"),
    )


async def make_site(db, slug="gulshan-lake", name="Gulshan Lake"):
    await db.execute(
        """insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status)
           values ($1, $2, 'Gulshan, Dhaka', 'lake', 12.5, ST_GeomFromText($3, 4326),
                   ST_SetSRID(ST_MakePoint(90.405, 23.805), 4326), '[90.40, 23.80, 90.41, 23.81]', 'needs_review')""",
        slug,
        name,
        SQUARE,
    )
    return slug


async def make_task(db, site, **extra):
    columns = {"title": "Clear the north bank", "site_id": site, **extra}
    names = ", ".join(columns)
    marks = ", ".join(f"${i}" for i in range(1, len(columns) + 1))
    return await db.fetchval(f"insert into tasks ({names}) values ({marks}) returning id", *columns.values())


# --- the whole API on a real database -------------------------------------------------------------------------------

TEST_DOMAIN = "t.test"


class Api:
    """The API on a real pool with a fake Supabase Auth. Rows are committed (the API uses its own connections) and
    everything made under TEST_DOMAIN is removed afterwards."""

    def __init__(self, client, db, auth):
        self.client, self.db, self.auth = client, db, auth

    async def add_member(self, name, role, *, can_sign_in=True, job_title=None, login=True, deactivated=False):
        """A team member who (by default) has a login. Returns (member id, auth user id)."""
        from app.services.accounts import initials_of

        auth_id = uuid4() if login else None
        title = job_title or {"admin": "Office Operator", "manager": "Project Manager"}.get(role, "Field Coordinator")
        member_id = await self.db.fetchval(
            """insert into team_members
                 (name, initials, email, job_title, app_role, can_sign_in, auth_user_id, deactivated_at)
               values ($1, $2, $3, $4, $5, $6, $7, case when $8 then now() end) returning id""",
            name,
            initials_of(name),
            f"{name.split()[0].lower()}-{uuid4().hex[:6]}@{TEST_DOMAIN}",
            title,
            role,
            can_sign_in and not deactivated,
            auth_id,
            deactivated,
        )
        return member_id, auth_id

    async def add_photo(self, *, has_waste=True, kind="report", by=None):
        """A photo as the upload step leaves it: stored, scanned and not yet attached to anything. Returns its id."""
        path = f"test/{uuid4().hex}.jpg"
        media_id = await self.db.fetchval(
            """insert into media (bucket, path, kind, mime, bytes, sha256, uploaded_by)
               values ('media', $1, $2, 'image/jpeg', 1000, $3, $4) returning id""",
            path, kind, uuid4().hex * 2, by,
        )  # fmt: skip
        if kind == "report":
            await self.db.execute(
                """insert into waste_analyses (media_id, model, model_version, has_waste, score)
                   values ($1, 'test', '0', $2, $3)""",
                media_id, has_waste, 0.9 if has_waste else 0.1,
            )  # fmt: skip
        return media_id

    async def add_site(self, slug="zz-test-lake", name="Test Lake", **extra):
        """A lake straight in the table (ids start 'zz-' so teardown finds them)."""
        await self.db.execute(
            """insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status)
               values ($1, $2, 'Test, Dhaka', 'lake', 12.5, ST_GeomFromText($3, 4326),
                       ST_SetSRID(ST_MakePoint(90.405, 23.805), 4326), '[23.80, 90.40, 23.81, 90.41]', $4)""",
            slug, name, SQUARE, extra.get("base_status", "needs_review"),
        )  # fmt: skip
        return slug

    def headers(self, auth_id):
        from tests.helpers import hs256

        return {"Authorization": f"Bearer {hs256(auth_id)}"}

    async def events(self, member_id):
        rows = await self.db.fetch("select action from account_events where member_id = $1 order by id", member_id)
        return [row["action"] for row in rows]

    async def member_by_email(self, email):
        return await self.db.fetchrow("select * from team_members where email = $1", email)


@pytest_asyncio.fixture
async def api():
    from app.core.config import Settings
    from app.db.pool import create_pool
    from app.main import create_app
    from tests.helpers import SECRET, FakeAuth

    settings = Settings(_env_file=None, database_url=URL, supabase_jwt_secret=SECRET)
    pool = await create_pool(settings, max_size=4)
    app = create_app(settings, pool=pool)
    auth = app.state.auth_admin = FakeAuth()
    transport = httpx.ASGITransport(
        app=app, raise_app_exceptions=False
    )  # an unexpected error is a 500, as in production
    client = httpx.AsyncClient(transport=transport, base_url="http://test")
    connection = await asyncpg.connect(URL)
    # The API commits its rows, and with them the id counters. The rollback-based tests expect the counters where the
    # seed left them (RPT-001 next), so put them back afterwards.
    counters = {row["prefix"]: row["last_value"] for row in await connection.fetch("select * from id_counters")}
    api = Api(client, connection, auth)
    api.app = app
    yield api
    await purge_test_data(connection)
    await connection.execute("delete from id_counters where prefix <> all($1)", list(counters))
    for prefix, last_value in counters.items():
        await connection.execute("update id_counters set last_value = $2 where prefix = $1", prefix, last_value)
    await connection.close()
    await client.aclose()
    await pool.close()


async def purge_test_data(connection) -> None:
    """Removes what the API tests made: everything tied to a test member (email at TEST_DOMAIN) or a 'zz-' lake."""
    like = f"%@{TEST_DOMAIN}"
    members = "select id from team_members where email like $1"
    sites = f"select id from sites where id like 'zz-%' or id = 'acct-test-site' or created_by in ({members})"
    tasks = f"select id from tasks where assignee_id in ({members}) or site_id in ({sites})"
    reports = f"select id from community_reports where reporter_email like $1 or entered_by in ({members}) or site_id in ({sites})"
    # Volunteers: their certificates, assignments, requests, sites and form go before the people and tasks they point at.
    for table in ("certificates", "volunteer_assignments", "volunteer_requests", "volunteer_sites"):
        column = "volunteer_id" if table in ("certificates", "volunteer_assignments") else "member_id"
        await connection.execute(f"delete from {table} where {column} in ({members})", like)
    await connection.execute(f"delete from volunteer_profiles where member_id in ({members})", like)
    # Emails queued by the tests' changes, and the history rows the tests' deliveries wrote (the seed's have no kind).
    await connection.execute("delete from jobs where type = 'send_email'")
    await connection.execute("delete from notification_logs where kind is not null")
    # Photos the upload step scanned (by the test detector) are removed with their marked-up copies.
    scanned = "select media_id from waste_analyses where model = 'test-detector'"
    marked = (
        "select annotated_media_id from waste_analyses where model = 'test-detector' and annotated_media_id is not null"
    )
    leftovers = [
        r["id"] for r in await connection.fetch(f"select id from media where id in ({scanned}) or id in ({marked})")
    ]
    await connection.execute(
        "delete from waste_analyses where model = 'test-detector' or media_id in (select id from media where path like 'test/%')"
    )
    await connection.execute("delete from media where id = any($1)", leftovers)
    subs = f"select id from task_submissions where task_id in ({tasks})"
    await connection.execute(f"delete from task_submission_media where submission_id in ({subs})", like)
    await connection.execute(f"delete from task_submissions where task_id in ({tasks})", like)
    await connection.execute(f"delete from site_budget_changes where site_id in ({sites})", like)
    for table in ("task_activity", "task_comments", "task_budget_topups", "cleanup_checks", "expenses"):
        await connection.execute(f"delete from {table} where task_id in ({tasks})", like)
    await connection.execute(f"delete from expenses where site_id in ({sites})", like)
    meetings = f"select id from meetings where organizer_id in ({members}) or task_id in ({tasks})"
    await connection.execute(
        f"delete from notification_logs where meeting_id in ({meetings}) or task_id in ({tasks})", like
    )
    for table in ("meeting_attendees", "meeting_guests"):
        await connection.execute(f"delete from {table} where meeting_id in ({meetings})", like)
    await connection.execute(f"delete from meetings where id in ({meetings})", like)
    await connection.execute(f"delete from tasks where id in ({tasks})", like)
    await connection.execute(f"delete from report_history where report_id in ({reports})", like)
    await connection.execute(
        f"delete from media where linked_table = 'community_reports' and linked_id in ({reports})", like
    )
    await connection.execute(f"delete from community_reports where id in ({reports})", like)
    for table in ("site_decisions", "site_budget_changes", "site_budgets"):
        await connection.execute(f"delete from {table} where site_id in ({sites})", like)
    await connection.execute(f"delete from comparisons where site_id in ({sites})", like)
    await connection.execute(f"delete from satellite_observations where site_id in ({sites})", like)
    await connection.execute(f"delete from satellite_scenes where site_id in ({sites})", like)
    await connection.execute(
        "delete from doc_entities"
    )  # the lakes and authorities the tests' documents were tagged with
    await connection.execute(f"delete from sites where id in ({sites})", like)
    await connection.execute(f"delete from media where uploaded_by in ({members}) or path like 'test/%'", like)
    await connection.execute(f"delete from user_inbox_state where member_id in ({members})", like)
    await connection.execute(f"delete from account_events where member_id in ({members})", like)
    # Documents the tests added (their passages go with them), the jobs that read them, and the assistant chats.
    await connection.execute(f"delete from documents where added_by in ({members})", like)
    await connection.execute("delete from jobs where type in ('ingest_document', 'extract_graph')")
    conversations = f"select id from assistant_conversations where member_id in ({members})"
    await connection.execute(f"delete from assistant_messages where conversation_id in ({conversations})", like)
    await connection.execute(f"delete from assistant_conversations where member_id in ({members})", like)
    # The /docs page's sections, team and settings: the API commits them, so put the page back as a first run finds it.
    await connection.execute("delete from docs_sections")
    await connection.execute("delete from docs_team")
    await connection.execute(
        "update docs_settings set enabled = true, visible_from = null, visible_until = null, updated_by = null"
    )
    await connection.execute("delete from team_members where email like $1", like)
