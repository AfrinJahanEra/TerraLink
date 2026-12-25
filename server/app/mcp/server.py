"""Builds TerraLink's MCP server and attaches it to the FastAPI app at /mcp (docs/MCP.md).

Transport: Streamable HTTP, stateless, plain JSON answers: every request stands alone, so it works behind the same
proxies and workers as the rest of the API and needs no session store. Sign-in: a personal access key as a bearer
token (auth.py). The tools only read, through the same services the web API uses.
"""

# Without this, `-> Services | None` inside build_mcp is worked out each time it runs. The tests swap `Services` for a
# function (tests/mcp_fakes.py), and `function | None` is an error before Python 3.14, which delays annotations itself.
from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Route

from app.mcp.auth import SCOPE, AccessKeyVerifier
from app.mcp.context import Services, ToolRunner
from app.mcp.limits import McpGate
from app.mcp.tools import TOOLS

PATH = "/mcp"
VERSION = "1.0.0"  # the tools' contract; tests/snapshots/mcp_tools.json changes with it

INSTRUCTIONS = """\
TerraLink monitors lakes, ponds, canals and wetlands across Bangladesh. These tools read its data; none changes it.
Start with get_lake_info to see which water bodies exist; the other tools take a lake's id or name.
Money is in Bangladeshi taka (BDT). Areas are hectares unless a field says m2. Dates are in Asia/Dhaka.
A satellite change smaller than its uncertainty is not a real change: say so rather than report it as one.
You see what the person who made the access key may see in the TerraLink app, nothing more."""


def build_mcp(app: FastAPI, services: Callable[[], Services | None] | None = None) -> MCPServer:
    """Adds the /mcp route to `app` and returns the server. Its session manager must run inside the app's lifespan.

    `services` makes the services for one tool call; tests hand in fakes. By default they use the app's pool.
    """
    settings = app.state.settings
    state = app.state

    def default_services() -> Services | None:
        return Services(state.pool, state.storage) if state.pool is not None else None

    server = MCPServer(
        name="terralink",
        title="TerraLink",
        description="Read-only access to TerraLink's lakes, satellite water checks, waste findings, tasks and budget.",
        instructions=INSTRUCTIONS,
        version=VERSION,
        token_verifier=AccessKeyVerifier(lambda: state.pool),
        auth=AuthSettings(issuer_url=settings.app_url, resource_server_url=None, required_scopes=[SCOPE]),
    )
    runner = ToolRunner(services or default_services)
    for tool in TOOLS:
        tool.register(server, runner)

    inner = server.streamable_http_app(
        streamable_http_path=PATH,
        stateless_http=True,
        json_response=True,
        # Host checking is off here because the API runs behind a proxy with its own host name; limits.py checks the
        # browser Origin against CORS_ORIGINS instead, which is what protects against DNS rebinding.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    # A plain route, not a mount: a mount would redirect /mcp to /mcp/, which some clients do not follow.
    app.router.routes.append(
        Route(
            PATH,
            endpoint=McpGate(
                inner,
                state,
                settings.cors_origin_list,
                client_ip_header=settings.client_ip_header,
                client_ip_hops=settings.client_ip_hops,
            ),
            methods=["GET", "POST", "DELETE"],
        )
    )
    return server
