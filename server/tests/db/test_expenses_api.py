"""Expenses, top-up requests and the lake budget through the real API and database (BACKEND_PLAN.md §2a)."""

from datetime import timedelta

import pytest

from app.core.clock import today_in_dhaka

TODAY = today_in_dhaka()
NEXT_WEEK = (TODAY + timedelta(days=7)).isoformat()


class Team:
    pass


async def team(api, estimate=1000, planned=None):
    t = Team()
    t.manager_id, t.manager = await api.add_member("Nusrat Jahan", "manager")
    t.coord_id, t.coord = await api.add_member("Rahim Uddin", "coordinator")
    t.other_id, t.other = await api.add_member("Sadia Akter", "coordinator")
    t.site = await api.add_site()
    if planned is not None:
        await api.db.execute("insert into site_budgets (site_id, planned) values ($1, $2)", t.site, planned)
    response = await api.client.post(
        "/api/v1/tasks",
        json={
            "title": "Clear the north bank",
            "site_id": t.site,
            "assignee_id": str(t.coord_id),
            "due_date": NEXT_WEEK,
            "estimated_cost": estimate,
        },
        headers=api.headers(t.manager),
    )
    t.task = response.json()["id"]
    return t


async def add(api, who, t, spend, *, receipt=True, **changes):
    values = {
        "task_id": t.task,
        "category": "labor",
        "amount": spend,
        "date": TODAY.isoformat(),
        "description": "Day labour",
    }
    if receipt and who == t.coord:
        values["receipt_media_id"] = str(await api.add_photo(kind="receipt", by=t.coord_id))
    values.update(changes)
    return await api.client.post("/api/v1/expenses", json=values, headers=api.headers(who))


async def review(api, t, expense_id, decision, note=None):
    return await api.client.post(
        f"/api/v1/expenses/{expense_id}/review",
        json={"decision": decision, "note": note},
        headers=api.headers(t.manager),
    )


async def task(api, t):
    return (await api.client.get(f"/api/v1/tasks/{t.task}", headers=api.headers(t.manager))).json()


async def summary(api, t):
    return (await api.client.get("/api/v1/budget/summary", headers=api.headers(t.manager))).json()


def lake(body, t):
    return next(row for row in body["lakes"] if row["site_id"] == t.site)


# --- who may do what --------------------------------------------------------------------------------------------------


async def test_each_endpoint_is_for_its_own_role(api):
    t = await team(api)
    _, boss = await api.add_member("Root Admin", "admin")
    expense = (await add(api, t.coord, t, 100)).json()["id"]
    assert (await api.client.get("/api/v1/expenses")).status_code == 401
    assert (await api.client.get("/api/v1/expenses", headers=api.headers(boss))).status_code == 403
    assert (await api.client.get("/api/v1/budget/summary", headers=api.headers(t.coord))).status_code == 403
    assert (await api.client.get("/api/v1/budget/summary", headers=api.headers(boss))).status_code == 403
    assert (await review(api, t, expense, "approved")).status_code == 409  # already approved: manager may review
    refused = await api.client.post(
        f"/api/v1/expenses/{expense}/review", json={"decision": "approved"}, headers=api.headers(t.coord)
    )
    assert refused.status_code == 403


# --- recording --------------------------------------------------------------------------------------------------------


async def test_an_expense_within_the_task_budget_is_accepted_at_once(api):
    t = await team(api)
    response = await add(api, t.coord, t, 400, receipt_note="  Bought at the market ")
    body = response.json()
    assert response.status_code == 201 and body["id"].startswith("EXP-")
    assert (body["approval_status"], body["auto_approved"], body["reviewed_by"]) == ("approved", True, None)
    assert body["review_note"] == "Within the task budget, accepted automatically." and body["top_up"] is None
    assert (body["site_id"], body["task_title"], body["created_by"]) == (t.site, "Clear the north bank", "Rahim Uddin")
    assert body["receipt_note"] == "Bought at the market" and body["receipt_media_id"] is not None
    after = await task(api, t)
    assert (after["actual_cost"], after["remaining_budget"]) == (400, 600)
    assert after["activity"][0]["action"] == f"Expense {body['id']} of 400 added"
    exactly = await add(api, t.coord, t, 600)  # the last of the budget fits exactly
    assert exactly.json()["approval_status"] == "approved"


