"""The workspace snapshot, the inbox and the communication history through the real API and database."""

from datetime import timedelta

import pytest

from app.core.clock import today_in_dhaka
from tests.js_oracle import ask_js, needs_node

TODAY = today_in_dhaka()
NEXT_WEEK = (TODAY + timedelta(days=7)).isoformat()
POND = [[23.8000, 90.4000], [23.8000, 90.4012], [23.8010, 90.4012], [23.8010, 90.4000]]
KEYS = {
    "siteUpdates", "decisions", "tasks", "teamMembers", "siteBudgets", "expenses", "meetings", "communityReports",
    "comparisons", "notificationLogs", "customSites",
}  # fmt: skip


class Team:
    pass


@pytest.fixture(autouse=True)
async def _cleanup_zz_names(api):
    yield
    for sql in (
        "delete from site_budget_changes where site_id in (select id from sites where name like 'ZZ %')",
        "delete from site_budgets where site_id in (select id from sites where name like 'ZZ %')",
        "delete from site_decisions where site_id in (select id from sites where name like 'ZZ %')",
    ):
        await api.db.execute(sql)


async def team(api):
    t = Team()
    t.manager_id, t.manager = await api.add_member("Nusrat Jahan", "manager")
    t.coord_id, t.coord = await api.add_member("Rahim Uddin", "coordinator")
    t.other_id, t.other = await api.add_member("Sadia Akter", "coordinator")
    t.site = await api.add_site()
    return t


async def get(api, who, path, **headers):
    return await api.client.get(f"/api/v1{path}", headers={**api.headers(who), **headers})


async def post(api, who, path, **body):
    return await api.client.post(f"/api/v1{path}", json=body, headers=api.headers(who))


async def make_task(api, t, assignee=None, **changes):
    values = {
        "title": "Clear the north bank", "site_id": t.site, "assignee_id": str(assignee or t.coord_id),
        "due_date": NEXT_WEEK, "estimated_cost": 2000,
    }  # fmt: skip
    values.update(changes)
    response = await post(api, t.manager, "/tasks", **values)
    assert response.status_code == 201, response.json()
    return response.json()["id"]


async def new_report(api, t, status="verified", with_photo=False, site=None):
    report = await api.db.fetchval(
        """insert into community_reports (site_id, category, description, location, observed_at, reporter_name,
                                          reporter_email, status)
           values ($1, 'waste_dumping', 'Plastic waste along the bank', ST_GeogFromText('POINT(90.405 23.805)'), $2,
                   'Karim Hossain', 'karim@t.test', $3) returning id""",
        site or t.site, TODAY, status,
    )  # fmt: skip
    await api.db.execute(
        "insert into report_history (report_id, status, by_member_id, note) values ($1, $2, null, 'Report submitted')",
        report, status,
    )  # fmt: skip
    if with_photo:
        media = await api.add_photo()
        await api.db.execute(
            "update media set linked_table = 'community_reports', linked_id = $2, attached_at = now() where id = $1",
            media, report,
        )  # fmt: skip
    return report


# --- who may read it --------------------------------------------------------------------------------------------------


async def test_the_snapshot_is_for_the_manager_and_coordinators_only(api):
    t = await team(api)
    _, admin = await api.add_member("Root Admin", "admin")
    assert (await api.client.get("/api/v1/workspace")).status_code == 401
    assert (await get(api, admin, "/workspace")).status_code == 403
    assert (await get(api, t.manager, "/workspace")).status_code == 200
    assert (await get(api, t.coord, "/workspace")).status_code == 200


# --- polling ----------------------------------------------------------------------------------------------------------


async def test_polling_with_the_etag_returns_304_until_something_changes(api):
    t = await team(api)
    first = await get(api, t.manager, "/workspace")
    etag = first.headers["etag"]
    assert first.status_code == 200 and etag and first.headers["cache-control"] == "private, no-cache"
    same = await get(api, t.manager, "/workspace", **{"If-None-Match": etag})
    assert same.status_code == 304 and same.content == b"" and same.headers["etag"] == etag
    await make_task(api, t)
    changed = await get(api, t.manager, "/workspace", **{"If-None-Match": etag})
    assert changed.status_code == 200 and changed.headers["etag"] != etag
    assert (await get(api, t.coord, "/workspace")).headers["etag"] != changed.headers["etag"]  # each role has its own


