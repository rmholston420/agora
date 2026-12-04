#!/usr/bin/env bash
# attempt-9 boundary runbook — attempt-8 boundary + ADR-SDX-029 image assertions.
#
# attempt-9 = attempt-8 + ADR-SDX-029 (tight-field re-cap: note 300->600,
# rationale 600->1200). The re-cap is in main (de265af/4d8c8ed) but NOT in the
# image attempt-8 left running (5fdedd7) — so this runbook's NEW step 4b
# asserts the re-cap is actually in the rebuilt image, in all THREE
# enforcement layers (Pydantic schema, service constants, taught grammar)
# and that the OLD caps are ABSENT. A boundary FAIL must abort the launch.
#
# = attempt-8 boundary (validated 2026-12-03) PLUS:
#   * 1.5d: archive stale unarchived S23-r7 arm rooms from killed attempts
#     (013235/112705/175322/220711 residue; safe after step 1's zero-live
#     check — the new round's rooms do not exist yet)
#   * 4b: assert ADR-SDX-029 in the worker image (schema + service + taught,
#     old caps absent)
#
# Every step is idempotent; safe to re-run.
set -u
AGORA=/home/rmholston/dev/agora
COMPOSE="docker compose -f $AGORA/deploy/compose.app.yaml"
PG="docker exec agora-app-postgres psql -U agora -d agora -tAc"
PGDBOS="docker exec agora-app-postgres psql -U agora -d agora_dbos -tAc"
FAIL=0

note() { echo "[boundary9] $*"; }
bad()  { echo "[boundary9] FAIL: $*"; FAIL=1; }

echo "=== attempt-9 boundary runbook $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
cd "$AGORA"
set -a; . ./.env.local; set +a

# --- 1. round over? ---------------------------------------------------------
LIVE=$(docker exec agora-app-postgres psql -U agora -d agora -tAc \
 "select count(*) from runs where state in ('active','awaiting_operator') and kind='forum_session'" 2>/dev/null || echo "?")
QUEUED=$(docker exec agora-app-postgres psql -U agora -d agora -tAc \
 "select count(*) from activations where state in ('queued','running')" 2>/dev/null || echo "?")
note "1. live forum runs=$LIVE queued/running activations=$QUEUED"
[ "${LIVE:-9}" -eq 0 ] 2>/dev/null || bad "live run still active — wait for the round to end"
[ "${QUEUED:-9}" -eq 0 ] 2>/dev/null || bad "queued/running activations remain — wait or reconcile"

# --- 1.5. residue drain (S23-r7 arm rooms EXEMPT from the test-room drain) --
DRAIN_RUNS=$($PG "update runs set state='failed', stop_reason='test_residual_drain_attempt9' where state in ('active','awaiting_operator') and room_id in (select id from rooms where title !~ 'S23-r7') returning 1" | grep -c . || echo 0)
note "1.5a. failed $DRAIN_RUNS stale nonterminal test runs (S23-r7 arms exempt)"
DRAIN_PTR=$($PG "update rooms set active_run_id=null where title !~ 'S23-r7' and active_run_id is not null returning 1" | grep -c . || echo 0)
note "1.5b. cleared $DRAIN_PTR dangling active_run_id on test rooms"
DROOMS=$($PG "update rooms set archived_at=now() where mode in ('open_forum','hybrid') and archived_at is null and title !~ 'S23-r7' returning 1" | grep -c . || echo 0)
note "1.5c. archived $DROOMS test-residue dynamics rooms"
ARM_TOUCHED=$($PG "select count(*) from rooms where title ~ 'S23-r7' and archived_at is not null and archived_at > now() - interval '5 minutes'" 2>/dev/null || echo "?")
[ "${ARM_TOUCHED:-0}" -eq 0 ] 2>/dev/null || bad "drain touched $ARM_TOUCHED arm rooms (S23-r7) — STOP"
LEFT_RUNS=$($PG "select count(*) from runs r where r.state in ('active','awaiting_operator') and r.room_id in (select id from rooms where title !~ 'S23-r7')" 2>/dev/null || echo "?")
[ "${LEFT_RUNS:-9}" -eq 0 ] 2>/dev/null || bad "$LEFT_RUNS nonterminal test runs remain after drain"

