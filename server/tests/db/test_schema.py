import asyncio

import asyncpg

from tests.db.conftest import SQUARE, fails, make_member, make_site, make_task

EXPECTED_TABLES = {
    "id_counters", "team_members", "account_events", "user_inbox_state", "media", "waste_analyses", "sites",
    "site_budgets", "site_budget_changes", "community_reports", "report_history", "tasks", "task_activity",
    "task_comments", "task_submissions", "task_submission_media", "task_budget_topups", "cleanup_checks", "expenses",
    "meetings", "meeting_attendees", "meeting_guests", "notification_logs", "satellite_scenes",
    "satellite_observations", "comparisons", "site_decisions", "satellite_waste_detections", "saved_reports",
    "assistant_conversations", "assistant_messages", "jobs", "report_followers", "volunteer_profiles",
    "volunteer_sites", "volunteer_requests", "volunteer_assignments", "certificates", "access_keys", "documents",
    "document_chunks", "doc_entities", "doc_relations", "document_chunk_tags", "docs_settings", "docs_sections",
    "docs_team",
}  # fmt: skip


async def test_every_table_of_the_plan_exists(db):
    rows = await db.fetch("select tablename from pg_tables where schemaname = 'public'")
    assert {row["tablename"] for row in rows} == EXPECTED_TABLES


async def test_postgis_is_on_and_lake_outlines_are_real_geometry(db):
    site = await make_site(db)
    hectares = await db.fetchval("select round(st_area(boundary::geography) / 10000) from sites where id = $1", site)
    assert hectares == 113
    inside = await db.fetchval(
        "select st_covers(boundary, st_setsrid(st_makepoint(90.405, 23.805), 4326)) from sites where id = $1", site
    )
    assert inside is True


# --- row security ----------------------------------------------------------------------------------------------------


async def test_row_security_is_on_for_every_table(db):
    rows = await db.fetch(
        "select relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity"
    )
    assert rows == []


async def test_the_browser_roles_can_touch_nothing(db):
    for role in ("anon", "authenticated"):
        for table in EXPECTED_TABLES:
            for privilege in ("select", "insert", "update", "delete"):
                allowed = await db.fetchval(
                    "select has_table_privilege($1, $2, $3)", role, f"public.{table}", privilege
                )
                assert not allowed, f"{role} can {privilege} {table}"


# --- readable ids ------------------------------------------------------------------------------------------------------


async def test_ids_count_up_per_prefix(db):
    assert [await db.fetchval("select next_id('RPT')") for _ in range(3)] == ["RPT-001", "RPT-002", "RPT-003"]
    assert await db.fetchval("select next_id('TL')") == "TL-001"
    assert await db.fetchval("select next_id('RPT')") == "RPT-004"


async def test_ids_keep_counting_past_three_digits(db):
    await db.execute("insert into id_counters values ('EXP', 999)")
    assert await db.fetchval("select next_id('EXP')") == "EXP-1000"


async def test_two_people_saving_at_once_never_get_the_same_id():
    """The old browser-only withFreeId could not promise this. Real connections, real commits, no shared transaction."""
    from tests.db.conftest import URL

    connections = [await asyncpg.connect(URL) for _ in range(12)]

    async def five_ids(connection):
        return [await connection.fetchval("select next_id('ZZZ')") for _ in range(5)]

    try:
        batches = await asyncio.gather(*(five_ids(c) for c in connections))
        ids = [one for batch in batches for one in batch]
        assert len(set(ids)) == 60
    finally:
        await connections[0].execute("delete from id_counters where prefix = 'ZZZ'")
        for c in connections:
            await c.close()


# --- team --------------------------------------------------------------------------------------------------------------


async def test_a_new_member_cannot_sign_in(db):
    member = await make_member(db)
    assert await db.fetchval("select can_sign_in from team_members where id = $1", member) is False


async def test_sign_in_needs_a_role(db):
    await fails(
        db,
        "insert into team_members (name, initials, email, job_title, can_sign_in) "
        "values ('No Role', 'NR', 'nr@example.org', 'Office Operator', true)",
        constraint="sign_in_needs_a_role",
    )


