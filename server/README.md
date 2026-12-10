# TerraLink backend

Everything that runs on a server lives here; the React frontend is in [`../app`](../app).

The target backend is **FastAPI + Supabase** (Postgres, auth and file storage). The foundation and the core records API are built and tested:
sign-in with a team gate, admin account management, the database schema, a background worker, and sites, reports, tasks,
expenses, the team, meetings and a role-scoped workspace snapshot (see
[docs/PHASE_1.md](docs/PHASE_1.md) and [docs/PHASE_2.md](docs/PHASE_2.md) and [docs/PHASE_2B.md](docs/PHASE_2B.md) (the frontend on the API) and [docs/PHASE_3.md](docs/PHASE_3.md) (photos and the waste detector) and [docs/PHASE_4.md](docs/PHASE_4.md) (emails and the Discord bot), which also
say how to test them, and [docs/PHASE_0.md](docs/PHASE_0.md) for the local setup and model weights). The frontend uses it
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

For the FastAPI backend, once it is written:

```bash
cd server
python -m venv .venv
.venv\Scripts\activate          # Windows; on macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
```
