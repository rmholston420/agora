#!/usr/bin/env bash
# attempt-15 boundary runbook — attempt-14 boundary + ADR-SDX-039 Lever 3 (truncation salvage).
# (stance-independence clause) image assertion.
#
# attempt-15 = attempt-13 boundary (drain / DBOS / build-from-HEAD / recreate)
# PLUS the attempt-15 lever check:
#   STANCE-INDEPENDENCE CLAUSE (the single NEW lever this round) — a static
#   sentence in the sdx-only stance_rules block of forum_action_schema_text
#   (the ADR-SDX-037 lever-2 surface). It is CODE, not a runtime flag: the
#   single-variable discipline vs r13 is carried by the code PIN (c644c1f
#   contains the clause; the r13 image at cff1ab3 does not), so this boundary
#   asserts the clause IS in the rebuilt worker image (L3 = 1 occurrence) and
#   that the ADR-SDX-037 first-action line it stacks on (L2 = 1) survives.
#   Both salvage flags (r12 prefix + r13 schema) STAY ON — carried from r13,
#   not variables; re-asserted unchanged.
#
# NOTE: this runbook REBUILDS + RECREATES the worker (step 3) with BOTH
# salvage flags ON. It MUST NOT be run while a capability job is in flight on
# the same worker.
#
# Every step is idempotent; safe to re-run once no job is in flight.
set -u
AGORA=/home/rmholston/dev/agora
COMPOSE="docker compose -f $AGORA/deploy/compose.app.yaml"
PG="docker exec agora-app-postgres psql -U agora -d agora -tAc"
PGDBOS="docker exec agora-app-postgres psql -U agora -d agora_dbos -tAc"
FAIL=0

note() { echo "[boundary15] $*"; }
bad()  { echo "[boundary15] FAIL: $*"; FAIL=1; }

echo "=== attempt-15 boundary runbook $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
cd "$AGORA"
set -a; . ./.env.local; set +a

# --- ADR-SDX-039 (attempt-13, UNCHANGED): schema salvage stays ON ----------------
export AGORA_FORUM_SCHEMA_SALVAGE=true
# ADR-SDX-038 (r12, UNCHANGED): the prefix salvage stays ON.
export AGORA_FORUM_PREFIX_SALVAGE=true
# ADR-SDX-039 (attempt-15, THE ONE NEW LEVER): the truncation salvage flips ON.
# Single-variable discipline vs r14: this is the ONLY flag that changes.
export AGORA_FORUM_TRUNCATE_SALVAGE=true

# --- 0. no capability job in flight -----------------------------------------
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

# --- 1.5. residue drain (S23-r7 arm rooms EXEMPT from the test-room drain) ---
ARMSNAP_A=$(mktemp)
ARMSNAP_B=$(mktemp)
$PG "select title || '|' || coalesce(archived_at::text, 'NULL') from rooms where title ~ 'S23-r7' order by title" > "$ARMSNAP_A"
DRAIN_RUNS=$($PG "update runs set state='failed', stop_reason='test_residual_drain_attempt14' where state in ('active','awaiting_operator') and room_id in (select id from rooms where title !~ 'S23-r7') returning 1" | grep -c . || echo 0)
note "1.5a. failed $DRAIN_RUNS stale nonterminal test runs (S23-r7 arms exempt)"
DRAIN_PTR=$($PG "update rooms set active_run_id=null where title !~ 'S23-r7' and active_run_id is not null returning 1" | grep -c . || echo 0)
note "1.5b. cleared $DRAIN_PTR dangling active_run_id on test rooms"
DROOMS=$($PG "update rooms set archived_at=now() where mode in ('open_forum','hybrid') and archived_at is null and title !~ 'S23-r7' returning 1" | grep -c . || echo 0)
note "1.5c. archived $DROOMS test-residue dynamics rooms"
# Guard (placed BEFORE 1.5d's intentional arm archive): the GENERAL drain must
# not have touched any arm room — a change here means the exemption regex broke.
$PG "select title || '|' || coalesce(archived_at::text, 'NULL') from rooms where title ~ 'S23-r7' order by title" > "$ARMSNAP_B"
if ! diff -q "$ARMSNAP_A" "$ARMSNAP_B" >/dev/null 2>&1; then
  bad "drain touched an S23-r7 arm room (exemption regex broken) — STOP"
