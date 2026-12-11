"""The team roster through the real API and database (BACKEND_PLAN.md §2b). Sign-in and roles stay with /accounts."""

from datetime import timedelta

import pytest

from app.core.clock import today_in_dhaka


def person(**changes):
    values = {"name": "Farhana Haque", "email": "farhana@t.test", "job_title": "Field Coordinator"}
    values.update(changes)
    return values


async def post(api, who, **changes):
    return await api.client.post("/api/v1/team", json=person(**changes), headers=api.headers(who))


async def patch(api, who, member_id, **changes):
    return await api.client.patch(f"/api/v1/team/{member_id}", json=changes, headers=api.headers(who))


async def test_the_manager_and_admin_see_the_team_and_only_the_admin_adds_to_it(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    _, admin = await api.add_member("Root Admin", "admin")
    _, coord = await api.add_member("Rahim Uddin", "coordinator")
    assert (await api.client.get("/api/v1/team")).status_code == 401
    for who in (manager, admin):
        assert (await api.client.get("/api/v1/team", headers=api.headers(who))).status_code == 200
    assert (await api.client.get("/api/v1/team", headers=api.headers(coord))).status_code == 403
    assert (await post(api, coord)).status_code == 403
    assert (await post(api, manager)).status_code == 403
    assert (await post(api, admin, email="by-admin@t.test")).status_code == 201


async def test_adding_a_person_makes_a_record_that_cannot_sign_in_yet(api):
    admin_id, admin = await api.add_member("Root Admin", "admin")
    response = await post(api, admin, name="  Farhana   Haque ", email=" Farhana@T.test ", availability="limited")
    body = response.json()
    assert response.status_code == 201 and body["name"] == "Farhana Haque" and body["initials"] == "FH"
    assert body["email"] == "farhana@t.test" and body["availability"] == "limited"
    assert (body["role"], body["can_sign_in"], body["has_login"], body["deactivated"]) == (None, False, False, False)
    assert (body["capacity"], body["open_tasks"]) == (4, 0)  # a field coordinator gets the default capacity
    added_by = await api.db.fetchval("select added_by from team_members where id = $1", body["id"])
    assert added_by == admin_id and await api.events(body["id"]) == ["added"]


async def test_capacity_is_for_field_coordinators_only(api):
    _, admin = await api.add_member("Root Admin", "admin")
    gis = (await post(api, admin, job_title="GIS Analyst", email="gis@t.test", capacity=9)).json()
    assert gis["capacity"] is None
    field = (await post(api, admin, email="field@t.test", name="Karim Mia", capacity=9)).json()
    assert field["capacity"] == 9
    assert (await post(api, admin, email="x@t.test", capacity=21)).status_code == 422
    assert (await post(api, admin, email="y@t.test", job_title="Janitor")).status_code == 422
    assert (await post(api, admin, email="not-an-email")).status_code == 422
    assert (await post(api, admin, name="X")).status_code == 422


async def test_a_name_or_email_already_on_the_team_is_refused(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    _, admin = await api.add_member("Root Admin", "admin")
    await post(api, admin)
    same_email = await post(api, admin, name="Someone Else", email="FARHANA@t.test")
    assert same_email.status_code == 409 and same_email.json()["error"]["code"] == "duplicate_member"
    same_name = await post(api, admin, name=" farhana HAQUE", email="other@t.test")
    assert same_name.status_code == 409
    mine = (await api.client.get("/api/v1/team", headers=api.headers(manager))).json()
    assert sum(1 for m in mine if m["email"].endswith("@t.test") and m["name"] == "Farhana Haque") == 1


async def test_a_deactivated_person_frees_their_name_but_not_their_email(api):
    _, admin = await api.add_member("Root Admin", "admin")
    await api.add_member("Farhana Haque", "coordinator", deactivated=True, can_sign_in=False)
    old_email = await api.db.fetchval("select email from team_members where name = 'Farhana Haque'")
    name_again = await post(api, admin, email="new-farhana@t.test")
    assert name_again.status_code == 201
    email_again = await post(api, admin, name="Brand New", email=old_email)
    assert email_again.status_code == 409 and email_again.json()["error"]["code"] == "duplicate_member"


async def test_editing_changes_only_what_is_sent_and_renames_through_to_tasks(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    coord_id, _ = await api.add_member("Rahim Uddin", "coordinator", login=False, can_sign_in=False)
    site = await api.add_site()
    # A task assigned to them before the rename keeps pointing at the same person (assigned directly: sign-in is off).
    task_id = await api.db.fetchval(
        """insert into tasks (title, site_id, origin, assignee_id, due_date, priority, status)
           values ('Clear the bank', $1, 'manual', $2, $3, 'Low', 'open') returning id""",
        site, coord_id, today_in_dhaka() + timedelta(days=7),
    )  # fmt: skip
    body = (await patch(api, manager, coord_id, name="Rahim Ahmed", availability="leave", capacity=6)).json()
    assert (body["name"], body["initials"], body["availability"], body["capacity"]) == ("Rahim Ahmed", "RA", "leave", 6)
    assert body["open_tasks"] == 1 and body["email"].endswith("@t.test")
    assert (
        await api.db.fetchval(
            "select name from team_members where id = (select assignee_id from tasks where id = $1)", task_id
        )
        == "Rahim Ahmed"
    )
    moved = (
        await patch(api, manager, coord_id, email=" Rahim.Ahmed@T.test ")
    ).json()  # no account yet: the email can change
    assert moved["email"] == "rahim.ahmed@t.test"


async def test_a_person_with_an_account_keeps_their_sign_in_email(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    coord_id, _ = await api.add_member("Rahim Uddin", "coordinator")
    response = await patch(api, manager, coord_id, email="new@t.test")
    assert response.status_code == 409 and response.json()["error"]["code"] == "email_locked"
    same = await patch(
        api, manager, coord_id, email=await api.db.fetchval("select email from team_members where id = $1", coord_id)
    )
    assert same.status_code == 200  # sending the address they already have is not a change


@pytest.mark.parametrize(
    "changes, status, code",
    [
        ({}, 422, "nothing_to_change"),
        ({"name": "X"}, 422, "invalid"),
        ({"capacity": 0}, 422, "invalid"),
        ({"availability": "asleep"}, 422, "invalid"),
        ({"name": "Nusrat Jahan"}, 409, "duplicate_member"),
    ],
)
async def test_bad_edits_are_refused(api, changes, status, code):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    coord_id, _ = await api.add_member("Rahim Uddin", "coordinator")
    response = await patch(api, manager, coord_id, **changes)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code or code == "invalid"


async def test_changing_the_job_moves_capacity_with_it(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    coord_id, _ = await api.add_member("Rahim Uddin", "coordinator")
    gis = (await patch(api, manager, coord_id, job_title="GIS Analyst")).json()
    assert (gis["job_title"], gis["capacity"]) == ("GIS Analyst", None)
    refused = await patch(api, manager, coord_id, capacity=5)
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "capacity_not_applicable"
    back = (await patch(api, manager, coord_id, job_title="Field Coordinator")).json()
    assert back["capacity"] == 4


async def test_unknown_and_deactivated_members_cannot_be_edited(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    gone_id, _ = await api.add_member("Gone Away", "coordinator", deactivated=True, can_sign_in=False)
    assert (await patch(api, manager, "00000000-0000-4000-8000-0000000000ee", name="Nobody")).status_code == 404
    refused = await patch(api, manager, gone_id, name="Gone Further")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "deactivated"
