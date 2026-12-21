#!/usr/bin/env bash
# ADR-0088: one-time Degoog fallback initialisation (packaged stack).
#
# A fresh Degoog instance ships with ZERO engines and SearXNG-compat mode
# OFF, so `GET /api/search?format=json` returns nothing until this runs.
# It drives the Degoog settings API from inside the worker container
# (the worker netns is where Degoog's loopback :4444 lives — the host
# cannot reach it). Idempotent: re-running re-installs the same engines
# and re-enables compat.
#
# Prerequisites: the packaged stack is up (`agora-app-degoog` running)
# and DEGOOG_SETTINGS_PASSWORDS is set in deploy/.env.deploy (the value
# the container was started with).
#
#   bash deploy/degoog/init.sh
set -euo pipefail

cd "$(dirname "$0")/../.."
source deploy/.env.deploy 2>/dev/null || true
: "${DEGOOG_SETTINGS_PASSWORDS:?set DEGOOG_SETTINGS_PASSWORDS in deploy/.env.deploy}"

exec_in_worker() {
  docker exec agora-app-worker sh -c "$1"
}

echo "waiting for degoog healthz..."
for _ in $(seq 1 30); do
  if exec_in_worker "curl -sf http://127.0.0.1:4444/healthz >/dev/null"; then break; fi
  sleep 2
done

# Authenticate: POST /api/settings/auth -> {ok, token}
TOKEN=$(exec_in_worker "curl -sf -X POST http://127.0.0.1:4444/api/settings/auth \
  -H 'Content-Type: application/json' \
  -d '{\"password\": \"$DEGOOG_SETTINGS_PASSWORDS\"}' | \
  python3 -c 'import json,sys; print(json.load(sys.stdin)[\"token\"])'")
[ -n "$TOKEN" ] || { echo "degoog auth failed" >&2; exit 1; }

# Enable the SearXNG-compatible JSON route (/api/search?format=json).
exec_in_worker "curl -sf -X POST http://127.0.0.1:4444/api/settings/general \
  -H 'Content-Type: application/json' -H 'x-settings-token: $TOKEN' \
  -d '{\"searxApiEnabled\":\"true\",\"apiKeySearchEnabled\":\"false\"}'" >/dev/null

# Install the comparable general-web engine set (same set as the
# 2026-12-21 scratch gate test, 8/10). No academic engines exist in
# the official store — that is why Degoog is a fallback, not primary.
for engine in bing duckduckgo brave ecosia startpage wikipedia; do
  exec_in_worker "curl -sf -X POST http://127.0.0.1:4444/api/store/install \
    -H 'Content-Type: application/json' -H 'x-settings-token: $TOKEN' \
    -d '{\"repoUrl\": \"https://github.com/degoog-org/official-extensions.git\", \
          \"itemPath\": \"engines/$engine\", \"type\": \"engine\"}'" >/dev/null
  echo "installed engine: $engine"
done

echo "degoog init done — verify with:"
echo "  docker exec agora-app-worker curl -s 'http://127.0.0.1:4444/api/search?q=multi-agent+debate+LLM&format=json' | head -c 400"