async def test_the_managers_own_expense_is_always_accepted_and_needs_no_receipt(api):
    t = await team(api)
    body = (await add(api, t.manager, t, 5000)).json()  # far over the task budget
    assert (body["approval_status"], body["auto_approved"], body["reviewed_by"]) == ("approved", False, "Nusrat Jahan")
    assert body["review_note"] is None and body["receipt_media_id"] is None
    assert (await task(api, t))["actual_cost"] == 5000


async def test_a_managers_expense_over_the_task_budget_raises_the_budget_so_the_books_add_up(api):
    t = await team(api)  # a budget of 1000
    await add(api, t.coord, t, 800)
    body = (await add(api, t.manager, t, 500)).json()  # 300 more than the 200 left
    assert body["approval_status"] == "approved"
    after = await task(api, t)
    assert (after["budget"], after["actual_cost"], after["remaining_budget"]) == (1300, 1300, 0)
    assert after["top_ups"][0]["amount"] == 300 and after["top_ups"][0]["expense_id"] == body["id"]
    assert "task budget raised by 300 to cover it" in after["activity"][0]["action"]
    inside = await add(api, t.manager, t, 0.5)  # nothing left, so even a small one raises it by exactly its own amount
    assert inside.status_code == 201 and (await task(api, t))["budget"] == 1300.5


async def test_cancelling_a_task_closes_the_money_requests_still_waiting_on_it(api):
    t = await team(api)
    await add(api, t.coord, t, 800)
    waiting = (await add(api, t.coord, t, 500, top_up={"amount": 300, "reason": "Boat hire was dearer"})).json()["id"]
    cancelled = await api.client.post(
        f"/api/v1/tasks/{t.task}/status",
        json={"status": "cancelled", "reason": "The city did it already"},
        headers=api.headers(t.manager),
    )
    assert cancelled.status_code == 200
    closed = (await api.client.get(f"/api/v1/expenses/{waiting}", headers=api.headers(t.manager))).json()
    assert closed["approval_status"] == "rejected" and "cancelled" in closed["review_note"]
    assert (await task(api, t))["pending_cost"] == 0
    # A request the manager had not yet answered can no longer be approved on a task that is closed.
    again = await review(api, t, waiting, "approved")
    assert again.status_code == 409


async def test_a_request_on_a_task_that_is_already_closed_cannot_be_approved(api):
    t = await team(api)
    await add(api, t.coord, t, 800)
    waiting = (await add(api, t.coord, t, 500, top_up={"amount": 300, "reason": "Boat hire was dearer"})).json()["id"]
    await api.db.execute(
        "update tasks set status = 'cancelled', cancel_reason = 'Done by the city' where id = $1", t.task
    )
    refused = await review(api, t, waiting, "approved")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "task_closed"
    rejected = await review(api, t, waiting, "rejected", "The task was cancelled")
    assert rejected.status_code == 200  # saying no is always possible


async def test_going_over_the_budget_needs_a_top_up_request_and_waits_for_the_manager(api):
    t = await team(api)
    await add(api, t.coord, t, 800)
    # 500 against 200 left: 300 over.
    small = await add(api, t.coord, t, 500, top_up={"amount": 100, "reason": "Boat hire was dearer"})
    assert small.status_code == 422 and small.json()["error"]["code"] == "topup_too_small"
    assert (await add(api, t.coord, t, 500)).json()["error"]["code"] == "topup_too_small"
    vague = await add(api, t.coord, t, 500, top_up={"amount": 300, "reason": "no"})
    assert vague.status_code == 422 and vague.json()["error"]["code"] == "reason_needed"
    assert await api.db.fetchval("select count(*) from expenses where task_id = $1", t.task) == 1

    asked = await add(api, t.coord, t, 500, top_up={"amount": 350, "reason": "  Boat hire was dearer "})
    body = asked.json()
    assert asked.status_code == 201 and (body["approval_status"], body["auto_approved"]) == ("pending", False)
    assert (
        body["top_up"] == {"amount": 350, "reason": "Boat hire was dearer", "granted": None}
        and body["reviewed_at"] is None
    )
    after = await task(api, t)  # a pending request spends nothing yet
    assert (after["actual_cost"], after["pending_cost"], after["budget"]) == (800, 500, 1000)
    assert after["activity"][0]["action"].endswith("(waiting for extra budget approval)")


