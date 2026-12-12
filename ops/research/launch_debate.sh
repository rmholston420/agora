#!/usr/bin/env bash
# Agora research-debate series — single-motion launcher.
#
# Host-side: runs the pre-GPU-burn double-check (12 points, fail-closed), then
# docker cp's the motion file + the in-container driver into the API container
# and fires ONE 4-seat evidence-governed debate session on :8090. The driver
# pulls the visible post transcript out as markdown for the adjudication
# artifact. No image rebuild is needed for a debate (no backend/src change
# since the last packaged build — assert that here).
#
# Usage: launch_debate.sh <motion-id> <motion-file>
#   e.g. launch_debate.sh ie-1 ops/research/motions/ie-1.md
#
# The debate is a live-model run on the single :8090 slot. It is serial and
# ~1-2h, so it is launched in the BACKGROUND by the operator (not this
# script); this script is the fail-closed GATE — a RED pre-flight aborts
# before a single GPU minute is spent.
#
# ADR-0083 (2026-12-09): platform-enforced debate seats (B′-platform). The
# "no backend/src change" premise (point 11) now means "no change since the
# ADR-0083 SURGICAL docker-cp deploy" (6 src files + migration b9c7a2e4d1f0
# cp'd into /app/src + site-packages of both containers; the entrypoint
# auto-ran the migration on restart — DB head is now b9c7a2e4d1f0). No image
# rebuild. Set AGORA_DEBATE_SEAT_ENFORCE=1 to fire the single-variable
# platform re-test (the driver binds each member's seat into the frozen
# standing identity); unset = the prompt-only baseline (byte-identical).

set -euo pipefail

AGORA=/home/rmholston/dev/agora
MOTION="${1:?usage: launch_debate.sh <motion-id> <motion-file>}"
MOTION_FILE="${2:?usage: launch_debate.sh <motion-id> <motion-file>}"
PVID="01a2077f-c474-76b9-81a6-f3fae7bbf0f3"   # dev-default profile version (qwen3.8-27b-code)
PIN="fd492db"   # r15 close (Lever 3 live) — must be an ancestor of HEAD
OUT="$AGORA/ops/research/adjudications"
mkdir -p "$OUT"

note() { echo "[$(date '+%H:%M:%S')] $*"; }
fail() { echo "[$(date '+%H:%M:%S')] RED: $*" >&2; exit 1; }

PG() { docker exec agora-app-postgres psql -U agora -d agora -tAc "$1"; }

note "=== pre-GPU-burn double-check (debate $MOTION) ==="

# 1. git state: pin is an ancestor of HEAD + tracked tree clean (debate is
#    docs + ops-only, so a dirty tree would only mean uncommitted debate work
#    — warn, don't hard-fail, since the launcher is not committing code).
cd "$AGORA"
git merge-base --is-ancestor "$PIN" HEAD 2>/dev/null || fail "pin $PIN not an ancestor of HEAD"
note "1. pin $PIN is an ancestor of HEAD (Lever 3 carried)"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  note "1b. WARNING: tracked tree dirty (debate does not need a clean tree, continuing)"
fi

# 2. persistent-shell DB env must be 0 (no leaked packaged-DB URL).
N=$(env | grep -cE 'AGORA_DATABASE_URL|DBOS_SYSTEM_DATABASE_URL' || true)
[ "${N:-0}" -eq 0 ] || fail "persistent shell has $N AGORA_DATABASE_URL/DBOS env leak"
note "2. persistent-shell DB env = 0"

# 3. no stray host workers (identify-before-kill: only the container worker
#    is expected; a host pid is legitimate only if it maps to the worker cgroup).
STRAY=$(pgrep -af 'agora[.]runtime[.]worker' 2>/dev/null | grep -v '\[docker\]\|conmon' || true)
if [ -n "$STRAY" ]; then
  note "3. inspecting host worker pid(s):"
  while read -r pid _; do
    CG=$(cat /proc/$pid/cgroup 2>/dev/null | grep -o 'docker-[0-9a-f]\{64\}' | head -1)
    if [ -n "$CG" ]; then
      note "   pid=$pid cgroup=$CG (container worker — OK)"
    else
      fail "stray host worker pid=$pid (no docker cgroup)"
    fi
  done <<<"$STRAY"