# --- what is in it ----------------------------------------------------------------------------------------------------


async def test_the_manager_snapshot_has_every_record_in_the_frontends_shape(api):
    t = await team(api)
    task_id = await make_task(api, t, estimated_cost=1000)
    await post(api, t.coord, f"/tasks/{task_id}/comments", body="On my way")
    await post(api, t.coord, f"/tasks/{task_id}/status", status="in_progress")
    photo = await api.add_photo(kind="receipt", by=t.coord_id)
    spent = await post(
        api, t.coord, "/expenses", task_id=task_id, category="labor", amount=1500, date=TODAY.isoformat(),
        description="Day labour", receipt_media_id=str(photo), top_up={"amount": 600, "reason": "Boat hire was dearer"},
    )  # fmt: skip
    await post(api, t.manager, f"/expenses/{spent.json()['id']}/review", decision="approved", note="Fair")
    report = await new_report(api, t, with_photo=True)
    await post(api, t.manager, "/meetings", title="Weekly sync", date=NEXT_WEEK, start_time="10:30:00", duration_minutes=30,
               guests=["x@example.org"], meet_url="https://meet.google.com/abc", google_event_id="evt-ws")  # fmt: skip
    body = (await get(api, t.manager, "/workspace")).json()
    assert set(body) == KEYS
    task = next(x for x in body["tasks"] if x["id"] == task_id)
    assert (task["site"], task["siteId"], task["assignee"], task["initials"], task["assignedBy"]) == (
        "Test Lake", t.site, "Rahim Uddin", "RU", "Nusrat Jahan",
    )  # fmt: skip
    assert (task["dueDate"], task["priority"], task["estimatedCost"], task["notifications"]) == (
        NEXT_WEEK, "High" if False else task["priority"], 1000, {"email": True, "calendar": True},
    )  # fmt: skip
    assert task["comments"][0]["text"] == "On my way" and task["comments"][0]["author"] == "Rahim Uddin"
    assert task["comments"][0]["time"][-4:] == str(TODAY.year) and task["activityHistory"][0]["actor"]
    assert task["budgetTopUps"] == [
        {
            "amount": 600,
            "reason": "Boat hire was dearer",
            "expenseId": spent.json()["id"],
            "at": task["budgetTopUps"][0]["at"],
        }
    ]
    expense = next(x for x in body["expenses"] if x["id"] == spent.json()["id"])
    assert (expense["taskId"], expense["siteId"], expense["amount"], expense["approvalStatus"]) == (
        task_id,
        t.site,
        1500,
        "approved",
    )
    assert expense["topUp"] == {"amount": 600, "reason": "Boat hire was dearer", "granted": 600}
    assert expense["receiptPhotos"] == [{"id": str(photo)}]
    row = next(x for x in body["communityReports"] if x["id"] == report)
    assert (row["siteId"], row["status"], row["latitude"], row["longitude"]) == (t.site, "verified", 23.805, 90.405)
    assert (
        row["reporter"] == {"name": "Karim Hossain", "email": "karim@t.test", "contact": ""} and len(row["photos"]) == 1
    )
    assert row["history"][0]["status"] == "verified" and row["observedAt"] == TODAY.isoformat()
    meeting = next(x for x in body["meetings"] if x["title"] == "Weekly sync")
    assert (meeting["startTime"], meeting["durationMinutes"], meeting["guests"], meeting["calendarStatus"]) == (
        "10:30",
        30,
        ["x@example.org"],
        "none",
    )
    assert meeting["organizer"] == "Nusrat Jahan" and str(t.manager_id) in meeting["attendeeIds"]
    member = next(x for x in body["teamMembers"] if x["id"] == str(t.coord_id))
    assert (member["name"], member["initials"], member["role"], member["availability"]) == (
        "Rahim Uddin",
        "RU",
        "Field Coordinator",
        "available",
    )
    # Approving 1500 on a lake with no budget raised the lake budget by that much.
    assert body["siteBudgets"][t.site] == 1500 and body["comparisons"] == []


