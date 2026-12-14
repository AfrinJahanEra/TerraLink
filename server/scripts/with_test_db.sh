#!/usr/bin/env bash
# Start a throwaway PostGIS database, apply every migration and the seed, run a command against it, then throw it away.
# Needs only Docker (not the Supabase CLI).
#
#   bash scripts/with_test_db.sh                       apply everything and report: "do the migrations work?"
#   bash scripts/with_test_db.sh python -m pytest -q   run the tests that need a real database
#
# The command sees TEST_DATABASE_URL, a connection string for the throwaway database. Tests that need it skip themselves
# when it is not set, so plain `pytest` still works without Docker.
set -euo pipefail

SERVER="$(cd "$(dirname "$0")/.." && pwd)"
NAME="terralink-test-db-$$"
IMAGE="terralink-test-db:15-postgis-pgvector" # Supabase runs Postgres 15 with PostGIS and pgvector; see test_db.Dockerfile

docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop and try again." >&2; exit 1; }
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

# PostGIS plus pgvector. The first build downloads a package; after that Docker's cache makes this a no-op.
docker build -q --platform linux/amd64 -t "$IMAGE" -f "$SERVER/scripts/test_db.Dockerfile" "$SERVER/scripts" >/dev/null

echo "Starting a throwaway $IMAGE ..." >&2
docker run -d --name "$NAME" --platform linux/amd64 -p 127.0.0.1::5432 -e POSTGRES_PASSWORD=postgres "$IMAGE" >/dev/null
# The image starts, runs its own setup, then restarts: wait for the second "ready" in the log.
for _ in $(seq 1 90); do
  [ "$(docker logs "$NAME" 2>&1 | grep -c 'ready to accept connections')" -ge 2 ] && break
  sleep 2
done
PORT="$(docker port "$NAME" 5432/tcp | head -1 | sed 's/.*://')"

admin() { docker exec -i "$NAME" psql -U postgres -v ON_ERROR_STOP=1 -q "$@"; }
sql() { docker exec -i -e PGOPTIONS="-c client_min_messages=warning" "$NAME" psql -U postgres -d terralink -v ON_ERROR_STOP=1 -q "$@"; }

admin -c "create database terralink template template0"
# What Supabase already has before the first migration runs: the extensions schema on the search path, and its browser roles.
admin -d terralink -c "create schema extensions"
admin -d terralink -c "alter database terralink set search_path = public, extensions"
# A stand-in for the part of Supabase's auth schema the seed writes to. The real one has more columns and is created by
# Supabase itself, so this only proves the seed's SQL runs; `supabase db reset` is the check against the real thing.
admin -d terralink -c "create schema auth" -c "create table auth.users (
  instance_id uuid, id uuid primary key, aud text, role text, email text unique, encrypted_password text,
  email_confirmed_at timestamptz, raw_app_meta_data jsonb, raw_user_meta_data jsonb, created_at timestamptz,
  updated_at timestamptz, confirmation_token text, recovery_token text, email_change_token_new text, email_change text)" \
  -c "create table auth.identities (id uuid primary key, user_id uuid references auth.users, provider_id text,
  provider text, identity_data jsonb, last_sign_in_at timestamptz, created_at timestamptz, updated_at timestamptz)"
admin -d terralink -c "create role anon nologin" -c "create role authenticated nologin" -c "create role service_role nologin bypassrls"

count=0
for file in "$SERVER"/supabase/migrations/*.sql; do
  echo "migration  $(basename "$file")" >&2
  sql < "$file"
  count=$((count + 1))
done
echo "seed       seed.sql" >&2
sql < "$SERVER/supabase/seed.sql" >/dev/null

export TEST_DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:${PORT}/terralink"
# For a command that starts containers of its own: they reach the database by this name over a shared Docker network.
export TEST_DATABASE_CONTAINER="$NAME"
if [ $# -gt 0 ]; then
  echo "Running: $*" >&2
  (cd "$SERVER" && "$@")
else
  tables="$(sql -At -c "select count(*) from pg_tables where schemaname = 'public'")"
  echo "OK: $count migration(s) and the seed applied; $tables tables in public. The throwaway database is gone." >&2
fi
