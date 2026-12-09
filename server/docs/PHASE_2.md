# Phase 2: the core records API

Phase 2 of [BACKEND_PLAN.md](BACKEND_PLAN.md) moves TerraLink's records and the rules around them out of the browser
(`AppProvider.jsx`) and into the server. Lakes, reports, tasks, expenses, budgets, the team, meetings, the notification
bell and a role-scoped snapshot of the workspace are now served by the API and enforced there, against a real database.
The frontend is **not switched over yet**; that is Phase 2b. Phase 2 stands on its own: everything below is tested through
the real HTTP layer and a real PostGIS database.

## What was built

| Step | What it adds |
|---|---|
| 2.1 | The derived state, as SQL views: `v_tasks` (budget, spent, pending, overdue), `v_reports` (resolved, stage), `v_sites` (status), `v_site_budgets`. Checked against the frontend's own `deriveWorkspace()` on random scenarios |
| 2.2 | The workflow rules in one pure module (`services/workflow.py`) and the geometry for drawn lakes (`services/geo.py`, ported exactly from the frontend) |
| 2.3 | Sites: add a lake from a drawn outline, decisions, the lake budget. The public map of lakes |
| 2.4 | Reports: the public form's submit, tracking by token, the manager's review, and entering a report for a resident |
| 2.5 | Tasks: create and assign, plan changes, start/block/resume, proof submissions, review, comments, budget. Tasks from a report, including "verify and assign" in one step |
| 2.6 | Expenses: auto-approve within the task budget, top-up requests, review, the lake budget raised on approval. The budget summary |
| 2.7 | Team roster and meetings |
| 2.8 | The notification bell (`/inbox`), the communication history, and `GET /workspace`, the snapshot in the frontend's own shapes. Also the daily clean-up of unattached photos |

All 36 routes are listed in the interactive docs at http://127.0.0.1:8000/docs once the API runs. The new ones:

| Area | Routes | Who |
|---|---|---|
| Public | `GET /public/sites`, `GET /public/reports`, `GET /public/reports/{id}`, `GET /public/reports/mine?tokens=`, `POST /public/reports` | anyone |
| Sites | `GET/POST /sites`, `GET /sites/{id}`, `POST /sites/{id}/decisions`, `PUT /sites/{id}/budget` | manager |
| Reports | `GET/POST /reports`, `POST /reports/{id}/review`, `POST /reports/{id}/tasks` | manager |
| Tasks | `GET/POST /tasks`, `GET /tasks/{id}`, `PATCH .../plan`, `POST .../status`, `.../submissions`, `.../review`, `.../comments`, `.../budget` | manager; a coordinator on their own tasks |
| Money | `GET/POST /expenses`, `GET /expenses/{id}`, `POST /expenses/{id}/review`, `GET /budget/summary` | manager; a coordinator on their own tasks |
| People | `GET/POST /team`, `PATCH /team/{id}` | manager and admin |
| Meetings | `GET/POST /meetings`, `GET /meetings/{id}` | manager creates; a coordinator sees those they were invited to |
| Bell and log | `GET /inbox`, `POST /inbox/opened`, `GET /communications` | manager, coordinator |
| Snapshot | `GET /workspace` (ETag, `If-None-Match` gives 304) | manager, coordinator |

### The rules the server now enforces for everyone

These were only checked in the browser before, so anyone with the API could skip them.

- **Only the assignee moves a task.** The manager cancels and reopens, and returns or approves proof; nobody reviews
  work they submitted themselves.
- **A task can only go to a field coordinator who can sign in.** Otherwise nobody could move it.
- **Reasons** of at least five characters to block, cancel, return a task or reject a report or an expense.
- **Proof needs 1 to 3 photos, new for each round.** A photo from an earlier round, or somebody else's, is refused.
- **A report with no photo must have a completed field check** before it can be verified. A review can carry a task, and
  if the task fails the report does not move (one transaction).
- **An expense within the task's remaining budget is accepted at once; above it, the coordinator must ask for at least
  the shortfall, with a reason.** Approving that request raises the task's budget, and the lake's budget too if it can no
  longer cover it. The lake's budget row is locked while this happens, so two approvals cannot both think there is room.
- **No spending on a closed task**, not even by the manager. A coordinator must attach a receipt photo; the manager need not.
- **A coordinator never receives** another coordinator's tasks, any budget figure, the reporter's name, email or contact,
  or a colleague's email address, whether through the list endpoints or the snapshot.
- **The public output** has no reporter data and no rejected reports. A resident's tracking token is shown once and only
  its hash is stored.

## Decisions to know about

1. **Which wins on a lake's status: an open report or a measurement?** BACKEND_PLAN.md §2a says measurement before open
   reports. The frontend code (`deriveSites` in `siteState.js`) does it the other way round: *decision, then open reports,
   then the latest measurement, then the base status*. **I followed the code**, because the views are tested against it
   and the pages already behave that way. If the plan was the intent, it is a one-line change in `v_sites` and in
   `deriveSites`; tell me.
