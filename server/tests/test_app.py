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


async def test_a_browser_on_an_allowed_origin_can_read_the_etag(client):
    """Without Access-Control-Expose-Headers the frontend cannot see the ETag, and /workspace would never answer 304."""
    response = await client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "etag" in response.headers["access-control-expose-headers"].lower()


async def test_an_unknown_origin_gets_no_cors_headers(client):
    response = await client.get("/health", headers={"Origin": "https://elsewhere.example"})
    assert "access-control-allow-origin" not in response.headers
