"""The field-task workflow through the real API and database (BACKEND_PLAN.md §2a)."""

from datetime import timedelta

import pytest

from app.core.clock import today_in_dhaka

TODAY = today_in_dhaka()
NEXT_WEEK = (TODAY + timedelta(days=7)).isoformat()


class Team:
    """A manager, a coordinator, a second coordinator and a lake, each with a login."""


async def team(api):
    t = Team()
    t.manager_id, t.manager = await api.add_member("Nusrat Jahan", "manager")
    t.coord_id, t.coord = await api.add_member("Rahim Uddin", "coordinator")
    t.other_id, t.other = await api.add_member("Sadia Akter", "coordinator")
    t.site = await api.add_site()
    return t


def body(t, **changes):
    values = {
        "title": "Clear the north bank",
        "site_id": t.site,
        "assignee_id": str(t.coord_id),
        "due_date": NEXT_WEEK,
        "priority": "High",
        "estimated_cost": 5000,
    }
    values.update(changes)
    return values


async def make_task(api, t, **changes):
    response = await api.client.post("/api/v1/tasks", json=body(t, **changes), headers=api.headers(t.manager))
    assert response.status_code == 201, response.json()
    return response.json()


async def call(api, who, method, path, **json):
    return await api.client.request(method, f"/api/v1/tasks{path}", headers=api.headers(who), json=json or None)


async def start(api, t, task_id):
    return await call(api, t.coord, "POST", f"/{task_id}/status", status="in_progress")


def proof(photos, **changes):
    values = {
        "summary": "Cleared the bank and bagged the waste.",
        "completed_on": TODAY.isoformat(),
        "photo_ids": [str(photo) for photo in photos],
    }
    values.update(changes)
    return values


async def submit(api, t, task_id, photos=None, **changes):
    photos = photos if photos is not None else [await api.add_photo(kind="completion", by=t.coord_id)]
    return await call(api, t.coord, "POST", f"/{task_id}/submissions", **proof(photos, **changes))


async def to_review(api, t):
    task = await make_task(api, t)
    await start(api, t, task["id"])
    assert (await submit(api, t, task["id"])).status_code == 201
    return task["id"]


# --- who may do what --------------------------------------------------------------------------------------------------


async def test_each_endpoint_is_for_its_own_role(api):
    t = await team(api)
    _, boss = await api.add_member("Root Admin", "admin")
    task = await make_task(api, t)
    tid = task["id"]
    assert (await api.client.get("/api/v1/tasks")).status_code == 401
    assert (await call(api, boss, "GET", "")).status_code == 403
    # A coordinator cannot create, plan, review or fund a task.
    assert (await call(api, t.coord, "POST", "", **body(t))).status_code == 403
    assert (await call(api, t.coord, "PATCH", f"/{tid}/plan", priority="Low")).status_code == 403
    assert (
        await call(api, t.coord, "POST", f"/{tid}/review", decision="approved", outcome="resolved")
    ).status_code == 403
    assert (await call(api, t.coord, "POST", f"/{tid}/budget", amount=100)).status_code == 403
    # The manager does not do the field work.
    assert (await call(api, t.manager, "POST", f"/{tid}/status", status="in_progress")).status_code == 403
    assert (await call(api, t.manager, "POST", f"/{tid}/submissions", **proof([]))).status_code in (403, 422)


# --- creating ---------------------------------------------------------------------------------------------------------


async def test_the_manager_creates_and_assigns_a_task(api):
    t = await team(api)
    task = await make_task(api, t, description="  Bags are at the gate  ", notify_calendar=False)
    assert task["id"].startswith("TL-") and task["status"] == "open" and task["origin"] == "manual"
    assert (task["assignee"], task["assignee_initials"], task["assigned_by"]) == ("Rahim Uddin", "RU", "Nusrat Jahan")
    assert task["site_name"] == "Test Lake" and task["description"] == "Bags are at the gate"
    assert (task["estimated_cost"], task["budget"], task["actual_cost"], task["remaining_budget"]) == (
        5000,
        5000,
        0,
        5000,
    )
    assert task["overdue"] is False and task["notify_email"] is True and task["notify_calendar"] is False
    assert task["activity"][0]["action"] == "Task created" and task["activity"][0]["actor"] == "Nusrat Jahan"
    assert task["comments"] == [] and task["submissions"] == [] and task["top_ups"] == []


