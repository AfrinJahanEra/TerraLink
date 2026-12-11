# Phase 8 — Hardening, Backups and Deployment

This document covers the production hardening and host-operations setup from `BACKEND_PLAN.md §1b` and `§7 (P8)`.

## 1. Security hardening built into the API

- **Public endpoint rate limiting** (`app/core/hardening.py`, `app/api/v1/routes/public.py`):
  - `GET /api/v1/public/*`: 120 requests/min per IP
  - `POST /api/v1/public/reports/photos`: 15 uploads/min per IP
  - `POST /api/v1/public/reports`: 10 submissions/min per IP
  - Respects `CF-Connecting-IP` and `X-Forwarded-For` behind Cloudflare Tunnel or a reverse proxy, and returns `429` with `Retry-After`.
- **Cloudflare Turnstile** (`TURNSTILE_SECRET` in `server/.env`):
  - Checked on `POST /api/v1/public/reports` and `POST /api/v1/public/reports/photos` via the `cf-turnstile-response` header.
  - Skipped automatically when `TURNSTILE_SECRET` is empty (local development).
- **Upload validation** (`app/services/images.py`):
  - Explicit magic-byte signature verification (JPEG `FF D8 FF`, PNG `89 50 4E 47 0D 0A 1A 0A`, WebP `RIFF....WEBP`) alongside Pillow full decode, decompression-bomb guard (50 MP), 10 MB limit, max 3 photos per submission, and full re-encoding that strips EXIF metadata from public copies.
- **Structured JSON logging & PII redaction** (`app/core/logging.py`, `app/main.py`):
  - Emits single-line JSON logs in production (`APP_ENV=production`) with `request_id`, `method`, `path`, `status`, `duration_ms`, and `client_ip`.
  - Automatically scrubs emails, phone numbers, JWTs, Bearer tokens, and `password=` / `api_key=` / `token=` pairs before writing to stdout.
  - Adds `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.

## 2. Public tunnel (expose only FastAPI port 8000)

Never expose Supabase ports (`54321`, `54322`, `54323`). Forward only `http://127.0.0.1:8000`:

- **Cloudflare Tunnel (recommended):**
  ```bash
  cloudflared tunnel login
  cloudflared tunnel create terralink-api
  cloudflared tunnel route dns terralink-api api.yourdomain.org
  cloudflared tunnel run --url http://127.0.0.1:8000 terralink-api
  ```
- **Tailscale Funnel (alternative, no custom domain):**
  ```bash
  tailscale funnel --bg 8000
  ```
- Set `VITE_API_URL=https://api.yourdomain.org` in Vercel and `CORS_ORIGINS=https://your-app.vercel.app` in `server/.env`.

## 3. Keep-awake & start on boot

- **Containers:** `server/docker-compose.yml` sets `restart: unless-stopped` on both `api` and `worker`.
- **Windows host:**
  - Enable **Start Docker Desktop when you sign in to your computer**.
  - Set Power Plan to **High Performance** and disable sleep while plugged in (`powercfg /change standby-timeout-ac 0`).
  - Register `supabase start` and `docker compose -f server/docker-compose.yml up -d` as a startup task in Task Scheduler.
- **Linux host:**
  - `sudo systemctl enable docker` and `sudo systemctl mask sleep.target suspend.target hibernate.target`.

## 4. Nightly backups (off-machine)

Run `server/scripts/backup.sh` (Linux/macOS) or `server/scripts/backup.ps1` (Windows) nightly. Set `BACKUP_REMOTE` (any `rclone` remote, e.g. Google Drive or S3/R2) so backups leave the host machine:

- **Linux cron (`02:30` daily):**
  ```cron
  30 2 * * * cd /path/to/TerraLink/server && BACKUP_REMOTE="gdrive:terralink-backups" ./scripts/backup.sh >> /var/log/terralink-backup.log 2>&1
  ```
- **Windows Task Scheduler:** Action `powershell.exe`, arguments `-ExecutionPolicy Bypass -File H:\Projects\Hackathon\TerraLink\server\scripts\backup.ps1 -BackupRemote "gdrive:terralink-backups"`.

## 5. Pre-launch checklist

1. Set `APP_ENV=production` and `DEMO_MODE=false` in `server/.env`.
2. Replace or remove the seeded demo admin (`user123@iut-dhaka.edu` / `123`) in Supabase Studio and create real admin + staff accounts.
3. Set `TURNSTILE_SECRET`, `CORS_ORIGINS`, `ASSISTANT_DB_PASSWORD` (and run `python -m app.db.assistant_login`), and `GEMINI_API_KEY`.
4. Verify `GET /health` and `GET /ready` through the tunnel and run one test backup + restore.
