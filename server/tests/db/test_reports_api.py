"""Community reports through the real API and database: the public form, staff entry, review and what residents see."""

from datetime import datetime, timedelta

import pytest

from app.core.clock import today_in_dhaka

BANK = {"lat": 23.8005, "lon": 90.4006}  # inside the square from add_site (90.40-90.41, 23.80-23.81)
NOWHERE = {"lat": 23.9500, "lon": 90.2000}  # outside every lake


def form(photos, **changes):
    body = {
        "category": "waste_dumping",
        "description": "Plastic bags and household waste piled along the north bank.",
        "location": BANK,
        "observed_at": today_in_dhaka().isoformat(),
        "reporter_name": "Karim Hossain",
        "reporter_email": "karim@t.test",
        "photo_ids": [str(photo) for photo in photos],
    }
    body.update(changes)
    return body


async def submit(api, photos, **changes):
    return await api.client.post("/api/v1/public/reports", json=form(photos, **changes))


async def manager(api):
    return await api.add_member("Nusrat Jahan", "manager")


async def review(api, auth, report_id, status, note=None):
    return await api.client.post(
        f"/api/v1/reports/{report_id}/review", json={"status": status, "note": note}, headers=api.headers(auth)
    )


# --- the public form ---------------------------------------------------------------------------------------------------


async def test_a_resident_reports_a_problem_with_a_photo_that_shows_waste(api):
    site = await api.add_site()
    photo = await api.add_photo()
    response = await submit(api, [photo])
    body = response.json()
    assert response.status_code == 201, body
    assert body["id"].startswith("RPT-") and body["stage"] == "submitted"
    assert body["site_id"] == site and body["site_name"] == "Test Lake"  # placed by the server from the pin
    assert len(body["tracking_token"]) >= 30
    row = await api.db.fetchrow("select * from community_reports where id = $1", body["id"])
    assert row["status"] == "pending" and row["submitted_via"] == "web" and row["has_photo_evidence"] is True
    assert row["tracking_token_hash"] != body["tracking_token"]  # only a hash is stored
    media = await api.db.fetchrow("select linked_table, linked_id, attached_at from media where id = $1", photo)
    assert (media["linked_table"], media["linked_id"]) == ("community_reports", body["id"]) and media["attached_at"]
    history = await api.db.fetch("select status, note from report_history where report_id = $1", body["id"])
    assert [(h["status"], h["note"]) for h in history] == [("pending", "Report submitted")]


async def test_a_pin_outside_every_lake_makes_a_location_based_report(api):
    await api.add_site()
    body = (await submit(api, [await api.add_photo()], location=NOWHERE)).json()
    assert body["site_id"] is None and body["site_name"] is None


@pytest.mark.parametrize(
    "case, changes, code",
    [
        ("short description", {"description": "Too short"}, "description_short"),
        ("future date", {"observed_at": (today_in_dhaka() + timedelta(days=1)).isoformat()}, "date_in_future"),
        ("no photos", {"photo_ids": []}, "photo_needed"),
        ("unknown photo", {"photo_ids": ["00000000-0000-4000-8000-000000000999"]}, "photo_missing"),
    ],
)
async def test_the_form_refuses_what_the_dialog_refuses(api, case, changes, code):
    photo = await api.add_photo()
    response = await submit(api, [photo], **changes)
    assert response.status_code == 422 and response.json()["error"]["code"] == code, case
    assert await api.db.fetchval("select count(*) from community_reports where reporter_email = 'karim@t.test'") == 0


async def test_a_report_whose_photos_show_no_waste_is_rejected(api):
    clean = await api.add_photo(has_waste=False)
    response = await submit(api, [clean])
    assert response.status_code == 422 and response.json()["error"]["code"] == "no_waste_in_photos"
    # One photo that does show waste is enough, even next to one that does not.
    waste = await api.add_photo(has_waste=True)
    assert (await submit(api, [clean, waste])).status_code == 201


async def test_a_photo_cannot_be_used_twice_or_be_a_wrong_kind(api):
    photo = await api.add_photo()
    assert (await submit(api, [photo])).status_code == 201
    again = await submit(api, [photo])
    assert again.status_code == 422 and again.json()["error"]["code"] == "photo_missing"
    receipt = await api.add_photo(kind="receipt")
    assert (await submit(api, [receipt])).json()["error"]["code"] == "photo_missing"