@pytest.mark.parametrize(
    "changes, code",
    [
        ({"title": " ab "}, "title_needed"),
        ({"estimated_cost": -1}, "estimate_negative"),
        ({"due_date": (TODAY - timedelta(days=1)).isoformat()}, "date_in_past"),
        ({"priority": "Whenever"}, "invalid"),
        ({"origin": "report"}, "origin_mismatch"),
    ],
)
async def test_bad_tasks_are_refused(api, changes, code):
    t = await team(api)
    response = await call(api, t.manager, "POST", "", **body(t, **changes))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code or code == "invalid"
    assert await api.db.fetchval("select count(*) from tasks where site_id = $1", t.site) == 0


async def test_an_unknown_lake_is_a_404(api):
    t = await team(api)
    assert (await call(api, t.manager, "POST", "", **body(t, site_id="zz-nowhere"))).status_code == 404


async def test_only_a_coordinator_who_can_sign_in_can_be_given_work(api):
    t = await team(api)
    manager_id, _ = await api.add_member("Another Manager", "manager")
    off_id, _ = await api.add_member("Sign In Off", "coordinator", can_sign_in=False)
    gone_id, _ = await api.add_member("Gone Away", "coordinator", deactivated=True)
    nobody_id, _ = await api.add_member("No Login Yet", "coordinator", can_sign_in=False, login=False)
    for person in (manager_id, off_id, gone_id, nobody_id, "00000000-0000-4000-8000-0000000000ff"):
        response = await call(api, t.manager, "POST", "", **body(t, assignee_id=str(person)))
        assert response.status_code == 422 and response.json()["error"]["code"] == "assignee_not_eligible", person


async def test_a_task_from_a_report_needs_the_report_to_be_under_review_or_verified(api):
    t = await team(api)
    report = await api.db.fetchval(
        """insert into community_reports (site_id, category, description, location, observed_at, reporter_email)
           values ($1, 'waste_dumping', 'Plastic waste along the bank', ST_GeogFromText('POINT(90.405 23.805)'), $2, 'x@t.test')
           returning id""",
        t.site, TODAY,
    )  # fmt: skip
    refused = await call(api, t.manager, "POST", "", **body(t, report_id=report))
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "report_not_reviewed"
    await api.db.execute("update community_reports set status = 'under_review' where id = $1", report)
    task = await make_task(api, t, report_id=report)
    assert task["origin"] == "report" and task["report_id"] == report
    assert task["activity"][0]["action"] == f"Task created from report {report}"
    other = await api.add_site("zz-other-lake", "Other Lake")
    mismatch = await call(api, t.manager, "POST", "", **body(t, report_id=report, site_id=other))
    assert mismatch.status_code == 422 and mismatch.json()["error"]["code"] == "site_mismatch"
    assert (await call(api, t.manager, "POST", "", **body(t, report_id="RPT-99999"))).status_code == 404


# --- reading ----------------------------------------------------------------------------------------------------------


async def test_a_coordinator_sees_only_their_own_tasks(api):
    t = await team(api)
    mine = await make_task(api, t, title="Mine")
    theirs = await make_task(api, t, title="Theirs", assignee_id=str(t.other_id))
    assert {x["id"] for x in (await call(api, t.manager, "GET", "")).json()} == {mine["id"], theirs["id"]}
    assert [x["id"] for x in (await call(api, t.coord, "GET", "")).json()] == [mine["id"]]
    assert (await call(api, t.coord, "GET", f"/{mine['id']}")).status_code == 200
    assert (await call(api, t.coord, "GET", f"/{theirs['id']}")).status_code == 404  # not even whether it exists
    assert (await call(api, t.manager, "GET", "/TL-99999")).status_code == 404


async def test_open_work_is_ordered_by_deadline_then_priority_and_finished_work_goes_last(api):
    t = await team(api)
    soon = (TODAY + timedelta(days=2)).isoformat()
    later = await make_task(api, t, title="Later", due_date=(TODAY + timedelta(days=9)).isoformat())
    urgent = await make_task(api, t, title="Urgent soon", due_date=soon, priority="Urgent")
    low = await make_task(api, t, title="Low soon", due_date=soon, priority="Low")
    cancelled = await make_task(api, t, title="Cancelled", due_date=(TODAY + timedelta(days=1)).isoformat())
    await call(api, t.manager, "POST", f"/{cancelled['id']}/status", status="cancelled", reason="Not needed any more")
    order = [x["id"] for x in (await call(api, t.manager, "GET", "")).json()]
    assert order == [urgent["id"], low["id"], later["id"], cancelled["id"]]


