#!/usr/bin/env bash
# attempt-8 boundary runbook — the round-end handoff as one script.
#
# attempt-8 = attempt-7 + ADR-SDX-026 (forum validator lockstep): the forum
# validator passes the malformed string straight to parse_forum_batch so the
# ADR-SDX-024 trailing-closer salvage is REACHABLE in the production retry
# loop (attempt-7 proved it was dead code behind the old json.loads gate:
# 5/5 solo invalids were attempt-1->attempt-2 REPAIR recoveries of shapes
# parse_forum_batch rescues directly). attempt-7 stays a clean caps +
# raw-cap measurement (its image provably carries no ADR-SDX-026); attempt-8
# isolates the salvage's contribution on top.
#
# = attempt-7 boundary PLUS:
#   * step 4: also asserts the worker image carries ADR-SDX-026
#     (workflow.py marker present AND the old outer json.loads gate ABSENT
#      from _forum_batch_validator)
#
# attempt-7 = the FIRST CLEAN re-run after the attempt-6 invalidation. The
# leaked `.env.local` env (packaged DB URLs) let the full test suite run
# against the packaged benchmark DB; its `test_isolation` teardown swept the
# solo + full arms and left 75 test rooms / 48 dangling active_run_id / 17
# stale active test runs. This runbook = the validated attempt-6 boundary
# PLUS:
#   * step 1.5: incident drain — fail stale test runs, clear dangling
#     active_run_id, archive test-residue dynamics rooms (S23-r7 arms exempt)
#   * step 4: also asserts the worker image carries ADR-SDX-024
#     (trailing-closers salvage, allow_trailing_closers=True)
#
# attempt-7 image = HEAD (caps line + raw-cap line + §19.2 note +
# ADR-SDX-024 trailing-closers salvage). A/B: attempt-5 (none of these) vs
# attempt-7 (all).
#
# Every step is idempotent; safe to re-run.
#   1. confirm the round is actually over (no live run, no queued/running activations)
#   2. drain DBOS (packaged agora_dbos) — the CRITICAL-OPS rule
#   3. recreate the stack on the current image (worker + searxng CO-recreate —
#      network_mode: service:worker, the RERUN-5 sidecar trap) + api
#   4. verify the new worker carries ADR-SDX-022 (image-content check)
#   5. verify the SearXNG sidecar is 200 FROM INSIDE the worker
#   6. verify the tripwire is open (the §21.5 boot probe ran with live gates)
#   7. verify the usable family=forum capability report still exists
#   8. verify dynamics candidates are bounded (dead test rooms archived)
#   9. verify budgets: global_social day-scope not exhausted (reset if needed)
#
# After this passes:  bash launch_r7_forum.sh   (attempt-6)
# Then:               the diff harness (r7_invalids_diff.py) for the after-column.
set -u
AGORA=/home/rmholston/dev/agora
COMPOSE="docker compose -f $AGORA/deploy/compose.app.yaml"
PG="docker exec agora-app-postgres psql -U agora -d agora -tAc"
PGDBOS="docker exec agora-app-postgres psql -U agora -d agora_dbos -tAc"
FAIL=0

note() { echo "[boundary] $*"; }
bad()  { echo "[boundary] FAIL: $*"; FAIL=1; }

echo "=== attempt-8 boundary runbook $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
cd "$AGORA"
set -a; . ./.env.local; set +a

# --- 1. round over? ---------------------------------------------------------
# run_state: active|awaiting_operator|completed|failed. activation_state:
# queued|running|completed|failed|cancelled|rejected_epoch. "Live" = nonterminal.
LIVE=$(docker exec agora-app-postgres psql -U agora -d agora -tAc \
 "select count(*) from runs where state in ('active','awaiting_operator') and kind='forum_session'" 2>/dev/null || echo "?")
QUEUED=$(docker exec agora-app-postgres psql -U agora -d agora -tAc \
 "select count(*) from activations where state in ('queued','running')" 2>/dev/null || echo "?")
note "1. live forum runs=$LIVE queued/running/dispatched activations=$QUEUED"
[ "${LIVE:-9}" -eq 0 ] 2>/dev/null || bad "live run still active — wait for the round to end"
[ "${QUEUED:-9}" -eq 0 ] 2>/dev/null || bad "queued/running activations remain — wait or reconcile"