else
  note "3. no stray host workers"
fi

# 4. containers healthy.
for c in agora-app-worker agora-app-api agora-app-searxng agora-app-postgres; do
  S=$(docker ps --filter name="$c" --filter status=running --format '{{.Names}}' | grep -c "$c" || true)
  [ "${S:-0}" -ge 1 ] || fail "container $c not running"
done
WSTATE=$(docker inspect --format '{{.State.Health.Status}}' agora-app-worker 2>/dev/null || echo unknown)
[ "$WSTATE" = "healthy" ] || fail "worker not healthy ($WSTATE)"
note "4. worker+api healthy, searxng+postgres up"

# 5. in-worker SearXNG sidecar = 200 (a dead sidecar -> degenerate empty search).
SC=$(docker exec agora-app-worker sh -c 'curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:8080/search?q=test&format=json"' 2>/dev/null || echo 000)
[ "$SC" = "200" ] || fail "in-worker SearXNG sidecar returned $SC (need 200)"
note "5. SearXNG sidecar 200"

# 5b. search-provider CREDENTIAL: the primary provider's key must be present in
#     the worker env. The Tavily key rides on the creation-time shell env (it is
#     ${AGORA_TAVILY_API_KEY} in compose, sourced from .env.local by the launch
#     scripts); a `docker compose up -d` that does NOT source .env.local resolves
#     it to empty, and EVERY seat's live web_search then fails no_api_key while
#     the sidecar (point 5) still 200s — the whole live-evidence foundation
#     silently dies while pre-flight stays green. C-2 2026-12-09.
PROV=$(docker exec agora-app-worker sh -c 'echo "${AGORA_SEARCH_PROVIDER:-}"' 2>/dev/null)
if [ "$PROV" = "tavily" ]; then
  KLEN=$(docker exec agora-app-worker sh -c 'echo "${#AGORA_TAVILY_API_KEY}"' 2>/dev/null || echo 0)
  [ "${KLEN:-0}" -ge 1 ] || fail "AGORA_TAVILY_API_KEY empty in worker (recreate that didn't source .env.local — source it, re-export, recreate worker)"
  note "5b. search provider=tavily, key present (len=$KLEN)"
elif [ "$PROV" = "searxng" ]; then
  note "5b. search provider=searxng (covered by point 5)"
else
  fail "unknown/empty AGORA_SEARCH_PROVIDER='$PROV'"
fi

# 6. :8090 serving.
H=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8090/health 2>/dev/null || echo 000)
[ "$H" = "200" ] || fail ":8090 health $H (need 200)"
note "6. :8090 = 200"

# 7. no live round state.
R=$(PG "select count(*) from runs where state in ('active','awaiting_operator');")
A=$(PG "select count(*) from activations where state in ('queued','running');")
[ "${R:-1}" -eq 0 ] || fail "$R active/awaiting runs"
[ "${A:-1}" -eq 0 ] || fail "$A queued/running activations"
note "7. no live round state (0 runs / 0 activations)"

# 8. budgets 0/0 + 0 non-archived tick rooms (the real dynamics cost).
SPENT=$(PG "select coalesce((spent->>'tokens')::numeric,0)::bigint from resource_budget_scopes where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1;")
LIVE_ROOMS=$(PG "select count(*) from rooms where mode in ('open_forum','hybrid') and archived_at is null;")
note "8. global_social spent=${SPENT:-?} | non-archived tick rooms=${LIVE_ROOMS:-?}"
if [ "${LIVE_ROOMS:-0}" -gt 5 ]; then
  fail "$LIVE_ROOMS non-archived open_forum/hybrid rooms — archive dead test rooms first"
fi
if [ "${SPENT:-0}" -gt 0 ]; then
  note "   resetting global_social day-scope spend (soak residue)"
  PG "update resource_budget_scopes set spent='{}', reserved='{}' where scope_type='global_social' and window_start::date=CURRENT_DATE"
fi

# 9. launcher lock free.
flock -n "$AGORA/.launch.lock" -c 'true' 2>/dev/null || fail ".launch.lock busy"
note "9. launcher lock free"

