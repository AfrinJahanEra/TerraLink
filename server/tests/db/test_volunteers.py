"""Volunteers through the real API and database (docs/VOLUNTEERS.md): sign-up, the form, asking the admin, the admin's
answer, assigning to a lake, and certificates."""

import json

import asyncpg
import pytest

from tests.db.conftest import TEST_DOMAIN

PASSWORD = "a-long-password"


async def email_kinds(api):
    """The kinds of the emails queued so far (the jobs table keeps each payload as JSON text)."""
    rows = await api.db.fetch("select payload from jobs where type = 'send_email' order by id")
    return [
        json.loads(row["payload"])["kind"] if isinstance(row["payload"], str) else row["payload"]["kind"]
        for row in rows
    ]


async def sign_up(api, name="Rina Akter", email=None, **extra):
    """Signs a volunteer up the way the page does; returns (member id, auth id, email)."""
    email = email or f"{name.split()[0].lower()}-vol@{TEST_DOMAIN}"
    body = {"name": name, "email": email, "password": PASSWORD, "agree": True, **extra}
    response = await api.client.post("/api/v1/public/volunteers/signup", json=body)
    assert response.status_code == 201, response.text
    row = await api.member_by_email(email)
    return row["id"], row["auth_user_id"], email


def mine(api, auth_id, method="get", path="", **body):
    return getattr(api.client, method)(f"/api/v1/me/volunteer{path}", headers=api.headers(auth_id), **body)


async def fill_form(api, auth_id, sites=("zz-test-lake",), kind="available", experience="Cleared a pond with a club."):
    patch = await mine(
        api, auth_id, "patch", json={"phone": "01711000000", "district": "Dhaka", "area": "Mirpur",
                                      "has_experience": True, "experience": experience},
    )  # fmt: skip
    assert patch.status_code == 200, patch.text
    put = await mine(api, auth_id, "put", "/sites", json={"sites": [{"site_id": s, "kind": kind} for s in sites]})
    assert put.status_code == 200, put.text


async def approved_volunteer(api, admin_auth, name="Rina Akter", sites=("zz-test-lake",), kind="available"):
    member_id, auth_id, email = await sign_up(api, name)
    await fill_form(api, auth_id, sites, kind)
    assert (await mine(api, auth_id, "post", "/request")).status_code == 200
    reviewed = await api.client.post(
        f"/api/v1/admin/volunteers/{member_id}/review", json={"decision": "approve"}, headers=api.headers(admin_auth)
    )
    assert reviewed.status_code == 200, reviewed.text
    return member_id, auth_id


async def staff(api):
    """An admin and a manager with logins, and one lake. Returns (admin auth, manager auth, manager id)."""
    _, admin = await api.add_member("Root Admin", "admin")
    manager_id, manager = await api.add_member("Nusrat Jahan", "manager")
    await api.add_site()
    return admin, manager, manager_id


# --- signing up -----------------------------------------------------------------------------------------------------


async def test_signing_up_makes_a_volunteer_who_can_only_fill_their_form(api):
    member_id, auth_id, email = await sign_up(api)
    row = await api.member_by_email(email)
    assert (row["app_role"], row["job_title"], row["can_sign_in"]) == ("volunteer", "Volunteer", True)
    assert api.auth.named("create_user")[0][1:] == (email, PASSWORD, "Rina Akter")
    assert await api.events(member_id) == ["volunteer_signed_up"]

    me = (await api.client.get("/api/v1/me", headers=api.headers(auth_id))).json()
    assert me["role"] == "volunteer" and me["permissions"] == ["atlas.view", "volunteer.profile"]
    form = (await mine(api, auth_id)).json()
    assert form["status"] == "draft" and form["sites"] == []
    assert form["missing"] == ["phone", "district", "area", "has_experience", "sites"]