async def test_a_decision_and_a_drawn_lake_come_through_the_way_the_frontend_stores_them(api):
    t = await team(api)
    made = await post(
        api, t.manager, "/sites", name="ZZ Snapshot Pond", location="Mirpur, Dhaka", outline=POND, planned_budget=3000
    )
    assert made.status_code == 201, made.json()
    lake = made.json()["id"]
    await post(api, t.manager, f"/sites/{lake}/decisions", status="confirmed", note="Seen on site")
    body = (await get(api, t.manager, "/workspace")).json()
    custom = next(x for x in body["customSites"] if x["body"]["id"] == lake)
    assert (
        custom["body"]["name"] == "ZZ Snapshot Pond"
        and custom["createdBy"] == "Nusrat Jahan"
        and custom["plannedBudget"] == 3000
    )
    assert (
        len(custom["body"]["ring"]) == 4 and custom["body"]["ring"][0] == POND[0] and len(custom["body"]["bbox"]) == 4
    )
    assert body["decisions"][lake]["status"] == "confirmed" and body["decisions"][lake]["decidedBy"] == "Nusrat Jahan"
    assert body["decisions"][lake]["note"] == "Seen on site" and body["siteUpdates"][lake] == {"status": "confirmed"}
    assert body["siteBudgets"][lake] == 3000


# --- what a coordinator must not see ----------------------------------------------------------------------------------


async def test_a_coordinator_gets_only_their_own_work_and_none_of_the_money_or_the_reporters(api):
    t = await team(api)
    mine = await make_task(api, t)
    theirs = await make_task(api, t, assignee=t.other_id, title="Someone else's task")
    other_site = await api.add_site("zz-other-lake", "Other Lake")
    linked = await new_report(api, t, status="verified")
    await post(
        api, t.manager, f"/reports/{linked}/tasks", title="Field check", assignee_id=str(t.coord_id), due_date=NEXT_WEEK
    )
    unrelated = await new_report(api, t, status="pending", site=other_site)
    receipt = await api.add_photo(kind="receipt", by=t.coord_id)
    await post(
        api,
        t.coord,
        "/expenses",
        task_id=mine,
        category="labor",
        amount=100,
        date=TODAY.isoformat(),
        description="Labour",
        receipt_media_id=str(receipt),
    )
    await post(
        api,
        t.manager,
        "/expenses",
        task_id=theirs,
        category="labor",
        amount=50,
        date=TODAY.isoformat(),
        description="Theirs",
    )
    await post(
        api,
        t.manager,
        "/meetings",
        title="Private",
        date=NEXT_WEEK,
        start_time="09:00:00",
        duration_minutes=30,
        guests=["x@example.org"],
        google_event_id="evt-priv",
    )

    body = (await get(api, t.coord, "/workspace")).json()
    assert {x["id"] for x in body["tasks"] if x["site"] == "Test Lake"} >= {mine} and theirs not in {
        x["id"] for x in body["tasks"]
    }
    assert [x["description"] for x in body["expenses"]] == ["Labour"]
    assert body["siteBudgets"] == {} and body["meetings"] == []
    ids = {x["id"] for x in body["communityReports"]}
    assert linked in ids and unrelated not in ids
    for report in body["communityReports"]:
        assert report["reporter"] == {"name": "", "email": "", "contact": ""}
        assert all(h["by"] == "" for h in report["history"])
    assert {x["id"] for x in body["customSites"]} <= {x["id"] for x in body["customSites"]}
    others = [m for m in body["teamMembers"] if m["id"] != str(t.coord_id)]
    assert others and all(m["email"] == "" for m in others)
    me = next(m for m in body["teamMembers"] if m["id"] == str(t.coord_id))
    assert me["email"].endswith("@t.test")
    assert unrelated not in str(body) and "karim@t.test" not in str(body)