async def test_a_deactivated_member_cannot_sign_in(db):
    member = await make_member(db, can_sign_in=True)
    await fails(
        db,
        "update team_members set deactivated_at = now() where id = $1",
        member,
        constraint="deactivated_cannot_sign_in",
    )


async def test_emails_are_unique_ignoring_case_and_stored_lower_case(db):
    await make_member(db, email="a@example.org")
    await fails(db, "select 1 where false") if False else None
    await fails(
        db,
        "insert into team_members (name, initials, email, job_title) values ('Other', 'O', 'a@example.org', 'GIS Analyst')",
        kind=asyncpg.UniqueViolationError,
    )
    await fails(
        db,
        "insert into team_members (name, initials, email, job_title) values ('Loud', 'L', 'A@Example.org', 'GIS Analyst')",
        constraint="team_members_email_check",
    )


async def test_job_titles_roles_availability_and_capacity_are_limited(db):
    base = "insert into team_members (name, initials, email, job_title{c}) values ('Zed Zed', 'ZZ', 'z@example.org', '{t}'{v})"
    await fails(db, base.format(c="", t="Wizard", v=""))
    await fails(db, base.format(c=", app_role", t="GIS Analyst", v=", 'owner'"))
    await fails(db, base.format(c=", availability", t="GIS Analyst", v=", 'asleep'"))
    await fails(db, base.format(c=", capacity", t="GIS Analyst", v=", 21"))
    await fails(db, base.format(c=", capacity", t="GIS Analyst", v=", 0"))


# --- sites -------------------------------------------------------------------------------------------------------------


async def test_site_names_are_unique_ignoring_case(db):
    await make_site(db, "gulshan-lake", "Gulshan Lake")
    await fails(
        db,
        "insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status) "
        "values ('other', 'GULSHAN LAKE', 'x y', 'lake', 5, ST_GeomFromText($1, 4326), "
        "ST_SetSRID(ST_MakePoint(90.4, 23.8), 4326), '[]', 'needs_review')",
        SQUARE,
        kind=asyncpg.UniqueViolationError,
    )


async def test_a_site_needs_a_sensible_slug_type_status_and_area(db):
    point = "ST_SetSRID(ST_MakePoint(90.4, 23.8), 4326)"
    template = (
        "insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status) "
        "values ('{id}', 'Name', 'Place', '{type}', {area}, ST_GeomFromText('{square}', 4326), {point}, '[]', '{status}')"
    )
    ok = dict(id="ok-slug", type="lake", area="1", square=SQUARE, point=point, status="no_change")
    for bad in (dict(id="Bad Slug"), dict(type="ocean"), dict(area="0.001"), dict(status="great")):
        await fails(db, template.format(**{**ok, **bad}))
    await db.execute(template.format(**ok))


async def test_a_lake_outline_must_be_a_polygon_in_wgs84(db):
    await fails(
        db,
        "insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status) "
        "values ('line', 'Line', 'Place', 'lake', 1, ST_GeomFromText('LINESTRING(90 23, 91 24)', 4326), "
        "ST_SetSRID(ST_MakePoint(90.4, 23.8), 4326), '[]', 'no_change')",
        kind=asyncpg.DataError,
    )


# --- reports -----------------------------------------------------------------------------------------------------------

REPORT = (
    "insert into community_reports (category, description, location, observed_at, {extra}) "
    "values ('waste_dumping', $1, ST_SetSRID(ST_MakePoint(90.405, 23.805), 4326)::geography, current_date, {values})"
)


async def test_a_web_report_gets_the_next_report_id_and_starts_pending(db):
    row = await db.fetchrow(
        REPORT.format(extra="submitted_via", values="'web'").replace("insert", "insert", 1)
        + " returning id, status, has_photo_evidence",
        "Plastic bags piled on the north bank",
    )
    assert (row["id"], row["status"], row["has_photo_evidence"]) == ("RPT-001", "pending", True)


async def test_a_report_description_needs_ten_characters(db):
    await fails(db, REPORT.format(extra="submitted_via", values="'web'"), "too short")


