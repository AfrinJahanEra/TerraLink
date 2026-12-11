"""Who may sign in (BACKEND_PLAN.md §1a), through the real API on a real database. Supabase Auth is a recording fake."""

import json
from uuid import uuid4

import pytest

from app.core.errors import Conflict, ServiceUnavailable
from app.services.accounts import initials_of

NEW = {"name": "Maliha Rahman", "email": "Maliha@T.test", "role": "coordinator", "password": "temp-pass-1"}


async def admin(api):
    return await api.add_member("Root Admin", "admin")


async def post(api, auth_id, path="", **body):
    return await api.client.post(f"/api/v1/admin/accounts{path}", json=body, headers=api.headers(auth_id))


async def patch(api, auth_id, member_id, **body):
    return await api.client.patch(f"/api/v1/admin/accounts/{member_id}", json=body, headers=api.headers(auth_id))


# --- who may use these endpoints --------------------------------------------------------------------------------------


async def test_only_the_admin_reaches_the_accounts_endpoints(api):
    _, manager = await api.add_member("Nusrat Jahan", "manager")
    _, coordinator = await api.add_member("Rahim Uddin", "coordinator")
    for who in (manager, coordinator):
        assert (await api.client.get("/api/v1/admin/accounts", headers=api.headers(who))).status_code == 403
        assert (await post(api, who, **NEW)).status_code == 403
    assert (await api.client.get("/api/v1/admin/accounts")).status_code == 401
    assert api.auth.calls == []


async def test_the_list_shows_everyone_with_their_login_state_and_open_tasks(api):
    _, boss = await admin(api)
    coordinator, _ = await api.add_member("Rahim Uddin", "coordinator")
    await api.add_member("Sadia Akter", "coordinator", can_sign_in=False, login=False)
    await api.db.execute(
        "insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status) "
        "values ('acct-test-site', 'Acct Test Lake', 'x y', 'lake', 5, "
        "ST_GeomFromText('POLYGON((90 23, 90.1 23, 90.1 23.1, 90 23.1, 90 23))', 4326), "
        "ST_SetSRID(ST_MakePoint(90, 23), 4326), '[]', 'needs_review')"
    )
    await api.db.execute(
        "insert into tasks (id, title, site_id, assignee_id) values ('ACCT-1', 'Clear the bank', 'acct-test-site', $1)",
        coordinator,
    )
    rows = (await api.client.get("/api/v1/admin/accounts", headers=api.headers(boss))).json()
    mine = {row["name"]: row for row in rows if row["email"].endswith("@t.test")}
    assert mine["Rahim Uddin"]["open_tasks"] == 1 and mine["Rahim Uddin"]["has_login"] is True
    assert mine["Sadia Akter"]["has_login"] is False and mine["Sadia Akter"]["can_sign_in"] is False


# --- giving someone a sign-in -----------------------------------------------------------------------------------------


async def test_creating_an_account_with_a_password_adds_the_person_to_the_team(api):
    _, boss = await admin(api)
    response = await post(api, boss, **NEW)
    body = response.json()
    assert response.status_code == 201
    assert body["role"] == "coordinator" and body["can_sign_in"] and body["has_login"]
    assert body["email"] == "maliha@t.test" and body["job_title"] == "Field Coordinator"
    assert api.auth.named("create_user") == [("create_user", "maliha@t.test", "temp-pass-1", "Maliha Rahman")]
    row = await api.member_by_email("maliha@t.test")
    assert row["initials"] == "MR" and row["capacity"] == 4 and row["auth_user_id"] is not None
    assert await api.events(row["id"]) == ["added", "sign_in_enabled"]


async def test_the_new_person_can_use_the_api_at_once(api):
    _, boss = await admin(api)
    await post(api, boss, **NEW)
    row = await api.member_by_email("maliha@t.test")
    me = await api.client.get("/api/v1/me", headers=api.headers(row["auth_user_id"]))
    assert me.status_code == 200 and me.json()["role"] == "coordinator"


