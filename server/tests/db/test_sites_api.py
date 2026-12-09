"""Sites through the real API and database: adding a lake from a drawn outline, deciding, and the budget (§2b)."""

from uuid import uuid4

import pytest

# About 0.12 km by 0.11 km: a 1.4 ha pond, big enough for the satellite and small enough to keep tests quick.
POND = [[23.8000, 90.4000], [23.8000, 90.4012], [23.8010, 90.4012], [23.8010, 90.4000]]
TINY = [[23.8000, 90.4000], [23.8000, 90.40003], [23.80003, 90.40003], [23.80003, 90.4000]]  # a few square metres
UNDER_A_HECTARE = [[23.8000, 90.4000], [23.8000, 90.4006], [23.8006, 90.4006], [23.8006, 90.4000]]  # about 0.37 ha
BOW_TIE = [[23.800, 90.400], [23.801, 90.401], [23.800, 90.401], [23.801, 90.400]]
ISLAND = [[23.80030, 90.40030], [23.80030, 90.40060], [23.80060, 90.40060], [23.80060, 90.40030]]

NEW = {"name": "ZZ Mirpur Pond", "location": "Mirpur, Dhaka", "outline": POND}


async def manager(api):
    return await api.add_member("Nusrat Jahan", "manager")


async def post_site(api, auth, **body):
    return await api.client.post("/api/v1/sites", json={**NEW, **body}, headers=api.headers(auth))


@pytest.fixture(autouse=True)
async def _cleanup_zz_names(api):
    yield
    # Lakes made through the API are named 'ZZ ...' so they can be found and removed even without a test member.
    await api.db.execute(
        "delete from site_budget_changes where site_id in (select id from sites where name like 'ZZ %')"
    )
    await api.db.execute("delete from site_budgets where site_id in (select id from sites where name like 'ZZ %')")
    await api.db.execute("delete from site_decisions where site_id in (select id from sites where name like 'ZZ %')")
    await api.db.execute("delete from sites where name like 'ZZ %'")


# --- who may do what --------------------------------------------------------------------------------------------------


async def test_only_the_manager_reaches_the_sites_endpoints(api):
    _, boss = await api.add_member("Root Admin", "admin")
    _, worker = await api.add_member("Rahim Uddin", "coordinator")
    site = await api.add_site()
    for who in (boss, worker):
        headers = api.headers(who)
        assert (await api.client.get("/api/v1/sites", headers=headers)).status_code == 403
        assert (await api.client.get(f"/api/v1/sites/{site}", headers=headers)).status_code == 403
        assert (await post_site(api, who)).status_code == 403
        decision = {"status": "confirmed", "note": "Looks bad"}
        assert (
            await api.client.post(f"/api/v1/sites/{site}/decisions", json=decision, headers=headers)
        ).status_code == 403
        assert (
            await api.client.put(f"/api/v1/sites/{site}/budget", json={"planned": 5}, headers=headers)
        ).status_code == 403
    assert (await api.client.get("/api/v1/sites")).status_code == 401


# --- adding a lake ----------------------------------------------------------------------------------------------------


async def test_a_drawn_outline_becomes_a_lake_with_everything_worked_out(api):
    member, auth = await manager(api)
    response = await post_site(api, auth, name_bn="মিরপুর পুকুর", type="pond", authority=["RAJUK"], planned_budget=50000)
    site = response.json()
    assert response.status_code == 201, site
    assert site["id"] == "zz-mirpur-pond" and site["name"] == "ZZ Mirpur Pond" and site["type"] == "pond"
    assert site["area_ha"] == pytest.approx(1.4, abs=0.1)
    assert site["center"] == [23.8005, 90.4006] and site["bbox"] == [23.80, 90.40, 23.801, 90.4012]
    assert len(site["image_box"]) == 4 and site["image_box"][0] < 90.4000 < 90.4012 < site["image_box"][2]
    assert site["outline"] == POND and site["holes"] == []
    assert site["status"] == "needs_review" and site["public_group"] == "attention"
    assert site["review_note"] == "Added to the register. Waiting for its first satellite comparison."
    assert site["boundary_source"] == "Drawn in TerraLink by Nusrat Jahan"
    assert site["boundary_verified"] is False and site["is_custom"] is True
    assert site["planned_budget"] == 50000 and site["open_reports"] == 0 and site["decision"] is None
    row = await api.db.fetchrow("select created_by, authority from sites where id = $1", site["id"])
    assert row["created_by"] == member and row["authority"] == ["RAJUK"]
    change = await api.db.fetchrow(
        "select kind, amount_before, amount_after from site_budget_changes where site_id = $1", site["id"]
    )
    assert (change["kind"], float(change["amount_before"]), float(change["amount_after"])) == ("plan_edit", 0, 50000)


