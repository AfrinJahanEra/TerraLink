"""The live /docs page through the real API and database (docs/DOCS_MODULE.md): the switch, the schedule, drafts, the team."""

import io
from datetime import UTC, datetime, timedelta

from PIL import Image

from tests.db.conftest import make_task

PUBLIC = "/api/v1/public/docs"
ADMIN = "/api/v1/admin/docs"
HOUR = timedelta(hours=1)


def now():
    return datetime.now(UTC)


def png(size=(800, 500), color="teal"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


async def admin_headers(api):
    _, auth = await api.add_member("Root Admin", "admin")
    return api.headers(auth)


async def settings(api, headers, **body):
    body = {"enabled": True, "visible_from": None, "visible_until": None, **body}
    return await api.client.put(f"{ADMIN}/settings", json=body, headers=headers)


def iso(moment):
    return moment.isoformat()


# --- who can change it -------------------------------------------------------------------------------------------------


async def test_only_the_admin_can_open_the_editor_and_change_anything(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    _, coordinator = await api.add_member("Rahim Uddin", "coordinator")
    admin = await admin_headers(api)
    body = {"enabled": False, "visible_from": None, "visible_until": None}
    assert (await api.client.get(ADMIN)).status_code == 401
    for who in (manager, coordinator):
        headers = api.headers(who)
        assert (await api.client.get(ADMIN, headers=headers)).status_code == 403
        assert (await api.client.put(f"{ADMIN}/settings", json=body, headers=headers)).status_code == 403
        assert (
            await api.client.post(f"{ADMIN}/sections", json={"title": "X", "group": "pitch"}, headers=headers)
        ).status_code == 403
        assert (
            await api.client.post(f"{ADMIN}/team", json={"name": "A", "role": "B", "email": "a@b.co"}, headers=headers)
        ).status_code == 403
    assert (await api.client.get(ADMIN, headers=admin)).status_code == 200
    assert (await api.client.get(PUBLIC)).status_code == 200  # and nobody needed to sign in to read it


# --- the page, as a visitor sees it ------------------------------------------------------------------------------------


async def test_the_page_starts_open_with_the_written_defaults_and_numbers_from_the_real_database(api):
    response = await api.client.get(PUBLIC)
    body = response.json()
    assert response.status_code == 200 and body["settings"]["state"] == "open"
    ids = [section["id"] for section in body["sections"]]
    assert ids[:2] == ["problem", "solution"] and "team" in ids and "changelog" in ids
    assert [s["group"] for s in body["sections"]] == sorted(
        (s["group"] for s in body["sections"]), key=["pitch", "technical"].index
    )
    assert all(
        "draft_body" not in section and "visible" not in section for section in body["sections"]
    )  # nothing unpublished leaks

    live = body["live"]
    assert set(live["stats"]) >= {"sites", "reports", "tasks", "comparisons", "volunteers", "documents"}
    assert all(isinstance(count, int) and count >= 0 for count in live["stats"].values())  # counts, never records
    assert live["api_total"] > 40 and 0 < live["api_public"] < live["api_total"]
    groups = {group["tag"]: group["endpoints"] for group in live["api"]}
    assert {"docs", "public", "tasks"} <= set(groups)
    assert any(e["path"] == "/api/v1/public/docs" and e["access"] == "public" for e in groups["docs"])
    assert any(e["path"].startswith("/api/v1/admin/docs") and e["access"] == "admin" for e in groups["docs"])
    names = {feature["name"] for feature in live["features"]}
    assert "Satellite waste segmentation" in names and all(
        f["status"] in ("live", "not_set_up") for f in live["features"]
    )


async def test_the_weekly_activity_counts_each_record_in_the_week_it_happened(api):
    async def activity():
        live = (await api.client.get(PUBLIC)).json()["live"]
        return live["activity"], {series["key"]: series["counts"] for series in live["activity"]["series"]}

    page, before = await activity()
    assert len(page["weeks"]) == 12 and all(datetime.fromisoformat(week).weekday() == 0 for week in page["weeks"])
    site = await api.add_site("zz-activity-lake", "Activity Lake")
    first = datetime.fromisoformat(page["weeks"][0]).replace(tzinfo=UTC)
    second = timedelta(seconds=1)
    moments = {
        "the first moment of week 0": first,
        "the last second of week 0": first + timedelta(weeks=1) - second,
        "the first moment of week 1": first + timedelta(weeks=1),
        "just before the window": first - second,
    }
    for moment in moments.values():
        await make_task(api.db, site, created_at=moment)
        await api.db.execute(
            """insert into community_reports (site_id, category, description, location, observed_at, created_at)
               values ($1, 'waste_dumping', 'Plastic waste along the bank', ST_GeogFromText('POINT(90.405 23.805)'),
                       current_date, $2)""",
            site, moment,
        )  # fmt: skip
    # Created before the window and completed in week 2: counted once, as completed.
    await make_task(
        api.db, site, created_at=first - HOUR, status="completed", completed_at=first + timedelta(weeks=2, hours=1)
    )
    # Left out of the totals on the page, so left out here too.
    await make_task(api.db, site, created_at=first, status="cancelled", cancel_reason="Not needed any more")
    await api.db.execute(
        """insert into expenses (site_id, category, amount, date, description, created_at)
           values ($1, 'other', 500, current_date, 'Boat hire', $2)""",
        site, first + timedelta(weeks=3),
    )  # fmt: skip

    page, after = await activity()
    grew = {key: [b - a for a, b in zip(before[key], after[key], strict=True)] for key in before}
    assert grew["reports"] == [2, 1] + [0] * 10
    assert grew["tasks_created"] == [2, 1] + [0] * 10
    assert grew["tasks_completed"] == [0, 0, 1] + [0] * 9
    assert grew["expenses"] == [0, 0, 0, 1] + [0] * 8
    assert all(series["total"] == sum(series["counts"]) for series in page["series"])


async def test_what_the_app_holds_shows_up_on_the_page(api):
    before = (await api.client.get(PUBLIC)).json()["live"]["stats"]["sites"]
    await api.add_site("zz-docs-lake", "Docs Lake")
    after = (await api.client.get(PUBLIC)).json()["live"]["stats"]["sites"]
    assert after == before + 1


async def test_the_page_never_shows_a_reporters_details(api):
    admin = await admin_headers(api)
    await api.add_member("Secret Person", "coordinator")
    text = (await api.client.get(PUBLIC)).text
    assert "t.test" not in text and "Secret Person" not in text
    assert (
        "t.test" not in (await api.client.get(ADMIN, headers=admin)).text
    )  # staff emails are not on the page, even for the admin


# --- the switch --------------------------------------------------------------------------------------------------------


async def test_switched_off_the_page_cannot_be_read_but_the_admin_still_can(api):
    admin = await admin_headers(api)
    assert (await settings(api, admin, enabled=False)).json()["state"] == "off"
    response = await api.client.get(PUBLIC)
    assert response.status_code == 403 and response.json()["error"]["code"] == "docs_off"
    assert "sections" not in response.text  # nothing of the page comes back
    assert (await api.client.get(f"{ADMIN}", headers=admin)).json()["settings"]["state"] == "off"
    assert (await settings(api, admin, enabled=True)).json()["state"] == "open"  # and turning it on is immediate
    assert (await api.client.get(PUBLIC)).status_code == 200


# --- the schedule ------------------------------------------------------------------------------------------------------


async def test_the_page_is_visible_only_inside_its_window(api):
    admin = await admin_headers(api)

    soon = await settings(api, admin, visible_from=iso(now() + HOUR), visible_until=iso(now() + 2 * HOUR))
    assert soon.json()["state"] == "not_yet"
    refused = await api.client.get(PUBLIC)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "docs_not_yet"
    assert refused.json()["error"]["details"]["opens_at"] is not None  # the page can say when it opens

    over = await settings(api, admin, visible_from=iso(now() - 2 * HOUR), visible_until=iso(now() - HOUR))
    assert over.json()["state"] == "ended"
    ended = await api.client.get(PUBLIC)
    assert ended.status_code == 403 and ended.json()["error"]["code"] == "docs_ended"

    inside = await settings(api, admin, visible_from=iso(now() - HOUR), visible_until=iso(now() + HOUR))
    assert inside.json()["state"] == "open" and (await api.client.get(PUBLIC)).status_code == 200

    only_start = await settings(api, admin, visible_from=iso(now() - HOUR))
    assert only_start.json()["state"] == "open"


async def test_off_wins_over_a_window_that_includes_now(api):
    admin = await admin_headers(api)
    response = await settings(
        api, admin, enabled=False, visible_from=iso(now() - HOUR), visible_until=iso(now() + HOUR)
    )
    assert response.json()["state"] == "off" and (await api.client.get(PUBLIC)).status_code == 403


async def test_a_window_must_make_sense(api):
    admin = await admin_headers(api)
    backwards = await settings(api, admin, visible_from=iso(now() + HOUR), visible_until=iso(now()))
    assert backwards.status_code == 422 and backwards.json()["error"]["code"] == "docs_window_order"
    no_zone = await settings(api, admin, visible_from="2026-12-20T09:00:00")
    assert no_zone.status_code == 422 and no_zone.json()["error"]["code"] == "docs_window_zone"
    assert (await settings(api, admin, enabled="maybe")).status_code == 422
    assert (await api.client.get(PUBLIC)).status_code == 200  # none of that changed the page


# --- editing the text --------------------------------------------------------------------------------------------------


async def section(api, admin, section_id):
    sections = (await api.client.get(ADMIN, headers=admin)).json()["sections"]
    return next(row for row in sections if row["id"] == section_id)


async def published_body(api, section_id):
    return next(s["body"] for s in (await api.client.get(PUBLIC)).json()["sections"] if s["id"] == section_id)


async def test_a_draft_stays_private_until_it_is_published(api):
    admin = await admin_headers(api)
    original = await published_body(api, "vision")

    saved = await api.client.patch(f"{ADMIN}/sections/vision", json={"draft_body": "A new **vision**."}, headers=admin)
    assert saved.status_code == 200 and saved.json()["has_draft"] and saved.json()["draft_body"] == "A new **vision**."
    assert await published_body(api, "vision") == original  # the public still reads the old text
    assert (await section(api, admin, "vision"))["body"] == original

    published = await api.client.post(f"{ADMIN}/sections/vision/publish", headers=admin)
    assert published.json()["body"] == "A new **vision**." and not published.json()["has_draft"]
    assert await published_body(api, "vision") == "A new **vision**."

    await api.client.patch(f"{ADMIN}/sections/vision", json={"draft_body": "Second thoughts"}, headers=admin)
    discarded = await api.client.post(f"{ADMIN}/sections/vision/discard", headers=admin)
    assert not discarded.json()["has_draft"] and discarded.json()["body"] == "A new **vision**."
    again = await api.client.post(f"{ADMIN}/sections/vision/publish", headers=admin)
    assert again.json()["body"] == "A new **vision**."  # publishing with no draft changes nothing


async def test_a_hidden_section_is_gone_from_the_page_but_kept_for_the_admin(api):
    admin = await admin_headers(api)
    hidden = await api.client.patch(f"{ADMIN}/sections/market", json={"visible": False}, headers=admin)
    assert hidden.json()["visible"] is False
    assert "market" not in [s["id"] for s in (await api.client.get(PUBLIC)).json()["sections"]]
    assert (await section(api, admin, "market"))["body"]  # the text is still there to edit
    await api.client.patch(f"{ADMIN}/sections/market", json={"visible": True}, headers=admin)
    assert "market" in [s["id"] for s in (await api.client.get(PUBLIC)).json()["sections"]]


async def test_a_new_section_is_public_only_after_it_is_published(api):
    admin = await admin_headers(api)
    made = await api.client.post(f"{ADMIN}/sections", json={"title": "Our Partners", "group": "pitch"}, headers=admin)
    assert made.status_code == 201 and made.json()["id"] == "our-partners" and made.json()["group"] == "pitch"
    assert "our-partners" not in [s["id"] for s in (await api.client.get(PUBLIC)).json()["sections"]]

    await api.client.patch(f"{ADMIN}/sections/our-partners", json={"draft_body": "IUT and friends."}, headers=admin)
    assert "our-partners" not in [s["id"] for s in (await api.client.get(PUBLIC)).json()["sections"]]
    await api.client.post(f"{ADMIN}/sections/our-partners/publish", headers=admin)
    public = (await api.client.get(PUBLIC)).json()["sections"]
    assert [s["id"] for s in public if s["group"] == "pitch"][-1] == "our-partners"  # added at the end of its group

    twin = await api.client.post(f"{ADMIN}/sections", json={"title": "Our Partners", "group": "pitch"}, headers=admin)
    assert twin.json()["id"] == "our-partners-2"  # never one that exists


async def test_a_section_can_be_renamed_and_removed_but_the_team_stays(api):
    admin = await admin_headers(api)
    renamed = await api.client.patch(f"{ADMIN}/sections/problem", json={"title": "The problem we solve"}, headers=admin)
    assert renamed.json()["title"] == "The problem we solve"
    assert (
        await api.client.patch(f"{ADMIN}/sections/problem", json={"title": "   "}, headers=admin)
    ).status_code == 422
    assert (await api.client.patch(f"{ADMIN}/sections/nope", json={"visible": False}, headers=admin)).status_code == 404

    assert (await api.client.delete(f"{ADMIN}/sections/competition", headers=admin)).status_code == 204
    assert "competition" not in [s["id"] for s in (await api.client.get(PUBLIC)).json()["sections"]]
    assert (await api.client.delete(f"{ADMIN}/sections/competition", headers=admin)).status_code == 404

    refused = await api.client.delete(f"{ADMIN}/sections/team", headers=admin)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "section_required"
    assert "team" in [s["id"] for s in (await api.client.get(PUBLIC)).json()["sections"]]


async def test_sections_move_up_and_down_within_their_group(api):
    admin = await admin_headers(api)

    async def pitch_order():
        return [s["id"] for s in (await api.client.get(PUBLIC)).json()["sections"] if s["group"] == "pitch"]

    start = await pitch_order()
    assert start[:3] == ["problem", "solution", "why-now"]
    down = await api.client.post(f"{ADMIN}/sections/problem/move", json={"direction": "down"}, headers=admin)
    assert down.status_code == 200 and [s["id"] for s in down.json() if s["group"] == "pitch"][:3] == [
        "solution",
        "problem",
        "why-now",
    ]
    assert (await pitch_order())[:3] == ["solution", "problem", "why-now"]

    await api.client.post(f"{ADMIN}/sections/problem/move", json={"direction": "up"}, headers=admin)
    assert await pitch_order() == start  # and back

    await api.client.post(f"{ADMIN}/sections/problem/move", json={"direction": "up"}, headers=admin)  # already first
    assert await pitch_order() == start
    last = start[-1]
    await api.client.post(f"{ADMIN}/sections/{last}/move", json={"direction": "down"}, headers=admin)  # already last
    assert await pitch_order() == start
    technical_first = (await api.client.get(PUBLIC)).json()["sections"][len(start)]["id"]
    assert technical_first == "overview"  # a pitch section never moves into the technical group
    assert (
        await api.client.post(f"{ADMIN}/sections/problem/move", json={"direction": "sideways"}, headers=admin)
    ).status_code == 422


# --- the team ----------------------------------------------------------------------------------------------------------


async def add_person(api, admin, **changes):
    body = {"name": "Naybur Rahman Sinha", "role": "Backend and AI", "email": "naybur@example.org", **changes}
    return await api.client.post(f"{ADMIN}/team", json=body, headers=admin)


async def test_a_team_member_is_added_with_a_photo_cut_to_the_same_square_as_everyone(api):
    admin = await admin_headers(api)
    made = await add_person(api, admin)
    person = made.json()
    assert made.status_code == 201 and person["photo_version"] is None  # no photo yet: the page shows a fallback avatar

    wide = await api.client.post(
        f"{ADMIN}/team/{person['id']}/photo", files={"file": ("me.png", png((1200, 700)), "image/png")}, headers=admin
    )
    assert wide.status_code == 200 and wide.json()["photo_version"] is not None

    second = (await add_person(api, admin, name="Afrin Jahan Era", email="afrin@example.org")).json()
    await api.client.post(
        f"{ADMIN}/team/{second['id']}/photo",
        files={"file": ("a.png", png((300, 900), "navy"), "image/png")},
        headers=admin,
    )

    for member in (person, second):
        served = await api.client.get(f"{PUBLIC}/team/{member['id']}/photo")
        assert served.status_code == 200 and served.headers["content-type"] == "image/jpeg"
        assert Image.open(io.BytesIO(served.content)).size == (320, 320)  # the wide one and the tall one alike

    shown = {m["name"]: m for m in (await api.client.get(PUBLIC)).json()["team"]}
    assert set(shown) == {"Naybur Rahman Sinha", "Afrin Jahan Era"}
    assert (
        shown["Naybur Rahman Sinha"]["email"] == "naybur@example.org"
        and shown["Naybur Rahman Sinha"]["role"] == "Backend and AI"
    )
    assert all(m["photo_version"] for m in shown.values())


async def test_team_members_are_validated_edited_and_removed(api):
    admin = await admin_headers(api)
    assert (await add_person(api, admin, email="not-an-email")).status_code == 422
    assert (await add_person(api, admin, name="")).status_code == 422
    assert (await add_person(api, admin, role="   ")).status_code == 422  # blank once trimmed
    assert (
        await api.client.post(f"{ADMIN}/sections", json={"title": "   ", "group": "pitch"}, headers=admin)
    ).status_code == 422
    person = (await add_person(api, admin, name="  Md. Mahbub Ur Rahman ", email=" mahbub@example.org ")).json()
    assert person["name"] == "Md. Mahbub Ur Rahman" and person["email"] == "mahbub@example.org"

    edited = await api.client.patch(f"{ADMIN}/team/{person['id']}", json={"role": "Frontend"}, headers=admin)
    assert edited.json()["role"] == "Frontend" and edited.json()["name"] == "Md. Mahbub Ur Rahman"
    assert (
        await api.client.patch(f"{ADMIN}/team/{person['id']}", json={"email": "nope"}, headers=admin)
    ).status_code == 422
    assert (
        await api.client.patch(f"{ADMIN}/team/{person['id']}", json={"name": "  "}, headers=admin)
    ).status_code == 422
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await api.client.patch(f"{ADMIN}/team/{missing}", json={"role": "x"}, headers=admin)).status_code == 404

    assert (await api.client.delete(f"{ADMIN}/team/{person['id']}", headers=admin)).status_code == 204
    assert (await api.client.delete(f"{ADMIN}/team/{person['id']}", headers=admin)).status_code == 404
    assert person["id"] not in [m["id"] for m in (await api.client.get(PUBLIC)).json()["team"]]


async def test_a_bad_photo_is_refused_and_a_person_without_one_has_none_to_serve(api):
    admin = await admin_headers(api)
    person = (await add_person(api, admin)).json()
    text = await api.client.post(
        f"{ADMIN}/team/{person['id']}/photo",
        files={"file": ("me.png", b"this is not a photo", "image/png")},
        headers=admin,
    )
    assert text.status_code == 422
    assert (await api.client.get(f"{PUBLIC}/team/{person['id']}/photo")).status_code == 404
    missing = "00000000-0000-0000-0000-000000000000"
    gone = await api.client.post(
        f"{ADMIN}/team/{missing}/photo", files={"file": ("a.png", png(), "image/png")}, headers=admin
    )
    assert gone.status_code == 404


async def test_the_photos_follow_the_page_when_it_is_off(api):
    admin = await admin_headers(api)
    person = (await add_person(api, admin)).json()
    await api.client.post(
        f"{ADMIN}/team/{person['id']}/photo", files={"file": ("a.png", png(), "image/png")}, headers=admin
    )
    assert (await api.client.get(f"{PUBLIC}/team/{person['id']}/photo")).status_code == 200
    await settings(api, admin, enabled=False)
    assert (await api.client.get(f"{PUBLIC}/team/{person['id']}/photo")).status_code == 403


async def test_the_editor_lists_the_team_and_every_section_whatever_the_state(api):
    admin = await admin_headers(api)
    await add_person(api, admin)
    await api.client.patch(f"{ADMIN}/sections/market", json={"visible": False}, headers=admin)
    await settings(api, admin, enabled=False)
    editor = (await api.client.get(ADMIN, headers=admin)).json()
    assert len(editor["sections"]) >= 25 and any(s["id"] == "market" and not s["visible"] for s in editor["sections"])
    assert [m["name"] for m in editor["team"]] == ["Naybur Rahman Sinha"]
    assert editor["live"]["api_total"] > 40


# --- text that shipped with an older version ---------------------------------------------------------------------------


async def test_new_shipped_text_reaches_sections_nobody_edited_and_leaves_edited_ones_alone(api, monkeypatch):
    from app.services import docs

    await api.client.get(PUBLIC)  # the first visit writes the defaults
    shipped = docs.load_defaults()
    old = {"problem": "The old problem text.", "vision": "The old vision text."}
    for section_id, body in old.items():
        await api.db.execute("update docs_sections set body = $2 where id = $1", section_id, body)
    await api.db.execute("update docs_sections set body = 'Our own words.' where id = 'vision'")  # the admin's edit

    newer = {**shipped, "sections": [dict(s) for s in shipped["sections"]]}
    for section in newer["sections"]:
        if section["id"] in old:
            section["replaces"] = [docs.text_fingerprint(section["title"], old[section["id"]])]
    monkeypatch.setattr(docs, "load_defaults", lambda: newer)
    api.app.state.docs_defaults_checked = False  # as after a restart

    current = {s["id"]: s for s in shipped["sections"]}
    assert await published_body(api, "problem") == current["problem"]["body"]
    assert await published_body(api, "vision") == "Our own words."
