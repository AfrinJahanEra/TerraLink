"""Tokens and fakes for the sign-in tests. The keys are generated on the spot; nothing here is a real Supabase secret."""

import time
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

SECRET = "test-secret-which-is-at-least-32-bytes-long"
URL = "http://supabase.test"


def claims(user_id: UUID | None = None, **overrides) -> dict:
    values = {
        "sub": str(user_id or uuid4()),
        "aud": "authenticated",
        "role": "authenticated",
        "email": "someone@example.org",
        "exp": int(time.time()) + 3600,
    }
    values.update(overrides)
    return {key: value for key, value in values.items() if value is not None}


def hs256(user_id=None, secret=SECRET, **overrides) -> str:
    return jwt.encode(claims(user_id, **overrides), secret, algorithm="HS256")


class KeyPair:
    """An ES256 key pair and the JWKS document that publishes its public half, as a Supabase stack does."""

    def __init__(self, kid="key-1"):
        self.kid = kid
        self.private = ec.generate_private_key(ec.SECP256R1())
        public = jwt.algorithms.ECAlgorithm.to_jwk(self.private.public_key(), as_dict=True)
        self.jwk = {**public, "kid": kid, "alg": "ES256", "use": "sig"}

    def token(self, user_id=None, **overrides) -> str:
        return jwt.encode(claims(user_id, **overrides), self.private, algorithm="ES256", headers={"kid": self.kid})


class FakePool:
    """Stands in for the database: returns the team row it was given when asked for that sign-in account."""

    def __init__(self, *rows):
        self.rows = rows
        self.queries = 0

    async def fetchrow(self, sql, *args):
        self.queries += 1
        return next((row for row in self.rows if row["auth_user_id"] == args[0]), None)

    async def fetchval(self, sql, *args):
        return 1


def team_row(auth_user_id, **overrides) -> dict:
    values = dict(
        id=uuid4(),
        auth_user_id=auth_user_id,
        name="Nusrat Jahan",
        initials="NJ",
        email="nusrat@example.org",
        job_title="Project Manager",
        app_role="manager",
        can_sign_in=True,
        deactivated=False,
        availability="available",
        capacity=None,
    )
    values.update(overrides)
    return values


class FakeAuth:
    """Stands in for Supabase Auth's admin API: remembers what it was asked and can be told to fail."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.fail_with: Exception | None = None
        self.next_id: UUID | None = None

    def _record(self, *call):
        self.calls.append(call)
        if self.fail_with:
            raise self.fail_with

    async def create_user(self, email, password, name):
        self._record("create_user", email, password, name)
        return self.next_id or uuid4()

    async def invite_user(self, email, name):
        self._record("invite_user", email, name)
        return self.next_id or uuid4()

    async def set_password(self, user_id, password):
        self._record("set_password", user_id, password)

    async def set_banned(self, user_id, banned):
        self._record("set_banned", user_id, banned)

    async def send_recovery(self, email):
        self._record("send_recovery", email)

    async def delete_user(self, user_id):
        self.calls.append(("delete_user", user_id))

    async def close(self):
        pass

    def named(self, name):
        return [call for call in self.calls if call[0] == name]
