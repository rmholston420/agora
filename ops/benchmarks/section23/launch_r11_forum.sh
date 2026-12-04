#!/usr/bin/env bash
# r11: the live §23.1 FORUM (open_forum / SDX) benchmark round — ATTEMPT 11,
# the ADR-SDX-037 lever round (body soft-target for the full arm +
# stance-elicitation / stance-first on proposal review).
#
# = the r10 launcher + the ASYMMETRIC repeat schedule. Attempt-10 ran a
# uniform n=3 (3 repeats x 3 arms = 9 runs ≈ 15h). ADR-SDX-037's design is
# deliberately asymmetric: the n=3 lives on the FULL arm (the decision arm for
# BOTH levers — it runs the longest register, so the body soft-target benefit
# is NOT solo-concentrated), while panel + solo are single no-regression
# checks. That is full:3 + panel:1 + solo:1 = 5 runs ≈ 3h on the single :8090
# slot (still MANDATORY 11-point pre-GPU-burn double-check + the boundary's
# fail-closed marker guards). The driver's per-arm repeat spec
# (AGORA_EVAL_REPS_PER_ARM) makes this expressible; run_forum_round.py is
# docker-copied fresh at launch, so it always carries the latest host driver.
#
# Code revision: the ADR-SDX-037 levers (sdx-conditional taught grammar + 4
# lockstep pins) landed at d26050a; backend/ is unchanged from d26050a to HEAD
# (ops/docs-only diffs since). The PIN records that code revision; the
# boundary builds the image from HEAD and step 4c content-asserts the levers
# are actually IN the rebuilt image (without it the round measures the
# pre-lever grammar).
#
# BOTH levers are ON in this round (disjoint outcome classes — the
# classify_invalids.py per-invalid decomposition isolates lever 1, the
# SDX-033 forum-quality columns isolate lever 2 — so no single-variable
# confound). ADR-SDX-038 records per-lever verdicts and closes/re-opens each
# independently.
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r11-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# §23.3 code revision pin — the ADR-SDX-037 levers in backend/.
PIN="d26050a"
# Asymmetric spec (ADR-SDX-037): n=3 on full (decision arm), 1 each on panel+solo.
REPS_SPEC="full:3,panel:1,solo:1"
# Uniform default fallback (unused when REPS_SPEC names every arm).
REPS_DEFAULT=1

# A ~3h round must never run twice. flock the script's own fd.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r11 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r11 forum round (ADR-SDX-037, spec=$REPS_SPEC) start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

# Fail-closed code-revision gate: the pin must be an ancestor of HEAD.
if ! git -C "$AGORA" merge-base --is-ancestor "$PIN" HEAD 2>/dev/null; then
  echo "FAIL: pin $PIN is not an ancestor of HEAD — the image would not carry ADR-SDX-037; aborting."
  exit 1
fi
echo "=== pin $PIN is an ancestor of HEAD (ADR-SDX-037 levers carried) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

export AGORA_EVAL_CODE_REVISION="$PIN"
export AGORA_EVAL_REPETITIONS="$REPS_DEFAULT"
export AGORA_EVAL_REPS_PER_ARM="$REPS_SPEC"
echo "=== pinned code revision: $PIN (ADR-SDX-037 levers) | per-arm repeats: $REPS_SPEC ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Boundary runbook FIRST — no in-flight capability job, drains residue,
# rebuilds the image from HEAD, asserts ALL prior ADRs (SDX-023/024/026/029)
# AND ADR-SDX-037 (both levers in the worker image) AND SDX-033 (forum eval in
# the api image), sidecar 200, tripwire open, dynamics candidates bounded,
# global_social day-scope reset. A FAIL aborts before the driver.
bash "$AGORA/ops/benchmarks/section23/boundary_attempt11.sh" || { echo "boundary11 FAIL — aborting round"; exit 1; }

# Distribution-level search gate before launch (ADR-0057).
bash "$AGORA/ops/benchmarks/section23/preflight_search.sh" || { echo "search gate FAIL — aborting"; exit 1; }

# Launch: the driver runs IN the API container (in-process create_session +
# in-container HTTP 127.0.0.1:8400 + in-container DB via its own
# AGORA_DATABASE_URL). docker cp pulls the LATEST host driver (with the
# per-arm repeat spec support). It runs full x3, panel x1, solo x1 = 5 runs
# and writes the (arm, run, repeat_index) state to /tmp/forum_r7_state.json.
docker cp "$AGORA/ops/benchmarks/section23/run_forum_round.py" agora-app-api:/tmp/run_forum_round.py
docker exec \
  -e AGORA_EVAL_PROFILE_VERSION_ID="$PVID" \
  -e AGORA_EVAL_API="http://127.0.0.1:8400" \
  -e AGORA_EVAL_CODE_REVISION="$PIN" \
  -e AGORA_EVAL_REPETITIONS="$REPS_DEFAULT" \
  -e AGORA_EVAL_REPS_PER_ARM="$REPS_SPEC" \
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
  --out /tmp/eval-r11
rc2=$?
echo "=== evaluate exit=$rc2 at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# Pull the reports out.
docker cp "agora-app-api:/tmp/eval-r11" "$OUT/"
echo "=== §23.4 ADR-SDX-037 per-lever analysis (forum-aware analyzer) ==="
EVAL_CSV=$(ls "$OUT/eval-r11"/eval-*.csv 2>/dev/null | head -1)
if [ -n "$EVAL_CSV" ]; then
  python3 "$AGORA/ops/benchmarks/section23/analyze_round.py" \
    --round-csv "$EVAL_CSV" \
    --out "$OUT/eval-r11/r11-adr-sdx037-analysis.md" \
    --title "§23.4 attempt-11 ADR-SDX-037 lever analysis (full n=3, panel/solo n=1)" \
    --code-rev "$PIN" \
    || echo "analyzer step failed (non-fatal — the eval CSV is the authoritative record)"
else
  echo "no eval CSV found in $OUT/eval-r11 — skipping analysis"
fi
echo "=== r11 forum round (ADR-SDX-037, spec=$REPS_SPEC) done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r11" 2>/dev/null
exit "$rc2"
