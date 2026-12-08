# TerraLink backend plan (FastAPI + Supabase)

## Context

The frontend (`app/`) is designed and works. The backend is not built yet:

- All business rules live in the browser. `app/src/store/AppProvider.jsx` holds every action (create task, review expense, verify report, …) and its permission check.
- The shared state is one JSON blob. `server/node/src/localDataServer.js` saves it to `workspace.json` with a revision number, and `app/src/store/useSharedWorkspace.js` polls it every 3 s and replays actions when two writes conflict. On Vercel there is no server at all, so every browser keeps its own data.
- Photos sit in IndexedDB, plus a local uploads folder when the Node server runs (`app/src/shared/services/photoStore.js`).
- Satellite measurement runs in the browser (`features/compare/services/sentinel.js`, `observation.js`).
- The report-photo waste check is a heuristic whose verdict a file name can change (`features/community/services/wasteDetection.js`). The trained detector in `ml/waste-detection` is not wired in.
- The Copilot is rule-based and runs in the browser (`features/assistant/engine/assistantEngine.js`).
- `server/app/` is an empty FastAPI skeleton (folders: api/v1/routes, core, db, schemas, services, repositories, integrations).

**Goal:** a real backend in `server/app`, following its route → service → repository/integration layering, that:

- owns the data, the permission rules and the side effects (email, alerts);
- serves the trained phone-photo waste model;
- runs the satellite water-change analysis;
- has a slot ready for the satellite waste model being built in the other session;
- hosts a grounded AI assistant.

The frontend changes as little as possible.

## Decisions already made

| Topic | Decision |
|---|---|
| Hosting | One Docker image on a container host (Render, Railway, Fly.io or Cloud Run) runs FastAPI plus a worker. Supabase provides Postgres (with PostGIS), Auth and Storage. The frontend stays on Vercel. |
| Phone waste model | **RF-DETR Nano**, Apache-2.0 licensed, served with onnxruntime. Wrap it behind a `WasteDetector` interface so YOLO26n stays a drop-in alternative. |
| Water measurement | Port the existing NDWI + SCL pipeline to Python now. Add Dynamic World through Google Earth Engine as a third water estimate once GEE access is approved. |
| Office operator | **No new role.** The manager and coordinator keep their roles. The manager does any on-behalf data entry. Reports keep a `submitted_via` field (`web` or `staff`) so this can be added later. |
| Staff access | **Invite-only.** Nobody can register. Only an email the admin has added to the team, with sign-in turned on, can log in. A new **admin** role manages who can sign in. A seeded admin account (`user123@iut-dhaka.edu`, password `123`) works as soon as the local Docker stack is up. See §1a. Residents still need no account. |
| Assistant LLM | Claude, through the Anthropic Python SDK on the Messages API with tool use. Model `claude-opus-5-5`. Keep the current rule-based engine as the offline fallback. |

---

## 1. Architecture

```
Vercel (React SPA) ──HTTPS + Supabase JWT──► FastAPI (container)
                                              ├── api/v1/routes/*      validate input, check permission, call a service
                                              ├── services/*           business rules (ported from AppProvider.jsx and domain/)
                                              ├── repositories/*       SQL through asyncpg / Supabase
                                              ├── integrations/*       SMTP, Discord, GEE, STAC, Anthropic, Storage
                                              ├── ml/                  WasteDetector (ONNX), satellite-waste adapter
                                              └── worker.py            job runner (satellite runs, scheduled monitoring, emails)
Supabase: Postgres + PostGIS │ Auth (staff accounts) │ Storage buckets (photos, rasters, PDFs)
```

**FastAPI is the only writer.** The browser uses Supabase JS only to sign in, and to upload through signed URLs that FastAPI issues. RLS stays on as defence in depth.

**Background jobs:**

