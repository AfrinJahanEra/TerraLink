import json
from uuid import uuid4

import httpx
import pytest

from app.core.config import Settings
from app.core.errors import AppError, Conflict, ServiceUnavailable
from app.integrations.supabase_auth import BAN_FOREVER, SupabaseAuthAdmin

KEY = "service-role-key-for-tests"


def client(handler):
    settings = Settings(_env_file=None, supabase_url="http://supabase.test/", supabase_service_role_key=KEY)
    return SupabaseAuthAdmin(settings, http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


class Recorder:
    def __init__(self, status=200, body=None):
        self.requests, self.status, self.body = [], status, body if body is not None else {"id": str(uuid4())}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json=self.body)

    @property
    def last(self):
        request = self.requests[-1]
        return request.method, request.url.path, json.loads(request.content) if request.content else None


async def test_every_call_carries_the_service_role_key():
    seen = Recorder()
    await client(seen).create_user("a@x.org", "password1", "A B")
    assert seen.requests[0].headers["apikey"] == KEY
    assert seen.requests[0].headers["authorization"] == f"Bearer {KEY}"


async def test_create_user_makes_a_confirmed_account_and_returns_its_id():
    new_id = uuid4()
    seen = Recorder(body={"id": str(new_id)})
    assert await client(seen).create_user("a@x.org", "password1", "A B") == new_id
    assert seen.last == (
        "POST",
        "/auth/v1/admin/users",
        {"email": "a@x.org", "password": "password1", "email_confirm": True, "user_metadata": {"name": "A B"}},
    )


async def test_invite_uses_the_invite_endpoint():
    seen = Recorder()
    await client(seen).invite_user("a@x.org", "A B")
    assert seen.last == ("POST", "/auth/v1/invite", {"email": "a@x.org", "data": {"name": "A B"}})


async def test_set_password_and_ban_and_unban_update_the_user():
    seen, user = Recorder(), uuid4()
    auth = client(seen)
    await auth.set_password(user, "new-password")
    assert seen.last == ("PUT", f"/auth/v1/admin/users/{user}", {"password": "new-password"})
    await auth.set_banned(user, True)
    assert seen.last[2] == {"ban_duration": BAN_FOREVER}
    await auth.set_banned(user, False)
    assert seen.last[2] == {"ban_duration": "none"}


async def test_recovery_and_delete():
    seen, user = Recorder(body={}), uuid4()
    auth = client(seen)
    await auth.send_recovery("a@x.org")
    assert seen.last == ("POST", "/auth/v1/recover", {"email": "a@x.org"})
    await auth.delete_user(user)
    assert seen.last[:2] == ("DELETE", f"/auth/v1/admin/users/{user}")


@pytest.mark.parametrize(
    "status, body, error, code",
    [
        (
            422,
            {"error_code": "email_exists", "msg": "A user with this email address has already been registered"},
            Conflict,
            "account_exists",
        ),
        (
            422,
            {"error_code": "weak_password", "msg": "Password should be at least 6 characters"},
            AppError,
            "weak_password",
        ),
        (404, {"msg": "User not found"}, AppError, "account_missing"),
        (401, {"msg": "invalid JWT"}, ServiceUnavailable, "not_ready"),
        (500, {"msg": "boom with secrets"}, ServiceUnavailable, "not_ready"),
    ],
)
async def test_gotrue_errors_become_plain_messages(status, body, error, code):
    with pytest.raises(error) as caught:
        await client(Recorder(status, body)).create_user("a@x.org", "password1", "A B")
    assert caught.value.code == code
    assert "secrets" not in caught.value.message and "JWT" not in caught.value.message


async def test_an_unreachable_auth_service_is_a_503():
    def down(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ServiceUnavailable):
        await client(down).create_user("a@x.org", "password1", "A B")


async def test_an_empty_success_answer_is_fine():
    await client(lambda request: httpx.Response(204)).send_recovery("a@x.org")