2. **One addition to the frontend's rule.** A reliable *decrease* saved after a manager's decision supersedes that
   decision, so the lake returns to "needs review". The JS has no such case. It is tested on its own.
3. **Photo upload is Phase 3.** `POST /public/reports` and the task submissions take the ids of photos that are already
   stored and scanned. The tests create those rows directly. Until Phase 3 there is no endpoint that stores a photo.
   `/workspace` therefore gives photos as `{"id": ...}` only; Phase 3 adds the file URLs.
4. **An expense has one receipt photo.** The table has one `receipt_media_id`; the browser form could attach several.
5. **`POST /team` makes a record that cannot sign in.** The admin gives it an account through `/admin/accounts`. A person who
   has an account keeps their sign-in email (`email_locked`); only the admin can change it. A deactivated person frees their
   name but not their email, because the database keeps emails unique.
6. **The bell is counted per person, not per browser.** Each item carries the time it started waiting; it is unread when
   that is after the person last opened the bell (`POST /inbox/opened`).
7. **The snapshot is a bridge.** It already scopes and shapes the records, but: `comparisons` is `[]` until the satellite
   phase; a task's top-up has no `approvedBy`; a coordinator's `siteBudgets` is `{}` (until the frontend swap, the browser
   fills its own demo numbers for the keys it lacks); member ids are UUIDs, while the frontend still hard-codes
   `member-nusrat` and `member-rahim` as the signed-in profiles. Phase 2b changes that to use `/me`.
8. **A manager's expense is "approved" by the manager; a coordinator's within-budget expense is approved by nobody** and is
   marked `auto_approved`, as in the browser.

### Left for later phases (on purpose)

| Item | Phase | Why |
|---|---|---|
| Emails and calendar invites; `POST /meetings/{id}/resend`; `POST /tasks/{id}/reminder`; the first-time overspend warning | 4 | Needs the email service. The logs they will write already have a table and are readable at `/communications` |
| `POST /public/reports/photos`, the waste detector, `POST /tasks/{id}/cleanup-check`, serving photo files | 3 | Needs the model and Storage |
| Rate limits and Turnstile on the public endpoints | 8 | |
| Saved satellite comparisons in the snapshot | 5 | |

The daily clean-up of unattached photos (`purge_unattached_media`) is built and tested, but it removes the file *before* the
record, and the Storage client arrives with Phase 3. Until then it only succeeds when there is nothing to remove, which is
always true while no photo can be uploaded. To schedule it later, have the host's cron (or `pg_cron`) run
`insert into jobs (type) values ('purge_unattached_media');` once a day.

## How to test Phase 2 locally

You need Python 3.12, Docker Desktop (running) and Node (for the tests that run the frontend's own code; without Node
they are skipped). Everything runs from the `server/` folder.

**1. Packages**, if you have not already:

```bash
cd server
uv venv && source .venv/bin/activate
uv pip install -r requirements-dev.txt
```

**2. Tests that need no database** (about 180 passed, the rest skipped, a few seconds):

```bash
make test
```

**3. Tests against a real database.** This starts a throwaway PostGIS container, applies all twelve migrations and the
seed, runs every database test, and removes the container (about a minute):

```bash
make test-db
```

Expect about 250 passed. What they prove, beyond the unit tests:

- `test_derived_views.py`: the views agree with the frontend's own `deriveWorkspace()` on 12 random scenarios. Swapping
  the status precedence makes it fail, which was checked.
- `test_workspace_api.py`: the whole snapshot, the seed plus a worked scenario, is handed to the frontend's real
  derivation code, and every task cost, resolved report, lake status and budget row matches what the API reports.
- One file per area (`test_sites_api`, `test_reports_api`, `test_tasks_api`, `test_expenses_api`, `test_team_api`,
  `test_meetings_api`) goes through the real HTTP layer for each role, including what must be refused.

**4. The image still builds and runs:**

```bash
make smoke
```

**5. By hand.** Start the real local Supabase stack as in [PHASE_1.md](PHASE_1.md) step 6, then sign in as the demo admin and
create a manager and a coordinator through `POST /api/v1/admin/accounts`. Sign in as the manager and try, in the docs page,
`POST /tasks` (the coordinator is a valid assignee), then sign in as the coordinator and `POST /tasks/{id}/status`. A
coordinator reading `GET /workspace` gets only their own tasks. This step needs the Supabase CLI, which the automated tests do
not, and it has not been run (see below).

## Not covered by these tests

- **The real Supabase stack**, as in Phase 1: `supabase start`, the real `auth` schema, and the GoTrue admin endpoints.
- **The frontend itself.** Phase 2 alone did not touch `app/`; [PHASE_2B.md](PHASE_2B.md) switches it over. The snapshot is checked against the frontend's domain
  code, not against the React pages.
- **Concurrency under load.** Task moves, expense approvals and the lake budget take row locks, but no test races two
  requests against each other.