# 1.5d: archive STALE unarchived S23-r7 arm rooms (killed-attempt residue —
# 013235/112705/175322/220711 from attempts 4-8). Safe: step 1 proved zero
# nonterminal runs/activations, and this round's rooms do not exist yet.
OLDARM=$($PG "update rooms set archived_at=now() where title like 'S23-r7%' and archived_at is null returning 1" | grep -c . || echo 0)
note "1.5d. archived $OLDARM stale S23-r7 arm rooms"

# --- 2. drain DBOS ----------------------------------------------------------
DBOS_ROWS=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "2. dbos.workflow_status rows before drain: $DBOS_ROWS"
$PGDBOS "truncate dbos.workflow_status, dbos.workflow_input, dbos.workflow_output, dbos.workflow_events, dbos.workflow_events_history, dbos.workflow_schedules, dbos.notifications cascade" >/dev/null 2>&1 || bad "DBOS TRUNCATE failed"
DBOS_AFTER=$($PGDBOS "select count(*) from dbos.workflow_status" 2>/dev/null || echo "?")
note "   dbos.workflow_status rows after drain: $DBOS_AFTER"
[ "${DBOS_AFTER:-9}" -eq 0 ] 2>/dev/null || bad "DBOS drain incomplete"

# --- 3. build the attempt-9 image from HEAD, then recreate ------------------
REV=$(git -C "$AGORA" rev-parse --short HEAD)
note "3a. building image from HEAD=$REV (must carry de265af ADR-SDX-029)..."
if ! $COMPOSE build api worker >/dev/null 2>&1; then
  echo "[boundary9] FAIL: compose build failed — aborting (do NOT recreate on the stale image)"
  exit 1
fi
note "   image built"
note "3b. recreating stack (worker + searxng co-recreate + api) on the new image..."
$COMPOSE up -d >/dev/null 2>&1 || bad "compose up -d failed"
sleep 15
UP=$(docker ps --filter "name=agora-app" --format '{{.Names}} {{.Status}}' | wc -l)
note "   agora-app containers up: $UP"
[ "${UP:-0}" -ge 3 ] || bad "expected 3-4 agora-app containers up, got $UP"