async def test_sign_up_needs_agreement_a_new_email_and_a_real_account(api):
    body = {"name": "Rina Akter", "email": f"rina-x@{TEST_DOMAIN}", "password": PASSWORD}
    refused = await api.client.post("/api/v1/public/volunteers/signup", json={**body, "agree": False})
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "terms_needed"
    assert (
        await api.client.post("/api/v1/public/volunteers/signup", json={**body, "password": "short", "agree": True})
    ).status_code == 422

    await sign_up(api, email=body["email"])
    again = await api.client.post("/api/v1/public/volunteers/signup", json={**body, "agree": True})
    assert again.status_code == 409 and again.json()["error"]["code"] == "account_exists"

    api.auth.fail_with = RuntimeError("the sign-in service is down")
    broken = await api.client.post(
        "/api/v1/public/volunteers/signup", json={**body, "email": f"other@{TEST_DOMAIN}", "agree": True}
    )
    assert broken.status_code == 500
    assert await api.member_by_email(f"other@{TEST_DOMAIN}") is None  # nothing half-made


async def test_a_volunteer_reaches_nothing_but_their_own_pages(api):
    _, auth_id, _ = await sign_up(api)
    for path in (
        "/tasks",
        "/workspace",
        "/team",
        "/admin/volunteers",
        "/admin/accounts",
        "/volunteer-assignments",
        "/inbox",
    ):
        assert (await api.client.get(f"/api/v1{path}", headers=api.headers(auth_id))).status_code == 403, path
    assert (await api.client.get("/api/v1/sites/zz-x/volunteers", headers=api.headers(auth_id))).status_code == 403


async def test_a_database_rule_keeps_the_volunteer_role_and_title_together(api):
    with pytest.raises(asyncpg.CheckViolationError):
        await api.db.execute(
            """insert into team_members (name, initials, email, job_title, app_role)
               values ('Odd One', 'OO', $1, 'Volunteer', 'manager')""",
            f"odd@{TEST_DOMAIN}",
        )
    with pytest.raises(asyncpg.CheckViolationError):
        await api.db.execute(
            """insert into team_members (name, initials, email, job_title, app_role)
               values ('Odd Two', 'OT', $1, 'Project Manager', 'volunteer')""",
            f"odd2@{TEST_DOMAIN}",
        )


# --- the form and the request ---------------------------------------------------------------------------------------


async def test_the_form_saves_as_they_go_and_sites_are_replaced_not_added_to(api):
    await api.add_site()
    await api.add_site("zz-second-lake", "Second Lake")
    _, auth_id, _ = await sign_up(api)

    saved = (await mine(api, auth_id, "patch", json={"phone": " 01711000000 ", "area": "  Mirpur  10 "})).json()
    assert (saved["phone"], saved["area"], saved["district"]) == ("01711000000", "Mirpur 10", None)
    assert "phone" not in saved["missing"] and "district" in saved["missing"]

    sites = [{"site_id": "zz-test-lake", "kind": "available", "note": "weekends"},
             {"site_id": "zz-second-lake", "kind": "interested"}]  # fmt: skip
    form = (await mine(api, auth_id, "put", "/sites", json={"sites": sites})).json()
    assert [(s["site_id"], s["kind"], s["note"]) for s in form["sites"]] == [
        ("zz-second-lake", "interested", None), ("zz-test-lake", "available", "weekends")]  # fmt: skip

    removed = (await mine(api, auth_id, "put", "/sites", json={"sites": sites[:1]})).json()
    assert [s["site_id"] for s in removed["sites"]] == ["zz-test-lake"]
    assert (await mine(api, auth_id, "put", "/sites", json={"sites": []})).json()["sites"] == []

    unknown = await mine(api, auth_id, "put", "/sites", json={"sites": [{"site_id": "nope", "kind": "available"}]})
    assert unknown.status_code == 422 and unknown.json()["error"]["code"] == "site_unknown"
    wrong_kind = await mine(
        api, auth_id, "put", "/sites", json={"sites": [{"site_id": "zz-test-lake", "kind": "bored"}]}
    )
    assert wrong_kind.status_code == 422


async def test_saying_no_experience_clears_the_description(api):
    await api.add_site()
    _, auth_id, _ = await sign_up(api)
    await fill_form(api, auth_id)
    form = (await mine(api, auth_id, "patch", json={"has_experience": False})).json()
    assert form["has_experience"] is False and form["experience"] is None and form["missing"] == []


