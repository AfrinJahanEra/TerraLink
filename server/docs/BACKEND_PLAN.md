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
- runs the trained satellite waste model (SegFormer-B0) on each new satellite observation;
- hosts an AI assistant that answers from the TerraLink database only, within what each role may see.

The frontend changes as little as possible.

**The behaviour to reproduce** is written down step by step in [`docs/userflow.md`](../../docs/userflow.md): who does what, when, and what each step waits for. §2a turns that flow into rules the server enforces, and §8 uses its example week as the end-to-end test.

## Decisions already made

| Topic | Decision |
|---|---|
| Hosting | **Everything but the frontend runs in Docker on one machine of ours; nothing on a cloud host.** `docker compose` runs FastAPI and the worker; the local Supabase stack (`supabase start`) provides Postgres with PostGIS, Auth and Storage; the models are read from `server/models`. **For now the demonstration runs completely locally, frontend included** (Vite dev server, API and Supabase all on localhost, nothing public). When the app goes public later, only the React frontend moves to Vercel, and the API then needs a public HTTPS address that points at this machine: §1b. The hosted Supabase project that was created in the dashboard is not used. |
| Phone waste model | **RF-DETR Nano**, Apache-2.0 licensed, served with onnxruntime. Wrap it behind a `WasteDetector` interface so YOLO26n stays a drop-in alternative. |
| Satellite waste model | **SegFormer-B0**, trained on MARIDA + MADOS (11 Sentinel-2 bands, 5 classes), served with onnxruntime behind a `SatelliteWasteSegmenter` interface so U-Net (ResNet-34) stays a drop-in alternative. Its findings are leads for the manager to confirm or dismiss, never automatic status changes. See §4c. |
| Water measurement | Port the existing NDWI + SCL pipeline to Python now. Add Dynamic World through Google Earth Engine as a third water estimate once GEE access is approved. |
| Office operator | **No new role.** The manager and coordinator keep their roles. The manager enters reports for residents who have no smartphone, through a staff endpoint (§2a, §3). Those reports are marked `submitted_via = 'staff'` with `entered_by`. They may have no photo, so they are flagged for a field check before they can be verified. |
| Staff access | **Invite-only.** Nobody can register. Only an email the admin has added to the team, with sign-in turned on, can log in. A new **admin** role manages who can sign in. A seeded admin account (`user123@iut-dhaka.edu`, password `123`) works as soon as the local Docker stack is up. See §1a. Residents still need no account. |
| Assistant | **Gemini, on a free API key, as text-to-SQL.** Each question becomes one read-only SQL query over our own database; the server runs it and lays out the answer. The database decides what each role can see, never the model, and no database rows are sent to Google (§4d). Questions about what a law or guide says go to a second, separate path over public PDFs the admin adds ([DOCUMENT_SEARCH.md](DOCUMENT_SEARCH.md)); no database row reaches it. Keep the current rule-based engine as the offline fallback for managers and coordinators. |

---

## 1. Architecture

```
Vercel (React SPA) ──HTTPS + Supabase JWT──► tunnel (§1b) ──► FastAPI (Docker, on our machine)
                                              ├── api/v1/routes/*      validate input, check permission, call a service
                                              ├── services/*           business rules (ported from AppProvider.jsx and domain/)
                                              ├── repositories/*       SQL through asyncpg / Supabase
                                              ├── integrations/*       SMTP, Discord, GEE, STAC, Gemini, Storage
                                              ├── ml/                  WasteDetector (RF-DETR, ONNX), SatelliteWasteSegmenter (SegFormer-B0, ONNX)
                                              └── worker.py            job runner (satellite runs, scheduled monitoring, emails)
Supabase, local Docker stack: Postgres + PostGIS │ Auth (staff accounts) │ Storage buckets (photos, rasters, PDFs)
```

**FastAPI is the only writer.** The browser uses Supabase JS only to sign in, and to upload through signed URLs that FastAPI issues. RLS stays on as defence in depth.

**Background jobs:**

- A `jobs` table with `FOR UPDATE SKIP LOCKED` polling runs in `python -m app.worker`, in the same image.
- No Redis or Celery yet.
- Scheduled monitoring runs as a cron entry that inserts a job: the host's cron, or Supabase `pg_cron`.

**Recommended packages** (pin exact versions; both models need only onnxruntime, not PyTorch or transformers): fastapi, uvicorn, pydantic-settings, asyncpg, sqlalchemy[asyncio] or plain asyncpg, supabase, python-multipart, pyjwt[crypto], onnxruntime, pillow, numpy, pystac-client, rasterio, pyproj, shapely, earthengine-api (phase 5b), google-genai, sqlglot (phase 7), aiosmtplib, pytest, httpx.

**Rules to port once to Python** (each file is pure, with no browser code):

| JS source | Python target | What it holds |
|---|---|---|
| `app/src/domain/access.js` | `core/permissions.py` | `PERMISSIONS`, the single permission table, plus the new `admin` role (§1a), `community.enter` (§2a) and `satellite_waste.review` (§4c) |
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
| Add a team member, or edit their details (§2b) | Yes | Yes | No |
| Turn sign-in on or off, set the sign-in role, deactivate | Yes | No | No |
| Set or reset a member's password, resend an invite | Yes | No | No |
| Edit availability and max open tasks (workload) | Yes | Yes | No |
| Programme work (reports, sites, tasks, budget) | No | Yes | Own tasks |
| Ask the assistant (§4d) | Members and accounts | Programme, and their field coordinators | Assigned work |

- New permission `accounts.manage`, granted to admin only.
- `team.view` and `team.manage` (adding members and editing their details, §2b) go to admin and manager. A member the manager adds starts with sign-in **off**; the admin turns it on.
- Admin lands on the Team page.
- `assistant.use` goes to all three roles (done). Until phase 7 the admin's Copilot is the browser engine `memberAnswers.js`, which knows members only.
- The system refuses to deactivate or demote the last active admin.
- An admin who also has to run the programme gets a second account with the manager role. This keeps "who approved what" in the audit trail tied to one role per account.

**How it works with Supabase Auth.**

- **Sign-ups off.** Set `[auth] enable_signup = false` in `server/supabase/config.toml`. Nobody can create an Auth user from the browser, and the Supabase ports are never exposed outside the machine (§1b).
- **Giving a member sign-in.** Only the admin adds the person (§2b) and then turns sign-in on for them on the Team page. FastAPI, holding the service-role key, calls the Supabase Auth admin API: create the user with a temporary password, or send an invite link, chosen in the dialog. The new user's id is stored in `team_members.auth_user_id`.
- **A request gate on every authenticated call.** FastAPI verifies the JWT, then loads the `team_members` row by `auth_user_id`. No row, sign-in off, or deactivated → **403**. A valid Supabase session alone is never enough.
- **Deactivating a member.** The row is flagged, the Auth user is banned through the admin API, and the member's tasks stay attached to their id for history. A coordinator with open tasks can't be deactivated, or have sign-in turned off, until the manager reassigns those tasks (§2a). Only the assignee can move a task, so otherwise it would be stuck.
- **Bulk entry.** A CSV import of team emails is the same call in a loop (phase P8).

**Seeded admin (local and demo only).**

