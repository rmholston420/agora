#!/usr/bin/env bash
# r13: the live §23.1 FORUM (open_forum / SDX) benchmark round — ATTEMPT 13,
# the ADR-SDX-039 round.
#
# = the r12 launcher + the ADR-SDX-039 changes (isolate the schema-salvage
# lever as the single NEW variable against class-(c) invalids):
#   SCHEMA SALVAGE ON — the worker runs with AGORA_FORUM_SCHEMA_SALVAGE=true
#     (set by boundary_attempt13.sh, which does the compose recreate; this
#     launcher only runs the driver and does NOT touch compose, so it
#     inherits the schema-salvage-ON worker the boundary already recreated).
#     Class (c) = complete, valid-JSON batches whose full model_validate
#     fails on one schema-invalid action — the ADR-SDX-038 mid-string salvage
#     cannot reach them (json.loads succeeds). Skip-invalid keeps the valid
#     followers, Pydantic stays the final arbiter.
#   PREFIX SALVAGE ON (UNCHANGED from r12) — AGORA_FORUM_PREFIX_SALVAGE=true
#     is re-carried by the boundary; the r12 vs r13 single variable is ONLY
#     the schema flag.
#   SESSION CAP 70 — the driver's session activation ceiling stays 70
#     (AGORA_EVAL_SESSION_ACTIVATIONS, the ADR-SDX-038 CONTROL variable —
#     unchanged from r12, keeps the full-arm register in-band).
#   LEVER STATE UNCHANGED (ADR-SDX-038 decisions 1+2) — body soft-target
#     absent; stance-elicitation kept (the boundary re-asserts both).
#
# The arm spec matches r11/r12 (full:3, panel:1, solo:1 = 5 runs ≈ 3h on the
# single :8090 slot) so r13 vs r12 is a clean comparison of the SAME arms /
# n / nudge schedule with ONLY the schema-salvage flag changed. The full arm
# carries n=3 (the decision arm — it runs the longest register, where the
# class-(c) over-cap bodies concentrate); panel + solo are single no-
# regression checks (salvage must not change their already-low invalid
# rates or break dispatch). MANDATORY 12-point pre-GPU-burn double-check +
# the boundary's fail-closed marker guards.
#
# Code revision: the ADR-SDX-039 schema salvage landed at cff1ab3. The PIN
# records that revision; the boundary builds the image from HEAD and
# 4a/4b content-assert BOTH salvages ARE in the rebuilt image AND BOTH
# worker env flags are ON (without it the round would measure flag-off under
# a salvage-ON label).
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r13-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# §23.3 code revision pin — the ADR-SDX-039 schema-salvage commit.
PIN="cff1ab3"
# Asymmetric spec (matches r11/r12; full carries the n=3 decision arm).
REPS_SPEC="full:3,panel:1,solo:1"
# Uniform default fallback (unused when REPS_SPEC names every arm).
REPS_DEFAULT=1
# ADR-SDX-038 §3 (unchanged control variable): full-arm session cap 70.
SESSION_CAP=70

# A ~3h round must never run twice. flock the script's own fd.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r13 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r13 forum round (ADR-SDX-039, spec=$REPS_SPEC, session_cap=$SESSION_CAP) start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

# Fail-closed code-revision gate: the pin must be an ancestor of HEAD.
if ! git -C "$AGORA" merge-base --is-ancestor "$PIN" HEAD 2>/dev/null; then
  echo "FAIL: pin $PIN is not an ancestor of HEAD — the image would not carry ADR-SDX-039 schema salvage; aborting."
  exit 1
fi
echo "=== pin $PIN is an ancestor of HEAD (ADR-SDX-039 schema salvage carried) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

export AGORA_EVAL_CODE_REVISION="$PIN"
export AGORA_EVAL_REPETITIONS="$REPS_DEFAULT"
export AGORA_EVAL_REPS_PER_ARM="$REPS_SPEC"
export AGORA_EVAL_SESSION_ACTIVATIONS="$SESSION_CAP"
echo "=== pinned code revision: $PIN (ADR-SDX-039 schema salvage) | per-arm repeats: $REPS_SPEC | session cap: $SESSION_CAP activations ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Boundary runbook FIRST — no in-flight capability job, drains residue,
# rebuilds the image from HEAD, asserts ALL prior ADRs AND ADR-SDX-039 (schema
# salvage in the worker image AND schema-salvage-ON at runtime; the r12 prefix
# salvage re-asserted unchanged; L1 absent / L2 present), sidecar 200,
# tripwire open, dynamics candidates bounded, global_social day-scope reset.
# It recreates the worker with BOTH salvage flags ON. A FAIL aborts.
bash "$AGORA/ops/benchmarks/section23/boundary_attempt13.sh" || { echo "boundary13 FAIL — aborting round"; exit 1; }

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
  --out /tmp/eval-r13
rc2=$?
echo "=== evaluate exit=$rc2 at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# Pull the reports out.
docker cp "agora-app-api:/tmp/eval-r13" "$OUT/"
echo "=== §23.4 ADR-SDX-039 schema-salvage analysis (forum-aware analyzer) ==="
EVAL_CSV=$(ls "$OUT/eval-r13"/eval-*.csv 2>/dev/null | head -1)
if [ -n "$EVAL_CSV" ]; then
  python3 "$AGORA/ops/benchmarks/section23/analyze_round.py" \
    --round-csv "$EVAL_CSV" \
    --out "$OUT/eval-r13/r13-adr-sdx039-analysis.md" \
    --title "§23.4 attempt-13 ADR-SDX-039 schema-salvage analysis (full n=3 cap-70, panel/solo n=1)" \
    --code-rev "$PIN" \
    || echo "analyzer step failed (non-fatal — the eval CSV is the authoritative record)"
else
  echo "no eval CSV found in $OUT/eval-r13 — skipping analysis"
fi
echo "=== r13 forum round (ADR-SDX-039, spec=$REPS_SPEC, session_cap=$SESSION_CAP) done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r13" 2>/dev/null
exit "$rc2"
