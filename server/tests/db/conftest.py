"""Tests in this folder run against a real Postgres with every migration applied.

    bash scripts/with_test_db.sh python -m pytest -q tests/db

Without TEST_DATABASE_URL (that script sets it) they skip, so a plain `pytest` still works without Docker.
Each test runs inside a transaction that is rolled back, so tests never see each other's rows.
"""

import os

import asyncpg
import pytest
import pytest_asyncio

URL = os.environ.get("TEST_DATABASE_URL")

SQUARE = "POLYGON((90.40 23.80, 90.41 23.80, 90.41 23.81, 90.40 23.81, 90.40 23.80))"


def pytest_collection_modifyitems(config, items):
    if URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL is not set: run bash scripts/with_test_db.sh python -m pytest")
    for item in items:
        if "/tests/db/" in str(item.fspath):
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