async def test_staff_entries_name_the_staff_member_and_web_reports_do_not(db):
    manager = await make_member(db)
    ok = "Resident described a dumping spot"
    await fails(
        db, REPORT.format(extra="submitted_via", values="'staff'"), ok, constraint="staff_entry_names_the_staff_member"
    )
    await fails(
        db,
        REPORT.format(extra="submitted_via, entered_by", values=f"'web', '{manager}'"),
        ok,
        constraint="staff_entry_names_the_staff_member",
    )
    await db.execute(
        REPORT.format(extra="submitted_via, entered_by, has_photo_evidence", values=f"'staff', '{manager}', false"), ok
    )


async def test_a_web_report_cannot_skip_the_photo(db):
    await fails(
        db,
        REPORT.format(extra="submitted_via, has_photo_evidence", values="'web', false"),
        "A report without a photo",
        constraint="web_report_has_photo_evidence",
    )


async def test_a_rejection_must_say_why(db):
    report = await db.fetchval(
        REPORT.format(extra="submitted_via", values="'web'") + " returning id", "Plastic bags on the bank"
    )
    await fails(
        db,
        "insert into report_history (report_id, status, note) values ($1, 'rejected', 'no')",
        report,
        constraint="rejection_has_a_note",
    )
    await db.execute(
        "insert into report_history (report_id, status, note) values ($1, 'rejected', 'Photo is of a different place')",
        report,
    )


# --- tasks -------------------------------------------------------------------------------------------------------------


async def test_a_task_starts_open_with_the_next_task_id(db):
    site = await make_site(db)
    task = await make_task(db, site)
    row = await db.fetchrow("select id, status, priority, origin from tasks where id = $1", task)
    assert tuple(row) == ("TL-001", "open", "Medium", "manual")


async def test_blocked_and_cancelled_tasks_must_give_a_reason(db):
    site = await make_site(db)
    await fails(
        db,
        "insert into tasks (title, site_id, status) values ('Blocked one', $1, 'blocked')",
        site,
        constraint="blocked_needs_a_reason",
    )
    await fails(
        db,
        "insert into tasks (title, site_id, status) values ('Cancelled one', $1, 'cancelled')",
        site,
        constraint="cancelled_needs_a_reason",
    )
    await db.execute(
        "insert into tasks (title, site_id, status, blocked_reason) values ('Blocked one', $1, 'blocked', 'Gate is locked')",
        site,
    )


async def test_a_completed_task_has_a_completion_time(db):
    site = await make_site(db)
    await fails(
        db,
        "insert into tasks (title, site_id, status) values ('Done one', $1, 'completed')",
        site,
        constraint="completed_has_a_time",
    )


async def test_a_task_from_a_report_names_the_report(db):
    site = await make_site(db)
    await fails(
        db,
        "insert into tasks (title, site_id, origin) values ('From a report', $1, 'report')",
        site,
        constraint="origin_report_needs_a_report",
    )


async def test_a_task_cannot_point_at_a_person_who_does_not_exist(db):
    site = await make_site(db)
    await fails(
        db,
        "insert into tasks (title, site_id, assignee_id) values ('Orphan', $1, gen_random_uuid())",
        site,
        kind=asyncpg.ForeignKeyViolationError,
    )


async def test_submission_rounds_are_numbered_per_task_and_never_repeat(db):
    site = await make_site(db)
    coordinator = await make_member(db, "Rahim Uddin", role="coordinator")
    task = await make_task(db, site)
    insert = "insert into task_submissions (task_id, round, summary, submitted_by) values ($1, $2, 'Cleared it', $3)"
    await db.execute(insert, task, 1, coordinator)
    await db.execute(insert, task, 2, coordinator)
    await fails(db, insert, task, 2, coordinator, kind=asyncpg.UniqueViolationError)


