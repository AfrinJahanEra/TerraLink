from uuid import uuid4

import asyncpg

from app.repositories.team import TeamRepository
from tests.db.conftest import URL, make_member


class Bound:
    """Lets the repository run on the test's own connection, so its rows stay inside the rolled-back transaction."""

    def __init__(self, db):
        self.fetchrow = db.fetchrow


async def test_a_member_is_found_by_their_sign_in_account(db):
    member_id = await make_member(db, can_sign_in=True)
    auth_id = await db.fetchval(
        "update team_members set auth_user_id = gen_random_uuid() where id = $1 returning auth_user_id", member_id
    )

    found = await TeamRepository(Bound(db)).by_auth_user_id(auth_id)
    assert found.id == member_id and found.app_role == "manager" and found.can_sign_in and not found.deactivated


async def test_an_unknown_account_finds_nobody(db):

    assert await TeamRepository(Bound(db)).by_auth_user_id(uuid4()) is None


async def test_lookup_by_email_ignores_case_and_spaces(db):
    member_id = await make_member(db, email="nusrat@example.org")

    found = await TeamRepository(Bound(db)).by_email("  Nusrat@Example.org ")
    assert found.id == member_id


async def test_the_pool_connects_and_decodes_jsonb():
    from app.core.config import Settings
    from app.db.pool import create_pool

    pool = await create_pool(Settings(_env_file=None, database_url=URL), max_size=2)
    try:
        assert await pool.fetchval("select '{\"a\": [1, 2]}'::jsonb") == {"a": [1, 2]}
        assert await pool.fetchval("select $1::jsonb", {"x": 1}) == {"x": 1}
        assert isinstance(pool, asyncpg.Pool)
    finally:
        await pool.close()