- `server/supabase/seed.sql` inserts the Auth user `user123@iut-dhaka.edu` with password `123`, plus its `team_members` row:
  - name "TerraLink Admin", `app_role = 'admin'`, `can_sign_in = true`.
- The password is stored as a bcrypt hash (`crypt('123', gen_salt('bf'))`) directly in `auth.users`, with a matching `auth.identities` row. This is the standard Supabase seeding pattern.
- Seeding bypasses Supabase's sign-up password-length check (minimum 6), so the 3-character password works. A password set later through the API must follow the normal rules.
- The seeded manager, coordinators and office staff are created as `team_members` rows with sign-in **off**. The admin turns sign-in on and sets a password for whoever needs to log in, for example the manager and a coordinator for the demo.
- **This account is for local and demo use only.** The seed runs only from `supabase db reset` and when `DEMO_MODE=true`. Before real staff use, change the password or remove the account, and create the real admin in the local Supabase Studio.

**Local stack with Docker.**

- `supabase start` runs the local Supabase stack in Docker: Postgres + PostGIS, Auth, Storage and Studio.
- `supabase db reset` applies the migrations and `seed.sql`, which creates the admin account.
- `docker compose up` (a new `server/docker-compose.yml`) runs the `api` and `worker` containers. They read `server/.env` (`SUPABASE_URL=http://host.docker.internal:54321` plus the local keys `supabase status` prints).
- The frontend (`npm run dev` with `VITE_API_URL=http://localhost:8000` and the local `VITE_SUPABASE_*` values) then signs in with the seeded admin.

---

### 1b. Where it runs

