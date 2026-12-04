#!/usr/bin/env bash
# attempt-11 boundary runbook — attempt-10 boundary + ADR-SDX-037 image assertions.
#
# attempt-11 = attempt-10 + ADR-SDX-037 (two taught-grammar-only levers,
# sdx=True-conditional, flag-off byte-identical):
#   lever 1 — body soft-target (full arm): 'publish_post.body: aim for
#     3,000–6,000; 8,000 is a hard rejection limit, never aim near it.'
#   lever 2 — stance-elicitation: 'your FIRST action is declare_stance'
#     (stance-first on reviewing a proposal/claim).
# The levers are in main (d26050a) but NOT in the image the running worker
# carries (it predates d26050a) — so this runbook's NEW step 4c asserts the
# ADR-SDX-037 taught text is actually in the REBUILT image. A boundary FAIL
# must abort the launch (never burn the slot on the wrong image).
#
# = attempt-10 boundary (validated 2026-12-04) PLUS:
#   * 4c: assert ADR-SDX-037 levers in the worker image (both taught strings
#     present — they are sdx-conditional so flag-off renders without them;
#     the flag-off byte-identical property is pinned by the unit test, this
#     gate proves the levers are actually IN the rebuilt image).
#
# NOTE: this runbook REBUILDS + RECREATES the worker (step 3). It MUST NOT be
# run while a capability job is in flight on the same worker (the P9-1
# decision-2 re-test 0b93a21a) — the forced order is: decision-2 completes,
# THEN this boundary, THEN launch_r11_forum.sh.
#
# Every step is idempotent; safe to re-run once no job is in flight.
set -u
AGORA=/home/rmholston/dev/agora
COMPOSE="docker compose -f $AGORA/deploy/compose.app.yaml"
PG="docker exec agora-app-postgres psql -U agora -d agora -tAc"
PGDBOS="docker exec agora-app-postgres psql -U agora -d agora_dbos -tAc"
FAIL=0

note() { echo "[boundary11] $*"; }
bad()  { echo "[boundary11] FAIL: $*"; FAIL=1; }

echo "=== attempt-11 boundary runbook $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
cd "$AGORA"
set -a; . ./.env.local; set +a

# --- 0. no capability job in flight (the decision-2 re-test shares the worker)
INFLIGHT=$($PG "select count(*) from capability_test_jobs where state in ('accepted','processing')" 2>/dev/null || echo "?")
note "0. in-flight capability_test_jobs=$INFLIGHT"
[ "${INFLIGHT:-9}" -eq 0 ] 2>/dev/null || bad "a capability job is in flight — the worker must be free before this boundary (it recreates the worker)"

# --- 1. round over? ---------------------------------------------------------
LIVE=$(docker exec agora-app-postgres psql -U agora -d agora -tAc \
 "select count(*) from runs where state in ('active','awaiting_operator') and kind='forum_session'" 2>/dev/null || echo "?")
QUEUED=$(docker exec agora-app-postgres psql -U agora -d agora -tAc \
 "select count(*) from activations where state in ('queued','running')" 2>/dev/null || echo "?")
note "1. live forum runs=$LIVE queued/running activations=$QUEUED"
[ "${LIVE:-9}" -eq 0 ] 2>/dev/null || bad "live run still active — wait for the round to end"
[ "${QUEUED:-9}" -eq 0 ] 2>/dev/null || bad "queued/running activations remain — wait or reconcile"

# --- 1.5. residue drain (S23-r7 arm rooms EXEMPT from the test-room drain) --
DRAIN_RUNS=$($PG "update runs set state='failed', stop_reason='test_residual_drain_attempt11' where state in ('active','awaiting_operator') and room_id in (select id from rooms where title !~ 'S23-r7') returning 1" | grep -c . || echo 0)
note "1.5a. failed $DRAIN_RUNS stale nonterminal test runs (S23-r7 arms exempt)"
DRAIN_PTR=$($PG "update rooms set active_run_id=null where title !~ 'S23-r7' and active_run_id is not null returning 1" | grep -c . || echo 0)
note "1.5b. cleared $DRAIN_PTR dangling active_run_id on test rooms"
DROOMS=$($PG "update rooms set archived_at=now() where mode in ('open_forum','hybrid') and archived_at is null and title !~ 'S23-r7' returning 1" | grep -c . || echo 0)
note "1.5c. archived $DROOMS test-residue dynamics rooms"
ARM_TOUCHED=$($PG "select count(*) from rooms where title ~ 'S23-r7' and archived_at is not null and archived_at > now() - interval '5 minutes'" 2>/dev/null || echo "?")
[ "${ARM_TOUCHED:-0}" -eq 0 ] 2>/dev/null || bad "drain touched $ARM_TOUCHED arm rooms (S23-r7) — STOP"
LEFT_RUNS=$($PG "select count(*) from runs r where r.state in ('active','awaiting_operator') and r.room_id in (select id from rooms where title !~ 'S23-r7')" 2>/dev/null || echo "?")
[ "${LEFT_RUNS:-9}" -eq 0 ] 2>/dev/null || bad "$LEFT_RUNS nonterminal test runs remain after drain"