# --- 1.5. INCIDENT drain (2026-12-02 attempt-6 residue) --------------------
# The env leak let the test suite hit this DB; its teardown left stale test
# runs, dangling active_run_id, and 75 test dynamics rooms. Drain ALL of it,
# with the S23-r7 arm rooms exempt (they are the benchmark rooms, never test).
DRAIN_RUNS=$($PG "update runs set state='failed', stop_reason='test_residual_drain_attempt8' where state in ('active','awaiting_operator') and room_id in (select id from rooms where title !~ 'S23-r7') returning 1" | grep -c . || echo 0)
note "1.5a. failed $DRAIN_RUNS stale nonterminal test runs (S23-r7 arms exempt)"
DRAIN_PTR=$($PG "update rooms set active_run_id=null where title !~ 'S23-r7' and active_run_id is not null returning 1" | grep -c . || echo 0)
note "1.5b. cleared $DRAIN_PTR dangling active_run_id on test rooms"
DROOMS=$($PG "update rooms set archived_at=now() where mode in ('open_forum','hybrid') and archived_at is null and title !~ 'S23-r7' returning 1" | grep -c . || echo 0)
note "1.5c. archived $DROOMS test-residue dynamics rooms (84 -> ~9)"
# The drain's UPDATE carries `title !~ 'S23-r7'`, so it CANNOT touch arm
# rooms; this guard is defense-in-depth against a typo in that exemption.
# It only looks at archives made in the last 5 minutes (i.e. by THIS
# runbook) — a same-day archive from an earlier attempt/teardown is not a
# drain touch (false positive caught 2026-12-03: the killed attempt-7
# first launch archived its 002814 rooms hours before this boundary).
ARM_TOUCHED=$($PG "select count(*) from rooms where title ~ 'S23-r7' and archived_at is not null and archived_at > now() - interval '5 minutes'" 2>/dev/null || echo "?")
[ "${ARM_TOUCHED:-0}" -eq 0 ] 2>/dev/null || bad "drain touched $ARM_TOUCHED arm rooms (S23-r7) — STOP"
LEFT_RUNS=$($PG "select count(*) from runs r where r.state in ('active','awaiting_operator') and r.room_id in (select id from rooms where title !~ 'S23-r7')" 2>/dev/null || echo "?")
[ "${LEFT_RUNS:-9}" -eq 0 ] 2>/dev/null || bad "$LEFT_RUNS nonterminal test runs remain after drain"

# --- 2. drain DBOS ----------------------------------------------------------
DBOS_ROWS=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "2. dbos.workflow_status rows before drain: $DBOS_ROWS"
$PGDBOS "truncate dbos.workflow_status, dbos.workflow_input, dbos.workflow_output, dbos.workflow_events, dbos.workflow_events_history, dbos.workflow_schedules, dbos.notifications cascade" >/dev/null 2>&1 || bad "DBOS TRUNCATE failed"
DBOS_AFTER=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "   dbos.workflow_status rows after drain: $DBOS_AFTER"
[ "${DBOS_AFTER:-9}" -eq 0 ] 2>/dev/null || bad "DBOS drain incomplete"

# --- 3. build the attempt-6 image from HEAD, then recreate ------------------
# The launcher (launch_r7_forum.sh) does NOT build — it runs the driver in
# the api container from whatever image is present. HEAD carries
# ADR-SDX-023 (success-path raw cap, e74a529) on top of ADR-SDX-022; without
# this the attempt-6 round would run on the pre-fix image and the 20k cap
# would confound the before/after again. Build is CPU-only (zero :8090 load)
# and must precede the co-recreate so the new image is what `up -d` pulls.
REV=$(git -C "$AGORA" rev-parse --short HEAD)
note "3a. building image from HEAD=$REV ..."
if ! $COMPOSE build api worker >/dev/null 2>&1; then
  echo "[boundary] FAIL: compose build failed — aborting (do NOT recreate on the stale image)"
  exit 1
fi
note "   image built"
note "3b. recreating stack (worker + searxng co-recreate + api) on the new image..."
$COMPOSE up -d >/dev/null 2>&1 || bad "compose up -d failed"
sleep 12
UP=$(docker ps --filter "name=agora-app" --format '{{.Names}} {{.Status}}' | wc -l)
note "   agora-app containers up: $UP"
[ "${UP:-0}" -ge 3 ] || bad "expected 3-4 agora-app containers up, got $UP"