- **Now: a fully local demonstration.** The frontend (`npm run dev`, http://localhost:5173), the API (http://localhost:8000) and the Supabase stack all run on one machine, and nothing is reachable from outside it. Settings: `VITE_API_URL=http://localhost:8000` and `CORS_ORIGINS=http://localhost:5173`. No Vercel, tunnel or Cloudflare/Tailscale account is needed yet, and the exposure rules below do not apply until the app goes public.

**When it goes public (later):**

- **One machine runs everything except the frontend:** a laptop or desktop of ours that is on whenever people use the app. `docker compose` runs the API and the worker. `supabase start` runs the database, Auth and Storage. The models are files in `server/models`, loaded by the API at start-up. There is no cloud host and no hosted Supabase project.
- **Vercel serves only the built React app.** The app's code runs in each person's browser (the manager's laptop, a coordinator's phone, a resident's phone), so the browser calls the API directly. `localhost` means "this machine" to a browser, so a coordinator's phone can't reach it. The API needs a **public HTTPS address that forwards to our machine**, set as `VITE_API_URL` in Vercel, and its Vercel address goes in `CORS_ORIGINS`.

| Way to get that address | Good | Watch out |
|---|---|---|
| Cloudflare Tunnel | Free, stable hostname, no open ports on the router | Needs a domain on Cloudflare for a permanent name |
| Tailscale Funnel | Free, stable `https://<machine>.<tailnet>.ts.net`, no domain | Public traffic limits apply; check them before the launch |
| ngrok with a reserved domain | Quick to set up | The free tier has one static domain and request limits |
| A "quick" tunnel (random address each start) | Fine for a demo | The address changes on every restart, so Vercel's `VITE_API_URL` goes stale |

Pick one when going public; the API doesn't care which. Rules that follow from this setup:

- **Expose only the API port** (FastAPI) through the tunnel. Never forward Supabase's ports (54321 API, 54322 Postgres, 54323 Studio): Studio can read and change every table.
- **The machine must be awake and online** for anyone to use the app. Use `restart: unless-stopped` in `docker-compose.yml`, start Docker at login, and stop the laptop sleeping. The userflow's residents reporting at night need it up too.
- **All data sits on this machine's disk.** Phase 8 adds a nightly backup (`pg_dump` plus a copy of the Storage volume) to somewhere else. A lost laptop must not mean lost reports.
- **Public endpoints matter more** because the machine is reachable from the internet: rate limits and Turnstile (phase 8), upload checks, and no seeded demo admin with `DEMO_MODE=true` once real staff use it.
- Satellite reads and model scoring run on the same machine and share its CPU with the API. At 28–182 ms a photo or tile, that is fine for a handful of lakes.

## 2. Data model (Supabase migrations in `server/supabase/migrations/`)

**IDs.** Keep the readable IDs the UI shows (RPT-###, TL-###, EXP-###, MTG-###, CMP-###). A per-prefix counter table gives each new ID in the same transaction, which replaces the `withFreeId` race fix.

**Assignees.** Tasks currently refer to their assignee **by name** (`task.assignee === member.name`). The backend uses `assignee_id` foreign keys, and the API returns both id and name.

| Table | Key columns / notes |
|---|---|
| `team_members` | id, auth_user_id (nullable), name, initials, email (unique, lower-cased), job_title (Project Manager, Field Coordinator, Office Operator, …), app_role (`admin` \| `manager` \| `coordinator` \| null), can_sign_in, deactivated_at, added_by, availability, capacity. Sign-in is allowed only when this row permits it (§1a). |
| `account_events` | append-only: member_id, action (added, sign_in_enabled, sign_in_disabled, role_changed, password_reset, invite_sent, deactivated), by, at |
| `sites` | id slug, name (unique, case-insensitive), name_bn, location, type (`lake` \| `pond` \| `canal` \| `river` \| `wetland`), authority, osm_ref, area_ha, boundary `geometry(Polygon,4326)`, center, bbox, image_box, base_status, review_note, boundary_source, boundary_verified, is_custom, baseline_media_id, created_by, created_at |
| `site_budgets`, `site_budget_changes` | planned amount, plus a history of edits and of money added when a request is approved (`lakeBudgetAdded`) |
| `site_decisions` | append-only: site_id, status (`needs_review` \| `confirmed` \| `inconclusive` only, the three the decision panel offers), reason, decided_by, decided_at, comparison_id (the latest saved comparison at the time, so a newer one can supersede it; §2a). The current decision is the latest row (today the app keeps only the latest). |
| `community_reports` | id, site_id (nullable: location-based reports; set by the server from the pin, §2a), category, description, location `geography(Point)`, observed_at (date, Dhaka), status, reporter_name / contact / email (shown only to the manager), submitted_via (`web` \| `staff`), entered_by (staff member, null for `web`), has_photo_evidence, tracking_token_hash, is_sample |
| `report_history` | status, by, at, note |
| `media` | id, bucket, path, kind (report, annotated, completion, receipt, baseline, sat_rgb, sat_mask, pdf), mime, bytes, sha256, width, height, exif_lat/lon, uploaded_by, linked record, attached_at. A resident's photos are uploaded and scanned **before** the report exists, so they start unattached; a daily job deletes unattached public uploads older than 24 h. |
| `waste_analyses` | media_id, model, model_version, has_waste, score, detections jsonb (label, confidence, box), coverage, severity, types, summary, recommendation, annotated_media_id |
| `tasks` | id, title, description, site_id, report_id, origin (report, site_review, satellite_waste, manual), satellite_detection_id (nullable), assignee_id, assigned_by_id, assigned_at, due_date, priority, estimated_cost, status, blocked_reason, cancel_reason, notify_email, notify_calendar, resolution jsonb, last_return jsonb, completed_at |
| `task_activity`, `task_comments`, `task_submissions` (round number, summary, completed_on, follow_up, expenses_status, location, AI pre-check per photo, + 1–3 media; one row per round, never overwritten), `task_budget_topups`, `cleanup_checks` | an append-only audit trail of every workflow event |
| `expenses` | id, task_id (nullable), site_id, category, amount `numeric(12,2)` in BDT, date, description, receipt_media_id, receipt_note, approval_status, auto_approved, topup_amount, topup_reason, reviewed_by, reviewed_at, review_note, lake_budget_added, created_by |
| `meetings`, `meeting_attendees`, `meeting_guests` | id MTG-###, title, agenda, date, start_time (Dhaka), duration_minutes, site_id, task_id, organizer_id, meet_url, calendar_url, google_event_id, status. Attendees are team members (by id); guests are any other email addresses. Each email sent is a `notification_logs` row. |
| `notification_logs` | channel (email, calendar, meet, discord), status (sent, failed), reason, related task / meeting / report, recipients, subject. This is the "communication history". |
| `user_inbox_state` | member_id, last_opened_at. Drives the unread number on the notification bell. |
| `satellite_scenes`, `satellite_observations` | one row per site + scene: all fields of the `observe()` result, plus `dw_water_area_m2` (null until phase 5b), rgb/mask media ids, and `waste_summary` jsonb (share of usable lake pixels per class, model version; null until scanned) |
| `comparisons` | id CMP-###, site_id, earlier_obs, later_obs, delta_m2, percent, uncertainty_m2, verdict, reliable, season_gap_days, warnings, saved_by, saved_at |
| `satellite_waste_detections` | one row per finding (§4c): id, site_id, observation_id, class (`debris` \| `floating_vegetation` \| `oil`), geometry `geometry(Polygon,4326)`, area_m2, pixel_count, mean_prob, max_prob, model_version, status (`new` \| `confirmed` \| `dismissed`), reviewed_by, reviewed_at, review_note, task_id |
| `saved_reports` | the brief's "save a report with images, tasks, costs and sources": params, snapshot jsonb, pdf media_id, created_by, sent_to |
| `team_members.manager_id` | built: the manager a field coordinator reports to, set by the admin on the Team page. Empty means every manager sees them, so one manager needs no setup. Cleared when that manager is deactivated or changes role. |
| `assistant_conversations`, `assistant_messages` | the conversation. Each answer keeps the SQL that ran and its row count (built: `citations` and `assistant_sources` are gone) |
| `jobs` | type, payload, status, attempts, run_after, result, error |

**Derived state** (task budget and actual cost, report `resolved`, site status precedence of decision > measurement > open reports > base) lives in SQL views `v_tasks`, `v_reports`, `v_sites`. That way the API, the Discord bot, reports and the assistant all compute exactly what `domain/siteState.js` computes today. The views also carry what the flow shows people:

- `v_reports.stage`: the resident's five-step tracker from `ReportProgress.jsx`, which is `submitted`, `under_review`, `verified`, `action_taken` (a linked task that is not cancelled) or `resolved`, plus `rejected`.
- `v_sites.public_group`: `stable`, `attention` or `neutral`, the three groups the public map uses (`siteGroup()` in `domain/status.js`).
- `v_tasks.overdue`: past the due date in Dhaka time and not closed.

**Seed:** `server/supabase/seed.sql`, generated from `app/src/data/*`:

- the admin account `user123@iut-dhaka.edu` / `123` (§1a);
- 5 sites with OSM rings, 15 tasks, 7 team members (sign-in off until the admin turns it on), budgets, expenses, meetings and 3 sample reports;
- `relativeToToday` dates kept relative to the seed day;
- run by `RESET_DEMO`.

---

## 2a. Workflow rules the server enforces

These come from the user flow ([`docs/userflow.md`](../../docs/userflow.md)) and from the checks in `AppProvider.jsx`. They live in one module, `services/workflow.py`, as transition tables. Every command endpoint calls it, so a move the flow doesn't allow is refused with **409** and a plain message, whoever sends it. CHECK constraints on the status columns back it up.

**Community report**

| From | To | Who | Guard |
|---|---|---|---|
| (new) | `pending` | Resident, or manager entering for one | Web: at least one stored photo has `has_waste`. Staff entry: photo optional; with none, `has_photo_evidence = false`. Description ≥ 10 characters; `observed_at` not after today in Dhaka. |
| `pending` | `under_review` | Manager | n/a |
| `pending`, `under_review` | `verified` | Manager | A report with `has_photo_evidence = false` needs a completed field-check task first. The manager creates that task from the report while it is `under_review`; it is the one case where a task links to a report that is not yet verified. |
| `pending`, `under_review` | `rejected` | Manager | Reason ≥ 5 characters. |
| `rejected` | `under_review` | Manager | Reopen review. |

- **Verify and assign in one step.** `POST /reports/{id}/review` can carry a task. The task is created first, in the same transaction, so if it fails nothing changes (as `ReportReview.jsx` does today).
- A report can have several tasks. `action_taken` and `resolved` are derived (§2), never stored.
- **The server places the pin.** `site_id` comes from `ST_Covers(sites.boundary, location)`, not from the browser. A pin outside every outline is saved with no site, as a location-based report.
- **The same problem twice.** Before sending, the form looks for open reports of the same kind within 50 m from the last 30 days. The resident either adds their photos and description to one (`POST /public/reports/{id}/join`, recorded in `report_followers`) or says it is different, which saves `possible_duplicate_of` as a hint; the manager may then merge (`POST /reports/{id}/merge`). A merged report's reporter becomes a follower with its description, so staff see every description on the report, numbered, oldest first (the public sees none, as before). A merged report keeps its row, with `merged_into` set, and leaves every list and count.
- **What the public sees.** `GET /public/reports` returns lake, category, date, stage and photos, with "Reporter" in place of any name, and leaves out rejected reports. The reviewer's note is returned only through `GET /public/reports/mine` to the holder of the tracking token.

**Field task**

| From | To | Who | Guard |
|---|---|---|---|
| (new) | `open` | Manager | The assignee is eligible (below). The estimate becomes the task budget. |
| `open`, `blocked` | `in_progress` | The assigned coordinator | n/a |
| `in_progress` | `blocked` | The assigned coordinator | Reason ≥ 5 characters. |
| `in_progress` | `awaiting_verification` | The assigned coordinator | **Photo proof is required**: 1–3 after-photos (JPG, PNG or WebP, ≤ 10 MB), all uploaded and stored before the submission is accepted. None may still show waste in the AI pre-check (§4a cleanup check). Plus a summary of ≥ 10 characters and a completion date up to today (Dhaka). Every resubmission needs its **own new photos**; earlier rounds stay on record. |
| `awaiting_verification` | `in_progress` | Manager | **Reject with a reason** (≥ 5 characters), stored as `last_return` and emailed to the coordinator. The coordinator fixes it and submits new proof. The loop repeats, with no limit on rounds, **until the manager approves**. |
| `awaiting_verification` | `completed` | Manager | Outcome `resolved`, `partial` or `not_resolved`. Refused if the reviewer submitted the latest proof. |
| `open`, `in_progress`, `blocked` | `cancelled` | Manager | Reason ≥ 5 characters. |
| `cancelled` | `open` | Manager | Reopen. |

- **Eligible assignee.** A team member who is a field coordinator, with `app_role = 'coordinator'`, sign-in on, and not deactivated. Only the assignee can start or submit work, so a task given to someone who can't sign in could never move. This also applies to reassignment.
- **No stranded tasks.** Deactivating a coordinator, or turning their sign-in off, is refused while they have open tasks. The response lists those tasks so the manager can reassign them first.
- Comments: the manager on any task, the coordinator on their own.
- No expenses on a completed or cancelled task.

**Expense**

| Case | Result |
|---|---|
| Coordinator, within the task's remaining budget | `approved`, `auto_approved = true`, counted at once. |
| Coordinator, over the remaining budget | Needs a top-up request of at least the shortfall, with a reason. Saved as `pending`, not counted. |
| Manager's own expense | `approved`. |
| Manager approves a pending request | Counted. The task budget rises by the top-up. If the lake budget can't cover it, the lake budget rises by the missing amount (`lake_budget_added`, logged in `site_budget_changes`). |
| Manager rejects a pending request | `rejected`, not counted. |

**Satellite waste finding** (§4c)

| From | To | Who | Guard |
|---|---|---|---|
| (new) | `new` | System | Created by the `satellite_waste_scan` job. |
| `new` | `confirmed` or `dismissed` | Manager | A note is required to dismiss. |
| `new`, `confirmed` | (task created) | Manager | The task gets `origin = 'satellite_waste'`; the finding keeps `task_id`. |

A finding never changes a lake's status or a report by itself.

**Lake status**

- The precedence stays: decision > latest comparison > open reports > starting status.
- **Change from today:** a decision covers the comparison it was made on. When a newer comparison is saved after the decision (for example by the monthly monitoring job) and shows a reliable decrease, the lake goes back to `needs_review` and appears under "Lakes to decide". Without this, an old decision would hide every later finding.
  - The parity test (§8) skips this case. The seed data has no comparisons, so it doesn't arise there.

**Cross-cutting**

- **Time zone.** Date-only fields (`observed_at`, `due_date`, expense date) are Asia/Dhaka calendar dates; timestamps are `timestamptz`. "Not in the future", "due today" and "overdue" use the Dhaka date, as `todayInDhaka()` does in the app.
- **Who gets "the manager's" emails.** Today the app sends them to one fixed member (`member-nusrat`). The backend sends the completion notice to the person who assigned the task, and the overspend warning to every active manager.
- **Overspend warning once.** The check runs inside the transaction that approves the spending, with the lake's budget row locked (`SELECT … FOR UPDATE`). Two approvals at the same moment then send one warning. Lowering a lake's budget below what has been spent also triggers it, as today.
- **Staff-entered reports.** The manager is shown as `entered_by` in the report history. The resident is given the report ID to quote when they call the office.

---

## 2b. Adding team members, sites and meetings (as the frontend does it)

The backend takes the same fields and applies the same checks as the dialogs in the app, so moving to the API changes nothing for the person using them. The browser keeps its checks for quick feedback; the server repeats them and is the one that decides.

**Team member** (`TeamPage.jsx` → `MemberModal.jsx`), by the manager or the admin:

| Field | Rule |
|---|---|
| Name | Required. Initials are worked out by the server (first letters of the first two words), as the dialog does. |
| Job title | One of Project Manager, Field Coordinator, Office Operator, GIS Analyst, Finance Officer. Only a Field Coordinator can be given tasks. |
| Email | Required, valid, unique among active members (stored lower-case). It is the address for task emails and meeting links, and the one the person signs in with. |
| Availability | `available`, `limited` or `leave`. |
| Max open tasks | 1–20, for field coordinators only (default 4). |

- The server gives the id (not `member-${Date.now()}`), records `added_by`, and starts the member with **sign-in off**. Turning it on is the admin's step (§1a); the admin's bell shows "New members without sign-in".
- A field coordinator can be given tasks only once sign-in is on (§2a, eligible assignee). The task dialog says so instead of hiding them.
- Editing works the same way. A name change shows everywhere at once, because tasks point to the member's id, not their name.

**Water body** (`SitesRegisterPage` → `SiteFormModal.jsx` + `OutlineDrawer.jsx`), by the manager (`sites.add`):

1. **In the browser, unchanged:** the manager finds the place (OpenStreetMap search, pasted coordinates or their own location), then clicks around the water edge on the aerial map.
2. **The request** (`POST /sites`): the outline as a list of `[lat, lon]` points, name, Bangla name (optional), location, type, responsible authority, starting status (optional), review note (optional), planned budget (optional), baseline photo (optional, uploaded first through `/media`).
3. **The server checks**, with the dialog's messages:
   - name ≥ 2 characters and not already in the register (case-insensitive);
   - location ≥ 2 characters;
   - at least 3 points, a valid polygon (shapely `make_valid`; a self-crossing outline is refused with "The outline crosses itself; redraw it"), and an area of at least 0.01 ha;
   - planned budget not negative, and kept only if the person also has `budget.edit`;
   - baseline photo: JPG, PNG or WebP, ≤ 10 MB.
4. **The server works out:**
   - the id slug from the name (lower-case, non-letters to `-`, then `-2`, `-3` … if taken), as `addSite` does;
   - area (PostGIS `ST_Area` on geography, which is the figure of record; the browser's estimate is only a preview), centre and bounding box;
   - starting status, if none was chosen: `insufficient_data` under 1 ha (`SATELLITE_MIN_HA`), otherwise `needs_review`. The choices are those of `STARTING_STATUSES`;
   - the default review note for a lake under 1 ha ("needs field evidence instead of a satellite comparison");
   - `boundary_source` "Drawn in TerraLink by <name>", `boundary_verified = false`, `is_custom = true`, `created_by`, `created_at`.
5. **In one transaction:** the site row, its budget row (if a budget was given) and the baseline photo link. The new lake then shows on the register, the public map and the satellite comparison at once.

**Meeting** (`MeetingModal.jsx`), by the manager (`schedule.manage`). The manager picks team members (and may add other email addresses), sets the title, date, start time, length and agenda, then clicks **Send**:

1. **The Meet link is made in the browser** with the manager's own Google sign-in (Google Identity Services, `calendar.events` scope). The browser creates a Calendar event with a Meet link (`conferenceData.createRequest`, `sendUpdates=all`), so Google also puts the meeting in each person's calendar.
2. **The browser posts the result** to `POST /meetings`: the form, the people picked, `meet_url`, `calendar_url` and `google_event_id`.
3. **The server checks** that there is at least one person, a title, a date and time not in the past (Dhaka), and a length of 15, 30, 45, 60, 90 or 120 minutes (the dialog's choices). It stores the meeting (MTG-###), the team members as attendees and any other addresses as guests.
4. **The server sends the link:** a TerraLink email with the Meet link, time, agenda and any linked task or lake to **every person picked**, after the save commits. Each email is logged, sent or failed, in the communication history; a failure is shown to the manager and can be resent with `POST /meetings/{id}/resend`.
5. Picked team members see the meeting in the app (a coordinator under their task's "Next meeting").

If Google refuses, nothing is saved and the manager sees why. If Google worked but the save fails, the browser retries the save with the same `google_event_id`, so there is never a second Meet link.

---

## 3. API surface (`/api/v1`). Each item maps to an existing `AppProvider.jsx` function

| Group | Endpoints | Permission (from `access.js`) |
|---|---|---|
| Auth / me | `GET /me` (profile, role, permissions list for the frontend's `can()`). There is **no register endpoint**; sign-in itself goes to Supabase Auth, and every API call then passes the team-row gate (§1a). | signed in + on the team |
| Accounts | `GET /admin/accounts`, `POST /admin/accounts` (email, name, role; temporary password or invite link), `PATCH /admin/accounts/{id}` (role, sign-in on/off, deactivate; **409** with the list of open tasks if the person still has any, §2a), `POST /admin/accounts/{id}/password` (set or reset), `POST /admin/accounts/{id}/invite` (resend) | `accounts.manage` (admin) |
| Snapshot (migration bridge) | `GET /workspace`: role-scoped records in the exact shape `parseWorkspace` expects. This is the `scope` logic from AppProvider, run on the server. Returns a `rev` / ETag for cheap polling. | signed in |
| Public | `GET /public/sites` (outline, public status group), `GET /public/reports` (reporter data removed), `GET /public/reports/{id}`, `POST /public/reports/photos` (upload + waste scan, returns the analysis; the photo stays unattached until submit), `POST /public/reports` (rejected unless at least one stored photo has `has_waste`; returns the ID and a tracking token), `GET /public/reports/mine?tokens=` (stage and the reviewer's latest note, for the token holder only), `POST /public/reports/{id}/join` (the same problem was already reported: the resident's waste photos join that open report if their pin is within 100 m, and they follow it with a tracking token of their own) | none; rate limit and Turnstile |
| Sites | `GET /sites`, `GET /sites/{id}`, `POST /sites` (drawn outline and the dialog's fields; checks and derived values in §2b), `POST /sites/{id}/decisions`, `PUT /sites/{id}/budget` | `sites.view`, `sites.add`, `sites.decide`, `budget.edit` |
| Community review | `GET /reports` (pending and under review first), `POST /reports` (staff entry for a resident without a smartphone: `submitted_via = 'staff'`, photo optional), `POST /reports/{id}/review` (under_review, verified, rejected or reopen, plus a note; may carry a task to create in the same transaction), `POST /reports/{id}/tasks`, `POST /reports/{id}/merge` (fold a duplicate into the open report it repeats: its photos, followers and tracking link move there, and it is closed as `rejected` with `merged_into` set; refused while it has a task) | `community.view`, `community.enter` (new, manager), `community.review`, `tasks.create` |
| Tasks | `GET /tasks` (a coordinator sees own only), `POST /tasks` (assignee must be eligible, §2a), `PATCH /tasks/{id}/plan`, `POST /tasks/{id}/status`, `POST /tasks/{id}/submissions`, `POST /tasks/{id}/review`, `POST /tasks/{id}/comments`, `POST /tasks/{id}/budget`, `POST /tasks/{id}/reminder`, `POST /tasks/{id}/cleanup-check` | rules from `setTaskStatus`, `submitCompletion`, `reviewCompletion` (no self-review; coordinator acts on own tasks only) |
| Expenses / budget | `GET /expenses`, `POST /expenses` (auto-approve within the task budget, otherwise a top-up request), `POST /expenses/{id}/review` (raises the lake budget when needed), `GET /budget/summary` | `expenses.add`, `expenses.approve`, `budget.view` |
| Team | `GET /team`, `POST /team` (add a member, sign-in off; §2b), `PATCH /team/{id}` (name, job title, email, availability, max open tasks). Sign-in itself goes through Accounts. | `team.view`, `team.manage` (admin, manager) |
| Meetings | `GET /meetings` (a coordinator sees the ones they are in), `POST /meetings` (stores the meeting with the Meet link the browser created, then **emails the link to everyone picked**; §2b), `POST /meetings/{id}/resend` (failed emails only) | `schedule.manage` |
| Media | `POST /media/upload-url` (signed upload), `GET /media/{id}` (signed download, access-checked) | depends on the linked record. A coordinator may also fetch the photos of the report used as a task's "before" picture (`beforeReportFor`), even when the task isn't linked to it. |
| Satellite | `POST /satellite/observations` (enqueue a job, or return the cached row), `GET /satellite/jobs/{id}`, `POST /satellite/comparisons` (save), `GET /sites/{id}/comparisons`, `GET /sites/{id}/satellite-waste` (findings and the latest summary; oil hidden unless asked for), `POST /satellite-waste/{id}/review` (confirm or dismiss, with a note), a task from a finding through `POST /tasks` with `satellite_detection_id` | `measurement.run`, `measurement.save`, `satellite_waste.review` (new, manager), `tasks.create` |
| Reports | `POST /reports/progress` (snapshot data), `POST /saved-reports`, `POST /saved-reports/{id}/send` | `reports.view`, `reports.share` |
| Notifications | `GET /inbox` (grouped like `notificationGroups.js`, plus a coordinator group "Money requests decided" and a manager group "Satellite findings to check"), `POST /inbox/opened`, `GET /communications?task=&meeting=` | signed in, scoped |
| Assistant | `POST /assistant/ask` (answer title, text, table, source record IDs), `GET /assistant/conversations/{id}` | `assistant.use` |
| Admin | `POST /admin/reset-demo` (only when `DEMO_MODE=true`) | `workspace.reset` |

**Side effects run on the server, after the transaction commits** (a job, or post-commit tasks):

- assignment email with an iCal invite and directions, on create **and on reassignment** (to the new coordinator);
- completion notice, to the person who assigned the task;
- **new:** "sent back for more work" email to the coordinator, with the manager's note (today only the bell shows it, and a coordinator in the field may not open the app);
- **new:** money request approved or rejected, to the coordinator who asked (bell, plus email);
- budget-overrun email to every active manager, the first time spending crosses the plan (§2a);
- meeting link, to every person picked for a meeting (§2b);
- reminder, sent by the manager; an optional daily job for tasks due tomorrow or overdue, off by default;
- report email with the PDF attached;
- Discord update.

The browser no longer sends these. Today they come from whichever browser makes the change, and the overrun check runs on stale local totals.

---

## 4. ML and data services

### 4a. Phone-photo waste detection (phase 3, mostly unblocked)

1. Publish the RF-DETR Nano `model.onnx` with its image-level threshold (**0.214**, chosen on the validation split) to the versioned store described in §4c (`ml/models.json`, `ml/publish_models.py`). Until that upload runs, the weights exist on one machine only (**blocker B1**). RF-DETR stopped at its 1.9 h budget; run `./push.sh full --resume` first if more training is wanted.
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
  - rasterio windowed COG reads of B03, B08, SCL and visual; for the waste scan (§4c), the same reader also fetches the 11 bands the model needs, once per scene;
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
  - **Blocker B2:** the noncommercial Earth Engine registration is done. Still needed: the Cloud project ID and a service-account key file (the account must be registered for Earth Engine). The key is mounted into the API container, never committed.
- Missing data stays explicit: `quality`, `validPercent`, and the "no scene" suggestion are returned as now.

### 4c. Satellite waste model (phase 6): SegFormer-B0

The model is trained. The pipeline is `ml/satellite-waste/terralink_satellite_pipeline.py` (results in `ml/satellite-waste/results/report_part_a.md` and `report_part_b.md`, on the `ml/waste-detection` branch).

**Why SegFormer-B0.** Of the twelve Sentinel-2 models compared on the MARIDA + MADOS test sets, it has:

- the best macro F1 over all five classes: **0.893**;
- debris F1 **0.712** (precision 0.603, recall 0.868, AP 0.706);
- almost no open water flagged as debris (0.03%);
- the smallest size (3.7 M parameters, 15 MB) and the fastest CPU speed (**28 ms** per 224 px tile with ONNX Runtime, 4 threads).

The random forest beats it on debris in the MARIDA test set alone (F1 0.794 vs 0.768), but not overall (0.670). It is also 246 MB, takes 188 ms per tile, and is weak on oil (F1 0.428). U-Net (ResNet-34) is the fallback with the same input and output: macro F1 0.863, 57 ms per tile. Its weights are downloaded and published alongside SegFormer's.

**Model contract** (from the pipeline's `build_network` and its ONNX export):

| | |
|---|---|
| File | `segformer_b0.onnx` (opset 17), 15 MB. The PyTorch state dict `segformer_b0.pt` is kept beside it. |
| Input | `x`: float32, fixed shape **1 × 11 × 224 × 224**. There are no dynamic axes, so tiles are scored one at a time. |
| Bands, in order | B1 B2 B3 B4 B5 B6 B7 B8 B8A B11 B12. Earth Search assets: `coastal, blue, green, red, rededge1, rededge2, rededge3, nir, nir08, swir16, swir22`. All resampled to 10 m (bilinear). |
| Pixel values | Raw L2A reflectance: `DN × 1e-4 + offset`, where the offset is −0.1 only when the scene is not already harmonised (the same `detectOffset` rule as `sentinel.js`). No-data becomes 0; values are clipped to −0.1…1.5. **Normalisation (mean/std) is built into the model**, so the backend must not normalise again. |
| Output | `logits`: 1 × 5 × 224 × 224. Softmax over the classes `debris, floating_vegetation, oil, water, other`, in that order. |
| Tiling | As in training: overlapping 224 px windows (32 px overlap), with probabilities averaged where they overlap. |

**How the backend runs it** (`ml/satellite_waste.py`, behind a `SatelliteWasteSegmenter` interface so U-Net can be swapped in):

1. **When:** a `satellite_waste_scan` job runs after each new `satellite_observations` row (manual run, comparison or monthly monitoring).
2. **Read the bands:** the §4b reader fetches the 11 bands for the same scene and the lake's bounding box plus a 10 m margin. The scan reuses the observation's scene, offset and SCL, so the water area and the waste scan always describe the same image.
3. **Score** each 224 px tile with onnxruntime. A Dhaka lake covers a handful of tiles, so a scan takes under a second on CPU.
4. **Mask:** keep pixels inside the lake outline, buffered 10 m inward like the NDWI area. Drop cloud, cloud shadow and no-data pixels (SCL 3, 8, 9, 10).
   - **Do not** mask to SCL water (class 6). A lake covered by water hyacinth is classified as vegetation by SCL, and that is exactly what the floating-vegetation class should find.
5. **Turn pixels into findings:** for debris, floating vegetation and oil, group touching pixels (`rasterio.features.shapes`, then shapely). Keep groups of at least `SAT_WASTE_MIN_PIXELS` (default 3 pixels, 300 m²) whose mean probability is at least that class's threshold. Each becomes a `satellite_waste_detections` row.
6. **Summarise:** the share of usable lake pixels in each class is stored on the observation (`waste_summary`), for the Data quality tab and the progress report.

**Class thresholds** (configuration, starting values):

| Class | Shown by default | Starting threshold | Why |
|---|---|---|---|
| `floating_vegetation` | Yes | argmax | The most useful class for Dhaka lakes. It stands in for water hyacinth, which has no open labels. |
| `debris` | Yes | argmax | Debris was under 1% of training pixels. Floating rubbish in a small lake is often smaller than a 10 m pixel, so expect few findings, mostly large mats. |
| `oil` | **No** | mean probability ≥ 0.8 | Trained on sea oil spills. In a lake, dark water is the likely false alarm (Gulshan Lake: 2.9% of its water flagged as oil in the preview). Stored for review, hidden from the map until checked on real lakes. |

**Where findings go in the flow.** A detection never changes a lake's status or a report on its own; it is a lead for the manager.

- New detections show in the manager's bell as "Satellite findings to check" and on `SatelliteWasteLayer.jsx` as a second layer, next to the ground-report hotspots.
- The manager marks each one **confirmed** or **dismissed** (with a note), or creates a task from it. Such a task has `origin = 'satellite_waste'` and the detection id, and then follows the normal task flow (§2a).
- Confirmed and dismissed detections, and resolved community reports at the same place, are the labelled Dhaka examples the model doesn't have yet (below).

**Known limits** (from the pipeline's caveats):

- **Domain gap.** It was trained on sea scenes with ACOLITE-corrected reflectance. TerraLink reads Sen2Cor L2A from Earth Search, and the lakes are small inland waters. The Bangladesh preview is only a visual check; there are no Dhaka labels yet.
- **Size limit.** At 10 m a pixel is 100 m². Lakes under about 1 ha (Gol Talab is 0.6 ha) get "insufficient data", as the water measurement already does.
- **Licence.** The encoder starts from `nvidia/mit-b0`, which NVIDIA releases under its SegFormer licence for non-commercial use. TerraLink is used non-commercially (the team confirmed this), so SegFormer-B0 stays the default. If that ever changes, U-Net (ResNet-34) is the drop-in fallback.
- **First field check.** Before findings are shown to the public, compare the first months of detections with the manager's confirm/dismiss decisions and with ground reports. Publish precision per class in the model card, and re-tune the thresholds.

**Publishing the weights.** The `models/` folders are git-ignored, so the weights are published to a versioned store: a **private Hugging Face model repo** (`<owner>/terralink-models`), one git tag per version.

- `ml/models.json` lists every file with its checksum, contract, metrics and licence. `ml/publish_models.py` checks the checksums, uploads and tags; it never overwrites a version.
- Version `v1` holds SegFormer-B0 (used), U-Net ResNet-34 (fallback) and the RF-DETR Nano phone model. **The upload has not been run yet** (blocker B1).
- The backend picks the satellite model with `SAT_WASTE_MODEL` (`segformer_b0` by default, or `unet_r34`), downloads the pinned tag at start-up with a read-only `HF_TOKEN`, and checks the checksum.

### 4d. AI assistant (phase 7): text-to-SQL with Gemini

**What it does.** A signed-in person asks in English, Bangla or Banglish. The answer comes only from the TerraLink database, limited to what their role may see.

```
question ─► API: who is asking? ─► Gemini: question + that role's table descriptions ─► SQL + answer layout
                                                                                          │
answer ◄── API fills the layout with the rows ◄── Postgres, as terralink_assistant ◄── SQL guard
```

**Gemini and the free key.**

- SDK `google-genai`, structured JSON output. The key comes from Google AI Studio and lives only in `server/.env` (`GEMINI_API_KEY`).
- Model in `GEMINI_MODEL`, default `gemini-3.5-flash-lite` (stable and free of charge when checked on 11 Dec 2026). Not `gemini-3.1-flash-lite`: it shuts down on 7 May 2027.
- On the free tier Google may use what is sent to improve its products, human reviewers may read it, and the [terms](https://ai.google.dev/gemini-api/terms) say not to send personal or confidential information. So:
  - **No database rows are sent to Gemini**, in the first call or any later one.
  - Before the question is sent, team members' and reporters' names, emails and phone numbers are swapped for placeholders (`:person_1`), which the server binds as query parameters.
  - Follow-up questions send the earlier questions and their SQL, never the results.
  - The chat panel says that questions are processed by Google.
- Free limits are per project, so the whole team shares one quota, and Google does not publish the numbers: read them in AI Studio. One model call per question (two if a query has to be repaired), and a per-person rate limit.

**What Gemini returns.**

| Field | Meaning |
|---|---|
| `sql` | one `SELECT` over the `assistant` views, or empty |
| `title`, `answer`, `empty_answer` | wording in the user's language, with placeholders such as `{row_count}` or `{first.name}` |
| `display`, `columns` | `number`, `list` or `table`, and the column labels |
| `refusal` | why it will not answer: outside the data, or outside this role |

The server fills the placeholders, formats BDT amounts and Dhaka dates, and adds record IDs (TL-001, RPT-004) as source chips. The model never writes a figure itself, so it cannot invent one. Because it never reads the rows, it also cannot be steered by text stored in them, such as a resident's report description.

**Who can see what.**

| Data | Admin | Project Manager | Field Coordinator |
|---|---|---|---|
| Members: name, job title, role, sign-in, availability, capacity, email | Everyone | Self and their field coordinators | Self |
| Account history (`account_events`) | Yes | No | No |
| Sites: status, area, open reports | No | All | Sites of their own tasks |
| Budgets and spending per site | No | All | No |
| Tasks, submissions, comments, activity | No | All | Assigned to them |
| Expenses | No | All | On their own tasks |
| Community reports | No | All, with reporter details | Linked to their own tasks, no reporter details |
| Meetings | No | All | Ones they attend |
| Satellite comparisons and findings | No | All | No |

"Their field coordinators" are those whose `manager_id` is that manager, or empty. Site status and budgets cover the whole programme for every manager.

**Enforcement: four layers, and none of them trusts the model.**

1. **A separate database login, `terralink_assistant`.** The migration creates it without a password; `python -m app.db.assistant_login` sets the one in `server/.env` (`ASSISTANT_DB_PASSWORD`). It has no right on any table in `public`, `auth` or `storage`, and no write right anywhere. It is a real login, not `SET ROLE` from the API's connection, so a query has nothing to switch back to.
2. **Only the `assistant` schema is readable.** Views such as `assistant.members`, `assistant.tasks`, `assistant.site_budgets` and `assistant.reports`, with secrets left out (`auth_user_id`, tracking token hashes). Each view reads a `SECURITY DEFINER` function that holds the row filter. Plain views over `v_tasks` and the other derived views do not work: those are `security_invoker`, so Postgres checks the caller's rights and answers "permission denied".
3. **The caller's identity cannot be changed from SQL.** The API writes `(connection pid, member, role, expiry)` into a private table through its own connection; the functions look up `pg_backend_pid()`. The assistant login cannot read or write that table. No row, no data. (A `set_config` variable would not do: a query can overwrite it.)
4. **SQL guard in the API** (`sqlglot`): exactly one `SELECT`; only the views of the caller's role; an allow-list of functions (so no `set_config`, `query_to_xml` or `pg_*`); no system schemas; a `LIMIT` of at most 200. The transaction is read-only, with a 5 s timeout.

Layers 1 to 3 were tried on a throwaway Postgres 15: the filtered view returned only the caller's row, and reading a base table, changing the identity, changing role and `query_to_xml` were all refused.

The prompt describes only the caller's views, so a coordinator's prompt does not mention budgets, and such a question is declined with a reason rather than answered with an empty result.

**When things go wrong.**

- A query the guard or Postgres rejects is sent back once for repair, with the error type only. Postgres error messages can quote stored values, so they stay in the server log.
- No key, quota used up (429) or Gemini unreachable: fall back to the browser's rule engines, `answerQuestion` for managers and coordinators and `answerMemberQuestion` for the admin. Both keep to the table above, except that the manager's does not yet apply `manager_id`.

**Limits to expect.** The model does not see the results, so it lists, counts, totals and compares what SQL can express, but writes no free-form analysis of them. Sending rows back for that would need a paid key and a fresh look at privacy.

---

## 5. Integrations

| Integration | Plan |
|---|---|
| Email | Port `server/node/src/email/emailService.js` (Nodemailer, iCal invite) to `integrations/email.py` with aiosmtplib. Templates from `store/automation/taskEmails.js` and `emailLayout.js` become Jinja templates. Retire the EmailJS fallback once the backend is live. |
| Google Calendar / Meet | **The link is made in the browser** for now: the manager's own Google OAuth token creates the event and its Meet link. **The backend stores the meeting and sends the link** to every person picked (§2b), replacing the EmailJS email the browser sends today. A server-side version needs stored refresh tokens and Google verification of the `calendar.events` scope; that comes later. |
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
8. `ChatWidget` calls `/assistant/ask`, shows the text or table it gets back, and says that questions are processed by Google.
9. From the user flow (§2a):
   - Community reports gains a **New report for a resident** form for the manager (staff entry, photo optional). `access.js` gains `community.enter`.
   - The task assignee pickers list only eligible coordinators.
   - The Team page shows the open-task list when a deactivation is refused.
   - `ReportProgress.jsx` and Explore's *My reports* read `stage` from the server instead of working it out.
   - The coordinator's bell gains "Money requests decided" (`notificationGroups.js`).
10. Satellite waste (§4c): `SatelliteWasteLayer.jsx` gains the findings as a second layer beside the ground-report hotspots, with confirm, dismiss and create-task actions for the manager. The manager's bell gains "Satellite findings to check". The Data quality tab shows the per-class summary.
   - `app/docs/DEMO_SCRIPT.md` is rewritten: it still has residents signing in to report, which the app no longer asks for.

---

## 7. Phases, dependencies and blockers

```
P0 decisions/accounts ─┬─► P1 foundation ─► P2 core records API ─► P2b frontend swap ─► P8 hardening + deploy
                       │                 ├─► P3 waste inference (needs B1) ───────────┘
                       │                 ├─► P4 automations + Discord (after P2)
                       │                 ├─► P5a satellite NDWI port ─► P5b Dynamic World (needs B2)
                       │                 │                            └─► P6 satellite waste (SegFormer-B0 trained; needs B3)
                       │                 └─► P7 assistant (after P2; needs B4)
```

| Phase | Contents | Depends on |
|---|---|---|
| **P0** | Local setup: Docker, the Supabase CLI, model weights in `server/models`, PostGIS migration (all in `server/docs/PHASE_0.md`). Earth Engine registered (B2; project ID and service-account key still to add). Publish the model weights with `ml/publish_models.py` (B1). `mit-b0` licence settled: non-commercial use (B3). (Later, when going public: choose how Vercel reaches the machine, §1b.) Get a Gemini API key from Google AI Studio (B4). | none |
| **P1 Foundation** | `core/config.py` (settings for `.env.example` + `SUPABASE_*`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `ASSISTANT_DB_PASSWORD`, `GEE_*`, `HF_TOKEN`, `MODEL_REPO`, `MODEL_VERSION`, `SAT_WASTE_MODEL`). JWT verification against Supabase JWKS, plus the team-row gate (§1a). Error handlers. `core/permissions.py` ported from `access.js`, with the admin role. Migrations for all tables + views + ID counters. `supabase/config.toml` with sign-ups off. Seed script with the admin account. Accounts endpoints. `server/docker-compose.yml` (api + worker). pytest + httpx test harness. Dockerfile. CI (lint + tests). | Docker and the Supabase CLI on the machine (P0) |
| **P2 Core API** | Sites, decisions, public and staff reports, tasks workflow, expenses/budget, team, meetings, inbox, notification logs, `/workspace` snapshot. `services/workflow.py` with the §2a transition tables, written first so every service uses it. Port the rules from AppProvider one service at a time, each with tests that copy the JS edge cases (self-review blocked, top-up minimum, lake budget raised on approval, reasons ≥5 chars, closed-task expenses refused, eligible assignee, no stranded tasks). The daily job that deletes unattached public photos. | P1 |
| **P2b Frontend swap** | §6 items 1–5 and 9, behind `VITE_API_URL` (unset = today's local mode). | P2 |
| **P3 Waste inference** | §4a. | P1 storage; B1 |
| **P4 Automations** | Server-side emails, including the two new ones (sent back for more work; money request decided). Budget-overrun detection under a row lock. Reminders, and the optional due-date job. Discord rewire. | P2 |
| **P5a Satellite** | §4b port, jobs, storage of images, monthly monitoring. | P1 |
| **P5b Dynamic World** | §4b. | P5a; B2 |
| **P6 Satellite waste** | §4c: `ml/satellite_waste.py` with the model contract, the `satellite_waste_scan` job after each observation, findings and summary, review endpoint, task from a finding, the manager's bell group, the second map layer. | P5a (shares its band reader); B3 |
| **P7 Assistant** | §4d. Already in place: `manager_id` and its Team page control, assistant access for all three roles, the Gemini settings, the `terralink_assistant` login (no rights yet), and the narrowed browser engines. Left to build: the `assistant` views and row filters, the SQL guard, the Gemini adapter, `/assistant/ask`, table answers and the Google notice in the chat panel. The access tests are written before Gemini is connected. | P2; B4 |
| **P8 Hardening** | Rate limits + Cloudflare Turnstile on public endpoints. Upload validation (magic bytes, 10 MB, 3 photos). PII redaction tests. Structured logging. Nightly backups of the database and the Storage volume to somewhere off the machine. Tunnel, start on boot and keep-awake settings (§1b). Update the README "Real services" table and `server/README.md`. | all |

**Critical path:** P1 → P2 → P2b. P3, P5a and P7 can go in parallel once P1 is done.

### Blocker register

| # | Blocker | Blocks | Who unblocks |
|---|---|---|---|
| B1 | **Local demo: done.** All the weights are in the downloaded `models/` folder, and `make models FOLDER=...` checks them against `ml/models.json` and copies them into `server/models`. Still open, for sharing with other machines: run `ml/publish_models.py` to put them in the private Hugging Face repo. RF-DETR training was cut short | P3 | ML owner (the upload is optional until a second machine needs the weights; optionally resume the run first and publish as `v2`) |
| B2 | Earth Engine: **registered** (noncommercial). Still needed: the Cloud project ID and a service-account key | P5b | Team lead |
| B3 | SegFormer-B0 is trained and its contract is in §4c. Still open: (1) run `ml/publish_models.py` (needs a Hugging Face token with write access) and give the server a read token; (2) licence: **settled**, TerraLink is non-commercial; (3) merge the `ml/waste-detection` branch, where the ML code is pushed, into `main` | P6 | ML owner |
| B4 | Gemini API key (free tier, Google AI Studio; its owner must be 18 or older) | P7 | Team lead |
| B5 | Docker Desktop and the Supabase CLI on the machine that will run the stack; a tunnel only when it goes public (§1b). No cloud host and no hosted Supabase project | P1+ | Team lead |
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
- **Workflow tests:** for every row of the §2a tables, the named role succeeds and every other role (and anonymous) gets 403 or 409. Plus:
  - verify-and-assign leaves nothing behind when the task part fails;
  - a task can't be assigned to a coordinator with sign-in off;
  - deactivating a coordinator with open tasks is refused and lists them;
  - a newer reliable decrease after a decision puts the lake back to Needs review;
  - two simultaneous approvals over a lake's budget send one warning;
  - a proof submission without photos, with a photo still showing waste, or reusing the previous round's photos is refused; reject → resubmit → reject → resubmit → approve leaves every round on record;
  - `POST /sites` gives the same id, status and area (within 1%) as the dialog for the same outline, and refuses a duplicate name, a self-crossing outline and an outline under 0.01 ha;
  - a member added by the manager has sign-in off and can't be given a task until the admin turns it on;
  - `POST /meetings` emails the link to every person picked and logs each one; posting the same `google_event_id` twice stores one meeting;
  - "observed today" is accepted at 00:30 Dhaka time, when it is still the previous day in UTC, and a UTC-based check would call it a future date.
- **End-to-end:** walk the example week in [`docs/userflow.md`](../../docs/userflow.md) §10 against the running backend (through the tunnel) with three browsers: a resident who never signs in, the manager and a coordinator. Confirm all three see the same data without the Node server, and that each email in the flow arrives. Then confirm:
  - a non-waste photo cannot be submitted;
  - the resident's tracker moves Submitted → Verified → Action taken → Resolved;
  - a staff-entered report with no photo can't be verified until its field-check task is completed;
  - a saved comparison shows in the other browser with its images.
- **Satellite waste model:**
  - Contract test: the loaded ONNX takes `x` 1×11×224×224 and returns `logits` 1×5×224×224.
  - Preprocessing parity: for the Gulshan Lake scene used in the pipeline's Bangladesh preview (same item id), the backend's per-class shares match `results_part_a.json` within 0.5 percentage points. This catches a wrong band order, a missing offset, or normalising twice.
  - Masking: a test lake whose surface SCL marks as vegetation still gets scanned (hyacinth case).
  - Only the manager can confirm or dismiss a finding; a new finding leaves the lake status unchanged.
- **Assistant:**
  - Access tests without any model, run directly as `terralink_assistant`: no table outside `assistant` can be read, nothing can be written, and for an admin, two managers and two coordinators every view returns exactly the rows in the §4d table.
  - Guard tests with hostile SQL: two statements, `set_config`, `query_to_xml`, `pg_catalog`, base tables, another role's view.
  - A test that records what is sent to Gemini and fails if it holds a stored name, email, phone number or any result row.
  - The questions in `app/docs/copilot-test-questions.txt` as an eval of the generated SQL, with an admin section added. The coordinator's public lake questions change: a lake with none of their tasks is now declined.