- A `jobs` table with `FOR UPDATE SKIP LOCKED` polling runs in `python -m app.worker`, in the same image.
- No Redis or Celery yet.
- Scheduled monitoring runs as a cron entry that inserts a job: the host's cron, or Supabase `pg_cron`.

**Recommended packages** (pin exact versions): fastapi, uvicorn, pydantic-settings, asyncpg, sqlalchemy[asyncio] or plain asyncpg, supabase, python-multipart, pyjwt[crypto], onnxruntime, pillow, numpy, pystac-client, rasterio, pyproj, shapely, earthengine-api (phase 5b), anthropic, aiosmtplib, pytest, httpx.

**Rules to port once to Python** (each file is pure, with no browser code):

| JS source | Python target | What it holds |
|---|---|---|
| `app/src/domain/access.js` | `core/permissions.py` | `PERMISSIONS`, the single permission table, plus the new `admin` role (§1a) |
| `domain/siteState.js` | SQL views, or `services/derive.py` | task budget and actual cost, report resolved, site status precedence |
| `domain/budget.js` | Python | site rows, summary, over-budget |
| `domain/tasks.js` | Python | `beforeReportFor`, overdue logic, `orderTasks` |
| `domain/observations.js`, `compareObservations` in `sentinel.js` | Python | method constants, verdict logic |
| `domain/waste.js`, `severityFor` in `wasteDetection.js` | Python | severity rules and recommendations |

### 1a. Accounts and sign-in (invite-only)

**Rule.** There is no public sign-up. A person can sign in only when all of these hold:

1. their email is on a `team_members` row;
2. that row has `can_sign_in = true` and an `app_role`;
3. the row is not deactivated.

Everyone else gets "Your email is not on the TerraLink team. Ask your admin." Residents are unaffected; reporting and Explore stay open without an account.

**Admin role.** Someone has to put emails on the team, so a third sign-in role is added: `admin`.

| | Admin | Project Manager | Field Coordinator |
|---|:---:|:---:|:---:|
| Add or remove team members, turn sign-in on or off, set their role | Yes | No | No |
| Set or reset a member's password, resend an invite | Yes | No | No |
| Edit availability and max open tasks (workload) | Yes | Yes | No |
| Programme work (reports, sites, tasks, budget) | No | Yes | Own tasks |

- New permission `accounts.manage`, granted to admin only.
- `team.view` and `team.manage` (workload fields) go to admin and manager.
- Admin lands on the Team page.
- The system refuses to deactivate or demote the last active admin.
- An admin who also has to run the programme gets a second account with the manager role. This keeps "who approved what" in the audit trail tied to one role per account.

**How it works with Supabase Auth.**

- **Sign-ups off.** Set `[auth] enable_signup = false` in `server/supabase/config.toml` locally, and turn sign-ups off in the hosted project. Nobody can create an Auth user from the browser.
- **Adding a member.** The admin adds an email on the Team page. FastAPI, holding the service-role key, calls the Supabase Auth admin API: create the user with a temporary password, or send an invite link, chosen in the dialog. The new user's id is stored in `team_members.auth_user_id`.
- **A request gate on every authenticated call.** FastAPI verifies the JWT, then loads the `team_members` row by `auth_user_id`. No row, sign-in off, or deactivated → **403**. A valid Supabase session alone is never enough.
- **Deactivating a member.** The row is flagged, the Auth user is banned through the admin API, and the member's tasks stay attached to their id for history.
- **Bulk entry.** A CSV import of team emails is the same call in a loop (phase P8).

**Seeded admin (local and demo only).**

- `server/supabase/seed.sql` inserts the Auth user `user123@iut-dhaka.edu` with password `123`, plus its `team_members` row:
  - name "TerraLink Admin", `app_role = 'admin'`, `can_sign_in = true`.
