# n8n: TerraLink's scheduler and WhatsApp sender

TerraLink uses [n8n](https://n8n.io) for two things: starting the timed jobs, and sending a resident's WhatsApp update.
n8n never does TerraLink's work itself. It only tells TerraLink *when*. The worker does the work as before, with the
same retries, emails and communication history. If n8n is off, nothing breaks: the jobs simply aren't started.

| File | What it is |
|---|---|
| [workflows/terralink-schedules.json](workflows/terralink-schedules.json) | The five timed jobs |
| [workflows/terralink-whatsapp.json](workflows/terralink-whatsapp.json) | The WhatsApp update to a resident, after a manager presses **Send** |
| [docker-compose.yml](docker-compose.yml) | Runs n8n next to the API and the worker |

## 1. The timed jobs

All times are Dhaka time.

| When | Job | What happens |
|---|---|---|
| Every day 07:00 | `remind_meetings` | An email to the organiser and every guest of a meeting later today, with the Meet link |
| Every day 08:00 | `remind_due_tasks` | An email to each person whose task is due tomorrow or overdue |
| Sunday 09:00 | `weekly_digest` | One summary email to each active manager: overdue tasks, tasks to verify, work done this week, open reports, expenses waiting, sites over budget |
| Every night 02:00 | `purge_unattached_media` | Deletes photos uploaded more than a day ago and never attached to a report or task |
| The 1st of each month, 03:00 | `monthly_monitoring` | The satellite check of every large enough lake against the same weeks last year. It needs the Earth Engine settings; without them the job fails and the failure is logged |

**How n8n starts a job.** n8n signs in to the database as `terralink_scheduler` and runs
`select scheduler.start_job('remind_meetings')`. That login can call this one function, with only these five job names.
It cannot read or change any table. If the same job is already waiting, the function returns that job instead of adding a
second one, so a double run sends nothing twice. On top of that, each person gets one reminder per meeting, and each
manager at most one summary a day.

## 2. The WhatsApp update

The manager still reads the drafted update and can change it. When n8n is set up, the draft shows a **Send** button
next to **Open WhatsApp**:

1. TerraLink queues a `send_whatsapp` job that holds the report ID and the text. The phone number is not put in the queue.
2. The worker reads the resident's number from the report, then posts `{to, text, report_id}` to the n8n webhook with the
   header `X-TerraLink-Secret`.
3. n8n sends the message through the WhatsApp Business Cloud API and answers: `200` sent, `422` refused by WhatsApp
   (not retried), `502` WhatsApp is busy or down (the worker tries again later).
4. The communication history records it as WhatsApp, with the number partly hidden (`+88017••••678`).

The resident reported through TerraLink, not by writing to you on WhatsApp first. WhatsApp therefore only accepts a
**template** that Meta has approved. Free text only works within 24 hours of the resident writing to you. The workflow
sends the template `terralink_report_update`, with the report ID and the manager's text as its two values. WhatsApp does
not allow line breaks inside a value, so n8n joins the text into one paragraph.

Without the WhatsApp part, leave `N8N_WEBHOOK_SECRET` empty. The Send button then stays hidden, and managers use
**Open WhatsApp** as before.

## 3. Set it up

### On TerraLink's side (the `server/` folder)

1. In `server/.env`, make up a value with `openssl rand -hex 24`:
   ```
   SCHEDULER_DB_PASSWORD=<the value>
   N8N_WEBHOOK_SECRET=                     # stays empty until you use WhatsApp (section 2); then another such value
   ```
   You don't need to set `N8N_WHATSAPP_WEBHOOK_URL`: [docker-compose.yml](docker-compose.yml) sets it.
2. Apply the new migration `20260101002200_n8n_scheduler.sql` the same way as the others: `supabase db reset` on this PC,
   or `npx supabase@3.6.0 db push` for the hosted project ([server/docs/DEPLOY.md](../server/docs/DEPLOY.md)).
3. Give the scheduler login its password: `docker compose run --rm api python -m app.db.scheduler_login`
4. Start everything, n8n included, from the `server/` folder:
   ```bash
   # this PC
   docker compose -f docker-compose.yml -f ../n8n/docker-compose.yml up --build -d
   # the VM
   docker compose -f docker-compose.yml -f docker-compose.prod.yml -f ../n8n/docker-compose.yml up --build -d
   ```

### In n8n

1. Open the editor at http://localhost:5678 and create the owner account. On the VM the editor is not open to the
   internet. Reach it from your PC through SSH, then open the same address:
   `ssh -L 5678:127.0.0.1:5678 ubuntu@<vm-address>`
2. Add the logins in **Credentials** with exactly these names:

   | Name | Type | Values |
   |---|---|---|
   | `TerraLink scheduler` | Postgres | User `terralink_scheduler`, password = `SCHEDULER_DB_PASSWORD`, database `postgres`. **This PC:** host `host.docker.internal`, port `55322`, SSL off. **Hosted Supabase:** the session pooler host, port `5432`, user `terralink_scheduler.<project-ref>`, SSL required |
   | `TerraLink webhook secret` | Header Auth | Only for WhatsApp. Name `X-TerraLink-Secret`, value = `N8N_WEBHOOK_SECRET` |
   | `WhatsApp Cloud API token` | Header Auth | Only for WhatsApp. Name `Authorization`, value `Bearer <your permanent access token>` |

3. **Workflows → Import from File**: `workflows/terralink-schedules.json`. Open each Postgres node and, if n8n hasn't
   picked the `TerraLink scheduler` login, pick it. Then **Publish** it.
4. Later, for WhatsApp: import `workflows/terralink-whatsapp.json` the same way, replace `YOUR_PHONE_NUMBER_ID` in the
   URL of **Send on WhatsApp** with your number's ID, publish it, and set `N8N_WEBHOOK_SECRET`.

To check the schedule, open **Meeting reminders** and run that step. It returns a `job_id`, and the worker sends the
emails within a few seconds. To change a time, edit its trigger.

### At Meta (only for WhatsApp, which Meta charges for)

1. A WhatsApp Business account with a phone number in the Meta developer app. Note the phone number ID.
2. A permanent access token for a system user, with the `whatsapp_business_messaging` permission.
3. A message template: name `terralink_report_update`, category **Utility**, language **English** (`en`), body:
   ```
   Update on your TerraLink report {{1}}:
   {{2}}
   ```
   Meta reviews it before it can be used. Template messages are charged per message: see Meta's current price list.

The URL uses Graph API `v26.0`. If Meta has retired that version, change the number in the URL.

## 4. Good to know

- **Security.** n8n's port is bound to `127.0.0.1`, so neither the editor nor the webhook is open to the internet. The
  worker reaches the webhook inside Docker's network, and the webhook also checks the secret. The n8n database login
  can't read anything, and n8n keeps the three logins encrypted in its volume `n8n_data`.
- **Licence.** n8n is "fair-code" under the Sustainable Use License, not open source. Running it yourself for your own
  organisation's work is free.
- **Without n8n.** The same jobs can be started by the server's cron: `insert into jobs (type) values ('remind_due_tasks');`
  ([server/docs/PHASE_4.md](../server/docs/PHASE_4.md)).
- **Tests.** `server/tests/test_n8n.py` covers the webhook client, the number rule and the two emails.
  `server/tests/db/test_n8n.py` covers the scheduler login, the reminders, the weekly summary and the WhatsApp job,
  using the real database and API.
