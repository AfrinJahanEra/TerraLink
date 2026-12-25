"""Who may use /mcp and what they see: access keys, roles, the checks before the SDK, and the audit line.

The tools answer with exactly the permissions of the web app (core/permissions.py), read again on every request.
"""

import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import LATEST_PROTOCOL_VERSION

from app.mcp import limits
from app.mcp.context import NO_PERMISSION, ToolRunner
from tests.mcp_fakes import ORIGIN, FakeServices

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": LATEST_PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}


# --- signing in with an access key ----------------------------------------------------------------------------------


async def test_without_a_key_the_answer_is_401_with_a_bearer_challenge(mcp_app):
    response = await mcp_app.post(INITIALIZE)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


@pytest.mark.parametrize("key", ["nonsense", "tl_" + "x" * 43, "Bearer-ish"])
async def test_a_key_that_is_not_one_of_ours_is_401(mcp_app, key):
    response = await mcp_app.post(INITIALIZE, key=key)
    assert response.status_code == 401
    assert mcp_app.store.touched == []


async def test_a_good_key_signs_in_and_is_marked_as_used(mcp_app):
    response = await mcp_app.post(INITIALIZE, key=mcp_app.key())
    assert response.status_code == 200
    body = response.json()["result"]
    assert body["serverInfo"]["name"] == "terralink"
    assert body["serverInfo"]["version"] == "1.0.0"
    assert "Bangladeshi taka" in body["instructions"]
    assert body["capabilities"]["tools"] is not None
    assert len(mcp_app.store.touched) == 1


async def test_an_expired_key_is_refused(mcp_app):
    key = mcp_app.store.key_for(mcp_app.by_role("manager"), expires_at=datetime.now(UTC) - timedelta(minutes=1))
    assert (await mcp_app.post(INITIALIZE, key=key)).status_code == 401


async def test_a_cancelled_key_stops_working_at_once(mcp_app):
    key = mcp_app.key()
    assert (await mcp_app.post(INITIALIZE, key=key)).status_code == 200
    mcp_app.store.keys.clear()  # what AccessKeysRepository.revoke does, as far as active_by_hash can tell
    assert (await mcp_app.post(INITIALIZE, key=key)).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"deactivated": True},
        {"can_sign_in": False},
        {"app_role": None},
        {"app_role": "admin"},
        {"app_role": "volunteer"},
    ],
)
async def test_a_key_stops_working_when_its_owner_could_not_use_it(mcp_app, change):
    owner = mcp_app.by_role("manager")
    key = mcp_app.key()
    mcp_app.store.members[owner.id] = owner.model_copy(update=change)
    assert (await mcp_app.post(INITIALIZE, key=key)).status_code == 401


# --- the same permissions as the web app ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("get_lake_info", {}),
        ("get_satellite_analysis", {"lake": "gulshan"}),
        ("get_waste_detection", {"lake": "gulshan"}),
        ("get_project_costs", {}),
    ],
)
async def test_a_coordinator_cannot_read_manager_pages(mcp_app, tool, arguments):
    async with mcp_app.session(mcp_app.key("coordinator")) as session:
        result = await session.call_tool(tool, arguments)
    assert result.is_error
    assert NO_PERMISSION in result.content[0].text


async def test_a_coordinator_sees_only_their_own_tasks(mcp_app):
    async with mcp_app.session(mcp_app.key("coordinator")) as session:
        data = (await session.call_tool("get_project_tasks", {"include_finished": True})).structured_content
    assert [task["id"] for task in data["tasks"]] == ["T-1"]
    assert {task["assignee"] for task in data["tasks"]} == {"Karim Uddin"}


async def test_a_role_change_counts_on_the_next_call_in_the_same_session(mcp_app):
    owner = mcp_app.by_role("manager")
    async with mcp_app.session(mcp_app.key()) as session:
        assert not (await session.call_tool("get_project_costs", {})).is_error
        mcp_app.store.members[owner.id] = owner.model_copy(update={"app_role": "coordinator"})
        result = await session.call_tool("get_project_costs", {})
    assert result.is_error and NO_PERMISSION in result.content[0].text


async def test_the_tool_reads_the_team_row_again_after_the_key_check(mcp_app):
    # The key check and every tool call both read the person's row; this covers the tool's own read.
    owner = mcp_app.by_role("manager")
    mcp_app.store.members[owner.id] = owner.model_copy(update={"deactivated": True})
    token = SimpleNamespace(subject=str(owner.id), client_id=str(uuid4()))
    ctx = SimpleNamespace(
        request_context=SimpleNamespace(request=SimpleNamespace(scope={"user": SimpleNamespace(access_token=token)}))
    )
    runner = ToolRunner(lambda: FakeServices(mcp_app.store))
    with pytest.raises(ToolError, match="deactivated"):
        async with runner.call(ctx, "get_project_costs", "budget.view"):
            pass


# --- what runs before the SDK ---------------------------------------------------------------------------------------


async def test_a_web_page_from_another_origin_is_refused(mcp_app):
    response = await mcp_app.post(INITIALIZE, key=mcp_app.key(), Origin="https://evil.example")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"


async def test_terralinks_own_origin_and_no_origin_are_let_through(mcp_app):
    assert (await mcp_app.post(INITIALIZE, key=mcp_app.key(), Origin=ORIGIN)).status_code == 200
    assert (await mcp_app.post(INITIALIZE, key=mcp_app.key())).status_code == 200


async def test_each_key_is_rate_limited(mcp_app, monkeypatch):
    monkeypatch.setattr(limits, "PER_KEY_PER_MINUTE", 2)
    key = mcp_app.key()
    assert [(await mcp_app.post(INITIALIZE, key=key)).status_code for _ in range(2)] == [200, 200]
    blocked = await mcp_app.post(INITIALIZE, key=key)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    # another key is not held up by the first one's limit
    assert (await mcp_app.post(INITIALIZE, key=mcp_app.key())).status_code == 200


async def test_each_address_is_rate_limited_even_with_made_up_keys(mcp_app, monkeypatch):
    monkeypatch.setattr(limits, "PER_ADDRESS_PER_MINUTE", 3)
    codes = [(await mcp_app.post(INITIALIZE, key=f"tl_made_up_{n:040d}")).status_code for n in range(4)]
    assert codes == [401, 401, 401, 429]


async def test_without_the_database_the_answer_is_503(client):
    response = await client.post("/mcp", json=INITIALIZE)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_ready"


async def test_the_rest_of_the_api_is_untouched(mcp_app):
    assert (await mcp_app.http.get("/health")).json()["status"] == "ok"
    assert (await mcp_app.http.get("/api/v1/me")).status_code == 401


# --- the audit line -------------------------------------------------------------------------------------------------


async def test_every_tool_call_leaves_one_audit_line_without_the_key(mcp_app, caplog):
    owner = mcp_app.by_role("manager")
    key = mcp_app.key()
    (stored,) = mcp_app.store.keys.values()
    key_id = stored.key_id
    with caplog.at_level(logging.INFO, logger="terralink.mcp"):
        async with mcp_app.session(key) as session:
            await session.call_tool("get_lake_info", {})
            await session.call_tool("get_lake_info", {"lake": "Dhanmondi"})
    lines = [record for record in caplog.records if record.name == "terralink.mcp"]
    assert [record.getMessage() for record in lines] == [
        f"mcp tool=get_lake_info member={owner.id} key={key_id} outcome=ok",
        f"mcp tool=get_lake_info member={owner.id} key={key_id} outcome=refused",
    ]
    assert all(record.duration_ms >= 0 for record in lines)
    assert key not in caplog.text
