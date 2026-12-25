"""One log line for every MCP tool call: which tool, whose key, how it ended and how long it took.

Arguments and results are never logged: they can hold the names of lakes under review or task notes. The member and
key ids are enough to find the person in team_members and access_keys. The JSON log formatter keeps only a few extra
fields (core/logging.py), so the details are in the message itself and the time in `duration_ms`.
"""

import logging
from uuid import UUID

log = logging.getLogger("terralink.mcp")


def record(tool: str, member_id: UUID | None, key_id: UUID | None, outcome: str, duration_ms: float) -> None:
    log.info(
        "mcp tool=%s member=%s key=%s outcome=%s",
        tool,
        member_id or "-",
        key_id or "-",
        outcome,
        extra={"duration_ms": round(duration_ms, 1)},
    )
