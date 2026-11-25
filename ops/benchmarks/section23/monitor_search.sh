#!/usr/bin/env bash
# ADR-0057/ADR-0059: mid-run search-health monitor (distribution gate, cheap
# subset). The launch preflight guards round start; v4 showed bing could
# degrade MID-SESSION (per-query junk after ~250 searches). This monitor
# re-runs the DISTRIBUTION gate every 5 min for up to 6h and logs each result
# so a mid-round regression is attributable (timestamp + run window).
#
# To bound Tavily call volume on the 5-min cadence, the monitor probes a cheap
# 5-query subset (AGORA_SEARCH_GATE_MAX_QUERIES=5) — the verdict's strict
# majority of 5 is 3 topical. The preflight (full 10-query distribution) is
# what actually gates the launch; this is a regression detector, not the gate.
set -u
LOG="/home/rmholston/dev/agora/ops/benchmarks/section23/out/v5/search_monitor.log"
mkdir -p "$(dirname "$LOG")"
DEADLINE=$(( $(date +%s) + 21600 ))
n=0
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  n=$((n+1))
  if out=$(AGORA_SEARCH_GATE_MAX_QUERIES=5 bash /home/rmholston/dev/agora/ops/benchmarks/section23/preflight_search.sh 2>&1); then rc=0; else rc=$?; fi
  echo "$(date '+%Y-%m-%d %H:%M:%S') probe#${n} rc=$rc :: $out" >>"$LOG"
  sleep 300
done
echo "$(date '+%Y-%m-%d %H:%M:%S') monitor finished (${n} probes)" >>"$LOG"
