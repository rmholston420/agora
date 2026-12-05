#!/usr/bin/env bash
# r12: the live §23.1 FORUM (open_forum / SDX) benchmark round — ATTEMPT 12,
# the ADR-SDX-038 round.
#
# = the r11 launcher + the ADR-SDX-038 changes (isolate the salvage lever as
# the single variable against rep2-class invalids):
#   SALVAGE ON — the worker runs with AGORA_FORUM_PREFIX_SALVAGE=true (set by
#     boundary_attempt12.sh, which does the compose recreate; this launcher
#     only runs the driver and does NOT touch compose, so it inherits the
#     salvage-ON worker the boundary already recreated).
#   SESSION CAP 70 — the driver's session activation ceiling drops 100 -> 70
#     (AGORA_EVAL_SESSION_ACTIVATIONS, read by run_forum_round.py). This is the
#     ADR-SDX-038 CONTROL variable: it holds the full-arm register + the
#     length-scaled invalid floor in-band so the salvage A/B is interpretable
#     (NOT a lever being tested — see docs/research/attempt12-lever-research.md
#     §3, which carries the honest caveat that r10's no-lever control register
#     DECLINED with length, so the cap is a control, not a claimed fix).
#   LEVER 1 REVERTED (ADR-SDX-038 decision 1) — the body soft-target is gone.
#   LEVER 2 KEPT (ADR-SDX-038 decision 2) — the stance-elicitation sequence
#     text is unchanged (diversity expectation dropped; the taught string is
#     the same, so it is not a new variable this round).
#
# The arm spec matches r11 (full:3, panel:1, solo:1 = 5 runs ≈ 3h on the single
# :8090 slot) so r12 vs r11 is a clean comparison of the SAME arms / n / nudge
# schedule with ONLY salvage-ON + session-cap-70 changed. The full arm carries
# n=3 (the decision arm — it runs the longest register, where salvage matters
# most); panel + solo are single no-regression checks (salvage must not change
# their already-low invalid rates or break dispatch). MANDATORY 12-point
# pre-GPU-burn double-check + the boundary's fail-closed marker guards.
#
# Code revision: the ADR-SDX-038 salvage (feature-flagged) landed at 4600909.
# The PIN records that revision; the boundary builds the image from HEAD and
# step 4a/4b content-assert the salvage IS in the rebuilt image AND the worker
# env is salvage-ON (without it the round would measure flag-off under a
# salvage-ON label).
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r12-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# §23.3 code revision pin — the ADR-SDX-038 salvage commit.
PIN="4600909"
# Asymmetric spec (matches r11; full carries the n=3 decision arm).
REPS_SPEC="full:3,panel:1,solo:1"
# Uniform default fallback (unused when REPS_SPEC names every arm).
REPS_DEFAULT=1
# ADR-SDX-038 §3: cap the full-arm session at 70 activations (control variable).
SESSION_CAP=70

# A ~3h round must never run twice. flock the script's own fd.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r12 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r12 forum round (ADR-SDX-038, spec=$REPS_SPEC, session_cap=$SESSION_CAP) start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

# Fail-closed code-revision gate: the pin must be an ancestor of HEAD.
if ! git -C "$AGORA" merge-base --is-ancestor "$PIN" HEAD 2>/dev/null; then
  echo "FAIL: pin $PIN is not an ancestor of HEAD — the image would not carry ADR-SDX-038 salvage; aborting."
  exit 1
fi
echo "=== pin $PIN is an ancestor of HEAD (ADR-SDX-038 salvage carried) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

export AGORA_EVAL_CODE_REVISION="$PIN"
export AGORA_EVAL_REPETITIONS="$REPS_DEFAULT"
export AGORA_EVAL_REPS_PER_ARM="$REPS_SPEC"
export AGORA_EVAL_SESSION_ACTIVATIONS="$SESSION_CAP"
echo "=== pinned code revision: $PIN (ADR-SDX-038 salvage) | per-arm repeats: $REPS_SPEC | session cap: $SESSION_CAP activations ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Boundary runbook FIRST — no in-flight capability job, drains residue,
# rebuilds the image from HEAD, asserts ALL prior ADRs AND ADR-SDX-038 (salvage
# in the worker image AND salvage-ON at runtime; L1 absent / L2 present),
# sidecar 200, tripwire open, dynamics candidates bounded, global_social
# day-scope reset. It recreates the worker WITH salvage ON. A FAIL aborts.
bash "$AGORA/ops/benchmarks/section23/boundary_attempt12.sh" || { echo "boundary12 FAIL — aborting round"; exit 1; }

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
  --out /tmp/eval-r12
rc2=$?
echo "=== evaluate exit=$rc2 at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# Pull the reports out.
docker cp "agora-app-api:/tmp/eval-r12" "$OUT/"
echo "=== §23.4 ADR-SDX-038 salvage analysis (forum-aware analyzer) ==="
EVAL_CSV=$(ls "$OUT/eval-r12"/eval-*.csv 2>/dev/null | head -1)
if [ -n "$EVAL_CSV" ]; then
  python3 "$AGORA/ops/benchmarks/section23/analyze_round.py" \
    --round-csv "$EVAL_CSV" \
    --out "$OUT/eval-r12/r12-adr-sdx038-analysis.md" \
    --title "§23.4 attempt-12 ADR-SDX-038 salvage analysis (full n=3 cap-70, panel/solo n=1)" \
    --code-rev "$PIN" \
    || echo "analyzer step failed (non-fatal — the eval CSV is the authoritative record)"
else
  echo "no eval CSV found in $OUT/eval-r12 — skipping analysis"
fi
echo "=== r12 forum round (ADR-SDX-038, spec=$REPS_SPEC, session_cap=$SESSION_CAP) done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r12" 2>/dev/null
exit "$rc2"
