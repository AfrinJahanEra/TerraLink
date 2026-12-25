# TerraLink's MCP server

TerraLink can be read by an AI assistant that speaks the [Model Context Protocol](https://modelcontextprotocol.io) (Claude Desktop, an IDE, your own script). It is a **read-only** window onto the same records the web app shows. It cannot change anything.

- **Address:** `https://<your API>/mcp` (locally `http://127.0.0.1:8000/mcp`).
- **Transport:** Streamable HTTP, stateless, plain JSON answers. Every request stands alone, so it needs no session store and works behind the same proxy as the rest of the API.
- **Code:** `app/mcp/`. The tools call the same services as the web API.

## Signing in: an access key

A person makes a personal access key in the app (the account's settings, or `POST /api/v1/me/access-keys`) and gives it to their AI tool as a bearer token:

```
Authorization: Bearer tl_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

- The key shows **once**, when it is made. Only a hash of it is stored.
- A key has the scope `mcp:read`, an expiry, and can be revoked. A person may hold at most 5 live keys.
- Every call reads the owner's team row again, so deactivating someone, or changing their role, takes effect at once.
- **A key sees what its owner sees in the app, nothing more.** A coordinator's key cannot read the budget; the admin's key sees no programme data.

## The tools

| Tool | What it answers | Needs |
|---|---|---|
| `get_lake_info` | The lakes, ponds, canals and wetlands, or one in detail: status, area, open reports, decision | `sites.view` |
| `get_satellite_analysis` | A lake's saved satellite comparisons: water area at each date, the change, its uncertainty and the verdict | `sites.view` |
| `get_waste_detection` | Waste found at a lake: satellite findings, and the AI photo checks of resident reports | `sites.view` (photos also `community.view`) |
| `get_project_tasks` | Tasks: lake, status, priority, deadline, whether late, who has it, its cost | `tasks.view` (a coordinator sees only their own) |
| `get_project_costs` | The budget in taka: planned, spent, set aside, remaining, per lake | `budget.view` |

The list of tools and their exact shapes is the contract in `tests/snapshots/mcp_tools.json`; a test fails if a tool changes without that file changing.

Money is in Bangladeshi taka, areas are hectares unless a field says `m2`, and dates are in Asia/Dhaka. A satellite change smaller than its uncertainty is **not** a real change, and the tool descriptions tell the assistant to say so.

## Limits and safety

- **The database must be up.** Without it no key can be checked, so the answer is `503`, not a misleading `401`.
- **Browser pages** may call `/mcp` only from one of TerraLink's own origins (`CORS_ORIGINS`), which is what protects a server on someone's machine from DNS rebinding. Desktop AI clients send no `Origin` and pass.
- **Rate limits:** 120 calls a minute per key, and 240 a minute per network address, so many invented keys from one place are slowed down too. Addresses are counted by the socket address unless `CLIENT_IP_HEADER` names a header your own proxy sets (see `.env.example`).
- **Audit log:** one line per call (tool, member, key, outcome, time). Arguments and results are never logged.
- **What leaves the building:** the answers go to whatever AI service the person connected. Report descriptions and reporter details are not returned, because a resident can write anything into them and an AI client might act on it; a photo check's one-line summary is returned, and the tool says it is untrusted text.

## Trying it

```bash
# 1. Make a key in the app, then:
curl -s http://127.0.0.1:8000/mcp \
  -H "Authorization: Bearer $TERRALINK_KEY" \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

In Claude Desktop, add it as a remote MCP server with that address and the key as the bearer token.
