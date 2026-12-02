#!/usr/bin/env bash
# r7: the first live §23.1 FORUM (open_forum / SDX) benchmark round.
#
# Precedents: research rounds v1..v6 (v6 = round of record, 3 arms x 3
# repeats, out/v6). Those used the research harness (python -m
# agora.eval.run benchmark), which is research-shaped (POST /runs ->
# kind=research_protocol, the retired ADR-0039 path) and cannot launch forum
# sessions. Forum sessions have NO HTTP start route (SOC-3: in-process
# create_session only), so this round uses ops/benchmarks/section23/
# run_forum_round.py (the forum analogue): 3 arms (solo/panel/full = 1/2/3
# structured-discussion rounds, IDENTICAL 3-member panels + ceilings),
# serial on the single :8090 slot, launched in the packaged API container.
#
# Arms x 1 repeat = 3 runs. The research rounds used 3 repeats for
# run-to-run spread; this round is single-trial (the 27B forum suite is
# borderline by construction, T8.6 — the §23.3 report says so explicitly and
# the numbers are directional, same caveat class as research v1).
#
# Collect: the kind-agnostic read-only `evaluate` verb (SOC-11e) scores the
# forum runs. It runs IN the API container using that container's own
# AGORA_DATABASE_URL (the packaged DB, 172.25.0.3:5432) — no host->container
# IP dependency, and the code_revision repro envelope reflects the image's
# own live config (AGORA_MODEL_FAKE / search_provider / slots).
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r7-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# A single ~3h round must never run twice (three duplicate dispatches hit this
# launcher on 2026-12-02; a double-launch would burn the 27B slot for 6h and
# interleave two rounds into the same log). flock the script's own fd: the
# second invocation exits 0 without touching anything.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r7 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r7 forum round start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

# §23.3: pin the code revision to the tree the worker image actually carries.
# The image is rebuilt from HEAD at round launch (the SDX-020 operator-note
# poison-edge fix — ADR-SDX-020 — is in this tree; the pre-fix 30795d3 image
# crash-looped the worker on the first r7 attempt). The v6 lesson: a mid-round
# host HEAD corrupts the record, so pin the image-verified tree.
PIN="${AGORA_EVAL_CODE_REVISION:-798dfa6}"
export AGORA_EVAL_CODE_REVISION="$PIN"
echo "=== pinned code revision: $PIN ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Distribution-level search gate before launch (ADR-0057): a contaminated
# round ingests 0 sources and measures nothing.
bash "$AGORA/ops/benchmarks/section23/preflight_search.sh" || { echo "search gate FAIL — aborting"; exit 1; }

# Launch: the driver runs IN the API container (in-process create_session +
# in-container HTTP 127.0.0.1:8400 + in-container DB via its own
# AGORA_DATABASE_URL). It writes the (arm, run) state to /tmp/forum_r7_state.json.
docker cp "$AGORA/ops/benchmarks/section23/run_forum_round.py" agora-app-api:/tmp/run_forum_round.py
docker exec \
  -e AGORA_EVAL_PROFILE_VERSION_ID="$PVID" \
  -e AGORA_EVAL_API="http://127.0.0.1:8400" \
  -e AGORA_EVAL_CODE_REVISION="$PIN" \
  agora-app-api python /tmp/run_forum_round.py
rc=$?
echo "=== driver exit=$rc at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
[ "$rc" -ne 0 ] && exit "$rc"

docker cp agora-app-api:/tmp/forum_r7_state.json "$OUT/forum_r7_state.json"
echo "=== state ==="
cat "$OUT/forum_r7_state.json"

# Collect (in-container): the kind-agnostic evaluate verb scores the 3 forum
# runs from the packaged DB and writes eval-*.csv / eval-*.md to --out.
mapfile -t RUNS < <(python3 -c "import json;[print(a['run_id']) for a in json.load(open('$OUT/forum_r7_state.json'))['arms']]")
mapfile -t ARMS < <(python3 -c "import json;[print(a['arm']) for a in json.load(open('$OUT/forum_r7_state.json'))['arms']]")
EV_ARGS=()
for i in "${!RUNS[@]}"; do
  EV_ARGS+=(--run "${RUNS[$i]}" --topic forum-debate-value --arm "${ARMS[$i]}")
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
echo "=== r7 forum round done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r7" 2>/dev/null
exit "$rc2"
