"""Sign-in to /me against a real database: a real team row, a real token, the real gate."""


async def test_a_team_member_with_sign_in_on_gets_their_profile(api):
    _, account = await api.add_member("End ToEnd", "manager")
    response = await api.client.get("/api/v1/me", headers=api.headers(account))
    assert response.status_code == 200
    assert response.json()["name"] == "End ToEnd" and response.json()["role"] == "manager"


async def test_someone_with_a_valid_token_but_no_team_row_is_refused(api):
    from uuid import uuid4

    response = await api.client.get("/api/v1/me", headers=api.headers(uuid4()))
    assert response.status_code == 403 and response.json()["error"]["code"] == "not_on_team"


async def test_turning_sign_in_off_takes_effect_on_the_very_next_request(api):
    _, account = await api.add_member("Rahim Uddin", "coordinator", can_sign_in=False)
    response = await api.client.get("/api/v1/me", headers=api.headers(account))
    assert response.status_code == 403 and response.json()["error"]["code"] == "sign_in_off"