@pytest.mark.parametrize(
    "changes, status, code",
    [
        ({"amount": 0}, 422, "amount_needed"),
        ({"amount": -5}, 422, "amount_needed"),
        ({"description": " ab "}, 422, "description_short"),
        ({"date": (TODAY + timedelta(days=1)).isoformat()}, 422, "date_in_future"),
        ({"category": "snacks"}, 422, "invalid"),
        ({"task_id": "TL-99999"}, 404, "not_found"),
    ],
)
async def test_bad_expenses_are_refused(api, changes, status, code):
    t = await team(api)
    response = await add(api, t.coord, t, 100, **changes)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code or code == "invalid"
    assert await api.db.fetchval("select count(*) from expenses where site_id = $1", t.site) == 0


async def test_a_coordinator_needs_a_receipt_and_it_must_be_their_own_unused_photo(api):
    t = await team(api)
    missing = await add(api, t.coord, t, 100, receipt=False)
    assert missing.status_code == 422 and missing.json()["error"]["code"] == "receipt_needed"
    theirs = str(await api.add_photo(kind="receipt", by=t.other_id))
    wrong_owner = await add(api, t.coord, t, 100, receipt=False, receipt_media_id=theirs)
    assert wrong_owner.json()["error"]["code"] == "receipt_missing"
    photo = str(await api.add_photo(kind="receipt", by=t.coord_id))
    assert (await add(api, t.coord, t, 100, receipt=False, receipt_media_id=photo)).status_code == 201
    reuse = await add(api, t.coord, t, 100, receipt=False, receipt_media_id=photo)  # a receipt is for one expense
    assert reuse.json()["error"]["code"] == "receipt_missing"


async def test_a_coordinator_can_only_spend_on_their_own_open_tasks(api):
    t = await team(api)
    assert (await add(api, t.other, t, 100)).status_code == 403
    no_task = await add(api, t.coord, t, 100, task_id=None)
    assert no_task.status_code == 422 and no_task.json()["error"]["code"] == "task_needed"
    await api.client.post(
        f"/api/v1/tasks/{t.task}/status", json={"status": "cancelled", "reason": "Not needed any more"},
        headers=api.headers(t.manager),
    )  # fmt: skip
    closed = await add(api, t.coord, t, 100)
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "task_closed"
    assert (await add(api, t.manager, t, 100)).status_code == 409  # not even the manager


async def test_the_manager_can_book_a_lake_level_expense_with_no_task(api):
    t = await team(api, planned=10000)
    response = await add(api, t.manager, t, 700, task_id=None, site_id=t.site)
    body = response.json()
    assert response.status_code == 201 and body["task_id"] is None and body["site_id"] == t.site
    assert lake(await summary(api, t), t)["actual"] == 700
    nowhere = await add(api, t.manager, t, 700, task_id=None, site_id="zz-nowhere")
    assert nowhere.status_code == 404 and (await add(api, t.manager, t, 5, task_id=None)).status_code == 404


# --- reviewing --------------------------------------------------------------------------------------------------------


