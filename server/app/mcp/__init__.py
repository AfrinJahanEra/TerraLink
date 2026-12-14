"""TerraLink's own MCP server: read-only tools for AI clients, at /mcp, signed in with personal access keys.

docs/MCP.md says what each tool returns, how to connect a client and what is kept out. Layout:
  server.py   builds the server and mounts it on the FastAPI app
  auth.py     checks the access key on every request
  limits.py   what runs before the SDK: database up, browser origin, rate limit
  context.py  what every tool call goes through: who is calling, may they, one audit line
  audit.py    the audit line
  lookup.py   finds a water body from an id or a name
  schemas.py  the only fields a tool may return
  tools/      one module per tool; each calls the same services the web API uses
"""
