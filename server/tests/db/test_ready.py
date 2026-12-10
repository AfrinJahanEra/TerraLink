import httpx

from app.core.config import Settings
from app.db.pool import create_pool
from app.main import create_app
from tests.db.conftest import URL


async def test_ready_says_ok_with_a_working_database():
    pool = await create_pool(Settings(_env_file=None, database_url=URL), max_size=2)
    try:
        transport = httpx.ASGITransport(app=create_app(Settings(_env_file=None), pool=pool))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            response = await http.get("/ready")
        assert response.status_code == 200 and response.json() == {"status": "ready"}
    finally:
        await pool.close()
