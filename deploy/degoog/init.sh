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
# and DEGOOG_SETTINGS_PASSWORDS is set in gitignored .env.local (the value
# the container was started with; export it before running this script).
#
#   bash deploy/degoog/init.sh
set -euo pipefail

cd "$(dirname "$0")/../.."
set -a && . ./.env.local 2>/dev/null || true
: "${DEGOOG_SETTINGS_PASSWORDS:?set DEGOOG_SETTINGS_PASSWORDS in .env.local (gitignored)}"

# Auth + compat enable + engine installs, in Python so the password is
# JSON-encoded by json.dumps (never shell-interpolated). Password rides
# in as an env var into the worker.
echo "waiting for degoog healthz..."
for _ in $(seq 1 30); do
  if docker exec agora-app-worker curl -sf -m 5 http://127.0.0.1:4444/healthz >/dev/null; then
    break
  fi
  sleep 2
done

DEGOOG_PW="$DEGOOG_SETTINGS_PASSWORDS" docker exec -i \
  -e DEGOOG_PW agora-app-worker python3 - <<'PY'
import json
import os
import urllib.request

BASE = "http://127.0.0.1:4444"
PW = os.environ["DEGOOG_PW"]


def call(method: str, path: str, body: dict | None = None, token: str | None = None):
    req = urllib.request.Request(
        BASE + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", **({"x-settings-token": token} if token else {})},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read() or b"{}")


token = call("POST", "/api/settings/auth", {"password": PW})["token"]
assert token, "degoog auth returned no token"

# Enable the SearXNG-compatible JSON route (/api/search?format=json).
call(
    "POST",
    "/api/settings/general",
    {"searxApiEnabled": "true", "apiKeySearchEnabled": "false"},
    token=token,
)

# Comparable general-web engine set (same as the 2026-12-21 scratch gate
# test, 8/10). The official store has no academic engines — that is why
# Degoog is a fallback, not primary.
for engine in ("bing", "duckduckgo", "brave", "ecosia", "startpage", "wikipedia"):
    call(
        "POST",
        "/api/store/install",
        {
            "repoUrl": "https://github.com/degoog-org/official-extensions.git",
            "itemPath": f"engines/{engine}",
            "type": "engine",
        },
        token=token,
    )
    print(f"installed engine: {engine}")
print("degoog init done")
PY

echo "verify:"
docker exec agora-app-worker \
  curl -s -m 30 'http://127.0.0.1:4444/api/search?q=multi-agent+debate+LLM&format=json' | head -c 400
echo
