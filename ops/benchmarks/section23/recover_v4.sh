#!/usr/bin/env bash
# v4 recovery (2026-11-25): the chain died on a 1/6 run-start race (panel r2)
# and never launched the full arm. The "failed" panel r2 (01a2112a-e8e3) is
# actually ALIVE and valid (app started it via the phase-exit driver). This
# script: (1) waits for that orphan to go terminal, then (2) launches the full
# arm (3 repeats) via the harness with the ADR-0057 search preflight. Serial by
# design — the orphan holds the single :8090 slot until it finishes.
set -u
AGORA=/home/rmholston/dev/agora
ORPHAN_RUN=01a2112a-e8e3-7e7e-86f4-bacb82f4a679
LOG="$AGORA/ops/benchmarks/section23/out/v4/recover.log"
mkdir -p "$AGORA/ops/benchmarks/section23/out/v4"
exec >>"$LOG" 2>&1
echo "=== recover_v4 start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

PG="docker exec agora-app-postgres psql -U agora -d agora -tA"
echo "waiting for orphan panel r2 ($ORPHAN_RUN) to go terminal ..."
DEADLINE=$(( $(date +%s) + 7200 ))
STATE=""
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  STATE=$($PG -c "select state from agora.runs where id='$ORPHAN_RUN'")
  case "$STATE" in
    completed|failed|cancelled|interrupted|awaiting_operator) break ;;
  esac
  sleep 60
done
echo "orphan panel r2 terminal state: '$STATE' at $(date '+%H:%M:%S %Z')"

# Full arm is a debate (chair frames) -> has_frame False at start -> immune to
# the frame_accepted race. Launch via the harness, same arm/repeat/round.
cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a
echo "=== launching full arm (3 repeats) at $(date '+%H:%M:%S %Z') ==="
AGORA_EVAL_API=http://127.0.0.1:18400 uv run python -m agora.eval.run benchmark \
  --topics "$AGORA/ops/benchmarks/section23/topic_research.yaml" \
  --arms full \
  --repeats 3 \
  --round 4 \
  --api http://127.0.0.1:18400 \
  --token "$AGORA_APP_OPERATOR_TOKEN" \
  --database-url "postgresql+asyncpg://agora:$AGORA_APP_PG_PASSWORD@172.25.0.2:5432/agora" \
  --search-preflight "bash $AGORA/ops/benchmarks/section23/preflight_search.sh" \
  --out "$AGORA/ops/benchmarks/section23/out/v4-full"
rc=$?
echo "=== full arm harness exit=$rc at $(date '+%H:%M:%S %Z') ==="
exit $rc