async def test_approving_a_request_raises_the_task_budget_by_what_was_asked(api):
    t = await team(api, planned=100000)
    await add(api, t.coord, t, 800)
    expense = (await add(api, t.coord, t, 500, top_up={"amount": 350, "reason": "Boat hire was dearer"})).json()["id"]
    done = (await review(api, t, expense, "approved", "Fair enough")).json()
    assert (done["approval_status"], done["reviewed_by"], done["review_note"]) == (
        "approved",
        "Nusrat Jahan",
        "Fair enough",
    )
    assert done["lake_budget_added"] is None
    after = await task(api, t)
    assert (after["extra_budget"], after["budget"], after["actual_cost"], after["remaining_budget"]) == (
        350,
        1350,
        1300,
        50,
    )
    assert after["top_ups"][0]["amount"] == 350 and after["top_ups"][0]["expense_id"] == expense
    assert after["activity"][0]["action"] == f"Extra budget of 350 approved with expense {expense}: Fair enough"
    assert (await review(api, t, expense, "rejected", "Changed my mind")).status_code == 409  # decided once


async def test_an_approved_request_says_what_was_given_when_that_is_more_than_was_asked(api):
    t = await team(api, estimate=1000, planned=50000)
    asked = (await add(api, t.coord, t, 1200, top_up={"amount": 200, "reason": "Extra truck"})).json()
    assert asked["top_up"] == {"amount": 200, "reason": "Extra truck", "granted": None}
    await add(api, t.manager, t, 900)  # the task spends most of its budget while the request waits
    answered = (await review(api, t, asked["id"], "approved")).json()
    assert answered["top_up"] == {"amount": 200, "reason": "Extra truck", "granted": 1100}
    activity = await api.db.fetchval(
        "select detail #>> '{}' from task_activity where task_id = $1 and detail #>> '{}' like '%Extra budget%'", t.task
    )
    assert "Extra budget of 1,100 approved" in activity
    record = (await api.client.get("/api/v1/workspace", headers=api.headers(t.coord))).json()
    expense = next(e for e in record["expenses"] if e["id"] == asked["id"])
    assert expense["topUp"] == {"amount": 200, "reason": "Extra truck", "granted": 1100}
    inbox = (await api.client.get("/api/v1/inbox", headers=api.headers(t.coord))).text
    assert "1,100 extra" in inbox and "200 extra" not in inbox


async def test_rejecting_needs_a_reason_and_spends_nothing(api):
    t = await team(api)
    await add(api, t.coord, t, 800)
    expense = (await add(api, t.coord, t, 500, top_up={"amount": 300, "reason": "Boat hire was dearer"})).json()["id"]
    refused = await review(api, t, expense, "rejected", "no")
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "reason_needed"
    done = (await review(api, t, expense, "rejected", "Use the existing boat")).json()
    assert (done["approval_status"], done["review_note"]) == ("rejected", "Use the existing boat")
    after = await task(api, t)
    assert (after["actual_cost"], after["budget"], after["pending_cost"], after["top_ups"]) == (800, 1000, 0, [])
    assert (
        after["activity"][0]["action"]
        == f"Expense {expense} rejected with its extra-budget request: Use the existing boat"
    )


async def test_an_unknown_expense_is_a_404(api):
    t = await team(api)
    assert (await review(api, t, "EXP-99999", "approved")).status_code == 404


async def test_approving_over_the_lake_plan_raises_the_lake_budget_and_logs_it(api):
    t = await team(api, planned=1100)
    await add(api, t.coord, t, 800)
    expense = (await add(api, t.coord, t, 500, top_up={"amount": 300, "reason": "Boat hire was dearer"})).json()["id"]
    # The lake has spent 800 of 1100; approving 500 takes it to 1300, so 200 is added.
    done = (await review(api, t, expense, "approved")).json()
    assert done["lake_budget_added"] == 200
    row = lake(await summary(api, t), t)
    assert (row["planned"], row["actual"], row["remaining"], row["over_budget"]) == (1300, 1300, 0, False)
    change = await api.db.fetchrow(
        "select kind, amount_before::float8 b, amount_after::float8 a, expense_id from site_budget_changes where site_id = $1",
        t.site,
    )
    assert (change["kind"], change["b"], change["a"], change["expense_id"]) == ("topup_approved", 1100, 1300, expense)


