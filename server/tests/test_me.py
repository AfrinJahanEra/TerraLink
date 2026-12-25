from uuid import uuid4

import httpx
import pytest
import pytest_asyncio

from app.core.config import Settings
from app.main import create_app
from tests.helpers import SECRET, FakePool, hs256, team_row


def build(*rows):
    app = create_app(Settings(_env_file=None, supabase_jwt_secret=SECRET), pool=FakePool(*rows))
    return app


@pytest_asyncio.fixture
async def make_client():
    clients = []

    async def make(*rows, app=None):
        app = app or build(*rows)
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.aclose()


async def test_me_without_a_token_is_401(make_client):
    client = await make_client()
    response = await client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_signed_in"
    assert response.headers["www-authenticate"] == "Bearer"


async def test_me_with_a_malformed_header_is_401(make_client):
    client = await make_client()
    for header in ("Token abc", "Bearer", "Bearer   ", "abc"):
        assert (await client.get("/api/v1/me", headers={"Authorization": header})).status_code == 401, header


async def test_me_with_a_bad_token_is_401(make_client):
    client = await make_client()
    response = await client.get("/api/v1/me", headers={"Authorization": "Bearer nonsense"})
    assert response.status_code == 401 and response.json()["error"]["code"] == "invalid_token"


async def test_me_returns_the_profile_and_the_permission_list_of_a_manager(make_client):
    account = uuid4()
    client = await make_client(team_row(account))
    response = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256(account)}"})
    body = response.json()
    assert response.status_code == 200
    assert body["name"] == "Nusrat Jahan" and body["role"] == "manager"
    assert "budget.view" in body["permissions"] and "accounts.manage" not in body["permissions"]
    assert body["permissions"] == sorted(body["permissions"])


async def test_me_for_an_admin_lists_only_account_and_team_permissions(make_client):
    account = uuid4()
    client = await make_client(team_row(account, app_role="admin", name="TerraLink Admin", initials="TA"))
    body = (await client.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256(account)}"})).json()
    assert body["permissions"] == [
        "accounts.manage",
        "assistant.use",
        "atlas.view",
        "certificates.issue",
        "docs.manage",
        "documents.manage",
        "team.manage",
        "team.view",
        "volunteer.review",
        "volunteer.view",
    ]


async def test_a_valid_sign_in_that_is_not_on_the_team_is_403(make_client):
    client = await make_client(team_row(uuid4()))  # a different person's row
    response = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256(uuid4())}"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_on_team"
    assert "Ask your admin" in response.json()["error"]["message"]


@pytest.mark.parametrize(
    "overrides, code",
    [
        ({"can_sign_in": False}, "sign_in_off"),
        ({"deactivated": True}, "deactivated"),
        ({"app_role": None}, "sign_in_off"),
    ],
)
async def test_a_member_who_may_not_sign_in_is_403_with_the_reason(make_client, overrides, code):
    account = uuid4()
    client = await make_client(team_row(account, **overrides))
    response = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256(account)}"})
    assert response.status_code == 403 and response.json()["error"]["code"] == code


async def test_without_a_database_the_answer_is_503(make_client):
    app = create_app(Settings(_env_file=None, supabase_jwt_secret=SECRET))
    client = await make_client(app=app)
    response = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {hs256()}"})
    assert response.status_code == 503


async def test_a_route_guarded_by_a_permission_lets_the_right_role_in_and_keeps_the_others_out(make_client):
    from fastapi import Depends

    from app.api.deps import require_permission

    manager, coordinator = uuid4(), uuid4()
    app = build(team_row(manager), team_row(coordinator, app_role="coordinator", name="Rahim Uddin"))

    @app.get("/budget-test", dependencies=[Depends(require_permission("budget.view"))])
    async def budget():
        return {"ok": True}

    client = await make_client(app=app)
    allowed = await client.get("/budget-test", headers={"Authorization": f"Bearer {hs256(manager)}"})
    denied = await client.get("/budget-test", headers={"Authorization": f"Bearer {hs256(coordinator)}"})
    assert allowed.status_code == 200
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "forbidden"
