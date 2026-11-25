#!/usr/bin/env bash
# ADR-0057 (v5): mid-run search-health monitor. The launch preflight only
# guards round start; v4 showed bing can degrade MID-SESSION (server-side
# per-query junk after ~250 searches — 4/5 repeated topic queries returned
# unrelated pages: NCBI/Hampton Inn/Yelp/H-E-B). This monitor re-runs the
# relevance-aware canary every 5 min for up to 4h and logs each result so a
# mid-round regression is attributable (timestamp + run window).
set -u
LOG="/home/rmholston/dev/agora/ops/benchmarks/section23/out/v5/search_monitor.log"
PREFLIGHT="bash /home/rmholston/dev/agora/ops/benchmarks/section23/preflight_search.sh"
mkdir -p "$(dirname "$LOG")"
# v5 runs ~3h at v2 pacing, + bounded search-gate waits (bing degradation
# windows are 10-30 min). 6h covers the round with margin.
DEADLINE=$(( $(date +%s) + 21600 ))
n=0
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  n=$((n+1))
  if out=$($PREFLIGHT 2>&1); then rc=0; else rc=$?; fi
  echo "$(date '+%Y-%m-%d %H:%M:%S') probe#${n} rc=$rc :: $out" >>"$LOG"
  sleep 300
done
echo "$(date '+%Y-%m-%d %H:%M:%S') monitor finished (${n} probes)" >>"$LOG"
