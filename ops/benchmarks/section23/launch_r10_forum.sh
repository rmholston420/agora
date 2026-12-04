#!/usr/bin/env bash
# r10: the live §23.1 FORUM (open_forum / SDX) benchmark round — ATTEMPT 10,
# the n=3 REPEAT.
#
# = the r9 launcher + an n=3 repeat loop + the §23.4 forum-aware analyzer.
# Attempt 10's job is to make the §23.3 forum claim STATISTICAL: instead of
# one run per arm (r9: solo/panel/full, each a single draw from the model's
# stochastic output), it runs 3 REPEATS per arm (9 runs) and reports each arm
# as a mean WITH its min–max spread; a cross-arm delta is called "separable"
# ONLY when the per-repeat ranges do not overlap (analyze_round.py's honesty
# gate — overlapping ranges are reported as "within run-to-run variability",
# no win claimed). The repeat also exercises ADR-SDX-033: the forum_quality
# section of the §23.3 report (stance position diversity / disagreement rate /
# interaction density + the S3 dynamics scalars), which is the forum analogue
# of the research round's accuracy section.
#
# The repeat code revision is the SDX-033 backend: the eval pipeline's
# forum_* columns were introduced at b5eadd0 and backend/ is byte-identical
# from b5eadd0..4e1a270 (the A9 pin 4d8c8ed does NOT carry SDX-033 — its
# forum columns were all blank, which is exactly what this round fixes).
# So the pin is b5eadd0 (the first commit carrying SDX-029 re-cap + SDX-033
# forum eval in backend/); the boundary builds the image from HEAD and its
# step 4c is the fail-closed gate that SDX-033 is actually IN the rebuilt
# image (without it the forum_quality section would be blank and the round's
# whole forum-quality claim would measure nothing).
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r10-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# §23.3 code revision pin — the backend code the image carries (SDX-029 re-cap
# + SDX-033 forum eval columns). b5eadd0 is the first commit with both in
# backend/; backend/ is unchanged through HEAD (docs-only diffs since). The
# boundary builds the image from HEAD and step 4c content-asserts SDX-033,
# so the pin records the code revision, not a live HEAD (the same convention
# attempt-9 used: pinned 4d8c8ed while the ops commit was HEAD at launch).
PIN="b5eadd0"
# 3 repeats per arm (the n=3 that makes the claim statistical).
REPS=3

# A ~15h round must never run twice (three duplicate dispatches hit the r9
# launcher on 2026-12-02; a double-launch would burn the 27B slot for 30h and
# interleave two rounds into the same log). flock the script's own fd: the
# second invocation exits 0 without touching anything.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r10 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r10 forum round (n=$REPS) start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

# Fail-closed code-revision gate: the pin must be an ancestor of HEAD, i.e.
# HEAD is at or after the SDX-033 backend code. A HEAD that has moved BACK
# (or onto a branch without the pin) would build an image that silently
# measures the wrong code — abort before burning the slot. (The boundary's
# step 4c content-assert is the second, independent gate on the actual image.)
if ! git -C "$AGORA" merge-base --is-ancestor "$PIN" HEAD 2>/dev/null; then
  echo "FAIL: pin $PIN is not an ancestor of HEAD — the image would not carry SDX-033; aborting."
  exit 1
fi
echo "=== pin $PIN is an ancestor of HEAD (SDX-033 backend carried) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

export AGORA_EVAL_CODE_REVISION="$PIN"
export AGORA_EVAL_REPETITIONS="$REPS"
echo "=== pinned code revision: $PIN (SDX-029 re-cap + SDX-033 forum eval) | repeats: $REPS ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Boundary runbook FIRST — drains residue, rebuilds the image from the pinned
# HEAD, asserts ADR-SDX-029 (re-cap in all three layers, old caps absent) AND
# ADR-SDX-033 (forum eval columns in the api image), sidecar 200, tripwire
# open, dynamics candidates bounded, global_social day-scope reset. A FAIL
# aborts the round before the driver (and before burning the slot).
bash "$AGORA/ops/benchmarks/section23/boundary_attempt10.sh" || { echo "boundary10 FAIL — aborting round"; exit 1; }

# Distribution-level search gate before launch (ADR-0057): a contaminated
# round ingests 0 sources and measures nothing.
bash "$AGORA/ops/benchmarks/section23/preflight_search.sh" || { echo "search gate FAIL — aborting"; exit 1; }

# Launch: the driver runs IN the API container (in-process create_session +
# in-container HTTP 127.0.0.1:8400 + in-container DB via its own
# AGORA_DATABASE_URL). It runs $REPS repeats of the 3 arms (9 runs total) and
# writes the (arm, run, repeat_index) state to /tmp/forum_r7_state.json.
docker cp "$AGORA/ops/benchmarks/section23/run_forum_round.py" agora-app-api:/tmp/run_forum_round.py
docker exec \
  -e AGORA_EVAL_PROFILE_VERSION_ID="$PVID" \
  -e AGORA_EVAL_API="http://127.0.0.1:8400" \
  -e AGORA_EVAL_CODE_REVISION="$PIN" \
  -e AGORA_EVAL_REPETITIONS="$REPS" \
  agora-app-api python /tmp/run_forum_round.py
rc=$?
echo "=== driver exit=$rc at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
[ "$rc" -ne 0 ] && exit "$rc"

docker cp agora-app-api:/tmp/forum_r7_state.json "$OUT/forum_r7_state.json"
echo "=== state ==="
cat "$OUT/forum_r7_state.json"

# Collect (in-container): the kind-agnostic evaluate verb scores ALL 9 forum
# runs from the packaged DB (3 arms x 3 repeats) and writes ONE combined
# eval-*.csv / eval-*.md to --out (named after the first run). The per-arm
# repeat_index is passed explicitly (the evaluate verb defaults it to the
# global 0..n-1, which would mislabel the repeats — the state file carries
# the correct per-arm index).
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
  --out /tmp/eval-r7
rc2=$?
echo "=== evaluate exit=$rc2 at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# Pull the reports out.
docker cp "agora-app-api:/tmp/eval-r7" "$OUT/"
echo "=== §23.4 n=3 analysis (forum-aware analyzer, ADR-SDX-033) ==="
EVAL_CSV=$(ls "$OUT/eval-r7"/eval-*.csv 2>/dev/null | head -1)
if [ -n "$EVAL_CSV" ]; then
  python3 "$AGORA/ops/benchmarks/section23/analyze_round.py" \
    --round-csv "$EVAL_CSV" \
    --out "$OUT/eval-r7/r10-n3-analysis.md" \
    --title "§23.4 r10 n=$REPS forum repeat analysis" \
    --code-rev "$PIN" \
    || echo "analyzer step failed (non-fatal — the eval CSV is the authoritative record)"
else
  echo "no eval CSV found in $OUT/eval-r7 — skipping analysis"
fi
echo "=== r10 forum round (n=$REPS) done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r7" 2>/dev/null
exit "$rc2"
