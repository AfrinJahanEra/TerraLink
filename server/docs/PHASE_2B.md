# Phase 2b: the frontend uses the API

Phase 2b of [BACKEND_PLAN.md](BACKEND_PLAN.md) (§6 items 1, 2, 4, 5 and 9) switches `app/` from its own browser-held
workspace to the server built in Phases 1 and 2. It is **opt-in**: with `VITE_API_URL` empty the app behaves exactly as
before (demo roles, data in the browser, the small local data server). Set it and the app signs in for real, reads the
server's snapshot and sends every change to an endpoint.

## Turning it on

```bash
# app/.env.local  (see app/.env.example)
VITE_API_URL=http://127.0.0.1:8000/api/v1
VITE_SUPABASE_URL=http://127.0.0.1:54321
VITE_SUPABASE_ANON_KEY=<the anon key `supabase status` prints>
```

`make db-up` loads the five pilot lakes from `seed.sql`. A stack that was started before they were added needs
`make db-reset` once, which clears its data.

The Supabase `site_url` is `http://localhost:5173`, so invite and password-reset links land on the app's
`/set-password` page. Use `localhost`, not `127.0.0.1`, in the browser when following one of those links.

## What was built

| Plan item | What changed |
|---|---|
| §6.1 API client | `shared/services/apiClient.js` (errors carry the server's plain message; one retry after a 401 through a token refresh), `session.js` (sign in, refresh, sign out, set password, over GoTrue with plain `fetch`), `api.js` (the shared instances and `apiMode`) |
| §6.2 Snapshot | `store/workspaceSync.js` + `useApiWorkspace.js`: `GET /workspace` polled with the ETag (a 304 changes nothing), out-of-order replies dropped, the last good copy kept when a poll fails. `useWorkspace.js` picks the API or the local hook once, at module load, so hook order never changes |
| §6.2 Actions | `store/apiActions.js`: every `AppProvider` action calls its endpoint, then refreshes. Callers already `await` and catch, so they work in both modes |
| §6.4 Sign-in | The role comes from `GET /me`, not `localStorage`. A person who is not on the team, or whose role the app does not know, is told so. Staff accounts come from the admin (the register page says so); an invite lands on a set-password page |
| §6.5 Assignees | Tasks belong to a person by id. The pickers offer only people the server will accept (`canBeAssigned`: a coordinator who can sign in and is not deactivated). Names remain the fallback for the local demo |
| §9 (new) | The admin role: a Team-only view with sign-in controls (invite, change role, deactivate, set a password, resend) on the Add and Edit dialogs; a deactivation refused for open tasks lists them |
| Public | Without an account the app reads `/public/sites`, `/public/reports` and, for "My reports", `/public/reports/mine` with the tracking tokens kept in the browser |
| Staff entry | Community reports gains **New report for a resident** (manager only, API mode only). A report with no photo is **sent for a field check** first (under review with a task); it can be verified once that task is done, which is the server's rule |
| Bell | The coordinator's bell gains **Money requests decided** (shown for a week), on the server's inbox as well |

Server changes this needed, all tested: `ETag` exposed to browsers (CORS); team records say who can be assigned work and
who can sign in; each report carries its `stage`; `action_taken` now needs a *verified* report with a task (a field-check
task on an unverified report stays "being checked", as in the local demo); the coordinator's decided-requests group.
`domain/access.js` and `core/permissions.py` are now identical and a test compares them exactly.

## What does not work in API mode yet

These are not bugs; each waits for a later phase, and the app says so in plain words where you hit it.

- **Photos** came with Phase 3 ([PHASE_3.md](PHASE_3.md)): residents send and scan photos from the public form, and
  coordinators send completion proof and receipts. (In Phase 2b alone, before that, none of these could be sent.)
- **Saving a satellite comparison** and **Reset demo data** (Phases 5 and 8).
- **Email** is sent by the server in this mode, and the Discord bot reads the API: see [PHASE_4.md](PHASE_4.md). Google
  Calendar events are still created by the browser.
- **The Copilot** is still the rule-based one in the browser (Phase 7).

## How it was checked

- `npm test` (53 tests: client, session, sync, every action's request body), `npx eslint src`, `npm run build`: all clean.
  The server suite (440 tests) and `ruff` pass.
- **In a real browser, against the real API and a throwaway PostGIS database:** the manager signed in and saw the five
  lakes; entered a report for a resident (RPT-001); was refused verification (no photo), sent someone to check, which
  created TL-001 and moved the report under review; the coordinator then saw TL-001 and nothing else; signed out, the
  public Explore page loaded from `/public/*` with no reporter details. With `VITE_API_URL` empty, the demo login, the
  seeded reports, the bell and the original "Verify and assign task" button all behave as before.

## Not checked

- **Real Supabase sign-in.** The browser checks used tokens signed with the shared test secret, put straight into the
  session, so the GoTrue calls (password sign-in, refresh, logout, invite and recovery links, set password) are covered by
  unit tests with a fake `fetch` only. The Phase 1 gap (`supabase start`, the real `auth` schema) is still open.
- **Pages not driven in the browser:** the admin Team page and its sign-in controls, the set-password page, the budget
  page, a coordinator starting or submitting work, a token that expires mid-session.
- Real staff addresses and a real admin password (the seeded demo admin is for local use only).
