from app.main import API_VERSION


async def test_health_answers_without_a_database(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": API_VERSION}


async def test_unknown_paths_are_404(client):
    assert (await client.get("/api/v1/nothing-here")).status_code == 404
