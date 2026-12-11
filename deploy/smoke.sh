#!/usr/bin/env bash
# Builds both images and checks the whole production stack on this machine (SPEC-007, Phase 1): a self-signed
# certificate, throwaway secrets, no SEC or model access. CI runs it in the job `images`. From the repository root:
#   deploy/smoke.sh
set -euo pipefail
cd "$(dirname "$0")/.."

export IMAGE_TAG=smoke WEB_PORT="${WEB_PORT:-8443}" POSTGRES_PASSWORD=smoke COOKIE_SECRET=smoke-secret
export TLS_DIR
TLS_DIR="$(mktemp -d)"
BACKEND=ghcr.io/mrdzen/regops-ai-backend:smoke
URL="https://127.0.0.1:$WEB_PORT"
compose() { docker compose -p regops-smoke -f compose.prod.yml "$@"; }
get() { curl -ksS --fail-with-body --max-time 20 "$@"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }
cleanup() { compose down -v --remove-orphans >/dev/null 2>&1 || true; rm -rf "$TLS_DIR"; }
trap cleanup EXIT

docker build -q -f backend/Dockerfile -t "$BACKEND" . >/dev/null
docker build -q -f frontend/Dockerfile -t ghcr.io/mrdzen/regops-ai-web:smoke . >/dev/null
ok "both images build"

# The image holds no golden answers, no SEC cache, no .env, and does not run as root.
found="$(docker run --rm "$BACKEND" sh -c \
  'find /srv/regops \( -name "golden*" -o -name ".env*" \) -not -path "*/.venv/*"; find /srv/regops/fixtures -type f')"
[ -z "$found" ] || fail "the backend image holds: $found"
[ "$(docker run --rm "$BACKEND" id -u)" != 0 ] || fail "the backend image runs as root"
ok "no golden files, cache or .env in the backend image; it runs as a non-root user"

# The API refuses to start without its cookie secret.
refusal="$(docker run --rm -e COOKIE_SECRET= -e DATABASE_URL=postgresql://x/x -e REDIS_URL=redis://x "$BACKEND" \
  timeout 20 regops serve 2>&1 || true)"
echo "$refusal" | grep -q "the API needs these settings: COOKIE_SECRET" || fail "the API started without COOKIE_SECRET"
ok "the API does not start without COOKIE_SECRET"

openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=localhost" \
  -keyout "$TLS_DIR/origin.key" -out "$TLS_DIR/origin.pem" 2>/dev/null
chmod 644 "$TLS_DIR/origin.key"
compose up -d --wait --quiet-pull 2>&1 | tail -3
ok "the stack is up and healthy"

get "$URL/health" | grep -q '"status":"ok"' || fail "/health is not ok"
ok "/health through nginx"

index="$(get "$URL/")"
echo "$index" | grep -q '<div id="root">' || fail "/ is not the app"
[ "$(get "$URL/runs/some-client-route")" = "$index" ] || fail "a client-side route does not return index.html"
get -I "$URL/" | grep -qi '^x-content-type-options: nosniff' || fail "the security headers are missing"
ok "the app and its client-side routes"

run_id="$(get "$URL/api/v1/demo-cases" | python3 -c \
  'import json,sys; print(next(c["replay_run_id"] for c in json.load(sys.stdin)["items"] if c["replay_run_id"]))')"
get "$URL/api/v1/investigations/$run_id/report" | grep -q '"status"' || fail "the replay has no report"
ok "the catalog and the report of replay $run_id"

# The stream of a finished run sends its recorded events and ends by itself. That nginx and Cloudflare pass a live
# run's events one by one is checked on the public URL (SPEC-007, Phase 4).
events="$(get -N -H 'Accept: text/event-stream' "$URL/api/v1/investigations/$run_id/events")"
echo "$events" | grep -q '^event: step' || fail "the events route sent no step event"
ok "the events route streams $(echo "$events" | grep -c '^event: ') events and ends"

rows() { compose exec -T postgres psql -U regops -d regops -Atc 'select count(*) from investigations where is_replay'; }
before="$(rows)"
compose run --rm -T migrate >/dev/null 2>&1 || fail "the second migrate run failed"
[ "$(rows)" = "$before" ] || fail "the second seed changed the number of replays"
ok "migrate is idempotent ($before replays)"

echo "smoke passed"
