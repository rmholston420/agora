#!/usr/bin/env bash
# §23 v7 clean round on mu_d (2026-12-21): first round on Muse-Glimmer-1.5-30B
# (mu_d, PVID 01a29721-bf95-76a8-8029-20747be084c0, §21.5-qualified research
# + forum, usable=True json_object). Supersedes launch_v6.sh, whose pins were
# stale by fire time: AGORA_EVAL_CODE_REVISION 45dea27 (pre-forum-fix) and
# --database-url host 172.25.0.2 (the API container now; postgres is .3).
#
# 3 arms (solo / panel_no_discussion / full) x 3 repeats = 9 serial runs
# (single :8090 slot — serial by design, §23.2 wall split). At v2 pacing
# (solo 28m / panel 32m / full 36m) the round is ~5-6h of model time + gate
# overhead. Pre-flight (ops/research/preflight.py --pvid ... --worker-url
# http://host.docker.internal:8090/v1) was GREEN 2026-12-21 09:02 EST; the
# 12-point pre-GPU-burn double-check cleared (boot 39.7h stable, no stray
# host workers, worker cgroup = docker, searxng 200, image carries the
# forum fix + 100k ceiling, day-caps reset).
#
# PROVIDER CHANGE (ADR-0089, 2026-12-21): merged primary — SearXNG
# (academic APIs) + Forage (browser-rendered SERPs); Tavily exception-only.
# First Tavily fire of this launcher halted on Tavily HTTP 432 (quota);
# solo r0/r1 completed on Tavily. This fire runs on the merged primary —
# distribution gate verified PASS 10/10 relevant against the deployed
# instance before fire. Rounds v4-v6 were Tavily; v7 merged-primary is a
# declared comparability caveat.
#
# Runs in a subshell so the exported DB/secret env cannot leak into the
# persistent agent shell (pre-GPU-burn checklist pt.2). flock prevents a
# second concurrent round.
(
  set -euo pipefail
  AGORA="$HOME/dev/agora"
  cd "$AGORA"

  # Fail closed: the pin must be an ancestor of HEAD, and the backend tree
  # must be the one the worker image was verified to carry. deploy/
  # compose.app.yaml env-only changes (e.g. ADR-0087 provider flip) are
  # allowed — they need no image rebuild.
  if ! git merge-base --is-ancestor ad17202 HEAD; then
    echo "ABORT: pinned ad17202 is not an ancestor of HEAD" >&2
    exit 2
  fi
  if [ -n "$(git diff --name-only ad17202 HEAD -- backend/ frontend/ | grep -v '^$')" ]; then
    echo "ABORT: backend/frontend changed since pinned ad17202" >&2
    exit 2
  fi

  exec 9>"$AGORA/ops/benchmarks/section23/.launch.lock"
  flock -n 9 || { echo "ABORT: another §23 launch holds .launch.lock" >&2; exit 2; }

  set -a && . "$AGORA/.env.local" && set +a
  # .env.local carries the COMPOSE hostname http://searxng:8080, which the
  # host-side cmd_benchmark collect_all() rejects at load_settings() SEC-4
  # (v7 died there after all 9 runs completed — no CSV written). The real
  # search happens inside the worker (loopback pin); host settings only
  # need a SEC-4-passing value.
  export AGORA_SEARXNG_URL=http://127.0.0.1:8080
  mkdir -p "$AGORA/ops/benchmarks/section23/out/v7"

  # Day-cap reset (2026-12-21 decision): the shared global/room 200k UTC-day
  # social caps are a per-day ceiling, not a run budget — a round fired
  # after earlier smoke traffic hits budget.scope_exhausted mid-round
  # (re-smoke attempt 6 spent 176,497/200k before the next reservation).
  # Reset ONLY today's social scopes; fail closed if the reset does not run.
  PGPASSWORD="$AGORA_APP_PG_PASSWORD" docker exec -e PGPASSWORD="$AGORA_APP_PG_PASSWORD" \
    agora-app-postgres psql -U agora -d agora -v ON_ERROR_STOP=1 -tAc \
    "UPDATE resource_budget_scopes SET spent='{}', reserved='{}'
     WHERE scope_type IN ('global_social','room_social','agent_social')
       AND window_start::date = CURRENT_DATE;" \
    | tee "$AGORA/ops/benchmarks/section23/out/v7/daycap-reset.log" || {
      echo "ABORT: social day-cap reset failed" >&2; exit 2; }

  # §23.3: pin the code revision to the tree the worker image was verified to
  # carry (backend identical through ad17202, the four v7-yield-diag fixes
  # b3f4099/ea8e6c6/db48850/ad17202 verified in the running worker image
  # via probe 9), not the host HEAD at collect time.
  export AGORA_EVAL_CODE_REVISION="ad17202"

  # Resolve the packaged postgres IP dynamically (compose reassigns .2/.3/.4
  # across recreates — never hardcode it).
  PG_IP="$(docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{if eq $k "agora-app_agora-app-net"}}{{$v.IPAddress}}{{end}}{{end}}' agora-app-postgres)"
  [ -n "$PG_IP" ] || { echo "ABORT: could not resolve agora-app-postgres IP" >&2; exit 2; }
  echo "postgres IP: $PG_IP"

  # Fail closed on search: distribution-level gate before every launch
  # (ADR-0057/0059), canonical probe in the worker.
  bash "$AGORA/ops/benchmarks/section23/preflight_search.sh" || {
    echo "ABORT: search preflight failed at round start" >&2; exit 2; }

  mkdir -p "$AGORA/ops/benchmarks/section23/out/v7"
  cd "$AGORA/backend"
  AGORA_EVAL_API=http://127.0.0.1:18400 uv run python -m agora.eval.run benchmark \
    --topics "$AGORA/ops/benchmarks/section23/topic_research.yaml" \
    --arms solo,panel_no_discussion,full \
    --repeats 3 \
    --round 7 \
    --api http://127.0.0.1:18400 \
    --token "$AGORA_APP_OPERATOR_TOKEN" \
    --profile-id 01a29721-bf95-76a8-8029-20747be084c0 \
    --database-url "postgresql+asyncpg://agora:${AGORA_APP_PG_PASSWORD}@${PG_IP}:5432/agora" \
    --search-preflight "bash $AGORA/ops/benchmarks/section23/preflight_search.sh" \
    --out "$AGORA/ops/benchmarks/section23/out/v7" 2>&1 \
    | tee "$AGORA/ops/benchmarks/section23/out/v7/clean-round.log"
)