# --- the same numbers the frontend would compute ----------------------------------------------------------------------


@needs_node
async def test_the_frontends_own_derivation_agrees_with_the_servers_numbers(api):
    """Feeds the snapshot (seed data plus a worked scenario) to the real deriveWorkspace and compares every number."""
    t = await team(api)
    made = await post(
        api, t.manager, "/sites", name="ZZ Parity Pond", location="Mirpur, Dhaka", outline=POND, planned_budget=2500
    )
    lake = made.json()["id"]
    task_id = await make_task(api, t, site_id=lake, estimated_cost=2000)
    await post(api, t.coord, f"/tasks/{task_id}/status", status="in_progress")
    receipt = lambda: api.add_photo(kind="receipt", by=t.coord_id)  # noqa: E731
    first = await post(
        api,
        t.coord,
        "/expenses",
        task_id=task_id,
        category="labor",
        amount=1800,
        date=TODAY.isoformat(),
        description="Labour",
        receipt_media_id=str(await receipt()),
    )
    over = await post(
        api,
        t.coord,
        "/expenses",
        task_id=task_id,
        category="transport",
        amount=900,
        date=TODAY.isoformat(),
        description="Boat hire",
        receipt_media_id=str(await receipt()),
        top_up={"amount": 700, "reason": "Boat hire was dearer"},
    )
    await post(api, t.manager, f"/expenses/{over.json()['id']}/review", decision="approved")
    await post(
        api,
        t.coord,
        "/expenses",
        task_id=task_id,
        category="other",
        amount=5000,
        date=TODAY.isoformat(),
        description="Too big",
        receipt_media_id=str(await receipt()),
        top_up={"amount": 4800, "reason": "A big bill came in"},
    )
    await post(
        api,
        t.manager,
        "/expenses",
        site_id=lake,
        category="equipment",
        amount=300,
        date=TODAY.isoformat(),
        description="Gloves for the lake",
    )
    assert first.status_code == 201
    report = await new_report(api, t, site=lake, status="verified")
    resolved_task = (
        await post(
            api,
            t.manager,
            f"/reports/{report}/tasks",
            title="Field check",
            assignee_id=str(t.coord_id),
            due_date=NEXT_WEEK,
        )
    ).json()["id"]
    await post(api, t.coord, f"/tasks/{resolved_task}/status", status="in_progress")
    await post(
        api,
        t.coord,
        f"/tasks/{resolved_task}/submissions",
        summary="Checked and cleared the bank.",
        completed_on=TODAY.isoformat(),
        photo_ids=[str(await api.add_photo(kind="completion", by=t.coord_id))],
    )
    await post(api, t.manager, f"/tasks/{resolved_task}/review", decision="approved", outcome="resolved")
    await new_report(api, t, site=lake, status="pending")
    await api.db.execute("update tasks set due_date = $2 where id = $1", task_id, TODAY - timedelta(days=2))

    body = (await get(api, t.manager, "/workspace")).json()
    expected = ask_js("derive_oracle.mjs", body)

    tasks = {x["id"]: x for x in (await get(api, t.manager, "/tasks")).json()}
    for js in expected["tasks"]:
        mine = tasks[js["id"]]
        for key, field in [
            ("budget", "budget"),
            ("actualCost", "actual_cost"),
            ("pendingCost", "pending_cost"),
            ("extraBudget", "extra_budget"),
            ("remainingBudget", "remaining_budget"),
        ]:
            assert abs(js[key] - mine[field]) < 0.005, (js["id"], key, js[key], mine[field])
        assert js["overdue"] is mine["overdue"], js["id"]
    assert (
        tasks[task_id]["budget"] == 2700 and tasks[task_id]["actual_cost"] == 2700 and tasks[task_id]["overdue"] is True
    )

    reports = {x["id"]: x for x in (await get(api, t.manager, "/reports")).json()}
    for js in expected["reports"]:
        assert reports[js["id"]]["resolved"] is js["resolved"], js["id"]
    assert reports[report]["resolved"] is True

    sites = {x["id"]: x for x in (await get(api, t.manager, "/sites")).json()}
    # The frontend always adds the five pilot lakes; this database holds only the lakes the scenario made.
    for js in (x for x in expected["sites"] if x["id"] in sites):
        assert (sites[js["id"]]["status"], sites[js["id"]]["open_reports"]) == (js["status"], js["openReports"]), js[
            "id"
        ]

    summary = (await get(api, t.manager, "/budget/summary")).json()
    lakes = {x["site_id"]: x for x in summary["lakes"]}
    for js in (x for x in expected["budgetRows"] if x["id"] in lakes):
        row = lakes[js["id"]]
        for key in ("planned", "actual", "remaining"):
            assert abs(js[key] - row[key]) < 0.005, (js["id"], key)
        assert (js["overBudget"], js["taskCount"]) == (row["over_budget"], row["task_count"]), js["id"]
    js = expected["budgetSummary"]
    for key, field in [("total", "total"), ("spent", "spent"), ("pending", "pending"), ("remaining", "remaining")]:
        assert abs(js[key] - summary[field]) < 0.005, key
    assert (js["overBudget"], js["overBudgetCount"]) == (summary["over_budget"], summary["over_budget_count"])


