"""The MCP tools' contract: names, inputs, outputs and hints, kept in tests/snapshots/mcp_tools.json.

AI clients and the prompts people write rely on these. A change here must be on purpose: update the snapshot with
    MCP_UPDATE_SNAPSHOT=1 python -m pytest tests/test_mcp_contract.py
raise app/mcp/server.py VERSION when a change is not backwards compatible, and note it in docs/MCP.md's changelog.
"""

import json
import os
from pathlib import Path

from app.core.permissions import PERMISSIONS
from app.mcp.server import VERSION
from app.mcp.tools import TOOLS
from app.services.access_keys import KEY_PERMISSIONS

SNAPSHOT = Path(__file__).parent / "snapshots" / "mcp_tools.json"


def describe(tools) -> dict:
    return {
        "version": VERSION,
        "tools": [
            {
                "name": tool.name,
                "title": tool.title,
                "description": tool.description,
                "annotations": tool.annotations.model_dump(mode="json", by_alias=True, exclude_none=True),
                "inputSchema": tool.input_schema,
                "outputSchema": tool.output_schema,
            }
            for tool in tools
        ],
    }


async def test_the_tools_match_the_snapshot(mcp_app):
    async with mcp_app.session(mcp_app.key()) as session:
        current = describe((await session.list_tools()).tools)
    if os.environ.get("MCP_UPDATE_SNAPSHOT"):
        SNAPSHOT.parent.mkdir(exist_ok=True)
        SNAPSHOT.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    assert SNAPSHOT.exists(), "No snapshot yet: run with MCP_UPDATE_SNAPSHOT=1 once and commit it."
    saved = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert current == saved, "The MCP tools changed. If that is on purpose, see this file's docstring."


def test_every_tool_names_a_real_permission_that_keys_allow():
    names = [tool.NAME for tool in TOOLS]
    assert len(set(names)) == len(names)
    for tool in TOOLS:
        assert tool.PERMISSION in PERMISSIONS, tool.NAME
        assert tool.PERMISSION in KEY_PERMISSIONS, tool.NAME


def test_every_key_permission_opens_at_least_one_tool():
    # Otherwise a role could make a key that can do nothing.
    assert set(KEY_PERMISSIONS) == {tool.PERMISSION for tool in TOOLS}
