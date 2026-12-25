"""The integrity migration (20260101002600) and the reference lakes (20260101002500), against a real database."""

from datetime import date

import asyncpg
import pytest

from tests.db.conftest import fails, make_member, make_site, make_task

REFERENCE_LAKES = {"gulshan-baridhara-lake", "hatirjheel", "dhanmondi-lake", "ramna-lake", "gol-talab"}


async def test_the_five_reference_lakes_exist_without_the_demo_seed(db):
    # They come from a migration now, so a database that never runs seed.sql has them (the deployment guide says not to).
    rows = await db.fetch("select id from sites where id = any($1)", sorted(REFERENCE_LAKES))
    assert {row["id"] for row in rows} == REFERENCE_LAKES
    assert not await db.fetchval("select count(*) from sites where is_custom and id = any($1)", sorted(REFERENCE_LAKES))


async def test_nan_and_absurd_amounts_are_refused_where_money_is_stored(db):
    site = await make_site(db)
    await fails(
        db,
        "insert into site_budgets (site_id, planned) values ($1, 'NaN')",
        site,
        constraint="site_budgets_planned_sane",
    )
    await fails(
        db,
        "insert into site_budgets (site_id, planned) values ($1, 2000000000)",
        site,
        constraint="site_budgets_planned_sane",
    )
    await db.execute("insert into site_budgets (site_id, planned) values ($1, 999999999.99)", site)
    await fails(
        db,
        "insert into tasks (title, site_id, estimated_cost) values ('Clear it', $1, 'NaN')",
        site,
        constraint="tasks_estimate_sane",
    )


async def test_a_sighting_dated_1950_and_a_deadline_in_9999_are_refused(db):
    site = await make_site(db)
    report = (
        "insert into community_reports (category, description, location, observed_at) values "
        "('waste_dumping', 'Plastic piled up at the edge', ST_SetSRID(ST_MakePoint(90.405, 23.805), 4326)::geography, $1)"
    )
    await fails(db, report, date(1950, 6, 1), constraint="community_reports_observed_sane")
    await fails(
        db,
        "insert into tasks (title, site_id, due_date) values ('Clear it', $1, date '9999-12-31')",
        site,
        constraint="tasks_due_sane",
    )


async def test_an_expense_must_name_the_lake_its_task_is_at(db):
    here, there = await make_site(db, "zz-here", "Here Lake"), await make_site(db, "zz-there", "There Lake")
    task = await make_task(db, here)
    expense = "insert into expenses (task_id, site_id, category, amount, date, description) values ($1, $2, 'labor', 100, current_date, 'Day labour')"
    await db.execute(expense, task, here)
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        async with db.transaction():
            await db.execute(expense, task, there)  # counted under both lakes before; refused now
    # A lake-level expense (no task) is still fine at any lake.
    await db.execute(
        "insert into expenses (site_id, category, amount, date, description) values ($1, 'labor', 50, current_date, 'Lake clean-up')",
        there,
    )


async def test_a_task_can_have_a_before_photo_and_an_after_photo_but_not_the_same_one(db):
    site = await make_site(db)
    task = await make_task(db, site)
    before, after = [
        await db.fetchval(
            "insert into media (bucket, path, kind, mime, bytes, sha256) values ('media', $1, 'completion', 'image/jpeg', 10, $2) returning id",
            f"x/{letter}.jpg",
            letter * 64,
        )
        for letter in "ab"
    ]
    check = (
        "insert into cleanup_checks (task_id, before_media_id, after_media_id, verdict) values ($1, $2, $3, 'cleaned')"
    )
    await db.execute(check, task, before, after)
    await fails(db, check, task, before, before, constraint="cleanup_checks_two_photos")


async def test_one_finding_becomes_one_task_and_one_pair_of_images_one_comparison(db):
    site = await make_site(db)
    indexes = {
        row["indexname"] for row in await db.fetch("select indexname from pg_indexes where schemaname = 'public'")
    }
    # A unique index is created only when the table held no duplicates when the migration ran; on a fresh database it is.
    assert {"comparisons_pair_key", "tasks_one_per_detection", "volunteer_assignments_one_open_lake"} <= indexes, site


async def test_a_volunteer_title_without_a_role_no_longer_slips_through(db):
    await fails(
        db,
        "insert into team_members (name, initials, email, job_title, app_role) values ('Odd One', 'OO', 'odd@example.org', 'Volunteer', null)",
        constraint="volunteer_title_matches_role_strict",
    )
    await make_member(db, "Real Manager")


async def test_the_database_roles_the_web_uses_cannot_read_or_run_anything_in_public(db):
    if not await db.fetchval("select exists (select 1 from pg_roles where rolname = 'anon')"):
        pytest.skip("this database has no anon role")
    for role in ("anon", "authenticated"):
        assert not await db.fetchval(
            "select exists (select 1 from information_schema.role_table_grants where grantee = $1 and table_schema = 'public')",
            role,
        ), f"{role} can still reach a table in public"
        assert not await db.fetchval("select has_function_privilege($1, 'public.next_id(text)', 'execute')", role)
