"""Supabase Auth's admin API (GoTrue), called with the service-role key. Only the server may do this: it can create
users, set passwords and ban accounts. Nothing here is reachable from the browser (BACKEND_PLAN.md §1a)."""

from uuid import UUID

import httpx

from app.core.config import Settings
from app.core.errors import AppError, Conflict, ServiceUnavailable

# "Forever" for a ban: GoTrue takes a duration. A ban stops a person signing in or refreshing a session.
BAN_FOREVER = "876000h"


class SupabaseAuthAdmin:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None):
        self.base = f"{settings.supabase_url.rstrip('/')}/auth/v1"
        key = settings.supabase_service_role_key
        self.headers = {"apikey": key, "Authorization": f"Bearer {key}"}
        self.http = http or httpx.AsyncClient(timeout=10)

    async def create_user(self, email: str, password: str, name: str) -> UUID:
        """A confirmed account with a password the admin chose (a temporary one the person should change)."""
        body = {"email": email, "password": password, "email_confirm": True, "user_metadata": {"name": name}}
        return UUID((await self._call("POST", "/admin/users", body))["id"])

    async def invite_user(self, email: str, name: str) -> UUID:
        """Creates the account and emails a link where the person sets their own password."""
        return UUID((await self._call("POST", "/invite", {"email": email, "data": {"name": name}}))["id"])

    async def set_password(self, user_id: UUID, password: str) -> None:
        await self._call("PUT", f"/admin/users/{user_id}", {"password": password})

    async def set_banned(self, user_id: UUID, banned: bool) -> None:
        """Stops (or allows again) sign-in and session refresh, whatever the team row says."""
        await self._call("PUT", f"/admin/users/{user_id}", {"ban_duration": BAN_FOREVER if banned else "none"})

    async def send_recovery(self, email: str) -> None:
        """Emails the person a link to choose a new password. Used to resend an invite."""
        await self._call("POST", "/recover", {"email": email})

    async def delete_user(self, user_id: UUID) -> None:
        await self._call("DELETE", f"/admin/users/{user_id}")

    async def close(self) -> None:
        await self.http.aclose()

    async def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        try:
            response = await self.http.request(method, self.base + path, json=body, headers=self.headers)
        except httpx.HTTPError as error:
            raise ServiceUnavailable("The sign-in service is not reachable. Try again in a moment.") from error
        if response.status_code < 400:
            return response.json() if response.content else {}
        raise _translate(response)


def _translate(response: httpx.Response) -> AppError:
    """GoTrue's error answers, in words the admin can act on. Its raw text is never passed through."""
    try:
        data = response.json()
    except ValueError:
        data = {}
    code = data.get("error_code") or data.get("code") or ""
    if code in ("email_exists", "user_already_exists") or "already" in str(data.get("msg", "")).lower():
        return Conflict("That email already has a sign-in account.", code="account_exists")
    if code == "weak_password":
        return AppError("That password is too weak. Use at least 8 characters.", code="weak_password")
    if response.status_code == 404:
        return AppError("That sign-in account does not exist any more.", code="account_missing")
    if response.status_code in (401, 403):
        return ServiceUnavailable(
            "The server is not allowed to manage sign-in accounts: check SUPABASE_SERVICE_ROLE_KEY."
        )
    return ServiceUnavailable("The sign-in service could not do that. Try again in a moment.")
