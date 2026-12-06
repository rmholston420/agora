#!/usr/bin/env bash
# r15: the live §23.1 FORUM (open_forum / SDX) benchmark round — ATTEMPT 15,
# the ADR-SDX-039 LEVER 3 round (truncation salvage, the third sibling flag).
#
# = the r14 launcher + the ADR-SDX-039 Lever 3 change (isolate the
# truncation salvage as the single NEW variable vs r14):
#   TRUNCATION SALVAGE ON — the lever is CODE + a runtime flag
#     (AGORA_FORUM_TRUNCATE_SALVAGE, the third sibling of the prefix + schema
#     salvage flags). The single-variable discipline vs r14 is carried by the
#     code PIN (c644c1f carries the truncation salvage; the r14 image at
#     ca890e2 does not) AND the flag flip: this launcher pins c644c1f and the
#     boundary re-asserts the truncation salvage is in the rebuilt image AND
#     AGORA_FORUM_TRUNCATE_SALVAGE=true in the worker env — without it the
#     round would measure a byte-identical r14 floor under a r15 label.
#   BOTH PRIOR SALVAGE FLAGS ON (UNCHANGED from r13/r14) — AGORA_FORUM_PREFIX_
#     SALVAGE + AGORA_FORUM_SCHEMA_SALVAGE stay true (carried from r13, not
#     variables). AGORA_FORUM_TRUNCATE_SALVAGE=true is the ONE flip vs r14.
#   STANCE-INDEPENDENCE CLAUSE ON (UNCHANGED from r14) — the ADR-SDX-039
#     Lever 2 static clause is CODE carried by the PIN; the boundary re-
#     asserts it (L3=1) so the round does not silently regress Lever 2.
#   SESSION CAP 70 — unchanged control variable (ADR-SDX-038 §3).
#
# The arm spec matches r11-r14 (full:3, panel:1, solo:1 = 5 runs on the
# single :8090 slot) so r15 vs r14 is a clean comparison of the SAME arms /
# n / nudge schedule / both prior salvage flags with ONLY the truncation
# salvage added. MANDATORY 12-point pre-GPU-burn double-check (done 2026-12-06,
# 12/12 green) + the boundary's fail-closed marker guards.
#
# Code revision: the ADR-SDX-039 Lever 3 truncation salvage landed at
# c644c1f. The PIN records that revision; the boundary builds the image from
# HEAD and asserts ALL prior ADRs AND ADR-SDX-039 Lever 3 (truncation salvage
# in the worker image + flag ON) AND Lever 2 (clause L3=1) AND both prior
# salvage flags ON.
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r15-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# §23.3 code revision pin — the ADR-SDX-039 Lever 3 truncation salvage.
PIN="c644c1f"
# Asymmetric spec (matches r11-r14; full carries the n=3 decision arm).
REPS_SPEC="full:3,panel:1,solo:1"
# Uniform default fallback (unused when REPS_SPEC names every arm).
REPS_DEFAULT=1
# ADR-SDX-038 §3 (unchanged control variable): full-arm session cap 70.
SESSION_CAP=70

# A ~7h round must never run twice. flock the script's own fd.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r15 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r15 forum round (ADR-SDX-039 Lever 3, spec=$REPS_SPEC, session_cap=$SESSION_CAP) start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

# Fail-closed code-revision gate: the pin must be an ancestor of HEAD.
if ! git -C "$AGORA" merge-base --is-ancestor "$PIN" HEAD 2>/dev/null; then
  echo "FAIL: pin $PIN is not an ancestor of HEAD — the image would not carry ADR-SDX-039 Lever 3; aborting."
  exit 1
fi
echo "=== pin $PIN is an ancestor of HEAD (ADR-SDX-039 Lever 3 truncation salvage carried) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

export AGORA_EVAL_CODE_REVISION="$PIN"
export AGORA_EVAL_REPETITIONS="$REPS_DEFAULT"
export AGORA_EVAL_REPS_PER_ARM="$REPS_SPEC"
export AGORA_EVAL_SESSION_ACTIVATIONS="$SESSION_CAP"
echo "=== pinned code revision: $PIN (ADR-SDX-039 Lever 3 truncation salvage) | per-arm repeats: $REPS_SPEC | session cap: $SESSION_CAP activations ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Boundary runbook FIRST — no in-flight capability job, drains residue,
# rebuilds the image from HEAD, asserts ALL prior ADRs AND ADR-SDX-039 Lever 3
# (truncation salvage in the worker image + flag ON; Lever 2 clause re-asserted
# L3=1; both prior salvage flags re-asserted ON from r13/r14), sidecar 200,
# tripwire open, dynamics candidates bounded, global_social day-scope reset.
# A FAIL aborts.
bash "$AGORA/ops/benchmarks/section23/boundary_attempt15.sh" || { echo "boundary15 FAIL — aborting round"; exit 1; }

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
  --out /tmp/eval-r15
rc2=$?
echo "=== evaluate exit=$rc2 at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# Pull the reports out.
docker cp "agora-app-api:/tmp/eval-r15" "$OUT/"
echo "=== §23.4 ADR-SDX-039 Lever 3 analysis (forum-aware analyzer) ==="
EVAL_CSV=$(ls "$OUT/eval-r15"/eval-*.csv 2>/dev/null | head -1)
if [ -n "$EVAL_CSV" ]; then
  python3 "$AGORA/ops/benchmarks/section23/analyze_round.py" \
    --round-csv "$EVAL_CSV" \
    --out "$OUT/eval-r15/r15-adr-sdx039-lever3-analysis.md" \
    --title "§23.4 attempt-15 ADR-SDX-039 Lever 3 truncation-salvage analysis (full n=3 cap-70, panel/solo n=1)" \
    --code-rev "$PIN" \
    || echo "analyzer step failed (non-fatal — the eval CSV is the authoritative record)"
else
  echo "no eval CSV found in $OUT/eval-r15 — skipping analysis"
fi
echo "=== r15 forum round (ADR-SDX-039 Lever 3, spec=$REPS_SPEC, session_cap=$SESSION_CAP) done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r15" 2>/dev/null
exit "$rc2"