fi
rm -f "$ARMSNAP_A" "$ARMSNAP_B"
LEFT_RUNS=$($PG "select count(*) from runs r where r.state in ('active','awaiting_operator') and r.room_id in (select id from rooms where title !~ 'S23-r7')" 2>/dev/null || echo "?")
[ "${LEFT_RUNS:-9}" -eq 0 ] 2>/dev/null || bad "$LEFT_RUNS nonterminal test runs remain after drain"

# 1.5d: archive STALE unarchived S23-r7 arm rooms (killed-attempt residue).
OLDARM=$($PG "update rooms set archived_at=now() where title like 'S23-r7%' and archived_at is null returning 1" | grep -c . || echo 0)
note "1.5d. archived $OLDARM stale S23-r7 arm rooms"

# --- 2. drain DBOS -----------------------------------------------------------
DBOS_ROWS=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "2. dbos.workflow_status rows before drain: $DBOS_ROWS"
$PGDBOS "truncate dbos.workflow_status, dbos.workflow_input, dbos.workflow_output, dbos.workflow_events, dbos.workflow_events_history, dbos.workflow_schedules, dbos.notifications cascade" >/dev/null 2>&1 || bad "DBOS TRUNCATE failed"
DBOS_AFTER=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "   dbos.workflow_status rows after drain: $DBOS_AFTER"
[ "${DBOS_AFTER:-9}" -eq 0 ] 2>/dev/null || bad "DBOS drain incomplete"

# --- 3. build the attempt-15 image from HEAD, then recreate (both salvages ON)
REV=$(git -C "$AGORA" rev-parse --short HEAD)
note "3a. building image from HEAD=$REV (must carry c644c1f ADR-SDX-039 Lever 3 truncation salvage (Lever 2 clause carried))..."
if ! $COMPOSE build api worker >/dev/null 2>&1; then
  echo "[boundary15] FAIL: compose build failed — aborting (do NOT recreate on the stale image)"
  exit 1
fi
note "   image built"
note "3b. recreating stack (worker + searxng co-recreate + api) with AGORA_FORUM_SCHEMA_SALVAGE=$AGORA_FORUM_SCHEMA_SALVAGE AGORA_FORUM_PREFIX_SALVAGE=$AGORA_FORUM_PREFIX_SALVAGE..."
$COMPOSE up -d >/dev/null 2>&1 || bad "compose up -d failed"
sleep 15
UP=$(docker ps --filter "name=agora-app" --format '{{.Names}} {{.Status}}' | wc -l)
note "   agora-app containers up: $UP"
[ "${UP:-0}" -ge 3 ] || bad "expected 3-4 agora-app containers up, got $UP"

