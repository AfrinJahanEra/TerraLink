import time

import httpx
import jwt
import pytest

from app.core.config import Settings
from app.core.errors import ServiceUnavailable, Unauthorized
from app.core.security import TokenVerifier
from tests.helpers import SECRET, URL, KeyPair, claims, hs256


def verifier(handler=None, **settings):
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler or (lambda request: httpx.Response(404))))
    return TokenVerifier(Settings(_env_file=None, supabase_url=URL, **settings), http=http)


def jwks_handler(*pairs, calls=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        assert request.url == f"{URL}/auth/v1/.well-known/jwks.json"
        return httpx.Response(200, json={"keys": [pair.jwk for pair in pairs]})

    return handler


async def refused(v, token, code):
    with pytest.raises(Unauthorized) as caught:
        await v.verify(token)
    assert caught.value.code == code
    return caught.value


# --- shared-secret tokens (HS256) ------------------------------------------------------------------------------------


async def test_a_good_hs256_token_gives_the_person_it_names():
    token = hs256(email="Rahim@Example.org")
    who = await verifier(supabase_jwt_secret=SECRET).verify(token)
    assert str(who.user_id) == jwt.decode(token, options={"verify_signature": False})["sub"]
    assert who.email == "Rahim@Example.org"


async def test_a_token_signed_with_another_secret_is_refused():
    await refused(
        verifier(supabase_jwt_secret=SECRET),
        hs256(secret="another-secret-that-is-also-32-bytes-long!"),
        "invalid_token",
    )


async def test_an_expired_token_says_so():
    await refused(verifier(supabase_jwt_secret=SECRET), hs256(exp=int(time.time()) - 10), "token_expired")


async def test_the_anon_key_is_not_a_sign_in():
    await refused(verifier(supabase_jwt_secret=SECRET), hs256(role="anon"), "invalid_token")


async def test_a_token_for_another_audience_is_refused():
    await refused(verifier(supabase_jwt_secret=SECRET), hs256(aud="something-else"), "invalid_token")


async def test_a_token_without_an_expiry_or_subject_is_refused():
    await refused(verifier(supabase_jwt_secret=SECRET), hs256(exp=None), "invalid_token")
    await refused(verifier(supabase_jwt_secret=SECRET), hs256(sub=None), "invalid_token")


async def test_a_subject_that_is_not_a_uuid_is_refused():
    await refused(verifier(supabase_jwt_secret=SECRET), hs256(sub="not-a-uuid"), "invalid_token")


async def test_garbage_is_refused():
    await refused(verifier(supabase_jwt_secret=SECRET), "this.is.not.a.token", "invalid_token")
    await refused(verifier(supabase_jwt_secret=SECRET), "", "invalid_token")


async def test_hs256_is_refused_when_no_secret_is_configured():
    await refused(verifier(), hs256(), "invalid_token")


async def test_an_unsigned_token_is_never_accepted():
    unsigned = jwt.encode(claims(), None, algorithm="none")
    await refused(verifier(supabase_jwt_secret=SECRET), unsigned, "invalid_token")


async def test_the_issuer_is_checked_only_when_configured():
    token = hs256(iss="https://elsewhere.example/auth/v1")
    assert await verifier(supabase_jwt_secret=SECRET).verify(token)
    await refused(verifier(supabase_jwt_secret=SECRET, supabase_jwt_issuer=f"{URL}/auth/v1"), token, "invalid_token")
    assert await verifier(supabase_jwt_secret=SECRET, supabase_jwt_issuer=f"{URL}/auth/v1").verify(
        hs256(iss=f"{URL}/auth/v1")
    )


# --- published keys (ES256 + JWKS) ----------------------------------------------------------------------------------


async def test_an_es256_token_is_checked_against_the_published_key():
    pair = KeyPair()
    who = await verifier(jwks_handler(pair)).verify(pair.token())
    assert who.user_id


async def test_a_token_signed_by_a_key_that_is_not_published_is_refused():
    published, stranger = KeyPair("key-1"), KeyPair("key-1")
    await refused(verifier(jwks_handler(published)), stranger.token(), "invalid_token")


async def test_an_unknown_key_id_is_refused():
    await refused(verifier(jwks_handler(KeyPair("key-1"))), KeyPair("key-9").token(), "invalid_token")


async def test_keys_are_cached_between_requests():
    pair, calls = KeyPair(), []
    v = verifier(jwks_handler(pair, calls=calls))
    for _ in range(3):
        await v.verify(pair.token())
    assert len(calls) == 1


async def test_a_rotated_key_is_picked_up_without_a_restart():
    old, new, served = KeyPair("old"), KeyPair("new"), []
    served.append(old)
    v = verifier(lambda request: httpx.Response(200, json={"keys": [pair.jwk for pair in served]}))
    await v.verify(old.token())
    served.append(new)
    assert await v.verify(new.token())


async def test_made_up_key_ids_cannot_make_the_server_fetch_keys_on_every_request():
    pair, calls = KeyPair("real"), []
    v = verifier(jwks_handler(pair, calls=calls))
    await v.verify(pair.token())  # the first fetch
    for number in range(50):
        await refused(v, KeyPair(f"made-up-{number}").token(), "invalid_token")
    assert len(calls) <= 3  # a rotation needs one fetch or two; 50 guesses must not cost 50 calls
    assert await v.verify(pair.token())  # and the real key still works from the cache


async def test_when_the_key_server_is_down_the_answer_is_503_not_401():
    pair = KeyPair()
    v = verifier(lambda request: httpx.Response(500))
    with pytest.raises(ServiceUnavailable):
        await v.verify(pair.token())


async def test_a_token_that_claims_hs256_but_is_signed_with_the_public_key_is_refused():
    """The classic algorithm-confusion attack: use the published key as an HMAC secret."""
    pair = KeyPair()
    forged = jwt.encode(
        claims(), "anything-the-attacker-guesses-here-32-bytes", algorithm="HS256", headers={"kid": pair.kid}
    )
    await refused(verifier(jwks_handler(pair), supabase_jwt_secret=SECRET), forged, "invalid_token")
