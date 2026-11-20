#!/usr/bin/env bash
# T0.2: Start Agora development dependencies (spec §20.3, T0.2 acceptance).
# Loopback-only. Generates the operator token into an ignored local env file.
# Waits for actual readiness (healthchecks + SQL probes), not arbitrary sleeps.
set -euo pipefail
cd "$(dirname "$0")/.."

# Prefer the podman-compose binary (works without a podman API socket). Fall back
# to the `podman compose` docker CLI plugin (needs the podman API socket running).
if command -v podman-compose >/dev/null 2>&1; then
  COMPOSE="podman-compose"
else
  COMPOSE="podman compose"
fi
[[ -f .env.local ]] && set -a && . ./.env.local && set +a
export COMPOSE_PROFILES="${COMPOSE_PROFILES:-}"
if [[ "${AGORA_SEARCH_PROVIDER:-fake}" == "searxng" ]]; then
  COMPOSE="$COMPOSE -f deploy/compose.yaml -f deploy/compose.searxng.yaml"
else
  COMPOSE="$COMPOSE -f deploy/compose.yaml"
fi

# Operator token: create once, restrictive permissions, cryptographically secure.
if [[ ! -f .env.local ]] || ! grep -q '^AGORA_OPERATOR_TOKEN=' ./.env.local 2>/dev/null; then
  tmp=$(mktemp)
  chmod 600 "$tmp"
  { echo "# Agora local environment (generated). NEVER commit this file."
    echo "AGORA_ENV=dev"
    echo "AGORA_OPERATOR_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  } > "$tmp"
  cat .env.example >> "$tmp" 2>/dev/null || true
  # .env.example values are development defaults; the token line above is authoritative.
  mv "$tmp" ./.env.local
  chmod 600 ./.env.local
  echo "generated .env.local (operator token, 256-bit urlsafe)"
fi
set -a; . ./.env.local; set +a

echo "==> pulling/creating containers"
$COMPOSE up -d postgres
$COMPOSE up -d phoenix
if [[ "${AGORA_SEARCH_PROVIDER:-fake}" == "searxng" ]]; then
  $COMPOSE up -d searxng
fi

echo "==> verifying databases (loopback 5435)"
for db in agora agora_dbos; do
  ok=""
  for i in $(seq 1 60); do
    if podman exec agora-postgres psql -U agora -d "$db" -tAc "SELECT 1" >/dev/null 2>&1 \
       && python3 -c "import socket; socket.create_connection(('127.0.0.1',5435),3).close()" >/dev/null 2>&1; then ok=1; break; fi
    sleep 1
  done
  [[ -n "$ok" ]] || { echo "FAIL: database $db not ready on 127.0.0.1:5435"; exit 1; }
  echo "ok: $db ready (container SQL + loopback port)"
done

echo "==> verifying loopback-only published ports"
for port in 5435 6006 4317; do
  if ss -ltn 2>/dev/null | awk '{print $5}' | grep -qE "0.0.0.0:${port}$|:::${port}$|\*:${port}$"; then
    echo "FAIL: port $port is bound non-loopback"; exit 1
  fi
  ss -ltn 2>/dev/null | grep -qE "127\.0\.0\.1:${port}\b" || { echo "FAIL: port $port not loopback-listening"; exit 1; }
  echo "ok: $port loopback-only"
done

echo "==> verifying Phoenix responds"
python3 - <<'PY'
import sys, time, urllib.request
ok = False
for _ in range(30):  # up to ~60s: Phoenix needs a few seconds to bind after (re)start
    try:
        r = urllib.request.urlopen("http://127.0.0.1:6006/", timeout=5)
        print(f"ok: Phoenix HTTP {r.status}")
        ok = True
        break
    except Exception:
        time.sleep(2)
if not ok:
    print("FAIL: Phoenix not responding after 60s")
    sys.exit(1)
PY

echo "dev-up: dependencies ready (agora/agora_dbos on :5435, Phoenix on :6006/:4317)"
