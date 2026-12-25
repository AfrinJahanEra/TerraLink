# Deploying TerraLink for free

The frontend is on Vercel. This guide puts the rest online without paying: the database and sign-in on a hosted Supabase project, and the API, the worker and the models on one free always-on virtual machine. TerraLink is non-commercial, which is what makes the free tiers and the model licences fit.

Free tiers change. Check each limit on the provider's pricing page before you rely on it.

```ini
Browser ── Vercel (React app)
   │
   └── HTTPS ──► Caddy ──► API + worker (Docker, on an Oracle Always Free VM) ──► ONNX models in ./models, photos in a volume
                                  │
                                  └──► hosted Supabase (Postgres + PostGIS, Auth)
```

This is a change from running everything on one machine ([BACKEND_PLAN.md](BACKEND_PLAN.md) §1b, [PHASE_8.md](PHASE_8.md)). The local setup still works as before.

## Why this layout

| Piece | Needs | Free home |
|---|---|---|
| React app | nothing new | Vercel |
| Database, sign-in, PostGIS | the migrations in `server/supabase/migrations` | Supabase hosted free project |
| API and worker | two processes from one image, always on, HTTPS | Oracle Cloud Always Free VM (Ampere ARM, up to 4 CPUs and 24 GB) |
| Models | about 216 MB of ONNX files, run on CPU | a folder on the VM (`server/models`) |
| Uploaded photos | a disk that survives restarts (`DiskStorage`) | the VM's disk |

Most other free hosts do not fit: a 512 MB web service cannot hold the models plus rasterio, many have no second always-on process for the worker, and any host with a wiped disk loses the report photos on every restart.

## 1. Supabase project

1. Create a project at supabase.com in a region near Dhaka (Singapore or Mumbai). Under Database, Extensions, turn on `postgis`.