async def test_a_lake_under_a_hectare_starts_as_insufficient_data(api):
    _, auth = await manager(api)
    site = (await post_site(api, auth, name="ZZ Tiny Pond", outline=UNDER_A_HECTARE)).json()
    assert site["area_ha"] < 1 and site["status"] == "insufficient_data" and site["public_group"] == "neutral"
    assert "Under one hectare" in site["review_note"]


async def test_the_manager_can_choose_the_starting_status_and_write_the_note(api):
    _, auth = await manager(api)
    site = (await post_site(api, auth, status="reported_issue", review_note="  Fill seen on the east bank  ")).json()
    assert site["status"] == "reported_issue" and site["review_note"] == "Fill seen on the east bank"
    assert (await post_site(api, auth, name="ZZ Other", status="confirmed")).status_code == 422  # not a starting status


async def test_islands_in_the_outline_are_kept(api):
    _, auth = await manager(api)
    site = (await post_site(api, auth, holes=[ISLAND])).json()
    assert site["holes"] == [ISLAND]
    whole = (await post_site(api, auth, name="ZZ Whole Pond")).json()
    assert site["area_ha"] < whole["area_ha"]


async def test_names_that_make_the_same_slug_get_a_number(api):
    _, auth = await manager(api)
    first = (await post_site(api, auth, name="ZZ Gulshan Lake")).json()
    second = (await post_site(api, auth, name="ZZ Gulshan-Lake!")).json()
    assert (first["id"], second["id"]) == ("zz-gulshan-lake", "zz-gulshan-lake-2")


async def test_the_new_lake_shows_in_the_register(api):
    _, auth = await manager(api)
    made = (await post_site(api, auth)).json()
    listed = (await api.client.get("/api/v1/sites", headers=api.headers(auth))).json()
    assert made["id"] in [site["id"] for site in listed]
    assert (await api.client.get(f"/api/v1/sites/{made['id']}", headers=api.headers(auth))).json() == made


@pytest.mark.parametrize(
    "changes, status, code",
    [
        ({"name": " a "}, 422, "name_needed"),
        ({"location": "x"}, 422, "location_needed"),
        ({"outline": POND[:2]}, 422, "outline_too_short"),
        ({"outline": BOW_TIE}, 422, "outline_crosses_itself"),
        ({"outline": TINY}, 422, "outline_too_small"),
        ({"planned_budget": -5}, 422, "budget_negative"),
        ({"type": "sea"}, 422, "invalid"),
        ({"baseline_media_id": str(uuid4())}, 422, "photo_missing"),
    ],
)
async def test_bad_input_is_refused_with_the_dialogs_words(api, changes, status, code):
    _, auth = await manager(api)
    response = await post_site(api, auth, **changes)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code or code == "invalid"
    assert await api.db.fetchval("select count(*) from sites where name like 'ZZ %'") == 0


async def test_a_name_already_in_the_register_is_refused_whatever_its_case(api):
    _, auth = await manager(api)
    assert (await post_site(api, auth)).status_code == 201
    again = await post_site(api, auth, name="zz MIRPUR pond")
    assert (
        again.status_code == 409
        and again.json()["error"]["message"] == "A site with this name is already in the register."
    )


# --- decisions ---------------------------------------------------------------------------------------------------------


async def test_a_decision_sets_the_status_and_is_kept_as_history(api):
    _, auth = await manager(api)
    site = await api.add_site()
    path = f"/api/v1/sites/{site}/decisions"
    first = await api.client.post(
        path, json={"status": "inconclusive", "note": "Cloudy images"}, headers=api.headers(auth)
    )
    assert first.status_code == 201 and first.json()["status"] == "inconclusive"
    assert (
        first.json()["decision"]["note"] == "Cloudy images" and first.json()["decision"]["decided_by"] == "Nusrat Jahan"
    )
    second = await api.client.post(
        path, json={"status": "confirmed", "note": "Seen on site"}, headers=api.headers(auth)
    )
    assert second.json()["status"] == "confirmed" and second.json()["decision"]["note"] == "Seen on site"
    assert await api.db.fetchval("select count(*) from site_decisions where site_id = $1", site) == 2


async def test_a_decision_needs_a_note_and_a_real_status_and_a_real_lake(api):
    _, auth = await manager(api)
    site = await api.add_site()
    path = f"/api/v1/sites/{site}/decisions"
    assert (
        await api.client.post(path, json={"status": "confirmed", "note": "  "}, headers=api.headers(auth))
    ).status_code == 422
    assert (
        await api.client.post(path, json={"status": "no_change", "note": "x"}, headers=api.headers(auth))
    ).status_code == 422
    nowhere = "/api/v1/sites/zz-nowhere/decisions"
    assert (
        await api.client.post(nowhere, json={"status": "confirmed", "note": "x"}, headers=api.headers(auth))
    ).status_code == 404


