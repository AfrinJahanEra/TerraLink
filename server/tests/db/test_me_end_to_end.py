"""Sign-in to /me against a real database: a real team row, a real token, the real gate."""

import asyncpg
import httpx
import pytest_asyncio

from app.core.config import Settings
from app.db.pool import create_pool
from app.main import create_app
from tests.db.conftest import URL
from tests.helpers import SECRET, hs256


@pytest_asyncio.fixture
async def api():
    """The API on a real pool. Rows are committed (the API uses its own connections), and removed afterwards."""
    pool = await create_pool(Settings(_env_file=None, database_url=URL), max_size=2)
    app = create_app(Settings(_env_file=None, database_url=URL, supabase_jwt_secret=SECRET), pool=pool)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    admin = await asyncpg.connect(URL)
    created = []

    async def add_member(email, role, **fields):
        row = await admin.fetchrow(
            """insert into team_members (name, initials, email, job_title, app_role, can_sign_in, auth_user_id, deactivated_at)
               values ($1, $2, $3, 'Project Manager', $4, $5, gen_random_uuid(), $6) returning id, auth_user_id""",
            fields.get("name", "Test Person"),
            "TP",
            email,
            role,
            fields.get("can_sign_in", True),
            fields.get("deactivated_at"),
        )
        created.append(row["id"])
        return row["auth_user_id"]

    client.add_member = add_member
    yield client
    await admin.execute("delete from team_members where id = any($1)", created)
    await admin.close()
    await client.aclose()
    await pool.close()


async def test_a_team_member_with_sign_in_on_gets_their_profile(api):
    account = await api.add_member("e2e-manager@example.org", "manager", name="End To End")
    response = await api.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256(account)}"})
    assert response.status_code == 200
    assert response.json()["name"] == "End To End" and response.json()["role"] == "manager"


async def test_someone_with_a_valid_token_but_no_team_row_is_refused(api):
    response = await api.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256()}"})
    assert response.status_code == 403 and response.json()["error"]["code"] == "not_on_team"


async def test_turning_sign_in_off_takes_effect_on_the_very_next_request(api):
    account = await api.add_member("e2e-coordinator@example.org", "coordinator", can_sign_in=False)
    response = await api.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256(account)}"})
    assert response.status_code == 403 and response.json()["error"]["code"] == "sign_in_off"