# --- 4. worker carries all prior ADRs (cumulative gate) -----------------------
CAPS=$(docker exec agora-app-worker sh -c "grep -c 'HARD LENGTH CAPS' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
RAWCAP=$(docker exec agora-app-worker sh -c "grep -c '_success_raw_cap' /app/src/agora/llm/gateway.py" 2>/dev/null || echo "0")
SALV=$(docker exec agora-app-worker sh -c "grep -c 'allow_trailing_closers=True' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
LO26=$(docker exec agora-app-worker sh -c "grep -c 'ADR-SDX-026' /app/src/agora/runtime/workflow.py" 2>/dev/null || echo "0")
GATE26=$(docker exec agora-app-worker sh -c "sed -n '/def _forum_batch_validator/,/^def /p' /app/src/agora/runtime/workflow.py | grep -c 'raw = json.loads'" 2>/dev/null || true)
GATE26=${GATE26:-0}
FA=/app/src/agora/core/forum_actions.py
NEW1200=$(docker exec agora-app-worker sh -c "grep -c 'max_length=1200' $FA" 2>/dev/null || true); NEW1200=${NEW1200:-0}
T1200A=$(docker exec agora-app-worker sh -c "grep -c 'rationale <=1200 chars' $FA" 2>/dev/null || true); T1200A=${T1200A:-0}
note "4. prior ADRs: caps_line=$CAPS raw_cap=$RAWCAP salvage=$SALV sdx026=$LO26 old_gate=$GATE26 sdx029[1200=$NEW1200 rat_desc=$T1200A]"
[ "${CAPS:-0}" -ge 1 ] || bad "worker image lacks the grammar caps line (wrong image?)"
[ "${RAWCAP:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-023 raw cap"
[ "${SALV:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-024 salvage opt-in"
[ "${LO26:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-026 forum-validator lockstep"
[ "${GATE26:-0}" -eq 0 ] || bad "worker image STILL has the outer json.loads gate (ADR-SDX-026 not in the image?)"
[ "${NEW1200:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-029 1200 re-cap (stale?)"
[ "${T1200A:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-029 taught rationale<=1200"

# --- 4a. ADR-SDX-038 prefix salvage IN the image + ON at runtime (UNCHANGED) --
PSV_FN=$(docker exec agora-app-worker sh -c "grep -c '_prefix_salvage_forum_batch' $FA" 2>/dev/null || true); PSV_FN=${PSV_FN:-0}
PSV_SET=$(docker exec agora-app-worker sh -c "grep -c 'AGORA_FORUM_PREFIX_SALVAGE' /app/src/agora/settings.py" 2>/dev/null || true); PSV_SET=${PSV_SET:-0}
PSV_WF=$(docker exec agora-app-worker sh -c "grep -c 'prefix_salvage' /app/src/agora/runtime/workflow.py" 2>/dev/null || true); PSV_WF=${PSV_WF:-0}
PSV_ENV=$(docker exec agora-app-worker sh -c "printenv AGORA_FORUM_PREFIX_SALVAGE" 2>/dev/null || echo "")
note "4a. ADR-SDX-038 prefix salvage: image[fn=$PSV_FN setting=$PSV_SET workflow=$PSV_WF] runtime_env='$PSV_ENV'"
[ "${PSV_FN:-0}" -ge 1 ] || bad "worker image lacks _prefix_salvage_forum_batch (salvage not built in?)"
[ "${PSV_SET:-0}" -ge 1 ] || bad "worker image lacks AGORA_FORUM_PREFIX_SALVAGE setting"
[ "${PSV_WF:-0}" -ge 1 ] || bad "worker image lacks the workflow prefix_salvage wiring"
[ "$PSV_ENV" = "true" ] || bad "worker AGORA_FORUM_PREFIX_SALVAGE='$PSV_ENV' (must be 'true' — unchanged from r12; recreate failed to carry the flag)"

# --- 4b. ADR-SDX-039 schema salvage IN the worker image + ON at runtime (UNCHANGED from r13) --
SSV_FN=$(docker exec agora-app-worker sh -c "grep -c '_schema_salvage_forum_batch' $FA" 2>/dev/null || true); SSV_FN=${SSV_FN:-0}
SSV_SET=$(docker exec agora-app-worker sh -c "grep -c 'AGORA_FORUM_SCHEMA_SALVAGE' /app/src/agora/settings.py" 2>/dev/null || true); SSV_SET=${SSV_SET:-0}
SSV_WF=$(docker exec agora-app-worker sh -c "grep -c 'schema_salvage\|AGORA_FORUM_SCHEMA_SALVAGE' /app/src/agora/runtime/workflow.py" 2>/dev/null || true); SSV_WF=${SSV_WF:-0}
SSV_CTL=$(docker exec agora-app-worker sh -c "grep -c 'schema_salvage' /app/src/agora/services/forum_controller.py" 2>/dev/null || true); SSV_CTL=${SSV_CTL:-0}
SSV_ENV=$(docker exec agora-app-worker sh -c "printenv AGORA_FORUM_SCHEMA_SALVAGE" 2>/dev/null || echo "")
note "4b. ADR-SDX-039 schema salvage: image[fn=$SSV_FN setting=$SSV_SET workflow=$SSV_WF controller=$SSV_CTL] runtime_env='$SSV_ENV'"
[ "${SSV_FN:-0}" -ge 1 ] || bad "worker image lacks _schema_salvage_forum_batch (ADR-SDX-039 not built in?)"
[ "${SSV_SET:-0}" -ge 1 ] || bad "worker image lacks AGORA_FORUM_SCHEMA_SALVAGE setting"
[ "${SSV_WF:-0}" -ge 1 ] || bad "worker image lacks the workflow schema_salvage wiring"
[ "${SSV_CTL:-0}" -ge 1 ] || bad "worker image lacks the controller schema_salvage plumbing"
[ "$SSV_ENV" = "true" ] || bad "worker AGORA_FORUM_SCHEMA_SALVAGE='$SSV_ENV' (must be 'true' — carried from r13; recreate failed to carry the flag)"

# --- 4f. ADR-SDX-039 LEVER 3: truncation salvage IN the worker image + ON at runtime (THE ONE NEW LEVER) --
TSV_FN=$(docker exec agora-app-worker sh -c "grep -c '_truncate_salvage_forum_batch' $FA" 2>/dev/null || true); TSV_FN=${TSV_FN:-0}
TSV_HLP=$(docker exec agora-app-worker sh -c "grep -c '_truncate_overcap_action_field' $FA" 2>/dev/null || true); TSV_HLP=${TSV_HLP:-0}
TSV_SET=$(docker exec agora-app-worker sh -c "grep -c 'AGORA_FORUM_TRUNCATE_SALVAGE' /app/src/agora/settings.py" 2>/dev/null || true); TSV_SET=${TSV_SET:-0}
TSV_WF=$(docker exec agora-app-worker sh -c "grep -c 'truncate_salvage' /app/src/agora/runtime/workflow.py" 2>/dev/null || true); TSV_WF=${TSV_WF:-0}
TSV_CTL=$(docker exec agora-app-worker sh -c "grep -c 'truncate_salvage' /app/src/agora/services/forum_controller.py" 2>/dev/null || true); TSV_CTL=${TSV_CTL:-0}
TSV_ENV=$(docker exec agora-app-worker sh -c "printenv AGORA_FORUM_TRUNCATE_SALVAGE" 2>/dev/null || echo "")
note "4f. ADR-SDX-039 lever 3 truncation salvage: image[fn=$TSV_FN helper=$TSV_HLP setting=$TSV_SET workflow=$TSV_WF controller=$TSV_CTL] runtime_env='$TSV_ENV'"
[ "${TSV_FN:-0}" -ge 1 ] || bad "worker image lacks _truncate_salvage_forum_batch (ADR-SDX-039 Lever 3 not built in? c644c1f not in image?)"
[ "${TSV_HLP:-0}" -ge 1 ] || bad "worker image lacks _truncate_overcap_action_field (Lever 3 helper missing?)"
[ "${TSV_SET:-0}" -ge 1 ] || bad "worker image lacks AGORA_FORUM_TRUNCATE_SALVAGE setting"
[ "${TSV_WF:-0}" -ge 1 ] || bad "worker image lacks the workflow truncate_salvage wiring"
[ "${TSV_CTL:-0}" -ge 1 ] || bad "worker image lacks the controller truncate_salvage plumbing"
[ "$TSV_ENV" = "true" ] || bad "worker AGORA_FORUM_TRUNCATE_SALVAGE='$TSV_ENV' (must be 'true' — THE r15 lever; recreate failed to carry the flag)"

# --- 4c. ADR-SDX-038 decision 1+2: lever state in the image (UNCHANGED) -------
L1=$(docker exec agora-app-worker sh -c "grep -c 'aim for 3,000' $FA" 2>/dev/null || true); L1=${L1:-0}
L1B=$(docker exec agora-app-worker sh -c "grep -c 'never aim near it' $FA" 2>/dev/null || true); L1B=${L1B:-0}
L2=$(docker exec agora-app-worker sh -c "grep -c 'your FIRST action is' $FA" 2>/dev/null || true); L2=${L2:-0}
note "4c. lever state: L1_soft_target=$L1 (must be 0) L1_hard_phrase=$L1B (must be 0) L2_stance_first=$L2 (must be 1)"
[ "${L1:-0}" -eq 0 ] || bad "worker image STILL has ADR-SDX-037 lever 1 (body soft-target) — decision 1 (revert) not in the image"
[ "${L1B:-0}" -eq 0 ] || bad "worker image STILL has lever 1 hard-limit phrase (revert incomplete?)"
[ "${L2:-0}" -eq 1 ] || bad "worker image L2 stance-elicitation = $L2 (expected 1 — decision 2 kept it; wrong image?)"

# --- 4e. ADR-SDX-039 LEVER 2: the stance-independence clause IN the image ------
# The round's single NEW lever (CODE, no runtime flag): the sdx-only taught
# clause must be present exactly once, stacked after the L2 first-action line.
L3=$(docker exec agora-app-worker sh -c "grep -c 'YOUR OWN assessment' $FA" 2>/dev/null || true); L3=${L3:-0}
L3B=$(docker exec agora-app-worker sh -c "grep -c 'to avoid disagreement' $FA" 2>/dev/null || true); L3B=${L3B:-0}
note "4e. ADR-SDX-039 lever 2 clause: L3_your_own=$L3 (must be 1) L3_clause_tail=$L3B (must be 1)"
[ "${L3:-0}" -eq 1 ] || bad "worker image L3 stance-independence clause = $L3 (expected 1 — c644c1f not in the image?)"
# NOTE: the clause's mid-phrase "'support' is not a default" is split across two
# source string literals (line-wrap), so grep it by the clause TAIL (single
# source line). head (YOUR OWN) + tail (to avoid disagreement) = full clause.
[ "${L3B:-0}" -eq 1 ] || bad "worker image L3 clause tail 'to avoid disagreement' = $L3B (expected 1 — clause truncated?)"

# --- 4d. the API image carries ADR-SDX-033 (forum quality eval columns) --------
S33MET=$(docker exec agora-app-api sh -c "grep -c 'forum_stance_position_diversity' /app/src/agora/eval/metrics.py" 2>/dev/null || true); S33MET=${S33MET:-0}
S33MET2=$(docker exec agora-app-api sh -c "grep -c 'forum_disagreement_rate' /app/src/agora/eval/metrics.py" 2>/dev/null || true); S33MET2=${S33MET2:-0}
S33COL=$(docker exec agora-app-api sh -c "grep -c 'sdx_dynamics_metrics' /app/src/agora/eval/collect.py" 2>/dev/null || true); S33COL=${S33COL:-0}
note "4d. ADR-SDX-033 in api image: metrics[forum_diversity=$S33MET forum_disagreement=$S33MET2] collect[sdx_dynamics_metrics=$S33COL]"
[ "${S33MET:-0}" -ge 1 ] || bad "api image lacks forum_stance_position_diversity (SDX-033 not in the image?)"
[ "${S33MET2:-0}" -ge 1 ] || bad "api image lacks forum_disagreement_rate (SDX-033 not in the image?)"
[ "${S33COL:-0}" -ge 1 ] || bad "api image lacks the sdx_dynamics_metrics collect query (SDX-033 not in the image?)"

# --- 5. SearXNG sidecar 200 from INSIDE the worker ----------------------------
SIDE=$(docker exec agora-app-worker curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8080/search?q=test&format=json' 2>/dev/null || echo "000")
note "5. in-worker sidecar search: HTTP $SIDE"
[ "$SIDE" = "200" ] || bad "sidecar not 200 from the worker (co-recreate failed?)"

# --- 6. tripwire open ---------------------------------------------------------
TRIP=$(docker logs agora-app-worker 2>&1 | grep "live capability tripwire" | tail -1)
note "6. tripwire: ${TRIP:-<no line — worker not booted live?>}"
echo "$TRIP" | grep -q "open=True" || bad "tripwire not open — live gates failed at worker boot"

# --- 7. usable family=forum capability report ---------------------------------
REPORT=$($PG "select count(*) from capability_reports where family='forum' and usable=true" 2>/dev/null || echo "?")
note "7. usable family=forum capability reports: $REPORT"
[ "${REPORT:-0}" -ge 1 ] || bad "no usable forum capability report"

# --- 8. dynamics candidates bounded -------------------------------------------
CANDS=$($PG "select count(*) from rooms r where r.archived_at is null and r.mode in ('open_forum','hybrid') and exists (select 1 from runs run where run.room_id=r.id and (run.state in ('active','awaiting_operator') or (run.ended_at is not null and run.ended_at > now() - interval '1 hour')))" 2>/dev/null || echo "?")
note "8. dynamics candidates (active-or-recent): $CANDS"
[ "${CANDS:-99}" -le 10 ] 2>/dev/null || bad "dynamics candidates $CANDS > 10 — archive dead rooms first"

# --- 9. global_social day-scope not exhausted ---------------------------------
SPENT=$($PG "select coalesce((spent->>'tokens')::numeric,0)::bigint from resource_budget_scopes where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1" 2>/dev/null || echo "?")
note "9. global_social tokens spent today: ${SPENT:-?}"
if [ "${SPENT:-0}" != "?" ] && [ "${SPENT:-0}" -gt 0 ] 2>/dev/null; then
  note "   resetting global_social day-scope (prior-soak residue)"
  $PG "update resource_budget_scopes set spent='{}', reserved='{}' where scope_type='global_social' and window_start::date=CURRENT_DATE" >/dev/null 2>&1
fi

echo "=== boundary15 $([ $FAIL -eq 0 ] && echo PASS || echo FAIL) ==="
if [ $FAIL -eq 0 ]; then
  echo "Next: bash ops/benchmarks/section23/launch_r15_forum.sh"
fi
exit $FAIL