# 1.5d: archive STALE unarchived S23-r7 arm rooms (killed-attempt residue).
OLDARM=$($PG "update rooms set archived_at=now() where title like 'S23-r7%' and archived_at is null returning 1" | grep -c . || echo 0)
note "1.5d. archived $OLDARM stale S23-r7 arm rooms"

# --- 2. drain DBOS ----------------------------------------------------------
DBOS_ROWS=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "2. dbos.workflow_status rows before drain: $DBOS_ROWS"
$PGDBOS "truncate dbos.workflow_status, dbos.workflow_input, dbos.workflow_output, dbos.workflow_events, dbos.workflow_events_history, dbos.workflow_schedules, dbos.notifications cascade" >/dev/null 2>&1 || bad "DBOS TRUNCATE failed"
DBOS_AFTER=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "   dbos.workflow_status rows after drain: $DBOS_AFTER"
[ "${DBOS_AFTER:-9}" -eq 0 ] 2>/dev/null || bad "DBOS drain incomplete"

# --- 3. build the attempt-11 image from HEAD, then recreate ----------------
REV=$(git -C "$AGORA" rev-parse --short HEAD)
note "3a. building image from HEAD=$REV (must carry d26050a ADR-SDX-037)..."
if ! $COMPOSE build api worker >/dev/null 2>&1; then
  echo "[boundary11] FAIL: compose build failed — aborting (do NOT recreate on the stale image)"
  exit 1
fi
note "   image built"
note "3b. recreating stack (worker + searxng co-recreate + api) on the new image..."
$COMPOSE up -d >/dev/null 2>&1 || bad "compose up -d failed"
sleep 15
UP=$(docker ps --filter "name=agora-app" --format '{{.Names}} {{.Status}}' | wc -l)
note "   agora-app containers up: $UP"
[ "${UP:-0}" -ge 3 ] || bad "expected 3-4 agora-app containers up, got $UP"