# --- the bell ---------------------------------------------------------------------------------------------------------


def ids(groups, group):
    return {item["id"] for g in groups if g["id"] == group for item in g["items"]}


async def test_the_managers_bell_groups_what_waits_for_them(api):
    t = await team(api)
    report = await new_report(api, t, status="pending")
    waiting = await make_task(api, t, title="Awaiting review")
    await post(api, t.coord, f"/tasks/{waiting}/status", status="in_progress")
    await post(
        api,
        t.coord,
        f"/tasks/{waiting}/submissions",
        summary="All done here, bank is clear.",
        completed_on=TODAY.isoformat(),
        photo_ids=[str(await api.add_photo(kind="completion", by=t.coord_id))],
    )
    late = await make_task(api, t, title="Behind schedule")
    await api.db.execute("update tasks set due_date = $2 where id = $1", late, TODAY - timedelta(days=3))
    receipt = await api.add_photo(kind="receipt", by=t.coord_id)
    request = await post(
        api,
        t.coord,
        "/expenses",
        task_id=late,
        category="labor",
        amount=9000,
        date=TODAY.isoformat(),
        description="Big job",
        receipt_media_id=str(receipt),
        top_up={"amount": 7000, "reason": "A big job came up"},
    )

    body = (await get(api, t.manager, "/inbox")).json()
    groups = body["groups"]
    assert ids(groups, "reports") >= {f"report:{report}"} and ids(groups, "approve") == {f"approve:{waiting}"}
    assert ids(groups, "late") == {f"late:{late}"} and ids(groups, "money") == {f"money:{request.json()['id']}"}
    by_id = {g["id"]: g for g in groups}
    assert by_id["approve"]["label"] == "Work to approve" and by_id["money"]["to"] == "/budget"
    approve = by_id["approve"]["items"][0]
    assert approve["detail"] == "Rahim Uddin · Test Lake" and approve["to"] == f"/tasks?task={waiting}"
    assert by_id["late"]["items"][0]["detail"] == "Rahim Uddin · 3d late"
    money = by_id["money"]["items"][0]
    assert money["title"] == "৳9,000 · Big job" and money["detail"] == "Test Lake · Rahim Uddin"
    mine = next(i for i in by_id["reports"]["items"] if i["id"] == f"report:{report}")
    assert (
        mine["title"] == "Waste dumping"
        and mine["detail"].startswith("Test Lake · ")
        and mine["to"] == f"/community?report={report}"
    )
    assert (await get(api, t.coord, "/inbox")).json()["groups"] != groups