2. Apply the migrations from this machine (the repo's `server/` folder):
   ```bash
   npx supabase@3.6.0 login
   npx supabase@3.6.0 projects list          # find the reference ID of the right project (the part of its dashboard address after /project/)
   npx supabase@3.6.0 link --project-ref YOUR_REAL_REF
   npx supabase@3.6.0 db push --remote --dry-run   # lists what would be applied
   npx supabase@3.6.0 db push --remote
   ```
   Run them one at a time and type the real reference ID without angle brackets (the shell reads `<` as a redirect). Without `--remote`, `db push` targets a local Supabase stack, and the first line it prints names the target, so check that it says your hosted project.
   Do not run `seed.sql`: it is demo data and a known admin password. (The five reference lakes the app always shows are in a
   migration now, so `db push` creates them without it; before, they were only in the seed and a hosted database had none, so a
   budget or task for Dhanmondi Lake was refused with "No such water body".)
3. Authentication, URL Configuration: set the Site URL to your Vercel address and add `https://<your-vercel-address>/set-password` to the redirect URLs (invite links land there).

4. Authentication, SMTP: add your own SMTP settings (a Gmail app password works). The built-in sender allows only a few emails an hour.

5. Create the first admin. In Authentication, Users, add a user with the admin's email and a password (tick auto-confirm), then in the SQL editor:

```sql
insert into public.team_members (id, auth_user_id, name, initials, email, job_title, app_role, can_sign_in)
select id, id, 'Your Name', 'YN', email, 'Office Operator', 'admin', true
from auth.users where email = 'admin@your-organisation.example';  -- the email you used when adding the user above
```

After that the admin makes everyone else from the Team page.

6. Copy what the server needs from Project Settings:
   - API: the project URL, the `anon` key and the `service_role` key (the service key stays on the server).
   - Database, Connection string: the **session pooler** string (port 5432). The direct connection is IPv6-only on the free plan, and the transaction pooler (port 6543) breaks `asyncpg`.

## 2. The virtual machine

1. Make an Oracle Cloud Always Free account (a card is asked for to verify you, and is not charged).

2. Create an instance: shape `VM.Standard.A1.Flex` with 2 CPUs and 12 GB, image Ubuntu 24.04, and add your SSH key. If it says "out of capacity", try again later or another availability domain.

3. Open ports 80 and 443 in the instance's subnet security list. Oracle's Ubuntu image also blocks them in the VM's own firewall:

```bash
sudo iptables -I INPUT 6 -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save
```

4. Install Docker and the compose plugin ([docs.docker.com/engine/install/ubuntu](https://docs.docker.com/engine/install/ubuntu/)), then `sudo usermod -aG docker $USER` and log in again.

## 3. A free HTTPS name

Vercel is HTTPS, and a browser will not let it call an HTTP API. Make a free name at duckdns.org (for example `terralink.duckdns.org`) and point it at the VM's public IP. Caddy fetches and renews the certificate by itself.

## 4. Code, models and settings

1. On the VM:

```bash
git clone https://github.com/AfrinJahanEra/TerraLink.git
cd TerraLink/server
```

2. Copy the model weights from the machine that has them (they are not in git). From that machine:

```bash
scp -r ~/TerraLink/models/. ubuntu@<vm-ip>:~/TerraLink/server/models/
```

Or use `ml/fetch_models.py` with a private Hugging Face repo (`MODEL_HF_REPO` and `HF_TOKEN`).

3. `cp .env.example .env`, then set at least:

```ini
APP_ENV=production
DEMO_MODE=false
API_DOMAIN=terralink.duckdns.org
CORS_ORIGINS=https://<your-vercel-address>
SUPABASE_URL=https://<ref>.supabase.co
SUPABASE_ANON_KEY=...
SUPABASE_SERVICE_ROLE_KEY=...
DATABASE_URL=postgresql://postgres.<ref>:<password>@<pooler-host>:5432/postgres
```

Add the SMTP, Discord, OpenRouter and Gemini keys you use ([.env.example](../.env.example) lists them). Production mode refuses to start with demo mode on, a `*` CORS list or missing keys. A password with `$` in it must be written `$$` here. For Earth Engine, copy the service-account key file to the VM and point `.env` at it; never commit it.

## 5. Start it

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
curl https://terralink.duckdns.org/ready
```

`docker-compose.prod.yml` swaps the two local Supabase addresses for the hosted ones from `.env`, turns on production mode, and adds Caddy (see [Caddyfile](../Caddyfile)). Only ports 80 and 443 are open to the internet; the API port is not.

## 6. Point Vercel at it

In the Vercel project, Settings, Environment Variables (Production), set:

```ini
VITE_API_URL=https://terralink.duckdns.org
VITE_SUPABASE_URL=https://<ref>.supabase.co
VITE_SUPABASE_ANON_KEY=<the anon key>
```

Then redeploy: these values are built into the app, so an old build keeps the old ones. If you use Google Calendar, add the Vercel address to the OAuth client's authorized origins.

## 7. Keep it running

- __Supabase pauses a free project after 7 days without use.__ The workflow `.github/workflows/keep-awake.yml` calls `/ready` (which reaches the database) twice a week. Add a repository variable `API_URL` with your API address under Settings, Secrets and variables, Actions, Variables.
- **Oracle can reclaim an Always Free VM that stays nearly idle for a long time.** Normal use of the app is enough. The containers restart by themselves (`restart: unless-stopped`) and after a reboot.
- __There are no free backups.__ Install `postgresql-client` on the VM (`sudo apt install postgresql-client`) and run [scripts/backup.sh](../scripts/backup.sh) from cron with `BACKUP_REMOTE` set, so the database dump and the photo folder leave the machine ([PHASE_8.md](PHASE_8.md) §4). Keep one copy off Oracle.

## 8. Check it works

1. Sign in on the Vercel site as the admin and invite a team member; the email arrives and its link opens the set-password page.
2. Send a report with a photo from the public page; the waste check returns a result.
3. Run a satellite comparison on a lake.
4. `docker compose logs -f api worker` on the VM shows no errors (logs are one JSON line each, with emails and tokens removed).

## If a card or a VM is not possible: Hugging Face Spaces

A Docker Space (free CPU, 16 GB of RAM, HTTPS built in, no card) can run the API from this same image. Its limits: the disk is wiped on every restart, so report photos are lost; it runs a single process, so the worker would have to start inside the API container; and it sleeps after a period without visits. It is fine for a short demonstration and a poor fit for real use. This repository does not ship that setup.