# --- 4. worker carries all prior ADRs (cumulative gate) ---------------------
CAPS=$(docker exec agora-app-worker sh -c "grep -c 'HARD LENGTH CAPS' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
RAWCAP=$(docker exec agora-app-worker sh -c "grep -c '_success_raw_cap' /app/src/agora/llm/gateway.py" 2>/dev/null || echo "0")
SALV=$(docker exec agora-app-worker sh -c "grep -c 'allow_trailing_closers=True' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
LO26=$(docker exec agora-app-worker sh -c "grep -c 'ADR-SDX-026' /app/src/agora/runtime/workflow.py" 2>/dev/null || echo "0")
GATE26=$(docker exec agora-app-worker sh -c "sed -n '/def _forum_batch_validator/,/^def /p' /app/src/agora/runtime/workflow.py | grep -c 'raw = json.loads'" 2>/dev/null || true)
GATE26=${GATE26:-0}
FA=/app/src/agora/core/forum_actions.py
NEW1200=$(docker exec agora-app-worker sh -c "grep -c 'max_length=1200' $FA" 2>/dev/null || true); NEW1200=${NEW1200:-0}
T1200A=$(docker exec agora-app-worker sh -c "grep -c 'rationale <=1200 chars' $FA" 2>/dev/null || true); T1200A=${T1200A:-0}
T1200B=$(docker exec agora-app-worker sh -c "grep -c \"'rationale' <=1200\" $FA" 2>/dev/null || true); T1200B=${T1200B:-0}
note "4. prior ADRs: caps_line=$CAPS raw_cap=$RAWCAP salvage=$SALV sdx026=$LO26 old_gate=$GATE26 sdx029[1200=$NEW1200 rat_desc=$T1200A rat_caps=$T1200B]"
[ "${CAPS:-0}" -ge 1 ] || bad "worker image lacks the grammar caps line (wrong image?)"
[ "${RAWCAP:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-023 raw cap"
[ "${SALV:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-024 salvage opt-in"
[ "${LO26:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-026 forum-validator lockstep"
[ "${GATE26:-0}" -eq 0 ] || bad "worker image STILL has the outer json.loads gate (ADR-SDX-026 not in the image?)"
[ "${NEW1200:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-029 1200 re-cap (stale?)"
[ "${T1200A:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-029 taught rationale<=1200"

# --- 4c. worker carries ADR-SDX-037 (the two levers) in the built image ------
# Both levers are sdx=True-conditional taught text in forum_actions.py. Each
# appears exactly ONCE in the file (in its `if sdx else ""` block); flag-off
# renders the prompt without them (pinned by the unit test). This gate proves
# the levers are actually IN the rebuilt image — without it, attempt-11 would
# burn the slot measuring the pre-lever grammar.
LEVER1=$(docker exec agora-app-worker sh -c "grep -c 'publish_post.body: aim for 3,000' $FA" 2>/dev/null || true); LEVER1=${LEVER1:-0}
LEVER1B=$(docker exec agora-app-worker sh -c "grep -c 'never aim near it' $FA" 2>/dev/null || true); LEVER1B=${LEVER1B:-0}
LEVER2=$(docker exec agora-app-worker sh -c "grep -c 'your FIRST action is' $FA" 2>/dev/null || true); LEVER2=${LEVER2:-0}
note "4c. ADR-SDX-037: lever1_soft_target=$LEVER1 (hard-limit phrase=$LEVER1B) lever2_stance_first=$LEVER2"
[ "${LEVER1:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-037 lever 1 (body soft-target) — wrong image"
[ "${LEVER1B:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-037 lever 1 hard-limit phrase (partial?)"
[ "${LEVER2:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-037 lever 2 (stance-elicitation) — wrong image"
# The levers are the ONLY 'aim for' / 'FIRST action' text: if a future edit
# adds a duplicate the sdx-conditional structure is broken — pin exact counts.
[ "${LEVER1:-0}" -eq 1 ] || bad "lever 1 appears $LEVER1 times (expected 1 — sdx-conditional structure?)"
[ "${LEVER2:-0}" -eq 1 ] || bad "lever 2 appears $LEVER2 times (expected 1 — sdx-conditional structure?)"

# --- 4d. the API image carries ADR-SDX-033 (forum quality eval columns) -----
S33MET=$(docker exec agora-app-api sh -c "grep -c 'forum_stance_position_diversity' /app/src/agora/eval/metrics.py" 2>/dev/null || true); S33MET=${S33MET:-0}
S33MET2=$(docker exec agora-app-api sh -c "grep -c 'forum_disagreement_rate' /app/src/agora/eval/metrics.py" 2>/dev/null || true); S33MET2=${S33MET2:-0}
S33COL=$(docker exec agora-app-api sh -c "grep -c 'sdx_dynamics_metrics' /app/src/agora/eval/collect.py" 2>/dev/null || true); S33COL=${S33COL:-0}
note "4d. ADR-SDX-033 in api image: metrics[forum_diversity=$S33MET forum_disagreement=$S33MET2] collect[sdx_dynamics_metrics=$S33COL]"
[ "${S33MET:-0}" -ge 1 ] || bad "api image lacks forum_stance_position_diversity (SDX-033 not in the image? — forum_quality section would be blank)"
[ "${S33MET2:-0}" -ge 1 ] || bad "api image lacks forum_disagreement_rate (SDX-033 not in the image?)"
[ "${S33COL:-0}" -ge 1 ] || bad "api image lacks the sdx_dynamics_metrics collect query (SDX-033 not in the image?)"

# --- 5. SearXNG sidecar 200 from INSIDE the worker --------------------------
SIDE=$(docker exec agora-app-worker curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8080/search?q=test&format=json' 2>/dev/null || echo "000")
note "5. in-worker sidecar search: HTTP $SIDE"
[ "$SIDE" = "200" ] || bad "sidecar not 200 from the worker (RERUN-5 trap — co-recreate failed?)"

# --- 6. tripwire open --------------------------------------------------------
TRIP=$(docker logs agora-app-worker 2>&1 | grep "live capability tripwire" | tail -1)
note "6. tripwire: ${TRIP:-<no line — worker not booted live?>}"
echo "$TRIP" | grep -q "open=True" || bad "tripwire not open — live gates failed at worker boot"

# --- 7. usable family=forum capability report --------------------------------
REPORT=$($PG "select count(*) from capability_reports where family='forum' and usable=true" 2>/dev/null || echo "?")
note "7. usable family=forum capability reports: $REPORT"
[ "${REPORT:-0}" -ge 1 ] || bad "no usable forum capability report"

# --- 8. dynamics candidates bounded -----------------------------------------
CANDS=$($PG "select count(*) from rooms r where r.archived_at is null and r.mode in ('open_forum','hybrid') and exists (select 1 from runs run where run.room_id=r.id and (run.state in ('active','awaiting_operator') or (run.ended_at is not null and run.ended_at > now() - interval '1 hour')))" 2>/dev/null || echo "?")
note "8. dynamics candidates (active-or-recent): $CANDS"
[ "${CANDS:-99}" -le 10 ] 2>/dev/null || bad "dynamics candidates $CANDS > 10 — archive dead rooms first"

# --- 9. global_social day-scope not exhausted --------------------------------
SPENT=$($PG "select coalesce((spent->>'tokens')::numeric,0)::bigint from resource_budget_scopes where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1" 2>/dev/null || echo "?")
note "9. global_social tokens spent today: ${SPENT:-?}"
if [ "${SPENT:-0}" != "?" ] && [ "${SPENT:-0}" -gt 0 ] 2>/dev/null; then
  note "   resetting global_social day-scope (prior-soak residue)"
  $PG "update resource_budget_scopes set spent='{}', reserved='{}' where scope_type='global_social' and window_start::date=CURRENT_DATE" >/dev/null 2>&1
fi

echo "=== boundary11 $([ $FAIL -eq 0 ] && echo PASS || echo FAIL) ==="
if [ $FAIL -eq 0 ]; then
  echo "Next: bash ops/benchmarks/section23/launch_r11_forum.sh"
fi
exit $FAIL