# 11. image content: no backend/src change since the last packaged build (the
#     debate needs NO rebuild — it runs the running image). Assert the latest
#     backend/ commit is an ancestor already present in the running worker
#     image (proxied by: the r15 pin's Lever-3 marker is in the worker image).
L3=$(docker exec agora-app-api sh -c "grep -c 'AGORA_FORUM_TRUNCATE_SALVAGE' /app/src/agora/settings.py" 2>/dev/null || true)
[ "${L3:-0}" -ge 1 ] || fail "api image lacks the r15 Lever-3 marker (image stale vs pin)"
note "11. api image carries the r15 pin's markers (no rebuild needed)"

# 12. :8090 restart-ISA tripwire: the running pid owns the GPU context AND the
#     ExecStart restart target is a CUDA build (a crash-restart picks up CUDA,
#     not CPU).
GPUPID=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader | head -1)
[ -n "$GPUPID" ] || fail "no GPU compute pid (is :8090 GPU-serving?)"
EXEC=$(systemctl --user cat llama-server-8090.service 2>/dev/null | grep -oP 'ExecStart=\K\S+' | head -1)
BD=$(dirname "$(dirname "$EXEC")")
CUDA=$(grep -E '^GGML_CUDA:' "$BD/CMakeCache.txt" 2>/dev/null)
echo "$CUDA" | grep -q 'ON' || fail ":8090 ExecStart build dir $BD is not CUDA ($CUDA)"
note "12. :8090 GPU pid=$GPUPID | ExecStart $BD | $CUDA (restart-safe)"

note "=== pre-flight GREEN — launching debate $MOTION ==="

# Dry-run gate (PRE_FLIGHT_ONLY=1): the 12-point pre-flight is the canonical
# fail-closed boundary before ANY >=1h :8090 burn (operator rule: clear every
# red before firing). PRE_FLIGHT_ONLY runs all 12 checks and exits 0 WITHOUT
# copying/firing, so the same script is both the read-only double-check and the
# launcher. The operator fires by re-running WITHOUT the flag (all-green).
if [ "${PRE_FLIGHT_ONLY:-0}" = "1" ]; then
  note "PRE_FLIGHT_ONLY=1 — all 12 checks GREEN, NOT firing (dry-run exit 0)"
  exit 0
fi

# Output locations: defaults keep the historical single-motion layout
# (/tmp/debate-$MOTION -> $OUT/debate-$MOTION). The EXP-1 pilot overrides
# both per cell (AGORA_DEBATE_OUT / AGORA_DEBATE_HOST_OUT) so each
# motion x arm lands in ops/research/adjudications/exp1/<MOTION>-arm-<ARM>/
# exactly where manifest-pilot.json's cells array points the scorer.
CONT_OUT="${AGORA_DEBATE_OUT:-/tmp/debate-$MOTION}"
HOST_OUT="${AGORA_DEBATE_HOST_OUT:-$OUT/debate-$MOTION}"

# Copy the motion file + the in-container driver (+ arm module) into the API
# container.
docker cp "$AGORA/$MOTION_FILE" agora-app-api:/tmp/debate-$MOTION.md
docker cp "$AGORA/ops/research/debate_session.py" agora-app-api:/tmp/debate_session.py
docker cp "$AGORA/ops/research/debate_arms.py" agora-app-api:/tmp/debate_arms.py
docker cp "$AGORA/ops/research/seat_telemetry.py" agora-app-api:/tmp/seat_telemetry.py

# Fire in the background (the debate is a 1-2h live-model run). The operator
# starts this line with background=true + notify; here we just launch it and
# hand back the state path so the transcript can be collected on completion.
# EXP-1 arm passthrough: AGORA_DEBATE_ARM is honored only when the operator
# sets it (default = series-standard 4-seat debate, unchanged behavior).
ARM_ENV_ARGS=()
if [ -n "${AGORA_DEBATE_ARM:-}" ]; then
  ARM_ENV_ARGS=(-e "AGORA_DEBATE_ARM=${AGORA_DEBATE_ARM}")
  note "EXP-1 arm: ${AGORA_DEBATE_ARM}"
