#!/usr/bin/env bash
# ADR-0057: §23 benchmark search preflight (canonical, packaged stack).
#
# Probes SearXNG from INSIDE the worker's netns (network_mode: service:worker,
# §12.2 loopback pin — the host cannot reach 127.0.0.1:8080). Exits non-zero
# if the canary query returns zero results, so `cmd_benchmark` aborts the
# round BEFORE any launch. A dead-search round must never masquerade as a
# fast one (v3, 2026-11-25: 6/9 runs ran against CAPTCHA/429-suspended
# backends and emitted 2-7 min "fast" walls with 0 evidence).
set -euo pipefail

CANARY="${1:-machine learning model averaging}"
WORKER="${AGORA_SEARCH_WORKER:-agora-app-worker}"
# ADR-0057 / §12.2: the probe runs INSIDE the worker's netns, where SearXNG
# (network_mode: service:worker) is loopback-pinned at 127.0.0.1:8080. Do NOT
# honor AGORA_SEARXNG_URL: on this host it carries the compose hostname
# (http://searxng:8080) which does not resolve in the worker netns (rc=6).
SEARXNG_URL="${AGORA_PREFLIGHT_SEARXNG_URL:-http://127.0.0.1:8080}"

enc=$(python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$CANARY")
if ! body=$(docker exec "$WORKER" curl -s -m 15 "${SEARXNG_URL}/search?q=${enc}&format=json" 2>&1); then
    echo "preflight: SEARCH UNREACHABLE — curl failed (container='$WORKER' url='$SEARXNG_URL'):" >&2
    echo "$body" >&2
    exit 2
fi

n=$(python3 -c '
import json, sys
try:
    d = json.loads(sys.argv[1])
    print(len(d.get("results") or []))
except Exception:
    print(0)
' "$body")

if [ "$n" -ge 1 ]; then
    echo "preflight: search OK (${n} results for canary '$CANARY')"
    exit 0
fi
echo "preflight: SEARCH DEAD — 0 results for canary '$CANARY' (backend rate-limit/CAPTCHA?)" >&2
echo "preflight: re-check backend suspensions and retry once they recover:" >&2
echo "  docker logs --since 10m ${WORKER%worker}searxng 2>&1 | grep -cE \"CAPTCHA|403|429\"" >&2
exit 1