async def test_at_most_three_photos(api):
    photos = [await api.add_photo() for _ in range(4)]
    assert (await submit(api, photos)).status_code == 422


# --- what the public sees --------------------------------------------------------------------------------------------


async def test_the_public_list_hides_the_reporter_and_rejected_reports(api):
    _, boss = await manager(api)
    await api.add_site()
    kept = (await submit(api, [await api.add_photo()])).json()["id"]
    rejected = (await submit(api, [await api.add_photo()])).json()["id"]
    assert (await review(api, boss, rejected, "rejected", "Not at this lake")).status_code == 200

    listed = (await api.client.get("/api/v1/public/reports")).json()
    ours = {report["id"]: report for report in listed if report["id"] in (kept, rejected)}
    assert list(ours) == [kept]
    text = str(ours[kept])
    for secret in ("Karim", "karim@t.test", "description", "reporter"):
        assert secret not in text
    assert ours[kept]["stage"] == "submitted" and ours[kept]["category"] == "waste_dumping"
    assert len(ours[kept]["photo_ids"]) == 1
    assert (await api.client.get(f"/api/v1/public/reports/{kept}")).status_code == 200
    assert (await api.client.get(f"/api/v1/public/reports/{rejected}")).status_code == 404
    assert (await api.client.get("/api/v1/public/reports/RPT-99999")).status_code == 404


async def test_the_public_map_shows_each_lake_with_its_group(api):
    site = await api.add_site()
    lakes = {lake["id"]: lake for lake in (await api.client.get("/api/v1/public/sites")).json()}
    lake = lakes[site]
    assert lake["public_group"] == "attention" and lake["name"] == "Test Lake"
    assert len(lake["outline"]) == 4 and lake["center"] == [23.805, 90.405]
    assert "planned_budget" not in lake and "review_note" not in lake


async def test_a_resident_follows_their_report_with_the_tracking_token(api):
    _, boss = await manager(api)
    await api.add_site()
    mine = (await submit(api, [await api.add_photo()])).json()
    other = (await submit(api, [await api.add_photo()])).json()
    path = "/api/v1/public/reports/mine"
    assert (await api.client.get(path, params={"tokens": mine["tracking_token"]})).json() == [
        {"id": mine["id"], "stage": "submitted", "note": None}
    ]
    await review(api, boss, mine["id"], "under_review", "We are checking the photos")
    both = (
        await api.client.get(path, params={"tokens": f"{mine['tracking_token']},{other['tracking_token']},nonsense"})
    ).json()
    assert {item["id"]: (item["stage"], item["note"]) for item in both} == {
        mine["id"]: ("under_review", "We are checking the photos"),
        other["id"]: ("submitted", None),
    }
    assert (await api.client.get(path, params={"tokens": "nonsense"})).json() == []
    assert (await api.client.get(path)).json() == []


# --- staff entry -------------------------------------------------------------------------------------------------------


async def test_the_manager_enters_a_report_for_a_resident_without_a_photo(api):
    member, boss = await manager(api)
    body = {k: v for k, v in form([]).items() if k != "photo_ids"}
    response = await api.client.post("/api/v1/reports", json=body, headers=api.headers(boss))
    created = response.json()
    assert response.status_code == 201 and created["tracking_token"] is None  # the resident quotes the report id
    report = (await api.client.get("/api/v1/reports", headers=api.headers(boss))).json()[0]
    assert report["id"] == created["id"]
    assert report["submitted_via"] == "staff" and report["entered_by"] == "Nusrat Jahan"
    assert (
        report["has_photo_evidence"] is False
        and report["history"][0]["note"] == "Entered by Nusrat Jahan for a resident"
    )


async def test_a_staff_entry_with_a_photo_that_shows_waste_has_photo_evidence(api):
    _, boss = await manager(api)
    photo = await api.add_photo()
    created = (await api.client.post("/api/v1/reports", json=form([photo]), headers=api.headers(boss))).json()
    report = (await api.client.get("/api/v1/reports", headers=api.headers(boss))).json()[0]
    assert (
        report["id"] == created["id"] and report["has_photo_evidence"] is True and report["photo_ids"] == [str(photo)]
    )


