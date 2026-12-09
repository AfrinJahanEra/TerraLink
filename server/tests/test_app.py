from app.main import API_VERSION


async def test_health_answers_without_a_database(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": API_VERSION}


async def test_unknown_paths_are_404(client):
    assert (await client.get("/api/v1/nothing-here")).status_code == 404


async def test_ready_is_503_when_there_is_no_database(client):
    response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "not_ready"
