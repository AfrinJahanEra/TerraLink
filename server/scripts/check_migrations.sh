#!/usr/bin/env bash
# Apply every migration, then the seed, to a throwaway PostGIS database and throw it away.
# Needs only Docker (not the Supabase CLI), so it works before the local stack is set up.
#   bash scripts/check_migrations.sh
set -euo pipefail

SERVER="$(cd "$(dirname "$0")/.." && pwd)"
NAME="terralink-migration-check-$$"
IMAGE="postgis/postgis:15-3.4"   # Supabase runs Postgres 15 with PostGIS

docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop and try again." >&2; exit 1; }
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

echo "Starting a throwaway $IMAGE ..."
docker run -d --name "$NAME" --platform linux/amd64 -e POSTGRES_PASSWORD=postgres "$IMAGE" >/dev/null
# The image starts, runs its own setup, then restarts: wait for the second "ready" in the log.
for _ in $(seq 1 90); do
  [ "$(docker logs "$NAME" 2>&1 | grep -c 'ready to accept connections')" -ge 2 ] && break
  sleep 2
done

sql() { docker exec -i -e PGOPTIONS="-c client_min_messages=warning" "$NAME" psql -U postgres -d terralink -v ON_ERROR_STOP=1 -q "$@"; }
docker exec "$NAME" psql -U postgres -At -c "create database terralink template template0" >/dev/null
# Supabase has this schema before the first migration runs.
sql -c "create schema extensions;"

count=0
for file in "$SERVER"/supabase/migrations/*.sql; do
  echo "migration  $(basename "$file")"
  sql < "$file"
  count=$((count + 1))
done
echo "seed       seed.sql"
sql < "$SERVER/supabase/seed.sql" >/dev/null

echo "Re-running the migrations: they must be safe to repeat ..."
for file in "$SERVER"/supabase/migrations/*.sql; do sql < "$file"; done

postgis="$(sql -At -c "set search_path = public, extensions; select postgis_version()")"
echo "OK: $count migration(s) and the seed applied; PostGIS $postgis. The throwaway database is gone."
