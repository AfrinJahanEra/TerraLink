# TerraLink backend

Everything that runs on a server lives here; the React frontend is in [`../app`](../app).

The backend is **FastAPI + Supabase** (Postgres + PostGIS, Auth and file storage). All phases (1–8) are implemented and tested:
sign-in with a team gate, admin account management, the database schema, a background worker, core records (sites, reports, tasks,
expenses, team, meetings, role-scoped workspace snapshot), phone-photo waste detection (RF-DETR Nano), automations & Discord,
satellite NDWI + Dynamic World water-change analysis, satellite waste segmentation (SegFormer-B0 / U-Net R34), Gemini text-to-SQL
assistant with 4-layer read-only isolation, and Phase 8 hardening (rate limits, Cloudflare Turnstile, structured JSON logging with
PII redaction, and nightly backup scripts — see [docs/PHASE_8.md](docs/PHASE_8.md); to put it online for free, see [docs/DEPLOY.md](docs/DEPLOY.md)). The assistant can also answer from public PDFs the admin adds, with the page of every source: see [docs/DOCUMENT_SEARCH.md](docs/DOCUMENT_SEARCH.md). When one Gemini key runs out, the next one in `GEMINI_FALLBACK_API_KEYS` is used, and when all are out a local Qwen model on Ollama plans the query: see [`../ml/raw_model`](../ml/raw_model/README.md). n8n starts the timed jobs (reminders, the weekly summary for managers) and can send a resident's WhatsApp update: see [`../n8n`](../n8n/README.md). A public `/docs` page (pitch deck plus technical documentation, with live counts, features, models and endpoints read from this server) can be switched on and off, scheduled and edited by the admin: see [docs/DOCS_MODULE.md](docs/DOCS_MODULE.md). The frontend uses it
when `VITE_API_URL` is set. Without it, the app runs as the local demo, with the small Node layer in [`node/`](node), which
the frontend's dev server starts by itself.

## Folder structure

```
server/
├── app/                     FastAPI application (accounts and the core records API: see docs/PHASE_1.md, docs/PHASE_2.md; the app uses it per docs/PHASE_2B.md)
│   ├── api/
│   │   └── v1/
│   │       └── routes/      One router per resource: workspace, photos, reports, sites, tasks, budget, team, email
│   ├── core/                Settings read from .env, security (Supabase auth), error handlers, logging
│   ├── db/                  Supabase client
│   ├── schemas/             Pydantic request and response models
│   ├── services/            Business rules, one module per feature
│   ├── repositories/        Supabase queries, one module per table group
│   └── integrations/        Outside services: SMTP email, Discord, Google Calendar and Meet
├── supabase/
│   └── migrations/          SQL migrations for the database schema
├── tests/                   Backend tests (pytest)
├── node/                    The current backend, in Node (see below)
│   ├── index.js             Entry: the Vite plugins app/vite.config.js loads
│   ├── src/
│   │   ├── localDataServer.js   Shared workspace and photo API, and the email endpoints
│   │   ├── email/
│   │   │   └── emailService.js  SMTP delivery, also used by the Vercel function in app/api
│   │   ├── discordBot.js        Discord bot: one forum post per lake, /status
│   │   └── paths.js             Where the runtime data is kept
│   └── local-data/          Runtime data: workspace.json and uploaded photos (not in git)
├── requirements.txt         Python packages for the FastAPI backend
├── .env.example             Every backend setting, with comments
└── .gitignore
```

How the FastAPI code is meant to flow, once written: a **route** checks the request and calls a **service**; the
service applies the rules and calls a **repository** (database) or an **integration** (email, Discord); **schemas**
describe what goes in and out. Each layer only talks to the one below it, so each piece stays small and testable.

## The current Node backend

`npm run dev` (and `npm run preview`) in `app/` loads `node/index.js` and runs, inside the same process:

| Endpoint | What it does |
| --- | --- |
| `GET /api/workspace`, `PUT /api/workspace` | The shared workspace every signed-in user sees, saved in `node/local-data/workspace.json`. A write must name the revision it was built on; a stale write gets `409`. |
| `PUT /api/photos/:id`, `GET /api/photos/:id`, `DELETE /api/photos` | Uploaded photos, saved as files in `node/local-data/uploads/` |
| `GET /api/email/status`, `POST /api/email` | Email over SMTP, with an optional calendar invitation |

The Discord bot starts as well when its four settings are present.

A production build (`npm run build`) never loads this folder. On Vercel the site is static and email goes through
the function in `app/api/`, which shares `node/src/email/emailService.js`. That function imports a file outside
`app/`, so Vercel's **Include files outside the root directory** option must stay on (it is on by default).

## Setup

```bash
cd server/node
npm install
```

Then copy `.env.example` to `.env` in this folder and fill in what you need (email, Discord). Restart `npm run dev`
in `app/` after changing it. Without `npm install` here, the app still runs, using the browser's storage only.

For the FastAPI backend with its database, sign-in and photo model, and for the backend tests, follow
[Getting Started in the main README](../README.md#16-getting-started).