async def test_only_the_manager_uses_the_staff_endpoints(api):
    _, boss = await api.add_member("Root Admin", "admin")
    _, worker = await api.add_member("Rahim Uddin", "coordinator")
    for who in (boss, worker):
        headers = api.headers(who)
        assert (await api.client.get("/api/v1/reports", headers=headers)).status_code == 403
        assert (await api.client.post("/api/v1/reports", json=form([]), headers=headers)).status_code == 403
        review_body = {"status": "verified"}
        assert (
            await api.client.post("/api/v1/reports/RPT-001/review", json=review_body, headers=headers)
        ).status_code == 403
    assert (await api.client.get("/api/v1/reports")).status_code == 401


async def test_the_manager_sees_the_reporter_and_pending_reports_come_first(api):
    _, boss = await manager(api)
    first = (await submit(api, [await api.add_photo()])).json()["id"]
    second = (await submit(api, [await api.add_photo()])).json()["id"]
    await review(api, boss, first, "rejected", "Not at this lake")
    listed = [
        r
        for r in (await api.client.get("/api/v1/reports", headers=api.headers(boss))).json()
        if r["id"] in (first, second)
    ]
    assert [r["id"] for r in listed] == [second, first]  # the pending one before the rejected one, though older
    assert listed[0]["reporter"] == {"name": "Karim Hossain", "contact": None, "email": "karim@t.test"}


# --- review ------------------------------------------------------------------------------------------------------------


async def test_the_review_walks_a_report_through_its_states_and_keeps_history(api):
    _, boss = await manager(api)
    report = (await submit(api, [await api.add_photo()])).json()["id"]
    assert (await review(api, boss, report, "under_review")).json()["status"] == "under_review"
    verified = (await review(api, boss, report, "verified", "Photos match the place")).json()
    assert verified["status"] == "verified" and verified["stage"] == "verified"
    assert [(h["status"], h["by"]) for h in verified["history"]] == [
        ("pending", "Reporter"),
        ("under_review", "Nusrat Jahan"),
        ("verified", "Nusrat Jahan"),
    ]


async def test_rejecting_needs_a_reason_and_can_be_reopened(api):
    _, boss = await manager(api)
    report = (await submit(api, [await api.add_photo()])).json()["id"]
    refused = await review(api, boss, report, "rejected", "no")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "reason_needed"
    assert await api.db.fetchval("select status from community_reports where id = $1", report) == "pending"
    assert (await review(api, boss, report, "rejected", "Not at this lake")).json()["stage"] == "rejected"
    assert (await review(api, boss, report, "under_review")).json()["status"] == "under_review"


@pytest.mark.parametrize("path", [("verified", "pending"), ("rejected", "verified"), ("under_review", "pending")])
async def test_a_move_the_flow_does_not_have_is_a_409(api, path):
    _, boss = await manager(api)
    report = (await submit(api, [await api.add_photo()])).json()["id"]
    if path[0] == "verified":
        await review(api, boss, report, "verified")
    elif path[0] == "rejected":
        await review(api, boss, report, "rejected", "Not at this lake")
    else:
        await review(api, boss, report, "under_review")
    response = await review(api, boss, report, path[1], "x" * 6)
    assert response.status_code == 409 and response.json()["error"]["code"] == "bad_move"


async def test_a_report_with_no_photo_cannot_be_verified_until_a_field_check_is_done(api):
    _, boss = await manager(api)
    site = await api.add_site()
    body = {k: v for k, v in form([]).items() if k != "photo_ids"}
    report = (await api.client.post("/api/v1/reports", json=body, headers=api.headers(boss))).json()["id"]
    await review(api, boss, report, "under_review")
    refused = await review(api, boss, report, "verified")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "field_check_needed"
    await api.db.execute(
        "insert into tasks (id, title, site_id, report_id, origin, status, completed_at) "
        "values ('ZZ-1', 'Field check', $1, $2, 'report', 'completed', now())",
        site, report,
    )  # fmt: skip
    assert (await review(api, boss, report, "verified")).json()["status"] == "verified"
    # A report with no photo can still be rejected without a field check.


async def test_the_resident_stage_follows_the_linked_task(api):
    _, boss = await manager(api)
    site = await api.add_site()
    created = (await submit(api, [await api.add_photo()])).json()
    report = created["id"]
    await review(api, boss, report, "verified")
    await api.db.execute(
        "insert into tasks (id, title, site_id, report_id, origin) values ('ZZ-2', 'Clear the bank', $1, $2, 'report')",
        site,
        report,
    )
    mine = lambda: api.client.get("/api/v1/public/reports/mine", params={"tokens": created["tracking_token"]})  # noqa: E731
    assert (await mine()).json()[0]["stage"] == "action_taken"
    await api.db.execute(
        "update tasks set status = 'completed', completed_at = now(), resolution = '{\"outcome\": \"resolved\"}' where id = 'ZZ-2'"
    )
    assert (await mine()).json()[0]["stage"] == "resolved"