fi
# ADR-0083 passthrough: AGORA_DEBATE_SEAT_ENFORCE=1 binds each member's seat
# into the frozen standing identity (the single-variable platform re-test).
# Unset (default) = the prompt-only baseline, byte-identical pre-ADR-0083.
SEAT_ENV_ARGS=()
if [ -n "${AGORA_DEBATE_SEAT_ENFORCE:-}" ]; then
  SEAT_ENV_ARGS=(-e "AGORA_DEBATE_SEAT_ENFORCE=${AGORA_DEBATE_SEAT_ENFORCE}")
  note "ADR-0083 seat-enforce: ${AGORA_DEBATE_SEAT_ENFORCE}"
else
  # Fail-closed (post motion-15 flag-drop, 2026-12-10): in the B'-platform
  # standing-default era a bare launch silently produces a prompt-only
  # baseline draw (seats NULL, self-claim collapse). A baseline draw now
  # requires an explicit PROMPT_ONLY_OK=1 acknowledgement.
  if [ -z "${PROMPT_ONLY_OK:-}" ]; then
    fail "AGORA_DEBATE_SEAT_ENFORCE unset — this would launch a PROMPT-ONLY baseline draw. Fire with AGORA_DEBATE_SEAT_ENFORCE=1 (standing default since ADR-0083), or set PROMPT_ONLY_OK=1 to deliberately run the baseline."
  fi
  note "RED: PROMPT-ONLY baseline draw (PROMPT_ONLY_OK=1) — seats will be NULL in room_members; drift expected. NOT a B'-platform confirmation draw."
fi
# 2026-12-12 operator GO (motion-18 short-run un-freeze): forward the
# short-run knobs to the container ONLY when the operator sets them.
# Unset = the driver's frozen defaults (10800 s wall / 100 activations),
# byte-identical to every pre-GO launch. Set only by
# orphan_ratio_trial.py short mode (wall 900 s + activation cap 16).
SHORT_ENV_ARGS=()
if [ -n "${AGORA_DEBATE_SESSION_WALL_S:-}" ]; then
  SHORT_ENV_ARGS+=(-e "AGORA_DEBATE_SESSION_WALL_S=${AGORA_DEBATE_SESSION_WALL_S}")
  note "short-run wall: ${AGORA_DEBATE_SESSION_WALL_S}s (frozen default 10800s)"
fi
if [ -n "${AGORA_DEBATE_SESSION_ACTIVATIONS:-}" ]; then
  SHORT_ENV_ARGS+=(-e "AGORA_DEBATE_SESSION_ACTIVATIONS=${AGORA_DEBATE_SESSION_ACTIVATIONS}")
  note "short-run activation cap: ${AGORA_DEBATE_SESSION_ACTIVATIONS} (frozen default 100)"
fi
mkdir -p "$HOST_OUT"
docker exec \
  -e AGORA_DEBATE_API="http://127.0.0.1:8400" \
  -e AGORA_DEBATE_PROFILE_VERSION_ID="$PVID" \
  -e AGORA_DEBATE_MOTION="$MOTION" \
  -e AGORA_DEBATE_MOTION_PATH="/tmp/debate-$MOTION.md" \
  -e AGORA_DEBATE_OUT="$CONT_OUT" \
  "${ARM_ENV_ARGS[@]}" \
  "${SEAT_ENV_ARGS[@]}" \
  "${SHORT_ENV_ARGS[@]}" \
  agora-app-api python /tmp/debate_session.py

rc=$?
note "=== driver exit=$rc at $(date '+%Y-%m-%d %H:%M:%S %Z') ==="

# Pull the outputs out.
docker cp "agora-app-api:$CONT_OUT" "$HOST_OUT"
# docker cp of a container DIRECTORY lands nested ($HOST_OUT/<dir>/); the
# manifest's state_path expects the files directly under $HOST_OUT — flatten.
_inner="$(basename "$CONT_OUT")"
if [ -d "$HOST_OUT/$_inner" ]; then
  find "$HOST_OUT/$_inner" -maxdepth 1 -mindepth 1 -exec mv {} "$HOST_OUT"/ \;
  rmdir "$HOST_OUT/$_inner"
fi
note "=== outputs -> $HOST_OUT ==="
ls -la "$HOST_OUT" 2>/dev/null || true
exit "$rc"
