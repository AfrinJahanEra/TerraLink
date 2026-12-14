"""Finds the water body a tool was asked about, from its id or its name (English or Bangla).

An AI client usually knows a lake by name ("Gulshan Lake"), not by its id, so tools accept either. A name that matches
more than one water body is refused with the candidates listed, never guessed.
"""

import re

from mcp.server.mcpserver.exceptions import ToolError

from app.schemas.sites import SiteOut
from app.services.sites import SitesService

LONGEST_REF = 120
SHOWN_CANDIDATES = 8


def _fold(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


async def find_lake(sites: SitesService, ref: str) -> SiteOut:
    wanted = _fold(ref or "")
    if not wanted:
        raise ToolError("Say which water body: its id or its name.")
    if len(wanted) > LONGEST_REF:
        raise ToolError("That is too long for a lake's id or name.")
    every = await sites.list()
    for site in every:
        if site.id.casefold() == wanted:
            return site
    names = {site.id: [_fold(site.name), _fold(site.name_bn or "")] for site in every}
    exact = [site for site in every if wanted in names[site.id]]
    if len(exact) == 1:
        return exact[0]
    matches = exact or [site for site in every if any(name and wanted in name for name in names[site.id])]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ToolError(f"No water body is called '{ref.strip()}'. Call get_lake_info without a lake to list them.")
    listed = ", ".join(f"{site.name} (id {site.id})" for site in matches[:SHOWN_CANDIDATES])
    raise ToolError(f"'{ref.strip()}' matches more than one water body: {listed}. Ask again with the id.")