async def test_a_returned_submission_needs_a_reason_and_a_reviewer(db):
    site = await make_site(db)
    coordinator = await make_member(db, "Rahim Uddin", role="coordinator")
    manager = await make_member(db)
    task = await make_task(db, site)
    submission = await db.fetchval(
        "insert into task_submissions (task_id, round, summary, submitted_by) values ($1, 1, 'Done', $2) returning id",
        task,
        coordinator,
    )
    await fails(
        db,
        "update task_submissions set decision = 'returned', reviewed_by = $2, reviewed_at = now(), review_note = 'no' where id = $1",
        submission,
        manager,
        constraint="return_has_a_reason",
    )
    await fails(
        db,
        "update task_submissions set decision = 'approved' where id = $1",
        submission,
        constraint="decided_has_a_reviewer",
    )


async def test_proof_photos_are_numbered_one_to_three(db):
    site = await make_site(db)
    coordinator = await make_member(db, "Rahim Uddin", role="coordinator")
    task = await make_task(db, site)
    submission = await db.fetchval(
        "insert into task_submissions (task_id, round, summary, submitted_by) values ($1, 1, 'Done', $2) returning id",
        task,
        coordinator,
    )
    media = await db.fetchval(
        "insert into media (bucket, path, kind, mime, bytes, sha256) values ('media', 'a.jpg', 'completion', 'image/jpeg', 10, repeat('a', 64)) returning id"
    )
    await fails(db, "insert into task_submission_media values ($1, $2, 4)", submission, media)
    await db.execute("insert into task_submission_media values ($1, $2, 1)", submission, media)


# --- expenses and meetings ------------------------------------------------------------------------------------------


EXPENSE = "insert into expenses (site_id, category, amount, date, description{c}) values ($1, '{cat}', {amount}, current_date, 'Boat hire'{v})"


async def test_an_expense_needs_a_known_category_and_a_positive_amount(db):
    site = await make_site(db)
    await fails(db, EXPENSE.format(c="", cat="fun", amount=10, v=""), site)
    await fails(db, EXPENSE.format(c="", cat="labor", amount=0, v=""), site)
    row = await db.fetchrow(
        EXPENSE.format(c="", cat="labor", amount=1500.5, v="") + " returning id, approval_status", site
    )
    assert tuple(row) == ("EXP-001", "pending")


async def test_auto_approved_must_mean_approved_and_a_rejection_needs_a_note(db):
    site = await make_site(db)
    await fails(
        db,
        EXPENSE.format(c=", auto_approved", cat="labor", amount=10, v=", true"),
        site,
        constraint="auto_approved_is_approved",
    )
    manager = await make_member(db)
    rejected = EXPENSE.format(
        c=", approval_status, reviewed_by, reviewed_at, review_note",
        cat="labor",
        amount=10,
        v=f", 'rejected', '{manager}', now(), 'no'",
    )
    await fails(db, rejected, site, constraint="rejection_has_a_note")


async def test_a_meeting_lasts_one_of_the_offered_lengths_and_a_calendar_event_is_saved_once(db):
    organizer = await make_member(db)
    base = "insert into meetings (title, date, start_time, duration_minutes, organizer_id{c}) values ('Weekly sync', current_date, '10:00', {d}, $1{v})"
    await fails(db, base.format(c="", d=50, v=""), organizer)
    await db.execute(base.format(c=", google_event_id", d=45, v=", 'evt-1'"), organizer)
    await fails(
        db, base.format(c=", google_event_id", d=30, v=", 'evt-1'"), organizer, kind=asyncpg.UniqueViolationError
    )


async def test_a_failed_notification_records_why(db):
    await fails(
        db,
        "insert into notification_logs (channel, status) values ('email', 'failed')",
        constraint="failure_has_a_reason",
    )
    await db.execute(
        "insert into notification_logs (channel, status, reason) values ('email', 'failed', 'SMTP refused the address')"
    )


# --- satellite findings ---------------------------------------------------------------------------------------------


async def _observation(db, site):
    scene = await db.fetchval(
        "insert into satellite_scenes (site_id, stac_id, captured_at) values ($1, 'S2A_1', now()) returning id", site
    )
    return await db.fetchval(
        "insert into satellite_observations (site_id, scene_id, method, quality, result) values ($1, $2, 'ndwi', 'good', '{}') returning id",
        site,
        scene,
    )