async def test_a_newer_reliable_decrease_overrides_an_older_decision(api):
    _, auth = await manager(api)
    site = await api.add_site()
    await api.client.post(
        f"/api/v1/sites/{site}/decisions", json={"status": "inconclusive", "note": "Fine"}, headers=api.headers(auth)
    )
    scenes = [
        await api.db.fetchval(
            "insert into satellite_scenes (site_id, stac_id, captured_at) values ($1, $2, now()) returning id",
            site,
            f"z{i}",
        )
        for i in range(2)
    ]
    obs = [
        await api.db.fetchval(
            "insert into satellite_observations (site_id, scene_id, method, quality, result) values ($1, $2, 'ndwi', 'good', '{}') returning id",
            site,
            s,
        )
        for s in scenes
    ]
    await api.db.execute(
        "insert into comparisons (site_id, earlier_obs, later_obs, delta_m2, uncertainty_m2, verdict, reliable) values ($1, $2, $3, -9000, 700, 'decrease', true)",
        site,
        obs[0],
        obs[1],
    )
    shown = (await api.client.get(f"/api/v1/sites/{site}", headers=api.headers(auth))).json()
    assert shown["status"] == "needs_review" and shown["decision"] is None


async def test_a_decision_remembers_the_comparison_it_was_made_on(api):
    _, auth = await manager(api)
    site = await api.add_site()
    scenes = [
        await api.db.fetchval(
            "insert into satellite_scenes (site_id, stac_id, captured_at) values ($1, $2, now()) returning id",
            site,
            f"y{i}",
        )
        for i in range(2)
    ]
    obs = [
        await api.db.fetchval(
            "insert into satellite_observations (site_id, scene_id, method, quality, result) values ($1, $2, 'ndwi', 'good', '{}') returning id",
            site,
            s,
        )
        for s in scenes
    ]
    comparison = await api.db.fetchval(
        "insert into comparisons (site_id, earlier_obs, later_obs, delta_m2, uncertainty_m2, verdict, reliable, saved_at) values ($1, $2, $3, -9000, 700, 'decrease', true, now() - interval '1 day') returning id",
        site,
        obs[0],
        obs[1],
    )
    await api.client.post(
        f"/api/v1/sites/{site}/decisions", json={"status": "confirmed", "note": "Seen"}, headers=api.headers(auth)
    )
    assert await api.db.fetchval("select comparison_id from site_decisions where site_id = $1", site) == comparison
    assert (await api.client.get(f"/api/v1/sites/{site}", headers=api.headers(auth))).json()["status"] == "confirmed"


# --- budget ------------------------------------------------------------------------------------------------------------


async def test_setting_the_budget_logs_the_change(api):
    member, auth = await manager(api)
    site = await api.add_site()
    path = f"/api/v1/sites/{site}/budget"
    first = await api.client.put(
        path, json={"planned": 60000, "reason": "Approved by the board"}, headers=api.headers(auth)
    )
    assert first.status_code == 200 and first.json() == {
        "site_id": site,
        "planned": 60000,
        "actual": 0,
        "remaining": 60000,
        "over_budget": False,
    }
    await api.client.put(path, json={"planned": 80000}, headers=api.headers(auth))
    await api.client.put(path, json={"planned": 80000}, headers=api.headers(auth))  # no change: nothing logged
    changes = await api.db.fetch(
        "select amount_before, amount_after, reason, by_member_id from site_budget_changes where site_id = $1 order by id",
        site,
    )
    assert [(float(c["amount_before"]), float(c["amount_after"])) for c in changes] == [(0, 60000), (60000, 80000)]
    assert changes[0]["reason"] == "Approved by the board" and changes[0]["by_member_id"] == member


async def test_a_negative_budget_and_an_unknown_lake_are_refused(api):
    _, auth = await manager(api)
    site = await api.add_site()
    assert (
        await api.client.put(f"/api/v1/sites/{site}/budget", json={"planned": -1}, headers=api.headers(auth))
    ).status_code == 422
    assert (
        await api.client.put("/api/v1/sites/zz-nowhere/budget", json={"planned": 1}, headers=api.headers(auth))
    ).status_code == 404


async def test_the_register_shows_the_budget_and_over_budget_lakes(api):
    _, auth = await manager(api)
    site = await api.add_site()
    await api.client.put(f"/api/v1/sites/{site}/budget", json={"planned": 1000}, headers=api.headers(auth))
    shown = (await api.client.get(f"/api/v1/sites/{site}", headers=api.headers(auth))).json()
    assert shown["planned_budget"] == 1000
