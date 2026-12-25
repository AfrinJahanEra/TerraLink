"""Verifying the sign-in token the browser sends (Authorization: Bearer <Supabase access token>).

Supabase signs tokens one of two ways, and a local stack can be either: with a shared secret (HS256), or with a key
pair whose public half is published at /auth/v1/.well-known/jwks.json (ES256, RS256 or EdDSA). Both are supported.
A token proves who someone is. Whether they may use TerraLink is the team-row gate (services/auth.py).
"""

import time
from dataclasses import dataclass
from uuid import UUID

import httpx
import jwt

from app.core.config import Settings
from app.core.errors import ServiceUnavailable, Unauthorized

ASYMMETRIC = {"ES256", "RS256", "EdDSA"}
JWKS_MAX_AGE_SECONDS = 600
# A token naming a key the server has never seen (a real rotation, or someone sending made-up ones) triggers a fetch, so
# without a limit each such request would cost an outbound call. A rotation needs one fetch, maybe two, and must work at
# once or people are signed out; a flood is held to JWKS_MAX_FETCHES in any JWKS_WINDOW_SECONDS.
JWKS_WINDOW_SECONDS = 30
JWKS_MAX_FETCHES = 3


@dataclass(frozen=True)
class Identity:
    """Who the token says the caller is."""

    user_id: UUID
    email: str | None


class TokenVerifier:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None):
        self.settings = settings
        self.http = http or httpx.AsyncClient(timeout=5)
        self._keys: dict[str, dict] = {}
        self._fetched_at = 0.0
        self._fetch_times: list[float] = []

    async def verify(self, token: str) -> Identity:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as error:
            raise Unauthorized("Your sign-in is not valid. Sign in again.", code="invalid_token") from error
        algorithm = header.get("alg")
        key = await self._key_for(algorithm, header.get("kid"))
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=[algorithm],
                audience="authenticated",
                issuer=self.settings.supabase_jwt_issuer or None,
                options={"require": ["exp", "sub"]},
            )
        except jwt.ExpiredSignatureError as error:
            raise Unauthorized("Your sign-in has expired. Sign in again.", code="token_expired") from error
        except jwt.PyJWTError as error:
            raise Unauthorized("Your sign-in is not valid. Sign in again.", code="invalid_token") from error
        # The anon key is also a signed token (role "anon"); only a signed-in person counts.
        if claims.get("role") != "authenticated":
            raise Unauthorized("Sign in to continue.", code="invalid_token")
        try:
            return Identity(user_id=UUID(claims["sub"]), email=claims.get("email"))
        except ValueError as error:
            raise Unauthorized("Your sign-in is not valid. Sign in again.", code="invalid_token") from error

    async def _key_for(self, algorithm: str | None, key_id: str | None):
        if algorithm == "HS256":
            if not self.settings.supabase_jwt_secret:
                raise Unauthorized("This server cannot check that kind of sign-in.", code="invalid_token")
            return self.settings.supabase_jwt_secret
        if algorithm in ASYMMETRIC:
            jwk = await self._jwk(key_id)
            return jwt.PyJWK(jwk).key
        # "none" and anything unexpected: never accepted.
        raise Unauthorized("Your sign-in is not valid. Sign in again.", code="invalid_token")

    async def _jwk(self, key_id: str | None) -> dict:
        now = time.monotonic()
        stale = now - self._fetched_at > JWKS_MAX_AGE_SECONDS
        if stale or key_id not in self._keys:
            # Fetch again when the cache is old, or when a key we have never seen shows up (a rotation), but only a few
            # times in a short while, whether or not the earlier tries worked.
            self._fetch_times = [at for at in self._fetch_times if now - at < JWKS_WINDOW_SECONDS]
            if len(self._fetch_times) < JWKS_MAX_FETCHES:
                self._fetch_times.append(now)
                await self._refresh_keys()
        if key_id not in self._keys:
            raise Unauthorized("Your sign-in is not valid. Sign in again.", code="invalid_token")
        return self._keys[key_id]

    async def _refresh_keys(self) -> None:
        url = f"{self.settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        try:
            response = await self.http.get(url)
            response.raise_for_status()
            self._keys = {key["kid"]: key for key in response.json()["keys"] if "kid" in key}
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ServiceUnavailable("Sign-in cannot be checked right now. Try again in a moment.") from error
        self._fetched_at = time.monotonic()

    async def close(self) -> None:
        await self.http.aclose()