# --- 4. worker carries ADR-SDX-022 + ADR-SDX-023 -----------------------------
CAPS=$(docker exec agora-app-worker sh -c "grep -c 'HARD LENGTH CAPS' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
NOTE=$(docker exec agora-app-worker sh -c "grep -c 'gpu_coverage_note' /app/src/agora/eval/export.py" 2>/dev/null || echo "0")
RAWCAP=$(docker exec agora-app-worker sh -c "grep -c '_success_raw_cap' /app/src/agora/llm/gateway.py" 2>/dev/null || echo "0")
SALV=$(docker exec agora-app-worker sh -c "grep -c 'allow_trailing_closers=True' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
LO26=$(docker exec agora-app-worker sh -c "grep -c 'ADR-SDX-026' /app/src/agora/runtime/workflow.py" 2>/dev/null || echo "0")
GATE26=$(docker exec agora-app-worker sh -c "sed -n '/def _forum_batch_validator/,/^def /p' /app/src/agora/runtime/workflow.py | grep -c 'raw = json.loads'" 2>/dev/null || true)
GATE26=${GATE26:-0}
note "4. worker ADR-SDX-022/023/024/026: HARD LENGTH CAPS=$CAPS gpu_coverage_note=$NOTE _success_raw_cap=$RAWCAP salvage_optin=$SALV sdx026_marker=$LO26 old_gate_in_forum_validator=$GATE26"
[ "${CAPS:-0}" -ge 1 ] || bad "worker image lacks the grammar caps line (wrong image?)"
[ "${NOTE:-0}" -ge 1 ] || bad "worker image lacks the §19.2 coverage note (wrong image?)"
[ "${RAWCAP:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-023 raw cap (build didn't carry e74a529?)"
[ "${SALV:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-024 trailing-closers opt-in (build didn't carry a1a57d2?)"
[ "${LO26:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-026 forum-validator lockstep (build didn't carry 5fdedd7?)"
[ "${GATE26:-0}" -eq 0 ] || bad "worker image STILL has the outer json.loads gate in _forum_batch_validator (ADR-SDX-026 not in the image?)"

# --- 5. SearXNG sidecar 200 from INSIDE the worker --------------------------
SIDE=$(docker exec agora-app-worker curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8080/search?q=test&format=json' 2>/dev/null || echo "000")
note "5. in-worker sidecar search: HTTP $SIDE"
[ "$SIDE" = "200" ] || bad "sidecar not 200 from the worker (RERUN-5 trap — co-recreate failed?)"

# --- 6. tripwire open --------------------------------------------------------
# The §21.5 boot probe runs at worker boot (AGORA_LIVE_DISPATCH=true in the
# packaged compose); its verdict is the boot log line
# "live capability tripwire: open=True (endpoint=...)" — in-memory state, no API field.
TRIP=$(docker logs agora-app-worker 2>&1 | grep "live capability tripwire" | tail -1)
note "6. tripwire: ${TRIP:-<no line — worker not booted live?>}"
echo "$TRIP" | grep -q "open=True" || bad "tripwire not open — live gates failed at worker boot (check worker log for live_not_authorized / no capability report)"

# --- 7. usable family=forum capability report --------------------------------
REPORT=$($PG "select count(*) from capability_reports where family='forum' and usable=true" 2>/dev/null || echo "?")
note "7. usable family=forum capability reports: $REPORT"
[ "${REPORT:-0}" -ge 1 ] || bad "no usable forum capability report — run the capability test before launch"

# --- 8. dynamics candidates bounded -----------------------------------------
# Mirror the production predicate (dynamics_recompute.dynamics_session_recent,
# ADR-SDX-016): a non-archived room is a candidate iff it has a run that is
# active/awaiting_operator OR recently closed (ended_at within 1h). This is
# runs-based, NOT rooms.status — keep it in lockstep with the code.
CANDS=$($PG "select count(*) from rooms r where r.archived_at is null and r.mode in ('open_forum','hybrid') and exists (select 1 from runs run where run.room_id=r.id and (run.state in ('active','awaiting_operator') or (run.ended_at is not null and run.ended_at > now() - interval '1 hour')))" 2>/dev/null || echo "?")
note "8. dynamics candidates (active-or-recent): $CANDS"
[ "${CANDS:-99}" -le 10 ] 2>/dev/null || bad "dynamics candidates $CANDS > 10 — archive dead test rooms first (scripts/dev_db_sweep.py analogue for the packaged DB)"

# --- 9. global_social day-scope not exhausted --------------------------------
# Budget columns: scope_type/scope_key; spent is a JSONB float under 'tokens'.
SPENT=$($PG "select coalesce((spent->>'tokens')::numeric,0)::bigint from resource_budget_scopes where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1" 2>/dev/null || echo "?")
note "9. global_social tokens spent today: ${SPENT:-?}"
if [ "${SPENT:-0}" != "?" ] && [ "${SPENT:-0}" -gt 0 ] 2>/dev/null; then
  note "   resetting global_social day-scope (soak residue)"
  $PG "update resource_budget_scopes set spent='{}', reserved='{}' where scope_type='global_social' and window_start::date=CURRENT_DATE" >/dev/null 2>&1
fi

echo "=== boundary runbook $([ $FAIL -eq 0 ] && echo PASS || echo FAIL) ==="
if [ $FAIL -eq 0 ]; then
  echo "Next: bash ops/benchmarks/section23/launch_r7_forum.sh"
fi
exit $FAIL