- The password is stored as a bcrypt hash (`crypt('123', gen_salt('bf'))`) directly in `auth.users`, with a matching `auth.identities` row. This is the standard Supabase seeding pattern.
- Seeding bypasses Supabase's sign-up password-length check (minimum 6), so the 3-character password works. A password set later through the API must follow the normal rules.
- The seeded manager, coordinators and office staff are created as `team_members` rows with sign-in **off**. The admin turns sign-in on and sets a password for whoever needs to log in, for example the manager and a coordinator for the demo.
- **This account is for local and demo use only.** The seed runs only from `supabase db reset` and when `DEMO_MODE=true`. Before a public deployment, change the password or remove the account, and create the real admin through the Supabase dashboard.

**Local stack with Docker.**

- `supabase start` runs the local Supabase stack in Docker: Postgres + PostGIS, Auth, Storage and Studio.
- `supabase db reset` applies the migrations and `seed.sql`, which creates the admin account.
- `docker compose up` (a new `server/docker-compose.yml`) runs the `api` and `worker` containers. They read `server/.env` (`SUPABASE_URL=http://host.docker.internal:54321` plus the local keys `supabase status` prints).
- The frontend (`npm run dev` with `VITE_API_URL=http://localhost:8000` and the local `VITE_SUPABASE_*` values) then signs in with the seeded admin.

---

## 2. Data model (Supabase migrations in `server/supabase/migrations/`)