async def test_an_invite_sends_a_link_instead_of_a_password(api):
    _, boss = await admin(api)
    response = await post(api, boss, name="Imran Hossain", email="imran@t.test", role="manager", delivery="invite")
    assert response.status_code == 201
    assert api.auth.named("invite_user") == [("invite_user", "imran@t.test", "Imran Hossain")]
    assert api.auth.named("create_user") == []
    assert await api.events((await api.member_by_email("imran@t.test"))["id"]) == [
        "added",
        "sign_in_enabled",
        "invite_sent",
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"password": None},  # a password is required unless an invite is chosen
        {"delivery": "invite"},  # an invite must not also carry a password
        {"password": "short"},
        {"email": "not-an-email"},
        {"name": "A"},
        {"role": "owner"},
        {"job_title": "Wizard"},
    ],
)
async def test_bad_input_is_refused_before_anything_happens(api, changes):
    _, boss = await admin(api)
    body = {**NEW, **changes}
    body = {key: value for key, value in body.items() if value is not None}
    assert (await post(api, boss, **body)).status_code == 422
    assert api.auth.calls == [] and await api.member_by_email("maliha@t.test") is None


async def test_a_person_already_on_the_team_without_a_login_is_upgraded_not_duplicated(api):
    _, boss = await admin(api)
    member_id, _ = await api.add_member("Sadia Akter", "coordinator", can_sign_in=False, login=False)
    email = await api.db.fetchval("select email from team_members where id = $1", member_id)
    response = await post(api, boss, name="Sadia Akter", email=email.upper(), role="manager", password="temp-pass-1")
    assert response.status_code == 201 and response.json()["id"] == str(member_id)
    assert response.json()["role"] == "manager" and response.json()["can_sign_in"]
    assert await api.db.fetchval("select count(*) from team_members where email = $1", email) == 1


async def test_someone_who_already_has_a_login_or_is_deactivated_gets_a_409(api):
    _, boss = await admin(api)
    has_login, _ = await api.add_member("Has Login", "manager")
    gone, _ = await api.add_member("Was Here", "manager", deactivated=True)
    for member_id, code in ((has_login, "account_exists"), (gone, "deactivated")):
        email = await api.db.fetchval("select email from team_members where id = $1", member_id)
        response = await post(api, boss, name="X Y", email=email, role="manager", password="temp-pass-1")
        assert response.status_code == 409 and response.json()["error"]["code"] == code
    assert api.auth.named("create_user") == []


async def test_if_supabase_refuses_nothing_is_left_in_the_team(api):
    _, boss = await admin(api)
    api.auth.fail_with = Conflict("That email already has a sign-in account.", code="account_exists")
    response = await post(api, boss, **NEW)
    assert response.status_code == 409 and response.json()["error"]["code"] == "account_exists"
    assert await api.member_by_email("maliha@t.test") is None


async def test_if_saving_fails_after_the_login_was_made_the_login_is_removed(api):
    _, boss = await admin(api)
    other, other_auth = await api.add_member("Other Person", "manager")
    api.auth.next_id = other_auth  # Auth hands back an id another member already owns, so our insert will fail
    response = await post(api, boss, **NEW)
    assert response.status_code == 500
    assert api.auth.named("delete_user") == [("delete_user", other_auth)]
    assert await api.member_by_email("maliha@t.test") is None


# --- changing an account ----------------------------------------------------------------------------------------------


async def test_turning_sign_in_off_blocks_the_person_and_bans_their_login(api):
    _, boss = await admin(api)
    member, auth_id = await api.add_member("Nusrat Jahan", "manager")
    response = await patch(api, boss, member, can_sign_in=False)
    assert response.status_code == 200 and response.json()["can_sign_in"] is False
    assert api.auth.named("set_banned") == [("set_banned", auth_id, True)]
    assert (await api.client.get("/api/v1/me", headers=api.headers(auth_id))).json()["error"]["code"] == "sign_in_off"
    assert await api.events(member) == ["sign_in_disabled"]


async def test_turning_sign_in_back_on_lifts_the_ban(api):
    _, boss = await admin(api)
    member, auth_id = await api.add_member("Nusrat Jahan", "manager", can_sign_in=False)
    assert (await patch(api, boss, member, can_sign_in=True)).json()["can_sign_in"] is True
    assert api.auth.named("set_banned") == [("set_banned", auth_id, False)]


async def test_sign_in_cannot_be_turned_on_for_someone_without_a_login(api):
    _, boss = await admin(api)
    member, _ = await api.add_member("Sadia Akter", "coordinator", can_sign_in=False, login=False)
    response = await patch(api, boss, member, can_sign_in=True)
    assert response.status_code == 409 and response.json()["error"]["code"] == "no_login"


async def test_a_role_change_is_recorded_and_takes_effect_immediately(api):
    _, boss = await admin(api)
    member, auth_id = await api.add_member("Nusrat Jahan", "manager")
    assert (await patch(api, boss, member, role="coordinator")).json()["role"] == "coordinator"
    assert (await api.client.get("/api/v1/me", headers=api.headers(auth_id))).json()["role"] == "coordinator"
    assert await api.events(member) == ["role_changed"]
    detail = await api.db.fetchval("select detail from account_events where member_id = $1", member)
    assert json.loads(detail) == {"from": "manager", "to": "coordinator"}