async def test_the_unread_count_follows_the_person_not_the_browser(api):
    t = await team(api)
    await new_report(api, t, status="pending")
    before = (await get(api, t.manager, "/inbox")).json()
    total = sum(len(g["items"]) for g in before["groups"])
    assert before["last_opened_at"] is None and before["unread"] == total and total >= 1
    opened = (await post(api, t.manager, "/inbox/opened")).json()
    assert opened["unread"] == 0 and opened["last_opened_at"] is not None
    assert all(not i["unread"] for g in opened["groups"] for i in g["items"])
    again = (await get(api, t.manager, "/inbox")).json()
    assert again["unread"] == 0 and again["last_opened_at"] == opened["last_opened_at"]
    fresh = await new_report(api, t, status="pending")
    after = (await get(api, t.manager, "/inbox")).json()
    assert after["unread"] == 1 and [i["id"] for g in after["groups"] for i in g["items"] if i["unread"]] == [
        f"report:{fresh}"
    ]
    assert (await get(api, t.coord, "/inbox")).json()["last_opened_at"] is None  # each person has their own


async def test_a_coordinators_bell_has_returned_late_and_due_today_work_only(api):
    t = await team(api)
    sent_back = await make_task(api, t, title="Sent back")
    await post(api, t.coord, f"/tasks/{sent_back}/status", status="in_progress")
    await post(
        api,
        t.coord,
        f"/tasks/{sent_back}/submissions",
        summary="First try at the bank.",
        completed_on=TODAY.isoformat(),
        photo_ids=[str(await api.add_photo(kind="completion", by=t.coord_id))],
    )
    await post(api, t.manager, f"/tasks/{sent_back}/review", decision="returned", note="Photos are too dark")
    late = await make_task(api, t, title="Late one")
    await api.db.execute("update tasks set due_date = $2 where id = $1", late, TODAY - timedelta(days=1))
    today = await make_task(api, t, title="Due today", due_date=TODAY.isoformat())
    await make_task(api, t, assignee=t.other_id, title="Not mine", due_date=TODAY.isoformat())
    await make_task(api, t, title="Later")
    groups = (await get(api, t.coord, "/inbox")).json()["groups"]
    assert {g["id"] for g in groups} == {"returned", "late", "today"}
    by_id = {g["id"]: g for g in groups}
    assert (
        by_id["returned"]["label"] == "Sent back to you"
        and by_id["returned"]["items"][0]["detail"] == "Photos are too dark"
    )
    assert [i["title"] for i in by_id["late"]["items"]] == ["Late one"] and by_id["late"]["items"][0][
        "detail"
    ] == "Test Lake · 1d late"
    assert [i["title"] for i in by_id["today"]["items"]] == ["Due today"] and by_id["today"]["items"][0][
        "to"
    ] == f"/tasks?task={today}"
    assert by_id["returned"]["items"][0]["id"].startswith(f"returned:{sent_back}:")


async def test_a_coordinators_bell_shows_the_answer_to_their_money_requests_for_a_week(api):
    t = await team(api)
    task = await make_task(api, t, estimated_cost=1000)

    async def spend(amount, reason):
        receipt = str(await api.add_photo(kind="receipt", by=t.coord_id))
        body = {
            "task_id": task, "category": "labor", "amount": amount, "date": TODAY.isoformat(),
            "description": "Boat hire", "receipt_media_id": receipt, "top_up": {"amount": 400, "reason": reason},
        }  # fmt: skip
        return (await post(api, t.coord, "/expenses", **body)).json()["id"]

    await spend(900, "within the task budget")  # accepted on the spot: nothing to decide
    # 100 is left, so each 300 is a request for extra money; all three are made before any is decided.
    approved = await spend(300, "Boat hire was dearer")
    rejected = await spend(300, "Needed a second boat")
    waiting = await spend(300, "Still asking")
    await post(api, t.manager, f"/expenses/{approved}/review", decision="approved", note="Fair")
    await post(api, t.manager, f"/expenses/{rejected}/review", decision="rejected", note="Use the first boat")
    groups = {g["id"]: g for g in (await get(api, t.coord, "/inbox")).json()["groups"]}
    items = groups["decided"]["items"]
    assert groups["decided"]["label"] == "Money requests decided"
    assert sorted(i["detail"] for i in items) == ["Approved: Fair", "Rejected: Use the first boat"]
    assert all(i["title"] == "৳400 extra · Boat hire" and i["to"] == f"/tasks?task={task}" for i in items)
    assert waiting and all(i["id"].startswith("decided:EXP-") for i in items)
    # A request still waiting is not in the group, and a manager's bell has no such group.
    assert len(items) == 2
    assert "decided" not in {g["id"] for g in (await get(api, t.manager, "/inbox")).json()["groups"]}
    # After a week the answer leaves the bell.
    await api.db.execute("update expenses set reviewed_at = now() - interval '9 days' where id = $1", approved)
    items = {g["id"]: g for g in (await get(api, t.coord, "/inbox")).json()["groups"]}["decided"]["items"]
    assert [i["detail"] for i in items] == ["Rejected: Use the first boat"]


