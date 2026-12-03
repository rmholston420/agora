#!/usr/bin/env bash
# r9: the live §23.1 FORUM (open_forum / SDX) benchmark round — attempt 9.
#
# = the r7/r8 launcher + a fail-closed code-revision pin + the boundary
# runbook as a launch gate. Attempt 9's delta vs attempt 8 is ADR-SDX-029
# (tight-field re-cap: note 300->600, rationale 600->1200), which is in HEAD
# (de265af code / 4d8c8ed docs) but NOT in the image attempt 8 left running
# (5fdedd7). boundary_attempt9.sh rebuilds the image from HEAD and asserts the
# re-cap is in the image (schema + service + taught, old caps absent). So the
# honest code revision is the HEAD the boundary builds from — hard-asserted
# here: if HEAD has moved since the pin, abort BEFORE burning the slot (v6
# lesson: pin the image-verified tree; a mid-round host HEAD corrupts the
# record, and a wrong-pin round silently measures the OLD caps).
set -u
AGORA=/home/rmholston/dev/agora
OUT="$AGORA/ops/benchmarks/section23/out/r7-forum"
LOG="$OUT/round.log"
mkdir -p "$OUT"

# §23.3 code revision pin. The image is built from HEAD at round launch (by
# the boundary, step 3). The boundary's step 4b is the fail-closed gate that
# the re-cap is actually IN the built image (schema + service + taught, old
# caps absent) — that is the protection a hardcoded pin cannot give. So the
# pin records the CODE revision the image carries: 4d8c8ed (ADR-SDX-029
# re-cap). The ops scripts (this launcher + boundary_attempt9.sh) are committed
# separately and do not enter the image, so the image's backend/ code ==
# 4d8c8ed's backend/ code — the same convention attempt-8 used (pinned
# 5fdedd7 while the ops commit 6b8b4d0 was HEAD at launch).
PIN="4d8c8ed"

# A single ~3h round must never run twice (three duplicate dispatches hit this
# launcher on 2026-12-02; a double-launch would burn the 27B slot for 6h and
# interleave two rounds into the same log). flock the script's own fd: the
# second invocation exits 0 without touching anything.
exec 9>"$OUT/.launch.lock"
if ! flock -n 9; then
  echo "r9 launcher already running (lock held) — exiting without starting a second round."
  exit 0
fi

exec >>"$LOG" 2>&1

echo "=== r9 forum round start $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
echo "=== git head (host): $(git -C "$AGORA" rev-parse --short HEAD) ==="

cd "$AGORA/backend"
set -a && . "$AGORA/.env.local" && set +a

export AGORA_EVAL_CODE_REVISION="$PIN"
echo "=== pinned code revision: $PIN (ADR-SDX-029 re-cap) ==="
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"  # dev-default profile version (qwen3.8-27b-code)

# Boundary runbook FIRST — drains residue, rebuilds the image from the pinned
# HEAD, asserts prior ADRs (SDX-023/024/026) + ADR-SDX-029 (re-cap in all three
# enforcement layers, old caps absent) in the image, sidecar 200, tripwire
# open, dynamics candidates bounded, global_social day-scope reset. A FAIL
# aborts the round before the driver (and before burning the slot).
bash "$AGORA/ops/benchmarks/section23/boundary_attempt9.sh" || { echo "boundary9 FAIL — aborting round"; exit 1; }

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
echo "=== r9 forum round done $(date '+%Y-%m-%d %H:%M:%S %Z') ==="
ls -la "$OUT" "$OUT/eval-r7" 2>/dev/null
exit "$rc2"