async def test_a_coordinator_with_open_tasks_cannot_lose_access_until_they_are_reassigned(api):
    _, boss = await admin(api)
    member, auth_id = await api.add_member("Rahim Uddin", "coordinator")
    await api.db.execute(
        "insert into sites (id, name, location, type, area_ha, boundary, center, bbox, base_status) "
        "values ('acct-test-site', 'Acct Test Lake', 'x y', 'lake', 5, "
        "ST_GeomFromText('POLYGON((90 23, 90.1 23, 90.1 23.1, 90 23.1, 90 23))', 4326), "
        "ST_SetSRID(ST_MakePoint(90, 23), 4326), '[]', 'needs_review')"
    )
    task = await api.db.fetchval(
        "insert into tasks (id, title, site_id, assignee_id) values ('ACCT-1', 'Clear the bank', 'acct-test-site', $1) returning id",
        member,
    )

    for change in ({"can_sign_in": False}, {"deactivated": True}, {"role": "manager"}):
        response = await patch(api, boss, member, **change)
        error = response.json()["error"]
        assert response.status_code == 409 and error["code"] == "has_open_tasks", change
        assert error["details"]["open_tasks"][0]["id"] == task == "ACCT-1"
    assert api.auth.named("set_banned") == []

    await api.db.execute("update tasks set status = 'completed', completed_at = now() where id = $1", task)
    assert (await patch(api, boss, member, can_sign_in=False)).status_code == 200


async def test_deactivating_turns_sign_in_off_and_reactivating_leaves_it_off(api):
    _, boss = await admin(api)
    member, auth_id = await api.add_member("Nusrat Jahan", "manager")
    gone = (await patch(api, boss, member, deactivated=True)).json()
    assert gone["deactivated"] and gone["can_sign_in"] is False
    assert api.auth.named("set_banned") == [("set_banned", auth_id, True)]
    assert (await api.client.get("/api/v1/me", headers=api.headers(auth_id))).json()["error"]["code"] == "deactivated"
    back = (await patch(api, boss, member, deactivated=False)).json()
    assert back["deactivated"] is False and back["can_sign_in"] is False
    assert (await patch(api, boss, member, can_sign_in=True)).json()["can_sign_in"] is True


async def test_an_admin_cannot_change_their_own_access(api):
    boss_id, boss = await admin(api)
    for change in ({"can_sign_in": False}, {"deactivated": True}, {"role": "manager"}):
        response = await patch(api, boss, boss_id, **change)
        assert response.status_code == 409 and response.json()["error"]["code"] == "own_account", change


async def test_an_unknown_member_is_a_404_and_an_empty_patch_is_a_422(api):
    _, boss = await admin(api)
    assert (await patch(api, boss, uuid4(), can_sign_in=False)).status_code == 404
    member, _ = await api.add_member("Nusrat Jahan", "manager")
    assert (await patch(api, boss, member)).status_code == 422


# --- passwords and invites ---------------------------------------------------------------------------------------------


async def test_the_admin_can_set_a_password_and_resend_an_invite(api):
    _, boss = await admin(api)
    member, auth_id = await api.add_member("Nusrat Jahan", "manager")
    email = await api.db.fetchval("select email from team_members where id = $1", member)
    assert (await post(api, boss, f"/{member}/password", password="a-new-password")).status_code == 204
    assert (await post(api, boss, f"/{member}/invite")).status_code == 204
    assert api.auth.named("set_password") == [("set_password", auth_id, "a-new-password")]
    assert api.auth.named("send_recovery") == [("send_recovery", email)]
    assert await api.events(member) == ["password_reset", "invite_sent"]


async def test_a_new_password_must_be_at_least_eight_characters(api):
    _, boss = await admin(api)
    member, _ = await api.add_member("Nusrat Jahan", "manager")
    assert (await post(api, boss, f"/{member}/password", password="short")).status_code == 422
    assert api.auth.calls == []


async def test_password_and_invite_need_a_login_and_an_active_person(api):
    _, boss = await admin(api)
    no_login, _ = await api.add_member("Sadia Akter", "coordinator", can_sign_in=False, login=False)
    gone, _ = await api.add_member("Was Here", "manager", deactivated=True)
    for member in (no_login, gone):
        assert (await post(api, boss, f"/{member}/password", password="a-new-password")).status_code == 409
        assert (await post(api, boss, f"/{member}/invite")).status_code == 409
    assert (await post(api, boss, f"/{uuid4()}/invite")).status_code == 404


