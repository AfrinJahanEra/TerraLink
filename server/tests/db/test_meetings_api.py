"""Meetings through the real API and database (BACKEND_PLAN.md §2b). Google Calendar itself stays in the browser."""

from datetime import timedelta

import pytest

from app.core.clock import today_in_dhaka

TODAY = today_in_dhaka()
NEXT_WEEK = (TODAY + timedelta(days=7)).isoformat()


class Team:
    pass


async def team(api):
    t = Team()
    t.manager_id, t.manager = await api.add_member("Nusrat Jahan", "manager")
    t.coord_id, t.coord = await api.add_member("Rahim Uddin", "coordinator")
    t.other_id, t.other = await api.add_member("Sadia Akter", "coordinator")
    t.site = await api.add_site()
    return t


def meeting(**changes):
    values = {
        "title": "Weekly field sync",
        "date": NEXT_WEEK,
        "start_time": "10:30:00",
        "duration_minutes": 45,
        "agenda": "  Bank clean-up plan ",
        "meet_url": "https://meet.google.com/abc-defg-hij",
        "calendar_url": "https://calendar.google.com/event?eid=xyz",
        "google_event_id": "evt-" + NEXT_WEEK,
    }
    values.update(changes)
    return values


async def post(api, who, **changes):
    return await api.client.post("/api/v1/meetings", json=meeting(**changes), headers=api.headers(who))


async def test_only_the_manager_schedules_meetings(api):
    t = await team(api)
    _, admin = await api.add_member("Root Admin", "admin")
    assert (await api.client.post("/api/v1/meetings", json=meeting())).status_code == 401
    assert (await post(api, t.coord)).status_code == 403
    assert (await post(api, admin)).status_code == 403
    assert (await api.client.get("/api/v1/meetings", headers=api.headers(admin))).status_code == 403


async def test_a_meeting_stores_its_link_attendees_and_guests(api):
    t = await team(api)
    coord_email = await api.db.fetchval("select email from team_members where id = $1", t.coord_id)
    response = await post(
        api, t.manager, guests=[coord_email.upper(), "Outside@Example.org", "outside@example.org", " "]
    )
    body = response.json()
    assert response.status_code == 201 and body["id"].startswith("MTG-")
    assert (body["title"], body["agenda"], body["duration_minutes"], body["status"]) == (
        "Weekly field sync",
        "Bank clean-up plan",
        45,
        "scheduled",
    )
    assert (body["meet_url"], body["organizer"]) == ("https://meet.google.com/abc-defg-hij", "Nusrat Jahan")
    assert body["guests"] == sorted([coord_email, "outside@example.org"])  # lower-cased, deduplicated
    assert sorted(a["name"] for a in body["attendees"]) == [
        "Nusrat Jahan",
        "Rahim Uddin",
    ]  # organiser plus the team guest
    assert (body["site_id"], body["task_id"]) == (None, None)


async def test_a_meeting_about_a_task_takes_that_tasks_lake(api):
    t = await team(api)
    task = (
        await api.client.post(
            "/api/v1/tasks",
            json={"title": "Clear the bank", "site_id": t.site, "assignee_id": str(t.coord_id), "due_date": NEXT_WEEK},
            headers=api.headers(t.manager),
        )
    ).json()["id"]
    body = (await post(api, t.manager, task_id=task, site_id="ignored")).json()
    assert (body["task_id"], body["task_title"], body["site_id"], body["site_name"]) == (
        task,
        "Clear the bank",
        t.site,
        "Test Lake",
    )
    about_lake = (await post(api, t.manager, site_id=t.site, google_event_id="evt-lake")).json()
    assert (about_lake["site_id"], about_lake["task_id"]) == (t.site, None)


async def test_saving_the_same_google_event_twice_returns_the_first_meeting(api):
    t = await team(api)
    first = await post(api, t.manager)
    again = await post(api, t.manager, title="A different title this time")
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["id"] == first.json()["id"] and again.json()["title"] == "Weekly field sync"
    assert (
        await api.db.fetchval("select count(*) from meetings where google_event_id = $1", meeting()["google_event_id"])
        == 1
    )
    without_event = [await post(api, t.manager, google_event_id=None) for _ in range(2)]
    assert [r.status_code for r in without_event] == [201, 201]  # no event id: nothing to deduplicate on


@pytest.mark.parametrize(
    "changes, status, code",
    [
        ({"title": " ab "}, 422, "title_needed"),
        ({"date": (TODAY - timedelta(days=1)).isoformat()}, 422, "date_in_past"),
        ({"guests": ["not an email"]}, 422, "guest_invalid"),
        ({"duration_minutes": 20}, 422, "invalid"),
        ({"meet_url": "http://meet.example/abc"}, 422, "link_invalid"),
        ({"task_id": "TL-99999"}, 404, "not_found"),
        ({"site_id": "zz-nowhere"}, 404, "not_found"),
    ],
)
async def test_bad_meetings_are_refused(api, changes, status, code):
    t = await team(api)
    response = await post(api, t.manager, **changes)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code or code == "invalid"
    assert await api.db.fetchval("select count(*) from meetings where organizer_id = $1", t.manager_id) == 0


async def test_a_coordinator_sees_only_meetings_they_were_invited_to(api):
    t = await team(api)
    coord_email = await api.db.fetchval("select email from team_members where id = $1", t.coord_id)
    invited = (await post(api, t.manager, guests=[coord_email], google_event_id="evt-1")).json()["id"]
    private = (await post(api, t.manager, guests=["x@example.org"], google_event_id="evt-2")).json()["id"]
    everyone = {m["id"] for m in (await api.client.get("/api/v1/meetings", headers=api.headers(t.manager))).json()}
    assert everyone == {invited, private}
    own = (await api.client.get("/api/v1/meetings", headers=api.headers(t.coord))).json()
    assert [m["id"] for m in own] == [invited]
    assert (await api.client.get(f"/api/v1/meetings/{invited}", headers=api.headers(t.coord))).status_code == 200
    assert (await api.client.get(f"/api/v1/meetings/{private}", headers=api.headers(t.coord))).status_code == 404
    assert (await api.client.get(f"/api/v1/meetings/{private}", headers=api.headers(t.other))).status_code == 404
    assert (await api.client.get(f"/api/v1/meetings/{private}", headers=api.headers(t.manager))).status_code == 200
    assert (await api.client.get("/api/v1/meetings/MTG-99999", headers=api.headers(t.manager))).status_code == 404
