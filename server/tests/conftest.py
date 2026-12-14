import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# ml/ holds plain scripts, not a package: make them importable for the tests.
sys.path.insert(0, str(REPO / "ml"))
# server/ holds the app and scripts: make `app` and `scripts` importable.
sys.path.insert(0, str(REPO / "server"))


import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402


@pytest_asyncio.fixture
async def client():
    """An HTTP client wired straight to a fresh app, with no network and no database."""
    from app.main import create_app

    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest_asyncio.fixture
async def mcp_app(monkeypatch):
    """TerraLink's MCP server on a fresh app, with fakes in place of the database (tests/mcp_fakes.py)."""
    from tests.mcp_fakes import running

    async with running(monkeypatch) as harness:
        yield harness