async def test_when_supabase_is_down_the_answer_is_503_and_nothing_changes(api):
    _, boss = await admin(api)
    member, _ = await api.add_member("Nusrat Jahan", "manager")
    api.auth.fail_with = ServiceUnavailable("down")
    response = await patch(api, boss, member, can_sign_in=False)
    assert response.status_code == 503
    assert await api.db.fetchval("select can_sign_in from team_members where id = $1", member) is True


# --- who a field coordinator reports to ------------------------------------------------------------------------------


async def reporting_line(api):
    _, boss = await admin(api)
    manager, manager_auth = await api.add_member("Nusrat Jahan", "manager")
    coordinator, _ = await api.add_member("Rahim Uddin", "coordinator")
    return boss, manager, manager_auth, coordinator


async def manager_of(api, member_id):
    return await api.db.fetchval("select manager_id from team_members where id = $1", member_id)


async def test_the_admin_sets_and_clears_who_a_coordinator_reports_to(api):
    boss, manager, manager_auth, coordinator = await reporting_line(api)
    response = await patch(api, boss, coordinator, manager_id=str(manager))
    assert response.status_code == 200 and response.json()["manager_id"] == str(manager)
    assert await manager_of(api, coordinator) == manager
    team = (await api.client.get("/api/v1/team", headers=api.headers(manager_auth))).json()
    assert {row["name"]: row["manager_id"] for row in team}["Rahim Uddin"] == str(manager)

    # Another change leaves it alone; an explicit null clears it.
    assert (await patch(api, boss, coordinator, can_sign_in=False)).json()["manager_id"] == str(manager)
    assert (await patch(api, boss, coordinator, manager_id=None)).json()["manager_id"] is None
    assert await manager_of(api, coordinator) is None
    changes = await api.db.fetch(
        "select detail from account_events where member_id = $1 and action = 'manager_changed' order by id", coordinator
    )
    assert len(changes) == 2


async def test_a_manager_cannot_set_the_reporting_line(api):
    _, manager, manager_auth, coordinator = await reporting_line(api)
    assert (await patch(api, manager_auth, coordinator, manager_id=str(manager))).status_code == 403
    assert await manager_of(api, coordinator) is None


async def test_only_a_coordinator_can_report_and_only_to_an_active_manager(api):
    boss, manager, _, coordinator = await reporting_line(api)
    other, _ = await api.add_member("Sadia Akter", "coordinator")
    response = await patch(api, boss, coordinator, manager_id=str(other))
    assert response.status_code == 409 and response.json()["error"]["code"] == "not_a_manager"
    assert (await patch(api, boss, coordinator, manager_id=str(uuid4()))).status_code == 409
    response = await patch(api, boss, manager, manager_id=str(manager))
    assert response.status_code == 409 and response.json()["error"]["code"] == "not_a_coordinator"
    assert await manager_of(api, coordinator) is None


async def test_a_coordinator_who_changes_role_stops_reporting_to_anyone(api):
    boss, manager, _, coordinator = await reporting_line(api)
    await patch(api, boss, coordinator, manager_id=str(manager))
    assert (await patch(api, boss, coordinator, role="manager")).json()["manager_id"] is None
    assert await manager_of(api, coordinator) is None


@pytest.mark.parametrize("change", [{"deactivated": True}, {"role": "coordinator"}])
async def test_a_manager_who_leaves_the_job_releases_their_coordinators(api, change):
    boss, manager, _, coordinator = await reporting_line(api)
    await patch(api, boss, coordinator, manager_id=str(manager))
    assert (await patch(api, boss, manager, **change)).status_code == 200
    assert await manager_of(api, coordinator) is None
    detail = await api.db.fetchval(
        "select detail from account_events where member_id = $1 and action = 'manager_changed' order by id desc limit 1",
        coordinator,
    )
    assert str(manager) in str(detail)


async def test_a_manager_whose_sign_in_is_only_turned_off_keeps_their_coordinators(api):
    boss, manager, _, coordinator = await reporting_line(api)
    await patch(api, boss, coordinator, manager_id=str(manager))
    assert (await patch(api, boss, manager, can_sign_in=False)).status_code == 200
    assert await manager_of(api, coordinator) == manager


def test_initials():
    assert initials_of("Nusrat Jahan") == "NJ" and initials_of("  rahim ") == "R" and initials_of("A B C") == "AB"