async def test_an_unknown_report_is_a_404(api):
    _, boss = await manager(api)
    assert (await review(api, boss, "RPT-99999", "verified")).status_code == 404


# --- tasks from a report -----------------------------------------------------------------------------------------------


async def assignee(api):
    return await api.add_member("Rahim Uddin", "coordinator")


def draft(coord_id, **changes):
    from datetime import timedelta as days

    values = {
        "title": "Clear the north bank",
        "assignee_id": str(coord_id),
        "due_date": (today_in_dhaka() + days(days=7)).isoformat(),
        "estimated_cost": 4500,
    }
    values.update(changes)
    return values


async def test_a_review_can_verify_and_assign_in_one_step(api):
    _, boss = await manager(api)
    coord, _ = await assignee(api)
    site = await api.add_site()
    report = (await submit(api, [await api.add_photo()])).json()["id"]
    response = await api.client.post(
        f"/api/v1/reports/{report}/review",
        json={"status": "verified", "note": "Matches the photos", "task": draft(coord)},
        headers=api.headers(boss),
    )
    body = response.json()
    assert response.status_code == 200 and body["status"] == "verified" and body["stage"] == "action_taken"
    assert [(t["title"], t["status"]) for t in body["tasks"]] == [("Clear the north bank", "open")]
    task = await api.db.fetchrow(
        "select site_id, origin, report_id, estimated_cost from tasks where report_id = $1", report
    )
    assert (task["site_id"], task["origin"], task["report_id"], float(task["estimated_cost"])) == (
        site,
        "report",
        report,
        4500,
    )


