#!/usr/bin/env bash
# ADR-0057/ADR-0059: §23 benchmark DISTRIBUTION-level search gate (preflight).
#
# ADR-0057 (v3/v4/v5) proved a SINGLE paper-shaped canary is STRUCTURALLY BLIND
# to the agent paraphrase distribution: the canary passed while the model's
# long topical queries were served query-irrelevant junk (dictionary defs of
# the first word, "Multi — one task" product pages), so a launched round
# ingested 0 usable sources (v4) — the count check passed and the launch went
# through. The fix: probe a REPRESENTATIVE SET of agent-style paraphrase
# queries and require a MAJORITY to return topical results — a distribution
# check, not a single-point check.
#
# The probe runs INSIDE the worker, through the worker's ACTUAL search
# provider — build_search_provider(load_settings()) (Tavily + operator key +
# hardened fetcher, or SearXNG, or fake). Testing the same surface the agents
# call at runtime is the whole point: the previous gate curl'd SearXNG
# directly, which went stale the moment the worker moved to Tavily.
#
# Exit codes (from agora.eval.search_gate_probe):
#   0 — PASS (>= strict-majority of queries topical)
#   1 — FAIL (fewer topical; junk/empty majority)
#   2 — DEAD (every probe hit a provider transport failure)
# `cmd_benchmark` (--search-preflight) aborts the round on any non-zero exit.
set -euo pipefail

WORKER="${AGORA_SEARCH_WORKER:-agora-app-worker}"
# Optional retarget: a topic-specific query list (JSON: [..] or {queries:[..]}),
# copied into the worker first (the file is host-side; ops/ is not in the image).
QUERIES_FILE="${AGORA_SEARCH_GATE_QUERIES:-}"
ARGS=()
if [ -n "${QUERIES_FILE}" ]; then
    cp "${QUERIES_FILE}" /tmp/.search_gate_queries.json
    ARGS+=("--queries" "/tmp/.search_gate_queries.json")
fi
# Cheap-subset override (the mid-run monitor probes fewer queries per 5-min tick
# to bound Tavily call volume): probe only the first N of the distribution.
MAX_QUERIES="${AGORA_SEARCH_GATE_MAX_QUERIES:-}"
if [ -n "${MAX_QUERIES}" ]; then
    ARGS+=("--max-queries" "${MAX_QUERIES}")
fi
if [ "$#" -ge 1 ]; then
    # A positional override is a min-relevant count (back-compat with callers).
    ARGS+=("--min-relevant" "$1")
fi

echo "search-gate: distribution probe inside ${WORKER} (provider = worker's live build_search_provider)" >&2
rc=0
# `|| rc=$?` so the probe's non-zero verdict doesn't trip `set -e` early.
out=$(docker exec "${WORKER}" python -m agora.eval.search_gate_probe "${ARGS[@]}" 2>&1) || rc=$?
if [ -n "${QUERIES_FILE}" ]; then
    docker exec "${WORKER}" rm -f /tmp/.search_gate_queries.json
fi
echo "$out" >&2
if [ "${rc}" -eq 0 ]; then
    echo "search-gate: PASS — distribution is topical; round may launch." >&2
    exit 0
fi
echo "search-gate: FAIL (rc=${rc}) — search distribution is not usable; DO NOT launch." >&2
exit "${rc}"
