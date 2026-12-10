# Phase 1: the foundation

Phase 1 of [BACKEND_PLAN.md](BACKEND_PLAN.md) puts a real, tested FastAPI service in front of a real database. It
does not yet hold any TerraLink records (that is Phase 2). It can answer "who are you, and may you be here?", and it
can run background jobs.

## What was built

| Step | What it adds |
|---|---|
| 1.1 | The app skeleton: `create_app`, `/health`, `/ready` (503 if the database is unreachable), `/api/v1`, CORS |
| 1.2 | Settings from `server/.env`. A production setup that is unsafe (demo mode, missing keys, wildcard CORS) refuses to start |
| 1.3 | One error shape, `{"error": {"code", "message", "details"}}`, for every failure. A 500 never leaks details |
| 1.4 | `app/core/permissions.py`: the single permission table, checked against `app/src/domain/access.js` by a parity test that runs the real JS through Node. It also holds three additions the frontend does not have yet (`accounts.manage`, `community.enter`, `satellite_waste.review`) |
| 1.5 | Eleven migrations: 33 tables, readable ids (`TL-001`, `RPT-001`, ...), CHECK constraints for the workflow rules, row-level security on everything, and the browser roles locked out |
| 1.6 | The database pool and the team repository |
| 1.7 | Sign-in: Supabase tokens are verified (shared secret or the published keys), then the **team gate**: a valid token is not enough, the person must be on the team with sign-in on and not deactivated. `GET /api/v1/me` |
| 1.8 | Admin accounts: list, create (password or invite), change role, turn sign-in on or off, deactivate, set a password, resend an invite. Plus the seeded demo admin |
| 1.9 | The background worker (`python -m app.worker`), the Dockerfile, `docker-compose.yml` and `make smoke` |
| 1.10 | CI (`.github/workflows/server.yml`), the doctor's Phase 1 package check, and this page |

### The access rules the accounts endpoints enforce

- Only the admin can reach `/api/v1/admin/accounts`. A manager or a coordinator gets 403.
- Nobody can change their own access (`own_account`), so an admin cannot lock themselves out by accident.
- The last admin who can sign in cannot be deactivated, signed out or demoted (`last_admin`).
- A coordinator with open tasks cannot lose access, or change role, until those tasks are reassigned
  (`has_open_tasks`; the answer lists the tasks). Only the assignee can move a task, so this would strand work.
- Turning sign-in off or deactivating also bans the person's Supabase Auth login, so no session can be refreshed.
- If Supabase Auth refuses or is down, the team table is left unchanged. If saving fails after the Auth account was
  made, the Auth account is deleted again.
- Every change is written to `account_events`.

### One deviation from the plan

BACKEND_PLAN.md lists the SQL views `v_tasks`, `v_reports` and `v_sites` under Phase 1. They are **deferred to Phase 2**.
They have to match `deriveWorkspace()` in the frontend exactly, which needs parity tests against the JS, and there is
nothing for them to read until the tasks, reports and sites endpoints exist. Building them now would mean guessing.

## How to test Phase 1 locally

You need Python 3.12 and Docker Desktop (running). Node is only needed for the permission parity test; without it that
one test is skipped. Everything runs from the `server/` folder.

**1. Install the packages** (a virtual environment, uv shown; `python3 -m venv .venv` works too):

```bash
cd server
uv venv && source .venv/bin/activate
uv pip install -r requirements-dev.txt
```

**2. The doctor.** The model weights are not needed for the Phase 1 tests, but the doctor still reports them:

```bash
make doctor PHASE=1
```

Expect `Python packages for the API are installed` to pass. Docker passes if it is running. The Supabase CLI line and
the four Supabase settings fail until step 6; that is expected.

**3. Tests that need no database** (about 130 passed and the rest skipped, a few seconds; the model-weight tests skip until you fetch the weights):

```bash
make test
```

**4. Tests against a real database.** This starts a throwaway PostGIS container, applies all eleven migrations and the
seed, runs the database tests, and removes the container. The first run downloads the image (about 400 MB):

```bash
make test-db
```

Expect about 90 passed. These are the tests that exercise the migrations, the team gate, the accounts rules, the seeded
admin and the worker against real Postgres. `docker ps -a` shows no `terralink-*` container left behind.

**5. The real image.** This builds the Docker image, starts the API and the worker in containers against a migrated
database, signs in as the seeded admin, checks that strangers get 401 and 403, runs a job in the worker, and stops it:

```bash
make smoke
```

Expect `OK: the image builds, the API and the worker run against the migrated database.` It takes about half a minute
once the image has been built.

**6. The real local Supabase stack** (the one thing the tests above cannot prove, because it needs the Supabase CLI):

```bash
brew install supabase/tap/supabase
make db-up
```

`supabase start` runs every migration, then `seed.sql`, against the real `auth` schema. Copy the printed API URL, `anon
key`, `service_role key` and database URL into `server/.env` (`cp .env.example .env` first). If `supabase status` shows a
JWT secret, set `SUPABASE_JWT_SECRET` too; newer stacks sign tokens with published keys, which the API fetches by
itself. Then:

```bash
make doctor PHASE=1
```

should pass. Then run the API and the worker:

```bash
docker compose up --build
```

and sign in as the seeded admin, with a token from Supabase Auth:

```bash
curl -s http://127.0.0.1:54321/auth/v1/token?grant_type=password \
  -H "apikey: <anon key>" -H "Content-Type: application/json" \
  -d '{"email": "user123@iut-dhaka.edu", "password": "123"}'
curl -s http://127.0.0.1:8000/api/v1/me -H "Authorization: Bearer <access_token from the first answer>"
```

Expect the admin's profile with `"role": "admin"`. Interactive API docs are at http://127.0.0.1:8000/docs.

### The seeded demo admin

`user123@iut-dhaka.edu` with password `123` is for local and demo use only. Its password is hashed straight into
`auth.users`, which skips Supabase's minimum length, so such a short password works there and nowhere else; a password
set later through the API must be at least 8 characters. Before real staff use, change it or remove the account.

## Not covered by these tests

- **`supabase start`, `config.toml` and the seed against the real `auth` schema.** The tests use a stand-in `auth`
  schema, so they prove the seed's SQL runs, not that it matches every column of the real one. Step 6 is that check.
- **The exact Supabase Auth admin endpoints** (`/auth/v1/admin/users`, `/invite`, `/recover`). The client's request
  shapes and error handling are tested against a mock, which cannot prove the real service accepts them. Create an
  account through `POST /api/v1/admin/accounts` once on the real stack to confirm.
