#!/usr/bin/env bash
# ADR-0057: §23 benchmark search preflight (canonical, packaged stack).
#
# Probes SearXNG from INSIDE the worker's netns (network_mode: service:worker,
# §12.2 loopback pin — the host cannot reach 127.0.0.1:8080). Exits non-zero if
# the canary query returns no RELEVANT results, so `cmd_benchmark` aborts the
# round BEFORE any launch.
#
# TWO dead-search failure modes must be caught (both observed 2026-11-25):
#   (1) v3: backends CAPTCHA/429-suspended -> 0 results.
#   (2) v4/v5: bing serving QUERY-IRRELEVANT junk (dictionary defs of the
#       first word, "Multi — one task" product pages). A result-COUNT check
#       passes (2) but it is functionally dead: the worker ingested 0 usable
#       sources (243/246 searches returned refs=null -> 0 claims / 0 citations
#       / 0 supported findings). A count-only preflight CANNOT catch (2), which
#       is exactly how v4 got launched.
#
# v5 CORRECTION (2026-11-25): the first version of this canary was
# "Eiffel Tower built 1889 Paris" — a SIMPLE FACTUAL query. It passed 10/10 at
# 01:36 while the agents' RESEARCH queries ("multi-agent debate ... improving
# factuality") were getting dictionary defs of "MULTI" minutes later. The
# degradation (bing-side, intermittent, datacenter-IP triggered — proven: the
# engine's exact URL/UA/headers fetched cleanly in a fresh process while the
# running app junked, and bing-direct curl was good in the same window) hits
# research-style queries, not simple factual ones. Eiffel was a BLIND SPOT.
# The canary is now the PAPER-SHAPED query the model actually searches
# (10-16 words, title + authors + arXiv id) — proven that the SHORT research
# canary ("multi-agent debate large language models improving factuality")
# returns the paper 3/3 while the LONG paper queries return word-level junk
# ("du.edu", "dictionary/multi-", "improving.com") at the same moment. The
# canary must be shaped like the failure. Probed through the merged default
# engine set (no engines= param) — the exact path the worker calls
# (tools/search.py build_url).
set -euo pipefail

# Paper-shape canary: a working search MUST surface the arXiv id 2305.14325
# (the Du et al 2023 paper — the benchmark topic). Overridable via $1 or
# AGORA_PREFLIGHT_CANARY; keyword via $2 or AGORA_PREFLIGHT_KEYWORD.
CANARY="${1:-${AGORA_PREFLIGHT_CANARY:-Du et al 2023 Improving Factuality and Reasoning in Language Models through Multiagent Debate arXiv 2305.14325}}"
KEYWORD="${2:-${AGORA_PREFLIGHT_KEYWORD:-2305.14325}}"
WORKER="${AGORA_SEARCH_WORKER:-agora-app-worker}"
# §12.2: probe runs INSIDE the worker netns (SearXNG loopback-pinned at
# 127.0.0.1:8080). Do NOT honor AGORA_SEARXNG_URL: on this host it carries the
# compose hostname (http://searxng:8080) which does not resolve in the netns.
SEARXNG_URL="${AGORA_PREFLIGHT_SEARXNG_URL:-http://127.0.0.1:8080}"

enc=$(python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$CANARY")
if ! body=$(docker exec "$WORKER" curl -s -m 15 "${SEARXNG_URL}/search?q=${enc}&format=json" 2>&1); then
    echo "preflight: SEARCH UNREACHABLE — curl failed (container='$WORKER' url='$SEARXNG_URL'):" >&2
    echo "$body" >&2
    exit 2
fi

# total = len(results); relevant = results whose title|url|content contains
# the keyword (default: the arXiv id 2305.14325 — the paper the agents are
# hunting). total>=1 but relevant==0 => junk mode (v4/v5) => fail.
read -r total relevant key < <(python3 -c '
import json, sys
try:
    key = sys.argv[1].lower()
    d = json.loads(sys.argv[2])
    rs = d.get("results") or []
    rel = 0
    if key:
        for r in rs:
            blob = ((r.get("title") or "") + " " + (r.get("url") or "") + " " + (r.get("content") or "")).lower()
            if key in blob:
                rel += 1
    print(len(rs), rel, key)
except Exception:
    print(0, 0, sys.argv[1])
' "$KEYWORD" "$body")

if [ "${relevant:-0}" -ge 1 ]; then
    echo "preflight: search OK (${relevant} relevant / ${total} results for canary '$CANARY')"
    exit 0
fi
if [ "${total:-0}" -ge 1 ]; then
    echo "preflight: SEARCH JUNK — ${total} results but 0 contain a canary keyword (SearXNG engine serving query-irrelevant results; v4 mode). Worker would ingest 0 usable sources." >&2
    exit 1
fi
echo "preflight: SEARCH DEAD — 0 results for canary '$CANARY' (backend rate-limit/CAPTCHA; v3 mode)." >&2
echo "preflight: re-check backend suspensions and retry once they recover:" >&2
echo "  docker logs --since 10m ${WORKER%worker}searxng 2>&1 | grep -cE \"CAPTCHA|403|429\"" >&2
exit 1
