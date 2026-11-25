#!/usr/bin/env bash
# ADR-0057/ADR-0059: mid-run search-health monitor (distribution gate, cheap
# subset). The launch preflight guards round start; v4 showed bing could
# degrade MID-SESSION (per-query junk after ~250 searches). This monitor
# re-runs the DISTRIBUTION gate every 10 min for up to 14h and logs each
# result so a mid-round regression is attributable (timestamp + run window).
#
# To bound Tavily call volume on the 10-min cadence, the monitor probes a
# cheap 3-query subset (AGORA_SEARCH_GATE_MAX_QUERIES=3) — the verdict's
# strict majority of 3 is 2 topical. The preflight (full 10-query
# distribution) is what actually gates each launch; this is a regression
# detector, not the gate. 3 queries x 10-min cadence x 14h ~= 252 calls —
# cheap.
set -u
LOG="/home/rmholston/dev/agora/ops/benchmarks/section23/out/v6/search_monitor.log"
mkdir -p "$(dirname "$LOG")"
# 9 serial runs at v2 pacing (17-36 min each) + gate waits: 14h covers the
# round with margin.
DEADLINE=$(( $(date +%s) + 50400 ))
n=0
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  n=$((n+1))
  if out=$(AGORA_SEARCH_GATE_MAX_QUERIES=3 bash /home/rmholston/dev/agora/ops/benchmarks/section23/preflight_search.sh 2>&1); then rc=0; else rc=$?; fi
  echo "$(date '+%Y-%m-%d %H:%M:%S') probe#${n} rc=$rc :: $out" >>"$LOG"
  sleep 600
done
echo "$(date '+%Y-%m-%d %H:%M:%S') monitor finished (${n} probes)" >>"$LOG"
