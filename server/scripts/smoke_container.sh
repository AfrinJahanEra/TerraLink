#!/usr/bin/env bash
# Build the real Docker image and prove it works: the API answers, reaches a migrated database, lets the seeded admin in
# and keeps strangers out; and the worker container runs a job. Needs only Docker. Run it through the throwaway database:
#
#   bash scripts/with_test_db.sh bash scripts/smoke_container.sh      (or: make smoke)
set -euo pipefail

: "${TEST_DATABASE_CONTAINER:?Run this through scripts/with_test_db.sh, which sets TEST_DATABASE_CONTAINER}"
SERVER="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="terralink-api:smoke"
API="terralink-smoke-api-$$"
WORKER="terralink-smoke-worker-$$"
NET="terralink-smoke-net-$$"
SECRET="smoke-test-secret-that-is-long-enough-1234"
ADMIN_ID="00000000-0000-4000-8000-0000000000a1" # the seeded admin (supabase/seed.sql)
# The containers reach the database by name over a network of their own. Not through the host: the throwaway database
# listens only on the host's 127.0.0.1, which Docker Desktop lets containers reach and Linux (CI) does not.
DB_URL="postgresql://postgres:postgres@$TEST_DATABASE_CONTAINER:5432/terralink"

cleanup() {
  docker rm -f "$API" "$WORKER" >/dev/null 2>&1 || true
  docker network disconnect "$NET" "$TEST_DATABASE_CONTAINER" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker network create "$NET" >/dev/null
docker network connect "$NET" "$TEST_DATABASE_CONTAINER"

step() { printf '\n== %s\n' "$*"; }
fail() { echo "FAILED: $*" >&2; docker logs "$API" 2>&1 | tail -20 >&2 || true; exit 1; }

step "Building the image"
docker build -q -t "$IMAGE" "$SERVER" >/dev/null

COMMON=(-e "DATABASE_URL=$DB_URL" -e "SUPABASE_JWT_SECRET=$SECRET" -e "MODEL_DIR=/app/models" --network "$NET")

step "Starting the API container"
docker run -d --name "$API" "${COMMON[@]}" -p 127.0.0.1::8000 "$IMAGE" >/dev/null
PORT="$(docker port "$API" 8000/tcp | head -1 | sed 's/.*://')"
BASE="http://127.0.0.1:$PORT"
for _ in $(seq 1 60); do
  curl -fsS "$BASE/ready" >/dev/null 2>&1 && break
  sleep 1
done
curl -fsS "$BASE/ready" >/dev/null 2>&1 || fail "the API never became ready"
echo "health  $(curl -fsS "$BASE/health")"
echo "ready   $(curl -fsS "$BASE/ready")"

step "Signing in as the seeded admin"
b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }
header="$(printf '{"alg":"HS256","typ":"JWT"}' | b64url)"
payload="$(printf '{"sub":"%s","aud":"authenticated","role":"authenticated","exp":%d}' "$ADMIN_ID" "$(($(date +%s) + 3600))" | b64url)"
signature="$(printf '%s.%s' "$header" "$payload" | openssl dgst -sha256 -hmac "$SECRET" -binary | b64url)"
TOKEN="$header.$payload.$signature"
me="$(curl -fsS -H "Authorization: Bearer $TOKEN" "$BASE/api/v1/me")" || fail "/me refused the seeded admin"
echo "me      $me"
echo "$me" | grep -q '"role":"admin"' || fail "the seeded admin did not come back as admin"

step "Keeping strangers out"
code="$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/v1/me")"
[ "$code" = "401" ] || fail "no token gave $code, expected 401"
echo "no token         -> 401"
stranger="$(printf '{"sub":"11111111-1111-4111-8111-111111111111","aud":"authenticated","role":"authenticated","exp":%d}' "$(($(date +%s) + 3600))" | b64url)"
sig2="$(printf '%s.%s' "$header" "$stranger" | openssl dgst -sha256 -hmac "$SECRET" -binary | b64url)"
code="$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $header.$stranger.$sig2" "$BASE/api/v1/me")"
[ "$code" = "403" ] || fail "a valid sign-in that is not on the team gave $code, expected 403"
echo "not on the team  -> 403"
code="$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $header.$payload.badsignature" "$BASE/api/v1/me")"
[ "$code" = "401" ] || fail "a forged token gave $code, expected 401"
echo "forged token     -> 401"

step "Running a job in the worker container"
docker exec -i "$API" python - <<PY
import asyncio, asyncpg
async def main():
    c = await asyncpg.connect("$DB_URL")
    await c.execute("delete from jobs")
    await c.execute("insert into jobs (type, payload) values ('ping', '{\"hello\": \"worker\"}')")
    await c.close()
asyncio.run(main())
PY
docker run -d --name "$WORKER" "${COMMON[@]}" "$IMAGE" python -m app.worker >/dev/null
status=""
for _ in $(seq 1 30); do
  status="$(docker exec "$API" python -c "
import asyncio, asyncpg
async def main():
    c = await asyncpg.connect('$DB_URL')
    print(await c.fetchval(\"select status || ' ' || coalesce(result::text, '') from jobs limit 1\"))
asyncio.run(main())")"
  case "$status" in succeeded*) break ;; esac
  sleep 1
done
echo "job     $status"
case "$status" in succeeded*hello*worker*) ;; *) docker logs "$WORKER" 2>&1 | tail -10 >&2; fail "the worker did not run the job" ;; esac

step "Stopping cleanly"
start=$(date +%s)
docker stop "$WORKER" >/dev/null
echo "worker stopped in $(($(date +%s) - start)) s"
printf '\nOK: the image builds, the API and the worker run against the migrated database.\n'