async def test_the_request_is_refused_until_the_form_is_complete_and_says_what_is_missing(api):
    await api.add_site()
    _, auth_id, _ = await sign_up(api)
    await mine(api, auth_id, "patch", json={"phone": "01711000000"})
    refused = await mine(api, auth_id, "post", "/request")
    error = refused.json()["error"]
    assert refused.status_code == 422 and error["code"] == "profile_incomplete"
    assert error["details"]["missing"] == ["district", "area", "has_experience", "sites"]
    assert "the district where you live" in error["message"] and "at least one lake" in error["message"]
    assert (await mine(api, auth_id)).json()["status"] == "draft"
    assert await api.db.fetchval("select count(*) from jobs where type = 'send_email'") == 0


async def test_asking_sends_the_form_once_and_tells_the_admin(api):
    admin, _, _ = await staff(api)
    member_id, auth_id, _ = await sign_up(api)
    await fill_form(api, auth_id)
    form = (await mine(api, auth_id, "post", "/request")).json()
    assert form["status"] == "pending" and form["requested_at"] is not None
    assert await api.events(member_id) == ["volunteer_signed_up", "volunteer_requested"]
    again = await mine(api, auth_id, "post", "/request")
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_pending"
    admins = await api.db.fetchval(
        "select count(*) from team_members where app_role = 'admin' and can_sign_in and deactivated_at is null"
    )
    assert (await email_kinds(api)).count("volunteer_request") == admins  # one email to each admin who can sign in


async def test_the_admin_reviews_the_form_as_it_was_when_it_was_sent(api):
    admin, _, _ = await staff(api)
    member_id, auth_id, _ = await sign_up(api)
    await fill_form(api, auth_id)
    await mine(api, auth_id, "post", "/request")
    await mine(api, auth_id, "patch", json={"phone": "01999999999", "area": "Gulshan"})  # edited after asking

    detail = (await api.client.get(f"/api/v1/admin/volunteers/{member_id}", headers=api.headers(admin))).json()
    assert detail["phone"] == "01999999999" and detail["area"] == "Gulshan"  # what the form says now
    sent = detail["requests"][0]["snapshot"]  # and what it said when sent
    assert (sent["phone"], sent["area"], sent["district"]) == ("01711000000", "Mirpur", "Dhaka")
    assert sent["sites"][0]["site_name"] == "Test Lake" and sent["has_experience"] is True


# --- the admin's answer ---------------------------------------------------------------------------------------------