DETECTION = (
    "insert into satellite_waste_detections (site_id, observation_id, class, geometry, area_m2, pixel_count, mean_prob, max_prob, model_version{c}) "
    "values ($1, $2, '{cls}', ST_GeomFromText('" + SQUARE + "', 4326), 900, 9, {mean}, 0.9, 'segformer_b0@v1'{v})"
)


async def test_a_new_finding_has_no_reviewer_and_a_reviewed_one_must_have_one(db):
    site = await make_site(db)
    observation = await _observation(db, site)
    manager = await make_member(db)
    await db.execute(DETECTION.format(c="", cls="debris", mean=0.8, v=""), site, observation)
    await fails(
        db,
        DETECTION.format(c=", status", cls="debris", mean=0.8, v=", 'confirmed'"),
        site,
        observation,
        constraint="reviewed_means_a_reviewer",
    )
    reviewed = DETECTION.format(
        c=", status, reviewed_by, reviewed_at", cls="debris", mean=0.8, v=f", 'confirmed', '{manager}', now()"
    )
    await db.execute(reviewed, site, observation)


async def test_findings_use_the_three_classes_and_a_mean_cannot_exceed_the_max(db):
    site = await make_site(db)
    observation = await _observation(db, site)
    await fails(db, DETECTION.format(c="", cls="water", mean=0.8, v=""), site, observation)
    await fails(
        db, DETECTION.format(c="", cls="oil", mean=0.95, v=""), site, observation, constraint="mean_not_above_max"
    )


async def test_a_task_from_a_satellite_finding_names_the_finding(db):
    site = await make_site(db)
    await fails(
        db,
        "insert into tasks (title, site_id, origin) values ('From space', $1, 'satellite_waste')",
        site,
        constraint="satellite_origin_needs_a_detection",
    )


async def test_a_site_decision_uses_the_three_outcomes_the_panel_offers(db):
    site = await make_site(db)
    manager = await make_member(db)
    insert = "insert into site_decisions (site_id, status, reason, decided_by) values ($1, '{s}', 'Looks smaller', $2)"
    await fails(db, insert.format(s="no_change"), site, manager)
    await db.execute(insert.format(s="confirmed"), site, manager)


# --- the worker's job queue ------------------------------------------------------------------------------------------


async def test_a_running_job_is_locked_and_a_queued_one_is_not(db):
    await fails(db, "insert into jobs (type, status) values ('x', 'running')", constraint="running_is_locked")
    await db.execute("insert into jobs (type, status, locked_at) values ('x', 'running', now())")


async def test_two_workers_never_claim_the_same_job():
    """FOR UPDATE SKIP LOCKED: while one worker holds a job, the next worker is handed a different one."""
    from tests.db.conftest import URL

    one, two = await asyncpg.connect(URL), await asyncpg.connect(URL)
    try:
        await one.execute("delete from jobs where type = 'skip-locked-test'")
        await one.execute("insert into jobs (type) select 'skip-locked-test' from generate_series(1, 2)")
        claim = "select id from jobs where status = 'queued' and type = 'skip-locked-test' order by id limit 1 for update skip locked"
        async with one.transaction():
            first = await one.fetchval(claim)
            async with two.transaction():
                second = await two.fetchval(claim)
        assert first is not None and second is not None and first != second
    finally:
        await one.execute("delete from jobs where type = 'skip-locked-test'")
        await one.close()
        await two.close()


# --- media -----------------------------------------------------------------------------------------------------------


async def test_a_file_is_attached_to_something_or_to_nothing(db):
    insert = "insert into media (bucket, path, kind, mime, bytes, sha256{c}) values ('media', $1, 'report', 'image/jpeg', 10, repeat('a', 64){v})"
    await db.execute(insert.format(c="", v=""), "loose.jpg")
    await fails(db, insert.format(c=", attached_at", v=", now()"), "half.jpg", constraint="attached_means_linked")
    await fails(db, insert.format(c="", v="").replace("repeat('a', 64)", "'short'"), "bad-hash.jpg")
    await fails(db, insert.format(c="", v=""), "loose.jpg", kind=asyncpg.UniqueViolationError)