async def test_a_task_past_its_deadline_is_overdue_until_it_is_closed(api):
    t = await team(api)
    task = await make_task(api, t)
    await api.db.execute("update tasks set due_date = $2 where id = $1", task["id"], TODAY - timedelta(days=3))
    assert (await call(api, t.manager, "GET", f"/{task['id']}")).json()["overdue"] is True
    await call(api, t.manager, "POST", f"/{task['id']}/status", status="cancelled", reason="Not needed any more")
    assert (await call(api, t.manager, "GET", f"/{task['id']}")).json()["overdue"] is False


# --- working the task -------------------------------------------------------------------------------------------------


async def test_the_assignee_starts_blocks_and_resumes_work(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    started = (await start(api, t, tid)).json()
    assert started["status"] == "in_progress" and started["activity"][0]["action"] == "Work started"
    refused = await call(api, t.coord, "POST", f"/{tid}/status", status="blocked", reason="no")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "reason_needed"
    blocked = (await call(api, t.coord, "POST", f"/{tid}/status", status="blocked", reason="Boat not available")).json()
    assert blocked["status"] == "blocked" and blocked["blocked_reason"] == "Boat not available"
    assert blocked["activity"][0]["action"] == "Marked blocked: Boat not available"
    resumed = (await start(api, t, tid)).json()
    assert resumed["status"] == "in_progress" and resumed["blocked_reason"] is None
    assert resumed["activity"][0]["action"] == "Work resumed"


async def test_only_the_assignee_moves_the_work(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    stranger = await call(api, t.other, "POST", f"/{tid}/status", status="in_progress")
    assert stranger.status_code == 403
    assert await api.db.fetchval("select status from tasks where id = $1", tid) == "open"


@pytest.mark.parametrize(
    "status, target",
    [("open", "blocked"), ("open", "open"), ("in_progress", "open"), ("awaiting_verification", "blocked")],
)
async def test_a_move_the_flow_does_not_have_is_a_409(api, status, target):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    await api.db.execute("update tasks set status = $2 where id = $1", tid, status)
    who = t.manager if target in ("open", "cancelled") else t.coord
    response = await call(api, who, "POST", f"/{tid}/status", status=target, reason="Because I said so")
    assert response.status_code == 409 and response.json()["error"]["code"] == "bad_move"


async def test_the_manager_cancels_with_a_reason_and_can_reopen(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    path = f"/{tid}/status"
    assert (await call(api, t.manager, "POST", path, status="cancelled", reason="x")).status_code == 422
    cancelled = (await call(api, t.manager, "POST", path, status="cancelled", reason="Report was a mistake")).json()
    assert cancelled["status"] == "cancelled" and cancelled["cancel_reason"] == "Report was a mistake"
    assert (await start(api, t, tid)).status_code == 409  # a cancelled task cannot be started
    reopened = (await call(api, t.manager, "POST", path, status="open")).json()
    assert reopened["status"] == "open" and reopened["cancel_reason"] is None
    assert reopened["activity"][0]["action"] == "Task reopened"


async def test_a_coordinator_cannot_cancel(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    assert (
        await call(api, t.coord, "POST", f"/{tid}/status", status="cancelled", reason="Too hard for me")
    ).status_code == 403


# --- submitting proof -------------------------------------------------------------------------------------------------


async def test_the_assignee_submits_proof_and_the_task_waits_for_review(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    await start(api, t, tid)
    first = await api.add_photo(kind="completion", by=t.coord_id)
    second = await api.add_photo(kind="completion", by=t.coord_id)
    response = await submit(api, t, tid, [first, second], follow_up="Check again next month")
    task = response.json()
    assert response.status_code == 201 and task["status"] == "awaiting_verification"
    sub = task["submissions"][0]
    assert (sub["round"], sub["decision"], sub["submitted_by"]) == (1, "pending", "Rahim Uddin")
    assert sub["photo_ids"] == [str(first), str(second)] and sub["follow_up"] == "Check again next month"
    assert task["activity"][0]["action"] == "Completion evidence submitted (2 photos)"
    attached = await api.db.fetchval(
        "select count(*) from media where linked_table = 'task_submissions' and attached_at is not null"
    )
    assert attached >= 2


@pytest.mark.parametrize(
    "changes, status, code",
    [
        ({"summary": "Too short"}, 422, "summary_short"),
        ({"completed_on": (TODAY + timedelta(days=1)).isoformat()}, 422, "date_in_future"),
        ({"photo_ids": []}, 422, "invalid"),
        ({"photo_ids": ["00000000-0000-4000-8000-000000000999"]}, 422, "photo_missing"),
    ],
)
async def test_proof_needs_a_summary_a_date_and_stored_photos(api, changes, status, code):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    await start(api, t, tid)
    response = await submit(api, t, tid, **changes)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code or code == "invalid"
    assert await api.db.fetchval("select status from tasks where id = $1", tid) == "in_progress"


async def test_proof_needs_the_task_to_be_started_and_four_photos_are_too_many(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    early = await submit(api, t, tid)
    assert early.status_code == 409 and early.json()["error"]["code"] == "not_in_progress"
    await start(api, t, tid)
    photos = [await api.add_photo(kind="completion", by=t.coord_id) for _ in range(4)]
    assert (await submit(api, t, tid, photos)).status_code == 422


async def test_only_the_assignee_can_submit_and_only_their_own_photos(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    await start(api, t, tid)
    theirs = await api.add_photo(kind="completion", by=t.other_id)
    refused = await submit(api, t, tid, [theirs])  # someone else's upload
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "photo_missing"
    mine = await api.add_photo(kind="completion", by=t.coord_id)
    stranger = await call(api, t.other, "POST", f"/{tid}/submissions", **proof([mine]))
    assert stranger.status_code == 403
    wrong_kind = await api.add_photo(kind="receipt", by=t.coord_id)
    assert (await submit(api, t, tid, [wrong_kind])).json()["error"]["code"] == "photo_missing"


# --- reviewing --------------------------------------------------------------------------------------------------------


async def test_approving_closes_the_task_with_an_outcome(api):
    t = await team(api)
    tid = await to_review(api, t)
    refused = await call(api, t.manager, "POST", f"/{tid}/review", decision="approved")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "outcome_needed"
    done = (
        await call(
            api, t.manager, "POST", f"/{tid}/review", decision="approved", outcome="partial", note="  Most cleared "
        )
    ).json()
    assert done["status"] == "completed" and done["completed_at"] is not None
    assert done["resolution"]["outcome"] == "partial" and done["resolution"]["note"] == "Most cleared"
    assert done["resolution"]["by"] == "Nusrat Jahan"
    assert (done["submissions"][0]["decision"], done["submissions"][0]["reviewed_by"]) == ("approved", "Nusrat Jahan")
    assert done["activity"][0]["action"] == "Completion approved, outcome: partial. Most cleared"


async def test_returning_needs_a_reason_and_loops_until_the_manager_approves(api):
    t = await team(api)
    tid = await to_review(api, t)
    refused = await call(api, t.manager, "POST", f"/{tid}/review", decision="returned", note="no")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "reason_needed"
    back = (
        await call(api, t.manager, "POST", f"/{tid}/review", decision="returned", note="Photos are too dark")
    ).json()
    assert back["status"] == "in_progress" and back["last_return"]["note"] == "Photos are too dark"
    assert back["last_return"]["by"] == "Nusrat Jahan" and back["submissions"][0]["decision"] == "returned"
    assert back["activity"][0]["action"] == "Returned for more work: Photos are too dark"

    reuse = await submit(api, t, tid, [uuid_of(back["submissions"][0]["photo_ids"][0])])
    assert reuse.status_code == 422 and reuse.json()["error"]["code"] == "photo_missing"  # every round needs new photos
    again = (await submit(api, t, tid)).json()
    assert [s["round"] for s in again["submissions"]] == [1, 2] and again["status"] == "awaiting_verification"
    done = (await call(api, t.manager, "POST", f"/{tid}/review", decision="approved", outcome="resolved")).json()
    assert done["status"] == "completed" and [s["decision"] for s in done["submissions"]] == ["returned", "approved"]


def uuid_of(text):
    from uuid import UUID

    return UUID(text)


async def test_a_task_with_nothing_to_review_cannot_be_reviewed(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    response = await call(api, t.manager, "POST", f"/{tid}/review", decision="approved", outcome="resolved")
    assert response.status_code == 409 and response.json()["error"]["code"] == "nothing_to_review"


async def test_nobody_reviews_work_they_submitted(api):
    t = await team(api)
    tid = await to_review(api, t)
    # Through the API only a coordinator can submit, so make the latest submission the manager's own to test the guard.
    await api.db.execute("update task_submissions set submitted_by = $2 where task_id = $1", tid, t.manager_id)
    response = await call(api, t.manager, "POST", f"/{tid}/review", decision="approved", outcome="resolved")
    assert response.status_code == 403 and response.json()["error"]["code"] == "own_work"


async def test_resolving_a_report_task_resolves_the_report(api):
    t = await team(api)
    report = await api.db.fetchval(
        """insert into community_reports (site_id, category, description, location, observed_at, reporter_email, status)
           values ($1, 'waste_dumping', 'Plastic waste along the bank', ST_GeogFromText('POINT(90.405 23.805)'), $2, 'x@t.test',
                   'verified') returning id""",
        t.site, TODAY,
    )  # fmt: skip
    tid = (await make_task(api, t, report_id=report))["id"]
    await start(api, t, tid)
    await submit(api, t, tid)
    await call(api, t.manager, "POST", f"/{tid}/review", decision="approved", outcome="resolved")
    assert await api.db.fetchval("select stage from v_reports where id = $1", report) == "resolved"


# --- plan, comments and budget ---------------------------------------------------------------------------------------


async def test_the_manager_reassigns_and_changes_the_plan(api):
    t = await team(api)
    task = await make_task(api, t)
    later = (TODAY + timedelta(days=14)).isoformat()
    moved = (
        await call(api, t.manager, "PATCH", f"/{task['id']}/plan", assignee_id=str(t.other_id), due_date=later)
    ).json()
    assert moved["assignee"] == "Sadia Akter" and moved["due_date"] == later
    assert moved["activity"][0]["action"] == "Reassigned from Rahim Uddin to Sadia Akter"
    assert moved["assigned_at"] > task["assigned_at"]
    tweaked = (await call(api, t.manager, "PATCH", f"/{task['id']}/plan", priority="Low", estimated_cost=7000)).json()
    assert (tweaked["priority"], tweaked["estimated_cost"], tweaked["budget"]) == ("Low", 7000, 7000)
    assert tweaked["activity"][0]["action"] == "Plan updated: estimated cost, priority"
    assert (await call(api, t.coord, "GET", f"/{task['id']}")).status_code == 404  # no longer theirs


async def test_the_plan_cannot_be_changed_to_something_wrong(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    path = f"/{tid}/plan"
    off_id, _ = await api.add_member("Sign In Off", "coordinator", can_sign_in=False)
    assert (await call(api, t.manager, "PATCH", path, assignee_id=str(off_id))).json()["error"][
        "code"
    ] == "assignee_not_eligible"
    empty = await api.client.patch(f"/api/v1/tasks{path}", json={}, headers=api.headers(t.manager))
    assert empty.json()["error"]["code"] == "nothing_to_change"
    assert (await call(api, t.manager, "PATCH", path, estimated_cost=-5)).json()["error"]["code"] == "estimate_negative"
    assert (await call(api, t.manager, "PATCH", path, title="ab")).json()["error"]["code"] == "title_needed"
    await call(api, t.manager, "POST", f"/{tid}/status", status="cancelled", reason="Not needed any more")
    closed = await call(api, t.manager, "PATCH", path, priority="Low")
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "task_closed"


async def test_comments_from_the_manager_and_the_assignee_only(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    path = f"/{tid}/comments"
    assert (await call(api, t.coord, "POST", path, body="On my way")).status_code == 201
    after = (await call(api, t.manager, "POST", path, body="  Thanks, take the boat  ")).json()
    assert [(c["author"], c["body"]) for c in after["comments"]] == [
        ("Rahim Uddin", "On my way"),
        ("Nusrat Jahan", "Thanks, take the boat"),
    ]
    assert (await call(api, t.other, "POST", path, body="Can I help?")).status_code == 403
    assert (await call(api, t.manager, "POST", path, body="   ")).status_code == 422


async def test_the_manager_adds_budget_to_a_task(api):
    t = await team(api)
    tid = (await make_task(api, t))["id"]
    path = f"/{tid}/budget"
    first = (await call(api, t.manager, "POST", path, amount=1500, reason="Boat hire is dearer")).json()
    assert (first["estimated_cost"], first["extra_budget"], first["budget"], first["remaining_budget"]) == (
        5000,
        1500,
        6500,
        6500,
    )
    assert first["top_ups"][0]["amount"] == 1500 and first["top_ups"][0]["reason"] == "Boat hire is dearer"
    assert first["activity"][0]["action"] == "Budget increased by 1,500: Boat hire is dearer"
    second = (await call(api, t.manager, "POST", path, amount=500)).json()
    assert second["budget"] == 7000 and second["top_ups"][1]["reason"] == "Budget added by the project manager"
    assert (await call(api, t.manager, "POST", path, amount=0)).status_code == 422
    await call(api, t.manager, "POST", f"/{tid}/status", status="cancelled", reason="Not needed any more")
    assert (await call(api, t.manager, "POST", path, amount=10)).status_code == 409
