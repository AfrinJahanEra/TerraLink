# Phase 4: emails and Discord from the server

With `VITE_API_URL` set, the browser no longer sends email. The API queues each message together with the change that
caused it, and the worker writes it, sends it and records the result in the communication history.

## What is sent

| When | To | Notes |
|---|---|---|
| A task is created or given to someone else | the assignee | with a calendar invitation when calendar notices are on |
| Completion is submitted | whoever assigned the task | |
| Completed work is sent back | the coordinator | |
| A money request is approved or rejected | whoever asked | |
| Spending first goes past a lake's plan | every active manager | once per crossing; again only after it has dropped back under. A lake with no budget never warns. |
| A meeting with a link is saved | everyone picked | "Send again" goes only to those it failed for |
| **Send reminder** on a task | the assignee | |
| The optional daily job | assignees of tasks due tomorrow or overdue | off until you schedule it |

## How it works

- `services/notify.py` adds a `send_email` job **in the same database transaction** as the change. A change that is
  rolled back sends nothing, and a saved change cannot lose its email.
- `services/delivery.py` (in the worker) reads the current records when it sends, so the email is never built from what a
  browser happened to hold.
- One job is one email to one person. A busy or unreachable server is retried up to three times, and one "failed" line is
  written after the last try. A refused address or missing settings is written at once and not retried.
- Delivery is at least once: if the worker stops between sending and recording, that one email can go twice.

## Settings (`server/.env`)

| Setting | Needed for |
|---|---|
| `SMTP_USER`, `SMTP_PASS` | sending anything. For Gmail, an app password. Host and port default to `smtp.gmail.com:465`. |
| `APP_URL` | the links inside emails |
| `WORKSPACE_SERVICE_TOKEN` | the bot's read access; at least 24 characters, otherwise the endpoint stays off |
| `TERRALINK_API_URL` | where the bot reads from, for example `http://localhost:8000/api/v1` |

Without the SMTP settings the app still works; each email shows in the history as failed, with the reason.

The worker has to be running (`docker compose up` starts it, or `python -m app.worker`), or messages stay queued.

For the daily reminders, have the host's cron insert a job once a day:

```sql
insert into jobs (type) values ('remind_due_tasks');
```

## Discord bot

It is still the Node bot. `GET /api/v1/service/workspace` gives it what it needs to announce lake status, tasks, reports
and budgets, with no reporter details, team list, meetings or email history. It asks every few seconds and gets an empty
"not changed" answer when nothing happened.

It starts inside `npm run dev` as before, or on its own when no dev server is running:

```bash
cd server/node
npm install
npm run discord -- --check   # read the workspace once and print it, without signing in to Discord
npm run discord              # run the bot
```

Set `DISCORD_IN_DEV_SERVER=false` when you run it on its own, so it does not also start in the dev server and post twice.

## Not moved

- **Emailing a progress report with its PDF** is still sent by the browser's Node mail endpoint. It moves with saved
  reports.
- **Google Calendar and Meet** events are still created in the browser with the manager's own Google sign-in.

## How it was checked

- Server tests cover each message, the once-per-crossing warning, retries and refusals, and a real SMTP exchange with a
  local test server. Frontend and bot tests cover the reminder, following invitations and reading the API.
- By hand, against a local mail sink: a task email with its calendar part, a meeting invitation with one refused address,
  "Send again", a reminder, and `npm run discord -- --check` against the API.
- **Not yet tried:** a real mail server such as Gmail, and signing the bot in to a real Discord server.
