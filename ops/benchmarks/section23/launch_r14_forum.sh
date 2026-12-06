#!/usr/bin/env bash
# r14: the live §23.1 FORUM (open_forum / SDX) benchmark round — ATTEMPT 14,
# the ADR-SDX-039 LEVER 2 round (stance-independence clause Part A).
#
# = the r13 launcher + the ADR-SDX-039 Lever 2 change (isolate the
# stance-independence clause as the single NEW variable vs r13):
#   STANCE-INDEPENDENCE CLAUSE ON — the lever is CODE (a static sentence in
#     the sdx-only stance_rules block of forum_action_schema_text, the
#     ADR-SDX-037 lever-2 surface), not a runtime flag. The single-variable
#     discipline vs r13 is carried by the code PIN (ca890e2 carries the
#     clause; the r13 image at cff1ab3 does not), so this launcher pins
#     ca890e2 and the boundary re-asserts the clause is in the rebuilt image
#     (L3=1) — without it the round would measure clause-free under a
#     clause-ON label.
#   BOTH SALVAGE FLAGS ON (UNCHANGED from r13) — AGORA_FORUM_PREFIX_SALVAGE
#     + AGORA_FORUM_SCHEMA_SALVAGE both stay true (set by
#     boundary_attempt14.sh, which does the compose recreate; this launcher
#     only runs the driver and inherits the both-salvages-ON worker).
#   SESSION CAP 70 — unchanged control variable (ADR-SDX-038 §3).
#
# The arm spec matches r11/r12/r13 (full:3, panel:1, solo:1 = 5 runs on the
# single :8090 slot) so r14 vs r13 is a clean comparison of the SAME arms /
# n / nudge schedule / both salvage flags with ONLY the clause added. The
# full arm carries n=3 (the decision arm — it runs the longest register,
# where the stance population is largest: r13 full carried 336 of 400
# stances, 77% support / 0 oppose = the dead-dissent baseline the clause
# targets); panel + solo are single checks. MANDATORY 12-point pre-GPU-burn
# double-check + the boundary's fail-closed marker guards.
#
# Code revision: the ADR-SDX-039 Lever 2 clause landed at ca890e2. The PIN
# records that revision; the boundary builds the image from HEAD and
# 4e content-asserts the clause IS in the rebuilt image (L3=1) AND the
# ADR-SDX-037 first-action line it stacks on survives (L2=1) AND BOTH
# salvage flags are ON (unchanged from r13).
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r14-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# §23.3 code revision pin — the ADR-SDX-039 Lever 2 stance-independence clause.
PIN="ca890e2"
# Asymmetric spec (matches r11/r12/r13; full carries the n=3 decision arm).
REPS_SPEC="full:3,panel:1,solo:1"
# Uniform default fallback (unused when REPS_SPEC names every arm).
REPS_DEFAULT=1
# ADR-SDX-038 §3 (unchanged control variable): full-arm session cap 70.
SESSION_CAP=70

# A ~3h round must never run twice. flock the script's own fd.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r14 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r14 forum round (ADR-SDX-039 Lever 2, spec=$REPS_SPEC, session_cap=$SESSION_CAP) start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

# Fail-closed code-revision gate: the pin must be an ancestor of HEAD.
if ! git -C "$AGORA" merge-base --is-ancestor "$PIN" HEAD 2>/dev/null; then
  echo "FAIL: pin $PIN is not an ancestor of HEAD — the image would not carry ADR-SDX-039 Lever 2; aborting."
  exit 1
fi
echo "=== pin $PIN is an ancestor of HEAD (ADR-SDX-039 Lever 2 clause carried) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

export AGORA_EVAL_CODE_REVISION="$PIN"
export AGORA_EVAL_REPETITIONS="$REPS_DEFAULT"
export AGORA_EVAL_REPS_PER_ARM="$REPS_SPEC"
export AGORA_EVAL_SESSION_ACTIVATIONS="$SESSION_CAP"
echo "=== pinned code revision: $PIN (ADR-SDX-039 Lever 2 clause) | per-arm repeats: $REPS_SPEC | session cap: $SESSION_CAP activations ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Boundary runbook FIRST — no in-flight capability job, drains residue,
# rebuilds the image from HEAD, asserts ALL prior ADRs AND ADR-SDX-039 Lever 2
# (clause in the worker image; both salvage flags re-asserted ON from r13;
# L1 absent / L2 present), sidecar 200, tripwire open, dynamics candidates
# bounded, global_social day-scope reset. A FAIL aborts.
bash "$AGORA/ops/benchmarks/section23/boundary_attempt14.sh" || { echo "boundary14 FAIL — aborting round"; exit 1; }