async def test_if_the_task_cannot_be_created_the_report_does_not_move(api):
    _, boss = await manager(api)
    off, _ = await api.add_member("Sign In Off", "coordinator", can_sign_in=False)
    await api.add_site()
    report = (await submit(api, [await api.add_photo()])).json()["id"]
    response = await api.client.post(
        f"/api/v1/reports/{report}/review",
        json={"status": "verified", "task": draft(off)},
        headers=api.headers(boss),
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == "assignee_not_eligible"
    assert await api.db.fetchval("select status from community_reports where id = $1", report) == "pending"
    assert await api.db.fetchval("select count(*) from report_history where report_id = $1", report) == 1


async def test_a_task_can_be_made_from_an_under_review_report_for_a_field_check(api):
    _, boss = await manager(api)
    coord, _ = await assignee(api)
    site = await api.add_site()
    body = {k: v for k, v in form([]).items() if k != "photo_ids"}
    report = (await api.client.post("/api/v1/reports", json=body, headers=api.headers(boss))).json()["id"]
    path = f"/api/v1/reports/{report}/tasks"
    early = await api.client.post(path, json=draft(coord), headers=api.headers(boss))
    assert early.status_code == 409 and early.json()["error"]["code"] == "report_not_reviewed"
    await review(api, boss, report, "under_review")
    made = await api.client.post(path, json=draft(coord, title="Field check of the bank"), headers=api.headers(boss))
    assert made.status_code == 201 and made.json()["report_id"] == report and made.json()["site_id"] == site


async def test_a_report_outside_every_lake_needs_the_task_to_name_one(api):
    _, boss = await manager(api)
    coord, _ = await assignee(api)
    site = await api.add_site()
    report = (await submit(api, [await api.add_photo()], location=NOWHERE)).json()["id"]
    await review(api, boss, report, "under_review")
    path = f"/api/v1/reports/{report}/tasks"
    missing = await api.client.post(path, json=draft(coord), headers=api.headers(boss))
    assert missing.status_code == 422 and missing.json()["error"]["code"] == "site_needed"
    named = await api.client.post(path, json=draft(coord, site_id=site), headers=api.headers(boss))
    assert named.status_code == 201 and named.json()["site_id"] == site


# --- the WhatsApp update to the resident -------------------------------------------------------------------------------


async def test_the_manager_drafts_a_whatsapp_update_about_the_lake(api):
    await api.add_site()
    report = (await submit(api, [await api.add_photo()])).json()["id"]
    _, boss = await manager(api)
    _, worker = await api.add_member("Rahim Uddin", "coordinator")
    path = f"/api/v1/reports/{report}/reporter-message"
    response = await api.client.post(path, headers=api.headers(boss))
    body = response.json()
    assert response.status_code == 200, body
    assert body["source"] == "template"  # the tests run without a Gemini key
    assert report in body["message"] and "Test Lake" in body["message"]
    assert f"/explore?report={report}" in body["message"]
    assert "Karim" not in body["message"] and "karim@t.test" not in body["message"]
    assert (await api.client.post(path, headers=api.headers(worker))).status_code == 403
    unknown = "/api/v1/reports/RPT-99999/reporter-message"
    assert (await api.client.post(unknown, headers=api.headers(boss))).status_code == 404


# --- the same problem reported twice ---------------------------------------------------------------------------------

NEARBY = {"lat": 23.8005, "lon": 90.4009}  # about 30 m east of BANK


async def join(api, report_id, photos, location=NEARBY, **changes):
    body = {"location": location, "photo_ids": [str(photo) for photo in photos], "reporter_contact": "01712345678"}
    body.update(changes)
    return await api.client.post(f"/api/v1/public/reports/{report_id}/join", json=body)


def without_time(followers):
    assert all(follower["at"] for follower in followers)
    return [{key: value for key, value in follower.items() if key != "at"} for follower in followers]


async def staff_report(api, auth, report_id):
    listed = (await api.client.get("/api/v1/reports", headers=api.headers(auth))).json()
    return next((report for report in listed if report["id"] == report_id), None)


async def test_a_resident_adds_their_photo_to_a_report_of_the_same_problem(api):
    _, boss = await manager(api)
    await api.add_site()
    first = (await submit(api, [await api.add_photo()])).json()
    photo = await api.add_photo()
    response = await join(
        api, first["id"], [photo], reporter_name="Rina Akter", description="  The heap is bigger now.  "
    )
    body = response.json()
    assert response.status_code == 201, body
    assert body["id"] == first["id"] and body["stage"] == "submitted" and body["site_name"] == "Test Lake"
    assert body["tracking_token"] and body["tracking_token"] != first["tracking_token"]
    media = await api.db.fetchrow("select linked_id from media where id = $1", photo)
    assert media["linked_id"] == first["id"]  # the photo is now evidence on the first report
    assert (
        await api.db.fetchval(
            "select count(*) from community_reports where id like 'RPT-%' and site_id = 'zz-test-lake'"
        )
        == 1
    )
    history = await api.db.fetch("select note from report_history where report_id = $1 order by id", first["id"])
    assert [h["note"] for h in history] == ["Report submitted", "Another resident added a photo"]
    # Their own link follows the report, and the manager sees who else is waiting for news.
    mine = await api.client.get("/api/v1/public/reports/mine", params={"tokens": body["tracking_token"]})
    assert [item["id"] for item in mine.json()] == [first["id"]]
    staff = await staff_report(api, boss, first["id"])
    assert without_time(staff["followers"]) == [
        {"name": "Rina Akter", "contact": "01712345678", "email": None, "description": "The heap is bigger now."}
    ]
    assert len(staff["photo_ids"]) == 2


async def test_joining_needs_a_waste_photo_an_open_report_close_by(api):
    _, boss = await manager(api)
    await api.add_site()
    first = (await submit(api, [await api.add_photo()])).json()
    too_far = await join(api, first["id"], [await api.add_photo()], location=NOWHERE)
    assert too_far.status_code == 422 and too_far.json()["error"]["code"] == "too_far"
    clean = await join(api, first["id"], [await api.add_photo(has_waste=False)])
    assert clean.status_code == 422 and clean.json()["error"]["code"] == "no_waste_in_photos"
    assert (await join(api, "RPT-99999", [await api.add_photo()])).status_code == 404
    await review(api, boss, first["id"], "rejected", "Not on the lake")
    closed = await join(api, first["id"], [await api.add_photo()])
    assert closed.status_code == 422 and closed.json()["error"]["code"] == "report_closed"


async def test_a_different_problem_close_by_is_flagged_for_the_manager(api):
    _, boss = await manager(api)
    await api.add_site()
    first = (await submit(api, [await api.add_photo()])).json()
    second = (await submit(api, [await api.add_photo()], possible_duplicate_of=first["id"])).json()
    unknown = (await submit(api, [await api.add_photo()], possible_duplicate_of="RPT-99999")).json()
    assert (await staff_report(api, boss, second["id"]))["possible_duplicate_of"] == first["id"]
    assert (await staff_report(api, boss, unknown["id"]))["possible_duplicate_of"] is None  # only a real report


async def test_the_manager_merges_a_duplicate_and_nothing_the_resident_sent_is_lost(api):
    _, boss = await manager(api)
    await api.add_site()
    first = (await submit(api, [await api.add_photo()])).json()
    photo = await api.add_photo()
    second = (await submit(api, [photo], possible_duplicate_of=first["id"], reporter_contact="01812345678")).json()
    response = await api.client.post(
        f"/api/v1/reports/{second['id']}/merge", json={"into": first["id"]}, headers=api.headers(boss)
    )
    body = response.json()
    assert response.status_code == 200, body
    assert body["id"] == first["id"] and len(body["photo_ids"]) == 2
    # The merged report's reporter, with what they wrote and when they sent it.
    sent_at = await api.db.fetchval("select created_at from community_reports where id = $1", second["id"])
    assert without_time(body["followers"]) == [
        {
            "name": "Karim Hossain",
            "contact": "01812345678",
            "email": "karim@t.test",
            "description": "Plastic bags and household waste piled along the north bank.",
        }
    ]
    assert datetime.fromisoformat(body["followers"][0]["at"]) == sent_at
    assert body["history"][-1]["note"] == f"{second['id']} was merged into this report"
    row = await api.db.fetchrow("select status, merged_into from community_reports where id = $1", second["id"])
    assert (row["status"], row["merged_into"]) == ("rejected", first["id"])
    assert (await api.db.fetchval("select linked_id from media where id = $1", photo)) == first["id"]
    # The merged report leaves the manager's list and the public one; its tracking link now shows the first report.
    assert await staff_report(api, boss, second["id"]) is None
    public = [report["id"] for report in (await api.client.get("/api/v1/public/reports")).json()]
    assert second["id"] not in public and first["id"] in public
    mine = await api.client.get("/api/v1/public/reports/mine", params={"tokens": second["tracking_token"]})
    assert [item["id"] for item in mine.json()] == [first["id"]]


@pytest.mark.parametrize(("has_waste", "backed"), [(False, False), (True, True)])
async def test_merging_backs_a_waste_report_only_with_a_photo_that_shows_waste(api, has_waste, backed):
    _, boss = await manager(api)
    await api.add_site()
    # Phoned in by a resident, so it has no photo and needs a field check before it can be verified.
    waste = (await api.client.post("/api/v1/reports", json=form([]), headers=api.headers(boss))).json()
    other = (await submit(api, [await api.add_photo(has_waste=has_waste)], category="water_pollution")).json()
    merged = await api.client.post(
        f"/api/v1/reports/{other['id']}/merge", json={"into": waste["id"]}, headers=api.headers(boss)
    )
    assert merged.status_code == 200, merged.text
    assert len(merged.json()["photo_ids"]) == 1  # the photo moves over either way
    verified = await review(api, boss, waste["id"], "verified")
    assert (verified.status_code == 200) is backed, verified.text
    if not backed:
        assert verified.json()["error"]["code"] == "field_check_needed"


async def test_a_merge_needs_two_open_reports_and_no_task_on_the_duplicate(api):
    _, boss = await manager(api)
    _, worker = await api.add_member("Sabbir Rahman", "coordinator")
    site = await api.add_site()
    first = (await submit(api, [await api.add_photo()])).json()["id"]
    second = (await submit(api, [await api.add_photo()])).json()["id"]

    async def merge(child, into, auth=boss):
        return await api.client.post(f"/api/v1/reports/{child}/merge", json={"into": into}, headers=api.headers(auth))

    assert (await merge(second, first, worker)).status_code == 403
    assert (await merge(second, second)).json()["error"]["code"] == "same_report"
    assert (await merge(second, "RPT-99999")).status_code == 404
    await api.db.execute(
        "insert into tasks (id, title, site_id, report_id, origin) values ('ZZ-3', 'Check the bank', $1, $2, 'report')",
        site,
        second,
    )
    assert (await merge(second, first)).json()["error"]["code"] == "has_tasks"
    await review(api, boss, first, "rejected", "Not on the lake")
    assert (await merge(second, first)).json()["error"]["code"] == "report_closed"