**IDs.** Keep the readable IDs the UI shows (RPT-###, TL-###, EXP-###, MTG-###, CMP-###). A per-prefix counter table gives each new ID in the same transaction, which replaces the `withFreeId` race fix.

**Assignees.** Tasks currently refer to their assignee **by name** (`task.assignee === member.name`). The backend uses `assignee_id` foreign keys, and the API returns both id and name.

| Table | Key columns / notes |
|---|---|
| `team_members` | id, auth_user_id (nullable), name, initials, email (unique, lower-cased), job_title (Project Manager, Field Coordinator, Office Operator, …), app_role (`admin` \| `manager` \| `coordinator` \| null), can_sign_in, deactivated_at, added_by, availability, capacity. Sign-in is allowed only when this row permits it (§1a). |
| `account_events` | append-only: member_id, action (added, sign_in_enabled, sign_in_disabled, role_changed, password_reset, invite_sent, deactivated), by, at |
| `sites` | id slug, name, location, osm_ref, area_ha, boundary `geometry(Polygon,4326)`, center, bbox, image_box, base_status, review_note, boundary_source, boundary_verified, is_custom, baseline_photo_id, created_by |
| `site_budgets`, `site_budget_changes` | planned amount, plus a history of edits and of money added when a request is approved (`lakeBudgetAdded`) |
| `site_decisions` | append-only: site_id, status, reason, decided_by, decided_at, comparison_id. The current decision is the latest row (today the app keeps only the latest). |
| `community_reports` | id, site_id (nullable: location-based reports), category, description, location `geography(Point)`, observed_at, status, reporter_name / contact / email (shown only to the manager), submitted_via, tracking_token_hash, is_sample |
| `report_history` | status, by, at, note |
| `media` | id, bucket, path, kind (report, annotated, completion, receipt, baseline, sat_rgb, sat_mask, pdf), mime, bytes, sha256, width, height, exif_lat/lon, uploaded_by, linked record |
| `waste_analyses` | media_id, model, model_version, has_waste, score, detections jsonb (label, confidence, box), coverage, severity, types, summary, recommendation, annotated_media_id |
| `tasks` | id, title, description, site_id, report_id, origin (report, site_review, manual), assignee_id, assigned_by_id, assigned_at, due_date, priority, estimated_cost, status, blocked_reason, cancel_reason, notify_email, notify_calendar, resolution jsonb, last_return jsonb, completed_at |
| `task_activity`, `task_comments`, `task_submissions` (+ media), `task_budget_topups`, `cleanup_checks` | an append-only audit trail of every workflow event |
| `expenses` | id, task_id (nullable), site_id, category, amount `numeric(12,2)` in BDT, date, description, receipt_media_id, receipt_note, approval_status, auto_approved, topup_amount, topup_reason, reviewed_by, reviewed_at, review_note, lake_budget_added, created_by |
| `meetings`, `meeting_attendees`, `meeting_guests` | type, date, start, duration, site_id, task_id, meet_url, calendar_url, status |
| `notification_logs` | channel (email, calendar, meet, discord), status (sent, failed), reason, related task / meeting / report, recipients, subject. This is the "communication history". |
| `user_inbox_state` | member_id, last_opened_at. Drives the unread number on the notification bell. |
| `satellite_scenes`, `satellite_observations` | one row per site + scene: all fields of the `observe()` result, plus `dw_water_area_m2` (null until phase 5b) and rgb/mask media ids |
| `comparisons` | id CMP-###, site_id, earlier_obs, later_obs, delta_m2, percent, uncertainty_m2, verdict, reliable, season_gap_days, warnings, saved_by, saved_at |
| `satellite_waste_detections` | placeholder for the other session's model: site_id, observation/scene id, geometry, score, class, model_version, status (new, reviewed, dismissed) |
| `saved_reports` | the brief's "save a report with images, tasks, costs and sources": params, snapshot jsonb, pdf media_id, created_by, sent_to |
| `assistant_sources` | official guide PDFs: title, publisher, url, media_id, anthropic_file_id |
| `assistant_conversations`, `assistant_messages` | the conversation, with citations jsonb |
| `jobs` | type, payload, status, attempts, run_after, result, error |

**Derived state** (task budget and actual cost, report `resolved`, site status precedence of decision > measurement > open reports > base) lives in SQL views `v_tasks`, `v_reports`, `v_sites`. That way the API, the Discord bot, reports and the assistant all compute exactly what `domain/siteState.js` computes today.

**Seed:** `server/supabase/seed.sql`, generated from `app/src/data/*`:

- the admin account `user123@iut-dhaka.edu` / `123` (§1a);
- 5 sites with OSM rings, 15 tasks, 7 team members (sign-in off until the admin turns it on), budgets, expenses, meetings and 3 sample reports;
- `relativeToToday` dates kept relative to the seed day;
- run by `RESET_DEMO`.

---

## 3. API surface (`/api/v1`). Each item maps to an existing `AppProvider.jsx` function

| Group | Endpoints | Permission (from `access.js`) |
|---|---|---|
| Auth / me | `GET /me` (profile, role, permissions list for the frontend's `can()`). There is **no register endpoint**; sign-in itself goes to Supabase Auth, and every API call then passes the team-row gate (§1a). | signed in + on the team |
| Accounts | `GET /admin/accounts`, `POST /admin/accounts` (email, name, role; temporary password or invite link), `PATCH /admin/accounts/{id}` (role, sign-in on/off, deactivate), `POST /admin/accounts/{id}/password` (set or reset), `POST /admin/accounts/{id}/invite` (resend) | `accounts.manage` (admin) |
| Snapshot (migration bridge) | `GET /workspace`: role-scoped records in the exact shape `parseWorkspace` expects. This is the `scope` logic from AppProvider, run on the server. Returns a `rev` / ETag for cheap polling. | signed in |
| Public | `GET /public/sites` (outline, public status group), `GET /public/reports` (reporter data removed), `GET /public/reports/{id}`, `POST /public/reports/photos` (upload + waste scan, returns the analysis), `POST /public/reports` (rejected unless at least one stored photo has `has_waste`), `GET /public/reports/mine?tokens=` | none; rate limit and Turnstile |
| Sites | `GET /sites`, `GET /sites/{id}`, `POST /sites` (drawn outline, validated with shapely), `POST /sites/{id}/decisions`, `PUT /sites/{id}/budget` | `sites.view`, `sites.add`, `sites.decide`, `budget.edit` |
| Community review | `GET /reports`, `POST /reports/{id}/review` (under_review, verified, rejected, plus a note), `POST /reports/{id}/tasks` | `community.view`, `community.review`, `tasks.create` |
| Tasks | `GET /tasks` (a coordinator sees own only), `POST /tasks`, `PATCH /tasks/{id}/plan`, `POST /tasks/{id}/status`, `POST /tasks/{id}/submissions`, `POST /tasks/{id}/review`, `POST /tasks/{id}/comments`, `POST /tasks/{id}/budget`, `POST /tasks/{id}/reminder`, `POST /tasks/{id}/cleanup-check` | rules from `setTaskStatus`, `submitCompletion`, `reviewCompletion` (no self-review; coordinator acts on own tasks only) |
| Expenses / budget | `GET /expenses`, `POST /expenses` (auto-approve within the task budget, otherwise a top-up request), `POST /expenses/{id}/review` (raises the lake budget when needed), `GET /budget/summary` | `expenses.add`, `expenses.approve`, `budget.view` |
| Team | `GET /team`, `PATCH /team/{id}` (availability and max open tasks only; adding people and sign-in go through Accounts) | `team.view`, `team.manage` (admin, manager) |
| Meetings | `GET /meetings`, `POST /meetings` (stores the Meet link the browser created; see §5) | `schedule.manage` |
| Media | `POST /media/upload-url` (signed upload), `GET /media/{id}` (signed download, access-checked) | depends on the linked record |
| Satellite | `POST /satellite/observations` (enqueue a job, or return the cached row), `GET /satellite/jobs/{id}`, `POST /satellite/comparisons` (save), `GET /sites/{id}/comparisons`, `GET /sites/{id}/satellite-waste` | `measurement.run`, `measurement.save` |
| Reports | `POST /reports/progress` (snapshot data), `POST /saved-reports`, `POST /saved-reports/{id}/send` | `reports.view`, `reports.share` |
| Notifications | `GET /inbox` (grouped like `notificationGroups.js`), `POST /inbox/opened`, `GET /communications?task=&meeting=` | signed in, scoped |
| Assistant | `POST /assistant/ask` (streamed answer with citations), `GET /assistant/conversations/{id}` | `assistant.use` |
| Admin | `POST /admin/reset-demo` (only when `DEMO_MODE=true`) | `workspace.reset` |

**Side effects run on the server, after the transaction commits** (a job, or post-commit tasks):

- assignment email with an iCal invite;
- completion notice;
- budget-overrun email, the first time spending crosses the plan;
- reminder;
- report email with the PDF attached;
- Discord update.

The browser no longer sends these. Today they come from whichever browser makes the change, and the overrun check runs on stale local totals.

---

## 4. ML and data services

### 4a. Phone-photo waste detection (phase 3, mostly unblocked)

1. Publish the RF-DETR Nano `model.onnx` and its threshold from `results.json` (val-chosen) to a versioned location: a Supabase `models` bucket or a Hugging Face model repo. **Blocker B1:** the weights exist only in the Kaggle output of `terralink-waste-detection`, and RF-DETR stopped at its 1.9 h budget, so run `./push.sh full --resume` first if more training is wanted.
2. `ml/waste_detector.py`:
   - loads the model once at startup;
   - preprocessing and decoding of the outputs match the export (input 384, per the pipeline's `benchmark_onnx(..., 384)` call);
   - maps the 5 classes to the UI's `types`, with `natural` never counting as waste;
   - computes coverage, `severityFor` and the recommendation;
   - draws the annotated JPEG with Pillow.
   - Output shape = the current `detectWaste()` result (`model, analysedAt, hasWaste, confidence, detections[{label, confidence, box{x,y,w,h}}], coverage, severity, types, summary, recommendation`), so `WasteAnalysis.jsx`, `wastePdf.js`, the hotspots and the Copilot keep working.
3. Run it in a threadpool (about 182 ms on CPU). Strip EXIF from the public copy and keep the GPS server-side.
4. After-photo cleanup check: run the same detector on before and after photos on the server, and keep `decideCleanup` thresholds (0.55 / 0.30) as configuration.
   - CLIP's 44% false-alarm rate on clean scenes makes it the weaker judge (`results/report.md`).
   - Keep the browser CLIP check as an offline fallback only.

### 4b. Satellite water change (phase 5)

- **5a. Python port of `sentinel.js` + `observation.js`:**
  - pystac-client against Earth Search;
  - rasterio windowed COG reads of B03, B08, SCL and visual;
  - pyproj for UTM;
  - the same NDWI > 0 rule, 10 m buffer, SCL validity, reflectance-offset detection, edge-pixel uncertainty and quality thresholds;
  - writes `satellite_observations` and the rgb/mask PNGs to Storage, so every user sees the same images;
  - **parity test:** for 2 sites × 2 dates, the Python areas match the browser numbers within one pixel.
- **Same-season composites** (the brief's "clear areas, same season, different years"): an optional median of clear scenes in a dry-season window (Jan–Mar) per year, flagged `method: ndwi-composite-v1`.
- **Scheduled monitoring:** a monthly job compares each site with the same window last year and sets `needs_review` on a reliable decrease. The rule already exists in `deriveSites`.
- **5b. Dynamic World:**
  - earthengine-api with a service account;
  - mean of the `water` probability (or label == 0) inside the outline, over the same scene/date window;
  - stored as `dw_water_area_m2`;
  - added to the agreement check and the Data quality tab.
  - **Blocker B2:** GEE Cloud project registration (noncommercial) and a service-account key.
- Missing data stays explicit: `quality`, `validPercent`, and the "no scene" suggestion are returned as now.

### 4c. Satellite waste model (phase 6, blocked on the other session)

- Write down an interface contract now, so both sessions build against it:
  - `detect(site_id, observation_id | scene_id, raster window) → [{geometry (GeoJSON), score, class, model_version}]`;
  - batch-callable from the worker;
  - CPU or GPU stated.
- The backend side: `satellite_waste_detections` table, job type `satellite_waste_scan` that runs after each new observation, `GET /sites/{id}/satellite-waste`, and a manager review status.
- The frontend's `SatelliteWasteLayer.jsx` today draws ground-report hotspots. It gets a second layer source.
- **Blocker B3:** the model's input (sensor and resolution: Sentinel-2 10 m or higher-resolution imagery?), its output format, and where the weights live.

### 4d. AI assistant (phase 7)

- `POST /assistant/ask` uses the Anthropic Python SDK (Messages API), `claude-opus-5-5`, adaptive thinking, streaming, and the server-side refusal `fallbacks: "default"` option.
- **Records through tools.** Read-only tools such as `list_tasks`, `get_site_status`, `get_comparison`, `list_reports`, `budget_summary` and `team_workload`:
  - Each tool runs the same role-scoped repository queries as the API, so a coordinator can never reach budget figures.
  - `strict: true` schemas, run in a tool-runner loop.
- **Official guides through document blocks.** There are only a handful of guides, so skip vector RAG:
  - Upload each PDF once to the Files API.
  - Pass them as `document` blocks with `citations: {enabled: true}`.
  - Put them before a `cache_control` breakpoint, so repeat questions read the guides from cache.
  - Answers return page-located citations plus record IDs, which map to the existing source chips.
- **Answers explain saved results only**: saved comparisons, decisions, tasks and costs, never a guess.
  - Bangla and Banglish input works natively. Answer in the user's language, or keep English as now (product choice).
- **Fallback:** if the API key is missing or the call fails, the existing `answerQuestion` rule engine answers. It moves server-side, or stays in the browser.
- **Blocker B4:** which official guides (for example DoE, Bangladesh Water Act 2013 rules, Ramsar handbooks), their licence to redistribute, and an `ANTHROPIC_API_KEY` for the deployed server.

---

## 5. Integrations

| Integration | Plan |
|---|---|
| Email | Port `server/node/src/email/emailService.js` (Nodemailer, iCal invite) to `integrations/email.py` with aiosmtplib. Templates from `store/automation/taskEmails.js` and `emailLayout.js` become Jinja templates. Retire the EmailJS fallback once the backend is live. |
| Google Calendar / Meet | **Keep it in the browser** for now: the manager's own Google OAuth token creates the event, and the backend stores the meeting and the log. A server-side version needs stored refresh tokens and Google verification of the `calendar.events` scope; that comes later. |
| Discord bot | Today it reads `workspace.json` from disk (`discordBot.js:52,185`). Point it at `GET /workspace` with a service token and trigger it from backend events. Keep the Node bot. |
| PDF | Stays client-side (jsPDF). The server stores uploaded PDFs for `saved_reports` and report emails. |

---

## 6. Frontend changes the backend depends on

1. `shared/services/localServer.js` becomes an `apiClient` (base URL `VITE_API_URL`, Supabase JWT header).
2. `useSharedWorkspace`: reads from `GET /workspace`, polled with ETag. Each `AppProvider` method calls its command endpoint instead of `dispatch`, then refetches. The reducer stays only for the local demo fallback.
3. `photoStore.js`: signed uploads to `/media`. IndexedDB stays as a cache only.
4. `features/auth`: real Supabase email/password sign-in. Role comes from `/me`, not `localStorage['terralink.role']`.
   - The role picker and the demo-fill on the sign-in screen go.
   - `RegisterPage` becomes a short notice: "Accounts are created by your TerraLink admin." Its route stays so old links work.
   - A 403 from the team gate shows "Your email is not on the TerraLink team. Ask your admin." and signs the session out.
   - Invite links land on a set-password page.
   - `domain/access.js` gains the `admin` role and `accounts.manage`. Admin's navigation is Team only.
   - The Team page's **Add member** and **Edit** dialogs gain sign-in controls (role, sign-in on/off, set password, resend invite), shown to the admin only.
5. Name-based assignee matching becomes `assignee_id`. This touches TasksPage, TeamPage, FieldMapPage, the assistant engine and `scope`.
6. `ReportForm` + `WasteScanModal` call `POST /public/reports/photos` instead of `detectWaste`.
7. `useComparison` calls `/satellite/observations` jobs. Client-side reading stays behind a flag until parity is shown.
8. `ChatWidget` calls `/assistant/ask`.

---

## 7. Phases, dependencies and blockers

```
P0 decisions/accounts ─┬─► P1 foundation ─► P2 core records API ─► P2b frontend swap ─► P8 hardening + deploy
                       │                 ├─► P3 waste inference (needs B1) ───────────┘
                       │                 ├─► P4 automations + Discord (after P2)
                       │                 ├─► P5a satellite NDWI port ─► P5b Dynamic World (needs B2)
                       │                 │                            └─► P6 satellite waste (needs B3)
                       │                 └─► P7 assistant (after P2; needs B4)
```

| Phase | Contents | Depends on |
|---|---|---|
| **P0** | Supabase project (PostGIS on). Container host account. Pull model weights (B1). Apply for GEE (B2, takes days to weeks, start now). Agree the satellite-waste contract with the other session (B3). Pick the guides and get an API key (B4). | none |
| **P1 Foundation** | `core/config.py` (settings for `.env.example` + `SUPABASE_*`, `ANTHROPIC_API_KEY`, `GEE_*`, `MODEL_URI`). JWT verification against Supabase JWKS, plus the team-row gate (§1a). Error handlers. `core/permissions.py` ported from `access.js`, with the admin role. Migrations for all tables + views + ID counters. `supabase/config.toml` with sign-ups off. Seed script with the admin account. Accounts endpoints. `server/docker-compose.yml` (api + worker). pytest + httpx test harness. Dockerfile. CI (lint + tests). | Docker locally; P0 Supabase only for the hosted deploy |
| **P2 Core API** | Sites, decisions, public and staff reports, tasks workflow, expenses/budget, team, meetings, inbox, notification logs, `/workspace` snapshot. Port the rules from AppProvider one service at a time, each with tests that copy the JS edge cases (self-review blocked, top-up minimum, lake budget raised on approval, reasons ≥5 chars, closed-task expenses refused). | P1 |
| **P2b Frontend swap** | §6 items 1–5, behind `VITE_API_URL` (unset = today's local mode). | P2 |
| **P3 Waste inference** | §4a. | P1 storage; B1 |
| **P4 Automations** | Server-side emails, budget-overrun detection, reminders, Discord rewire. | P2 |
| **P5a Satellite** | §4b port, jobs, storage of images, monthly monitoring. | P1 |
| **P5b Dynamic World** | §4b. | P5a; B2 |
| **P6 Satellite waste** | §4c. | P5a; B3 |
| **P7 Assistant** | §4d. | P2; B4 |
| **P8 Hardening** | Rate limits + Cloudflare Turnstile on public endpoints. Upload validation (magic bytes, 10 MB, 3 photos). PII redaction tests. Structured logging. Backups. Deploy, and update the README "Real services" table and `server/README.md`. | all |

**Critical path:** P1 → P2 → P2b. P3, P5a and P7 can go in parallel once P1 is done.

### Blocker register

| # | Blocker | Blocks | Who unblocks |
|---|---|---|---|
| B1 | RF-DETR ONNX weights + threshold live only in the Kaggle output; training was cut short | P3 | ML owner: download (optionally resume the run), publish versioned |
| B2 | Google Earth Engine noncommercial project + service account | P5b | Team lead applies; approval lead time |
| B3 | Satellite waste model I/O contract, sensor/resolution, weights location | P6 | Other session |
| B4 | Official guide list + redistribution rights; Anthropic API key for the server | P7 | Product owner |
| B5 | Supabase project + container host account (billing) | P1+ | Team lead |
| B6 | Real staff emails to add, and a real admin account with a strong password in place of the seeded `user123@iut-dhaka.edu` / `123` | Public go-live | Product owner; the admin then adds the staff |

---

## 8. Verification

- **Unit tests** (pytest) for every ported rule, mirroring the JS behaviour in `AppProvider.jsx` and `domain/*.js`.
- **Parity tests:**
  - `v_tasks`, `v_reports`, `v_sites` on seed data equal `deriveWorkspace()` output; a Node script dumps the JS result to JSON for comparison.
  - NDWI port vs browser numbers for fixed scenes.
  - Detector output shape vs `detectWaste()`.
- **API tests** with httpx against a local Supabase (`supabase start`): one test per permission row in `access.js`, for admin, manager, coordinator and anonymous. A coordinator must get 403 or filtered results.
- **Sign-in tests:**
  - After `supabase db reset` and `docker compose up`, `user123@iut-dhaka.edu` / `123` signs in, and `/me` returns role `admin`.
  - A sign-up through the Supabase client is refused.
  - A valid Supabase user whose email is not on the team gets 403 from every endpoint.
  - A member with sign-in off, or deactivated, gets 403.
  - Only the admin can call `/admin/accounts`.
  - The last admin cannot be deactivated or demoted.
  - Admin adds the manager and a coordinator, sets their passwords, and both can then sign in.
- **End-to-end:** run the 10-step demo in `app/docs/DEMO_SCRIPT.md` against the deployed backend in two browsers (manager and coordinator) and confirm they see the same data without the Node server. Then confirm:
  - a non-waste photo cannot be submitted;
  - assignment email and iCal invite arrive;
  - a saved comparison shows in the other browser with its images.
- **Assistant:** the questions in `app/docs/copilot-test-questions.txt` as a small eval. A coordinator asking for budget figures must be declined. Every answer that uses a guide has a page citation.