# --- 4. worker carries all prior ADRs ---------------------------------------
CAPS=$(docker exec agora-app-worker sh -c "grep -c 'HARD LENGTH CAPS' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
RAWCAP=$(docker exec agora-app-worker sh -c "grep -c '_success_raw_cap' /app/src/agora/llm/gateway.py" 2>/dev/null || echo "0")
SALV=$(docker exec agora-app-worker sh -c "grep -c 'allow_trailing_closers=True' /app/src/agora/core/forum_actions.py" 2>/dev/null || echo "0")
LO26=$(docker exec agora-app-worker sh -c "grep -c 'ADR-SDX-026' /app/src/agora/runtime/workflow.py" 2>/dev/null || echo "0")
GATE26=$(docker exec agora-app-worker sh -c "sed -n '/def _forum_batch_validator/,/^def /p' /app/src/agora/runtime/workflow.py | grep -c 'raw = json.loads'" 2>/dev/null || true)
GATE26=${GATE26:-0}
note "4. prior ADRs: caps_line=$CAPS raw_cap=$RAWCAP salvage=$SALV sdx026=$LO26 old_gate=$GATE26"
[ "${CAPS:-0}" -ge 1 ] || bad "worker image lacks the grammar caps line (wrong image?)"
[ "${RAWCAP:-0}" -ge 1 ] || bad "worker image lacks the ADR-SDX-023 raw cap"
[ "${SALV:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-024 salvage opt-in"
[ "${LO26:-0}" -ge 1 ] || bad "worker image lacks ADR-SDX-026 forum-validator lockstep"
[ "${GATE26:-0}" -eq 0 ] || bad "worker image STILL has the outer json.loads gate (ADR-SDX-026 not in the image?)"

# --- 4b. worker carries ADR-SDX-029 (the re-cap) in ALL THREE layers --------
# (a) Pydantic schema: note fields 600 (x3), stance rationale 1200 (x2);
#     the OLD note=300 and min_length=1 rationale=600 forms ABSENT
#     (steward_collapse.reason=300 and appeal/finding min_length=10,max=600
#      are deliberately NOT re-capped — assert their counts explicitly).
FA=/app/src/agora/core/forum_actions.py
NEW1200=$(docker exec agora-app-worker sh -c "grep -c 'max_length=1200' $FA" 2>/dev/null || true); NEW1200=${NEW1200:-0}
NEW600N=$(docker exec agora-app-worker sh -c "grep -c 'note: str = Field(default=\"\", max_length=600)' $FA" 2>/dev/null || true); NEW600N=${NEW600N:-0}
OLD300N=$(docker exec agora-app-worker sh -c "grep -c 'note: str = Field(default=\"\", max_length=300)' $FA" 2>/dev/null || true); OLD300N=${OLD300N:-0}
OLD600R=$(docker exec agora-app-worker sh -c "grep -c 'rationale: str = Field(min_length=1, max_length=600)' $FA" 2>/dev/null || true); OLD600R=${OLD600R:-0}
KEEP300=$(docker exec agora-app-worker sh -c "grep -c 'reason: str = Field(default=\"\", max_length=300)' $FA" 2>/dev/null || true); KEEP300=${KEEP300:-0}
KEEP600=$(docker exec agora-app-worker sh -c "grep -c 'rationale: str = Field(min_length=10, max_length=600)' $FA" 2>/dev/null || true); KEEP600=${KEEP600:-0}
# (b) service-layer constants (the second enforcement point)
SN=$(docker exec agora-app-worker sh -c "grep -c 'FLAG_NOTE_MAX = 600' /app/src/agora/services/moderation.py" 2>/dev/null || true); SN=${SN:-0}
SR=$(docker exec agora-app-worker sh -c "grep -c 'RATIONALE_MAX = 1200' /app/src/agora/core/stances.py" 2>/dev/null || true); SR=${SR:-0}
# (c) taught grammar (the number the model actually sees). The 1200 rationale
#     cap is taught in TWO distinct string forms: the per-action description
#     (line ~686: `rationale <=1200 chars`, unquoted) and the HARD LENGTH
#     CAPS block (line ~718: `'rationale' <=1200`, quoted). Assert BOTH.
T1200A=$(docker exec agora-app-worker sh -c "grep -c 'rationale <=1200 chars' $FA" 2>/dev/null || true); T1200A=${T1200A:-0}
T1200B=$(docker exec agora-app-worker sh -c "grep -c \"'rationale' <=1200\" $FA" 2>/dev/null || true); T1200B=${T1200B:-0}
T600N=$(docker exec agora-app-worker sh -c "grep -c \"'note' <=600\" $FA" 2>/dev/null || true); T600N=${T600N:-0}
TOLD=$(docker exec agora-app-worker sh -c "grep -c \"'note' <=300\" $FA" 2>/dev/null || true); TOLD=${TOLD:-0}
TOLDR=$(docker exec agora-app-worker sh -c "grep -c 'rationale <=600 chars' $FA" 2>/dev/null || true); TOLDR=${TOLDR:-0}
note "4b. ADR-SDX-029: schema[1200=$NEW1200 note600=$NEW600N old300=$OLD300N old600=$OLD600R keep300=$KEEP300 keep600=$KEEP600] service[FLAG_NOTE_MAX=$SN RATIONALE_MAX=$SR] taught[rat1200_desc=$T1200A rat1200_caps=$T1200B note<=600=$T600N old_note300=$TOLD old_rat600=$TOLDR]"
[ "${NEW1200:-0}" -eq 2 ] || bad "schema: expected 2 rationale max_length=1200, got $NEW1200"
[ "${NEW600N:-0}" -eq 3 ] || bad "schema: expected 3 note max_length=600, got $NEW600N"
[ "${OLD300N:-0}" -eq 0 ] || bad "schema: OLD note max_length=300 still present (re-cap not in image?)"
[ "${OLD600R:-0}" -eq 0 ] || bad "schema: OLD min_length=1 rationale max_length=600 still present (re-cap not in image?)"
[ "${KEEP300:-0}" -eq 1 ] || bad "schema: steward_collapse.reason=300 missing (was it touched?)"
[ "${KEEP600:-0}" -eq 2 ] || bad "schema: appeal/finding rationale min=10 max=600 count != 2 (were they touched?)"
[ "${SN:-0}" -ge 1 ] || bad "service: FLAG_NOTE_MAX = 600 missing (re-cap not in image?)"
[ "${SR:-0}" -ge 1 ] || bad "service: RATIONALE_MAX = 1200 missing (re-cap not in image?)"
[ "${T1200A:-0}" -ge 1 ] || bad "taught: 'rationale <=1200 chars' (per-action description) not taught"
[ "${T1200B:-0}" -ge 1 ] || bad "taught: quoted 'rationale' <=1200 (HARD LENGTH CAPS block) not taught"
[ "${T600N:-0}" -ge 1 ] || bad "taught: 'note' <=600 not taught"
[ "${TOLD:-0}" -eq 0 ] || bad "taught: OLD 'note' <=300 still taught (stale grammar?)"
[ "${TOLDR:-0}" -eq 0 ] || bad "taught: OLD 'rationale <=600 chars' still in stance_rules (stale grammar?)"

# --- 4c. the API image carries ADR-SDX-033 (forum quality eval columns) -----
# The r10 round is an n=3 REPEAT whose analysis hinges on the forum_quality
# section of the §23.3 report — the 16 forum_* columns ADR-SDX-033 surfaced
# into the eval pipeline. Those columns are computed in the API container's
# eval/ (metrics.py key-sets + compute_metrics, collect.py S3 query). If the
# image predates SDX-033 (as attempt-9's 4d8c8ed image does — the eval/ code
# is unchanged since, but the running image was built before it), the
# forum_quality section renders blank and the round's WHOLE forum-quality
# claim measures nothing. Assert the markers are in the REBUILT image.
# (export.py has NO literal forum_* string — the keys flow through the
# metrics.py key-sets into METRIC_COLS — so we assert metrics.py + collect.py.)
S33MET=$(docker exec agora-app-api sh -c "grep -c 'forum_stance_position_diversity' /app/src/agora/eval/metrics.py" 2>/dev/null || true); S33MET=${S33MET:-0}
S33MET2=$(docker exec agora-app-api sh -c "grep -c 'forum_disagreement_rate' /app/src/agora/eval/metrics.py" 2>/dev/null || true); S33MET2=${S33MET2:-0}
S33COL=$(docker exec agora-app-api sh -c "grep -c 'sdx_dynamics_metrics' /app/src/agora/eval/collect.py" 2>/dev/null || true); S33COL=${S33COL:-0}
note "4c. ADR-SDX-033 in api image: metrics[forum_diversity=$S33MET forum_disagreement=$S33MET2] collect[sdx_dynamics_metrics=$S33COL]"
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
  note "   resetting global_social day-scope (attempt-8 residue)"
  $PG "update resource_budget_scopes set spent='{}', reserved='{}' where scope_type='global_social' and window_start::date=CURRENT_DATE" >/dev/null 2>&1
fi

echo "=== boundary9 $([ $FAIL -eq 0 ] && echo PASS || echo FAIL) ==="
if [ $FAIL -eq 0 ]; then
  echo "Next: bash ops/benchmarks/section23/launch_r9_forum.sh"
fi
exit $FAIL