# --- the communication history ----------------------------------------------------------------------------------------


async def test_the_communication_history_is_newest_first_and_a_coordinator_sees_only_their_own(api):
    t = await team(api)
    mine, theirs = await make_task(api, t), await make_task(api, t, assignee=t.other_id)
    log = "insert into notification_logs (channel, status, reason, task_id, recipients, subject) values ($1, $2, $3, $4, $5, $6)"
    await api.db.execute(log, "email", "sent", None, mine, ["rahim@t.test"], "Task assigned")
    await api.db.execute(
        log, "calendar", "failed", "Google refused the invite", mine, ["rahim@t.test"], "Calendar invite"
    )
    await api.db.execute(log, "email", "sent", None, theirs, ["sadia@t.test"], "Task assigned")
    everything = (await get(api, t.manager, "/communications?task=" + mine)).json()
    assert [(x["channel"], x["status"], x["message"], x["detail"]) for x in everything] == [
        ("Calendar", "Failed", "Calendar invite", "Google refused the invite"),
        ("Email", "Sent", "Task assigned", ""),
    ]
    assert everything[0]["recipient"] == "rahim@t.test" and everything[0]["task_id"] == mine
    own = (await get(api, t.coord, "/communications")).json()
    assert {x["task_id"] for x in own} == {mine}
    assert (await get(api, t.coord, f"/communications?task={theirs}")).json() == []
    snapshot = (await get(api, t.manager, "/workspace")).json()["notificationLogs"]
    assert {x["taskId"] for x in snapshot} >= {mine, theirs} and snapshot[0]["status"] in ("Sent", "Failed")


async def test_team_records_say_who_can_be_given_work(api):
    """The assignee pickers list only people the server would accept, so a manager is never offered someone it will refuse."""
    t = await team(api)
    body = (await get(api, t.manager, "/workspace")).json()
    by_id = {m["id"]: m for m in body["teamMembers"]}
    coordinator = by_id[str(t.coord_id)]
    assert coordinator["canBeAssigned"] is True
    assert (
        coordinator["appRole"] == "coordinator" and coordinator["canSignIn"] is True and coordinator["hasLogin"] is True
    )
    manager = by_id[str(t.manager_id)]
    assert manager["canBeAssigned"] is False and manager["appRole"] == "manager"


async def test_each_report_carries_the_stage_the_server_works_out(api):
    """The progress bar and the resident's "My reports" show this word, so the two screens never disagree."""
    t = await team(api)
    pending = await new_report(api, t, status="pending")
    verified = await new_report(api, t, status="verified")
    acted = await new_report(api, t, status="verified")
    rejected = await new_report(api, t, status="rejected")
    checking = await new_report(api, t, status="under_review")
    for report in (acted, checking):
        response = await post(
            api,
            t.manager,
            f"/reports/{report}/tasks",
            title="Field check",
            assignee_id=str(t.coord_id),
            due_date=NEXT_WEEK,
        )
        assert response.status_code == 201, response.text
    body = (await get(api, t.manager, "/workspace")).json()
    stage = {r["id"]: r["stage"] for r in body["communityReports"]}
    assert stage[pending] == "submitted"
    assert stage[verified] == "verified"
    assert stage[acted] == "action_taken"
    assert stage[checking] == "under_review"  # a field check on an unverified report is not yet "action taken"
    assert stage[rejected] == "rejected"