async def test_only_the_admin_reviews_and_only_pending_requests_can_be_answered(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id, _ = await sign_up(api)
    review = lambda who, **body: api.client.post(  # noqa: E731
        f"/api/v1/admin/volunteers/{member_id}/review", json=body, headers=api.headers(who)
    )

    assert (await review(manager, decision="approve")).status_code == 403
    assert (await review(auth_id, decision="approve")).status_code == 403
    early = await review(admin, decision="approve")  # still a draft: nothing was asked
    assert early.status_code == 409 and early.json()["error"]["code"] == "wrong_status"

    await fill_form(api, auth_id)
    await mine(api, auth_id, "post", "/request")
    approved = (await review(admin, decision="approve")).json()
    assert approved["status"] == "approved" and approved["requests"][0]["decision"] == "approved"
    assert (await review(admin, decision="approve")).status_code == 409
    assert (await review(admin, decision="reject", note="Not now")).status_code == 409
    assert "volunteer_approved" in await api.events(member_id)
    assert "volunteer_decided" in await email_kinds(api)


async def test_a_rejection_needs_a_note_and_the_volunteer_can_fix_the_form_and_ask_again(api):
    admin, _, _ = await staff(api)
    member_id, auth_id, _ = await sign_up(api)
    await fill_form(api, auth_id)
    await mine(api, auth_id, "post", "/request")
    path = f"/api/v1/admin/volunteers/{member_id}/review"

    refused = await api.client.post(path, json={"decision": "reject"}, headers=api.headers(admin))
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "note_needed"
    rejected = (
        await api.client.post(
            path, json={"decision": "reject", "note": "Please add a phone that works"}, headers=api.headers(admin)
        )
    ).json()
    assert rejected["status"] == "rejected"

    form = (await mine(api, auth_id)).json()
    assert form["status"] == "rejected" and form["review_note"] == "Please add a phone that works"
    await mine(api, auth_id, "patch", json={"phone": "01822222222"})
    again = (await mine(api, auth_id, "post", "/request")).json()
    assert again["status"] == "pending" and again["review_note"] is None
    detail = (await api.client.get(f"/api/v1/admin/volunteers/{member_id}", headers=api.headers(admin))).json()
    assert [r["decision"] for r in detail["requests"]] == ["pending", "rejected"]  # newest first, each as it was
    assert detail["requests"][1]["snapshot"]["phone"] == "01711000000"


async def test_the_list_shows_waiting_requests_first_and_filters_by_status(api):
    admin, _, _ = await staff(api)
    waiting, auth_w, _ = await sign_up(api, "Waiting Person")
    await fill_form(api, auth_w)
    await mine(api, auth_w, "post", "/request")
    draft, _, _ = await sign_up(api, "Aaron Draft")
    done, _ = await approved_volunteer(api, admin, "Done Person")

    everyone = (await api.client.get("/api/v1/admin/volunteers", headers=api.headers(admin))).json()
    ours = [v for v in everyone if v["email"].endswith(f"@{TEST_DOMAIN}")]
    assert [v["status"] for v in ours] == ["pending", "approved", "draft"]  # waiting, then by request, drafts last
    pending = (await api.client.get("/api/v1/admin/volunteers?status=pending", headers=api.headers(admin))).json()
    assert [v["name"] for v in pending] == ["Waiting Person"] and pending[0]["site_count"] == 1
    assert (
        await api.client.get("/api/v1/admin/volunteers?status=bogus", headers=api.headers(admin))
    ).status_code == 422


async def test_suspending_stops_sign_in_and_reinstating_restores_it(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    path = f"/api/v1/admin/volunteers/{member_id}/review"
    await api.client.post(path, json={"decision": "suspend"}, headers=api.headers(admin))
    assert (await api.client.get("/api/v1/me", headers=api.headers(auth_id))).status_code == 403
    assert api.auth.named("set_banned")[-1][1:] == (auth_id, True)
    listed = (await api.client.get("/api/v1/sites/zz-test-lake/volunteers", headers=api.headers(manager))).json()
    assert listed == []  # a suspended volunteer cannot be chosen
    await api.client.post(path, json={"decision": "reinstate"}, headers=api.headers(admin))
    assert (await api.client.get("/api/v1/me", headers=api.headers(auth_id))).status_code == 200
    assert api.auth.named("set_banned")[-1][1:] == (auth_id, False)
    again = await api.client.post(path, json={"decision": "reinstate"}, headers=api.headers(admin))
    assert again.status_code == 409


# --- the project manager assigns ------------------------------------------------------------------------------------


async def assign(api, who, volunteer_id, site="zz-test-lake", **extra):
    body = {"volunteer_id": str(volunteer_id), "site_id": site, **extra}
    return await api.client.post("/api/v1/volunteer-assignments", json=body, headers=api.headers(who))


async def test_the_manager_sees_only_approved_volunteers_who_marked_the_lake(api):
    admin, manager, _ = await staff(api)
    await api.add_site("zz-other-lake", "Other Lake")
    _, _ = await approved_volunteer(api, admin, "Ayesha Free", kind="available")
    await approved_volunteer(api, admin, "Bashir Keen", kind="interested")
    await approved_volunteer(api, admin, "Chitra Elsewhere", sites=("zz-other-lake",))
    _, pending_auth, _ = await sign_up(api, "Dalim Waiting")
    await fill_form(api, pending_auth)
    await mine(api, pending_auth, "post", "/request")

    listed = (await api.client.get("/api/v1/sites/zz-test-lake/volunteers", headers=api.headers(manager))).json()
    assert [(v["name"], v["kind"]) for v in listed] == [("Ayesha Free", "available"), ("Bashir Keen", "interested")]
    assert listed[0]["phone"] == "01711000000" and listed[0]["tasks_contributed"] == 0
    assert (
        await api.client.get("/api/v1/sites/zz-test-lake/volunteers", headers=api.headers(admin))
    ).status_code == 200


async def test_a_volunteer_can_only_be_assigned_where_they_said_they_can_work(api):
    admin, manager, _ = await staff(api)
    await api.add_site("zz-other-lake", "Other Lake")
    member_id, auth_id = await approved_volunteer(api, admin)

    elsewhere = await assign(api, manager, member_id, "zz-other-lake")
    assert elsewhere.status_code == 409 and elsewhere.json()["error"]["code"] == "not_available_here"
    assert "has not said they are available" in elsewhere.json()["error"]["message"]

    # They add the other lake themselves; now it works.
    await mine(api, auth_id, "put", "/sites", json={"sites": [{"site_id": "zz-other-lake", "kind": "interested"}]})
    assert (await assign(api, manager, member_id, "zz-other-lake")).status_code == 201
    # ...and taking a lake off their list stops new assignments there.
    await mine(api, auth_id, "put", "/sites", json={"sites": [{"site_id": "zz-test-lake", "kind": "available"}]})
    assert (await assign(api, manager, member_id, "zz-other-lake")).status_code == 409


async def test_only_the_manager_assigns_and_only_approved_volunteers(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    assert (await assign(api, admin, member_id)).status_code == 403
    assert (await assign(api, auth_id, member_id)).status_code == 403
    pending_id, pending_auth, _ = await sign_up(api, "Eli Pending")
    await fill_form(api, pending_auth)
    not_approved = await assign(api, manager, pending_id)
    assert not_approved.status_code == 409 and not_approved.json()["error"]["code"] == "not_approved"
    assert (await assign(api, manager, "00000000-0000-4000-8000-0000000000ee")).status_code == 404
    assert (await assign(api, manager, member_id, "no-such-lake")).status_code == 404


async def test_an_assignment_can_name_a_task_at_the_same_lake_only(api):
    admin, manager, manager_id = await staff(api)
    await api.add_site("zz-other-lake", "Other Lake")
    member_id, _ = await approved_volunteer(api, admin)
    task = await api.db.fetchval(
        """insert into tasks (title, site_id, origin, due_date, priority, status, assigned_by_id)
           values ('Clear the bank', 'zz-test-lake', 'manual', current_date + 7, 'Low', 'open', $1) returning id""",
        manager_id,
    )
    elsewhere = await api.db.fetchval(
        """insert into tasks (title, site_id, origin, due_date, priority, status)
           values ('Other bank', 'zz-other-lake', 'manual', current_date + 7, 'Low', 'open') returning id"""
    )
    assert (await assign(api, manager, member_id, task_id=elsewhere)).json()["error"]["code"] == "task_other_site"
    assert (await assign(api, manager, member_id, task_id="TL-999999")).status_code == 404
    made = await assign(api, manager, member_id, task_id=task, note="Bring gloves")
    assert made.status_code == 201
    body = made.json()
    assert (body["status"], body["task_id"], body["task_title"], body["site_name"]) == (
        "offered",
        task,
        "Clear the bank",
        "Test Lake",
    )
    again = await assign(api, manager, member_id, task_id=task)
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_assigned"
    assert "volunteer_assigned" in await email_kinds(api)


async def test_the_volunteer_answers_their_own_assignment_once(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    _, other_auth = await approved_volunteer(api, admin, "Other Volunteer")
    assignment = (await assign(api, manager, member_id)).json()["id"]
    path = f"/api/v1/me/volunteer/assignments/{assignment}/respond"

    mine_list = (await mine(api, auth_id, "get", "/assignments")).json()
    assert [a["id"] for a in mine_list] == [assignment]
    assert (await mine(api, other_auth, "get", "/assignments")).json() == []
    assert (await api.client.post(path, json={"accept": True}, headers=api.headers(other_auth))).status_code == 404
    accepted = await api.client.post(path, json={"accept": True}, headers=api.headers(auth_id))
    assert accepted.json()["status"] == "accepted"
    again = await api.client.post(path, json={"accept": False}, headers=api.headers(auth_id))
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_answered"


# --- certificates ---------------------------------------------------------------------------------------------------


async def work(api, manager, member_id, auth_id, *, contributed=True):
    """One assignment, accepted and then completed. Returns the assignment id."""
    assignment = (await assign(api, manager, member_id)).json()["id"]
    await api.client.post(
        f"/api/v1/me/volunteer/assignments/{assignment}/respond", json={"accept": True}, headers=api.headers(auth_id)
    )
    done = await api.client.post(
        f"/api/v1/volunteer-assignments/{assignment}/complete",
        json={"contributed": contributed},
        headers=api.headers(manager),
    )
    assert done.status_code == 200, done.text
    return assignment


async def pending_certificates(api, admin):
    return (await api.client.get("/api/v1/admin/certificates?status=pending", headers=api.headers(admin))).json()


async def test_only_an_accepted_assignment_can_be_completed_and_by_the_manager(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    assignment = (await assign(api, manager, member_id)).json()["id"]
    complete = f"/api/v1/volunteer-assignments/{assignment}/complete"
    early = await api.client.post(complete, json={"contributed": True}, headers=api.headers(manager))
    assert early.status_code == 409 and early.json()["error"]["code"] == "not_accepted"
    await api.client.post(
        f"/api/v1/me/volunteer/assignments/{assignment}/respond", json={"accept": True}, headers=api.headers(auth_id)
    )
    assert (
        await api.client.post(complete, json={"contributed": True}, headers=api.headers(auth_id))
    ).status_code == 403
    assert (await api.client.post(complete, json={"contributed": True}, headers=api.headers(admin))).status_code == 403
    done = (await api.client.post(complete, json={"contributed": True}, headers=api.headers(manager))).json()
    assert (done["status"], done["contributed"]) == ("completed", True)
    assert (
        await api.client.post(complete, json={"contributed": True}, headers=api.headers(manager))
    ).status_code == 409
    cancel = await api.client.post(f"/api/v1/volunteer-assignments/{assignment}/cancel", headers=api.headers(manager))
    assert cancel.status_code == 409  # finished work cannot be cancelled


async def test_a_task_the_volunteer_did_not_contribute_to_earns_nothing(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    await work(api, manager, member_id, auth_id, contributed=False)
    assert await pending_certificates(api, admin) == []
    form = (await mine(api, auth_id)).json()
    assert form["tasks_contributed"] == 0


async def test_each_contribution_earns_a_certificate_and_five_earn_a_milestone_too(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    for turn in range(1, 6):
        await work(api, manager, member_id, auth_id)
        waiting = await pending_certificates(api, admin)
        assert len([c for c in waiting if c["kind"] == "contribution"]) == turn
        assert len([c for c in waiting if c["kind"] == "milestone"]) == (1 if turn == 5 else 0)
    milestone = next(c for c in await pending_certificates(api, admin) if c["kind"] == "milestone")
    assert (milestone["tasks_count"], milestone["title"]) == (5, "5 contributions to TerraLink")
    first = [c for c in await pending_certificates(api, admin) if c["kind"] == "contribution"][-1]
    assert first["tasks_count"] == 1 and first["title"] == "Certificate of Contribution at Test Lake"
    assert (await mine(api, auth_id)).json()["tasks_contributed"] == 5


async def test_a_certificate_is_the_volunteers_only_after_the_admin_issues_it(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    await work(api, manager, member_id, auth_id)
    [certificate] = await pending_certificates(api, admin)
    assert (await mine(api, auth_id, "get", "/certificates")).json() == []  # not yet

    path = f"/api/v1/admin/certificates/{certificate['id']}/issue"
    assert (await api.client.post(path, headers=api.headers(manager))).status_code == 403
    assert (await api.client.post(path, headers=api.headers(auth_id))).status_code == 403
    issued = (await api.client.post(path, headers=api.headers(admin))).json()
    assert issued["status"] == "issued" and issued["code"].startswith("TLC-") and issued["issued_at"]
    again = await api.client.post(path, headers=api.headers(admin))
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_issued"

    shown = (await mine(api, auth_id, "get", "/certificates")).json()
    assert [(c["code"], c["site_name"]) for c in shown] == [(issued["code"], "Test Lake")]
    assert "certificate_issued" in await email_kinds(api)
    assert "certificate_issued" in await api.events(member_id)


async def test_anyone_can_check_a_certificate_code_and_sees_only_who_and_what_for(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    await work(api, manager, member_id, auth_id)
    [certificate] = await pending_certificates(api, admin)
    code = (
        await api.client.post(f"/api/v1/admin/certificates/{certificate['id']}/issue", headers=api.headers(admin))
    ).json()["code"]

    checked = await api.client.get(f"/api/v1/public/certificates/{code}")  # no sign-in
    assert checked.status_code == 200
    assert set(checked.json()) == {
        "code", "volunteer_name", "title", "kind", "tasks_count", "issued_at", "status", "revoked_at",
    }  # fmt: skip
    assert checked.json()["volunteer_name"] == "Rina Akter"
    assert (checked.json()["status"], checked.json()["revoked_at"]) == ("issued", None)
    assert (
        await api.client.get(f"/api/v1/public/certificates/{code.lower()}")
    ).status_code == 200  # typed in lower case
    assert (await api.client.get("/api/v1/public/certificates/TLC-AAAA-BBBB-CCCC")).status_code == 404


async def test_a_pending_certificate_cannot_be_verified(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    await work(api, manager, member_id, auth_id)
    assert (await api.client.get("/api/v1/public/certificates/TLC-AAAA-BBBB-CCCC")).status_code == 404


# --- keeping volunteers out of the staff lists ----------------------------------------------------------------------


async def test_volunteers_are_not_in_the_team_the_accounts_list_or_the_workspace(api):
    admin, manager, _ = await staff(api)
    member_id, _ = await approved_volunteer(api, admin, "Visible Volunteer")
    email = (await api.member_by_email(f"visible-vol@{TEST_DOMAIN}"))["email"]

    team = (await api.client.get("/api/v1/team", headers=api.headers(manager))).json()
    assert email not in [m["email"] for m in team]
    accounts = (await api.client.get("/api/v1/admin/accounts", headers=api.headers(admin))).json()
    assert email not in [m["email"] for m in accounts]
    snapshot = (await api.client.get("/api/v1/workspace", headers=api.headers(manager))).json()
    assert email not in [m["email"] for m in snapshot["teamMembers"]]


async def test_the_admin_cannot_change_a_volunteer_through_the_staff_account_pages(api):
    admin, _, _ = await staff(api)
    member_id, _ = await approved_volunteer(api, admin)
    changed = await api.client.patch(
        f"/api/v1/admin/accounts/{member_id}", json={"role": "coordinator"}, headers=api.headers(admin)
    )
    assert changed.status_code == 409 and changed.json()["error"]["code"] == "is_volunteer"
    made = await api.client.post(
        "/api/v1/admin/accounts",
        json={
            "email": f"rina-vol@{TEST_DOMAIN}",
            "name": "Rina Akter",
            "role": "coordinator",
            "delivery": "password",
            "password": PASSWORD,
        },
        headers=api.headers(admin),
    )
    assert made.status_code == 409 and made.json()["error"]["code"] == "is_volunteer"


async def test_a_volunteer_sees_nothing_of_other_volunteers(api):
    admin, manager, _ = await staff(api)
    member_id, auth_id = await approved_volunteer(api, admin)
    other_id, other_auth = await approved_volunteer(api, admin, "Other Volunteer")
    assignment = (await assign(api, manager, other_id)).json()["id"]
    await api.client.post(
        f"/api/v1/me/volunteer/assignments/{assignment}/respond", json={"accept": True}, headers=api.headers(other_auth)
    )
    await api.client.post(
        f"/api/v1/volunteer-assignments/{assignment}/complete", json={"contributed": True}, headers=api.headers(manager)
    )
    assert (await mine(api, auth_id, "get", "/assignments")).json() == []
    assert (await mine(api, auth_id, "get", "/certificates")).json() == []
    assert (await mine(api, auth_id)).json()["tasks_contributed"] == 0
