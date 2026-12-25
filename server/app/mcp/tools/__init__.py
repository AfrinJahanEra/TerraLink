"""The TerraLink MCP tools, one module each. Every module has:

  NAME        the tool's name as clients see it
  PERMISSION  the permission (core/permissions.py) the caller's role needs: the one the matching web page checks
  register()  adds the tool to the server

All tools only read. tests/test_mcp_contract.py keeps their names, inputs and outputs from changing by accident.
"""

from app.mcp.tools import costs, lakes, satellite, tasks, waste

TOOLS = (lakes, satellite, waste, tasks, costs)