# Distribution-level search gate before launch (ADR-0057).
bash "$AGORA/ops/benchmarks/section23/preflight_search.sh" || { echo "search gate FAIL — aborting"; exit 1; }

# Launch: the driver runs IN the API container (in-process create_session +
# in-container HTTP 127.0.0.1:8400 + in-container DB via its own
# AGORA_DATABASE_URL). docker cp pulls the LATEST host driver (with the
# AGORA_EVAL_SESSION_ACTIVATIONS override). It runs full x3, panel x1, solo x1
# = 5 runs and writes the (arm, run, repeat_index) state to /tmp/forum_r7_state.json.
docker cp "$AGORA/ops/benchmarks/section23/run_forum_round.py" agora-app-api:/tmp/run_forum_round.py
docker exec \
  -e AGORA_EVAL_PROFILE_VERSION_ID="$PVID" \
  -e AGORA_EVAL_API="http://127.0.0.1:8400" \
  -e AGORA_EVAL_CODE_REVISION="$PIN" \
  -e AGORA_EVAL_REPETITIONS="$REPS_DEFAULT" \
  -e AGORA_EVAL_REPS_PER_ARM="$REPS_SPEC" \
  -e AGORA_EVAL_SESSION_ACTIVATIONS="$SESSION_CAP" \
  agora-app-api python /tmp/run_forum_round.py
rc=$?
echo "=== driver exit=$rc at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
[ "$rc" -ne 0 ] && exit "$rc"

docker cp agora-app-api:/tmp/forum_r7_state.json "$OUT/forum_r7_state.json"
echo "=== state ==="
cat "$OUT/forum_r7_state.json"

# Collect (in-container): the kind-agnostic evaluate verb scores ALL 5 forum
# runs and writes ONE combined eval-*.csv / eval-*.md (named after the first
# run). The per-arm repeat_index is passed explicitly (full carries 0,1,2;
# panel+solo carry 0).
mapfile -t RUNS < <(python3 -c "import json;[print(a['run_id']) for a in json.load(open('$OUT/forum_r7_state.json'))['arms']]")
mapfile -t ARMS < <(python3 -c "import json;[print(a['arm']) for a in json.load(open('$OUT/forum_r7_state.json'))['arms']]")
mapfile -t REPS_IDX < <(python3 -c "import json;[print(a.get('repeat_index',0)) for a in json.load(open('$OUT/forum_r7_state.json'))['arms']]")
EV_ARGS=()
for i in "${!RUNS[@]}"; do
  EV_ARGS+=(--run "${RUNS[$i]}" --topic forum-debate-value --arm "${ARMS[$i]}" --repeat-index "${REPS_IDX[$i]}")
done

docker exec \
  -e AGORA_EVAL_CODE_REVISION="$PIN" \
  agora-app-api python -m agora.eval.run evaluate \
  "${EV_ARGS[@]}" \
  --topic-version 1 \
  --out /tmp/eval-r14
rc2=$?
echo "=== evaluate exit=$rc2 at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# Pull the reports out.
docker cp "agora-app-api:/tmp/eval-r14" "$OUT/"
echo "=== §23.4 ADR-SDX-039 Lever 2 analysis (forum-aware analyzer) ==="
EVAL_CSV=$(ls "$OUT/eval-r14"/eval-*.csv 2>/dev/null | head -1)
if [ -n "$EVAL_CSV" ]; then
  python3 "$AGORA/ops/benchmarks/section23/analyze_round.py" \
    --round-csv "$EVAL_CSV" \
    --out "$OUT/eval-r14/r14-adr-sdx039-lever2-analysis.md" \
    --title "§23.4 attempt-14 ADR-SDX-039 Lever 2 stance-independence analysis (full n=3 cap-70, panel/solo n=1)" \
    --code-rev "$PIN" \
    || echo "analyzer step failed (non-fatal — the eval CSV is the authoritative record)"
else
  echo "no eval CSV found in $OUT/eval-r14 — skipping analysis"
fi
echo "=== r14 forum round (ADR-SDX-039 Lever 2, spec=$REPS_SPEC, session_cap=$SESSION_CAP) done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r14" 2>/dev/null
exit "$rc2"