async def test_a_lake_with_room_is_not_topped_up(api):
    t = await team(api, planned=50000)
    expense = (await add(api, t.coord, t, 1500, top_up={"amount": 500, "reason": "Boat hire was dearer"})).json()["id"]
    assert (await review(api, t, expense, "approved")).json()["lake_budget_added"] is None
    assert await api.db.fetchval("select count(*) from site_budget_changes where site_id = $1", t.site) == 0
    assert lake(await summary(api, t), t)["planned"] == 50000


async def test_a_lake_with_no_budget_set_is_raised_from_zero(api):
    t = await team(api)  # no site_budgets row at all
    expense = (await add(api, t.coord, t, 1500, top_up={"amount": 500, "reason": "Boat hire was dearer"})).json()["id"]
    assert (await review(api, t, expense, "approved")).json()["lake_budget_added"] == 1500
    assert lake(await summary(api, t), t)["planned"] == 1500


# --- reading ----------------------------------------------------------------------------------------------------------


async def test_a_coordinator_sees_only_expenses_on_their_own_tasks(api):
    t = await team(api)
    mine = (await add(api, t.coord, t, 100)).json()["id"]
    other_task = (
        await api.client.post(
            "/api/v1/tasks",
            json={"title": "Other work", "site_id": t.site, "assignee_id": str(t.other_id), "due_date": NEXT_WEEK},
            headers=api.headers(t.manager),
        )
    ).json()["id"]
    theirs = (await add(api, t.manager, t, 50, task_id=other_task)).json()["id"]
    everyone = {x["id"] for x in (await api.client.get("/api/v1/expenses", headers=api.headers(t.manager))).json()}
    assert everyone == {mine, theirs}
    own = (await api.client.get("/api/v1/expenses", headers=api.headers(t.coord))).json()
    assert [x["id"] for x in own] == [mine]
    assert (await api.client.get(f"/api/v1/expenses/{mine}", headers=api.headers(t.coord))).status_code == 200
    assert (await api.client.get(f"/api/v1/expenses/{theirs}", headers=api.headers(t.coord))).status_code == 404
    pending_only = await api.client.get("/api/v1/expenses?status=pending", headers=api.headers(t.manager))
    assert pending_only.json() == []
    by_task = await api.client.get(f"/api/v1/expenses?task_id={other_task}", headers=api.headers(t.manager))
    assert [x["id"] for x in by_task.json()] == [theirs]


async def test_the_budget_summary_adds_up(api):
    t = await team(api, estimate=2000, planned=5000)
    await add(api, t.coord, t, 600)
    await add(api, t.manager, t, 300, task_id=None, site_id=t.site)
    await add(api, t.coord, t, 2000, top_up={"amount": 700, "reason": "Boat hire was dearer"})  # pending, not counted
    body = await summary(api, t)
    row = lake(body, t)
    assert (row["planned"], row["actual"], row["remaining"], row["task_count"], row["over_budget"]) == (
        5000,
        900,
        4100,
        1,
        False,
    )
    # Only this task is open: 2000 given, 600 used, so 1400 is still to be spent.
    assert body["pending"] >= 1400
    others = [r for r in body["lakes"] if r["site_id"] != t.site]
    assert body["total"] == sum(r["planned"] for r in body["lakes"]) and body["spent"] == sum(
        r["actual"] for r in body["lakes"]
    )
    assert body["remaining"] == body["total"] - body["spent"] and body["over_budget_count"] == sum(
        1 for r in body["lakes"] if r["over_budget"]
    )
    assert len(body["lakes"]) == len(others) + 1


async def test_the_summary_flags_a_lake_that_is_over_budget(api):
    t = await team(api, planned=500)
    await add(api, t.manager, t, 800)  # the manager may overspend
    row = lake(await summary(api, t), t)
    assert (row["remaining"], row["over_budget"]) == (-300, True)
    assert (await summary(api, t))["over_budget_count"] >= 1
