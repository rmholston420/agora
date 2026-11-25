#!/usr/bin/env bash
# v6 clean round (2026-11-25): the first UNCONTAMINATED §23 benchmark launch.
#
# Precedents: v1/v2 = search-era rounds (v2 = round of record, SearXNG healthy
# window); v3 = dead-search contamination (canary absent); v4 = bing junk
# contamination (canary blind to distribution); v5 = PAUSED (3 attempts
# contaminated, ADR-0057 closeout 31a2d46).
#
# v6 differs by construction, not by luck:
#   (1) Tavily keyed search (ADR-0058) — the worker's live provider, verified
#       0-junk live across all 10 agent paraphrase classes.
#   (2) Run-start frame_accepted race fixed (ADR-0059) — v4's chain died on
#       this (panel r2 422, orphan run); the route now returns 202 + live
#       state on a lost race.
#   (3) Distribution-level search gate (ADR-0060) — the preflight probes the
#       worker's REAL provider over 10 agent paraphrases, strict-majority
#       topical, before EVERY launch (not just round start), with the 45-min
#       bounded-wait retry loop in the harness.
#
# 3 arms (solo / panel_no_discussion / full) x 3 repeats = 9 serial runs
# (single :8090 slot — serial by design, §23.2 wall split). At v2 pacing
# (solo 28m / panel 32m / full 36m) the round is ~5-6h of model time + gate
# overhead.
set -u
AGORA=/home/rmholston/dev/agora
LOG="$AGORA/ops/benchmarks/section23/out/v6/clean-round.log"
mkdir -p "$AGORA/ops/benchmarks/section23/out/v6"
exec >>"$LOG" 2>&1
echo "=== v6 clean round start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head: $(git -C "$AGORA" rev-parse --short HEAD) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a
# §23.3: pin the code revision to the tree the worker image was verified to
# carry (image-content hash check at build time), not the host HEAD at collect
# time. Update this when rebuilding the stack for a new round.
export AGORA_EVAL_CODE_REVISION="${AGORA_EVAL_CODE_REVISION:-45dea27}"
AGORA_EVAL_API=http://127.0.0.1:18400 uv run python -m agora.eval.run benchmark \
  --topics "$AGORA/ops/benchmarks/section23/topic_research.yaml" \
  --arms solo,panel_no_discussion,full \
  --repeats 3 \
  --round 6 \
  --api http://127.0.0.1:18400 \
  --token "$AGORA_APP_OPERATOR_TOKEN" \
  --database-url "postgresql+asyncpg://agora:$AGORA_APP_PG_PASSWORD@172.25.0.2:5432/agora" \
  --search-preflight "bash $AGORA/ops/benchmarks/section23/preflight_search.sh" \
  --out "$AGORA/ops/benchmarks/section23/out/v6"
rc=$?
echo "=== v6 clean round harness exit=$rc at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
exit $rc
