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
# Overridable via AGORA_DEBATE_PROFILE_VERSION_ID so a research proxy can route
# seats through the shared boot gateway (PVID endpoint == AGORA_MODEL_BASE_URL
# -> workflow._resolve_gateway "Default" branch -> shared gateway, not a fresh
# per-call direct-to-endpoint gateway). Motion 21B, 2026-12-15: hardcoding the
# :8090 PVID while the worker was repointed to :8490 made every seat open its
# own direct-:8090 gateway, bypassing the proxy (0 completions logged).
PVID="${AGORA_DEBATE_PROFILE_VERSION_ID:-01a2077f-c474-76b9-81a6-f3fae7bbf0f3}"   # dev-default (qwen3.8-27b-code)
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

# 11b. endpoint-equality (ADR-0041 _resolve_gateway; Motion 21B root cause,
#     2026-12-15): the SEAT PVID's endpoint MUST equal the worker's
#     AGORA_MODEL_BASE_URL. Per-call transport is PVID-scoped, not
#     worker-scoped: if the seat PVID's endpoint != the worker default, each
#     seat opens a FRESH per-call direct-to-endpoint gateway that bypasses the
#     shared boot gateway (i.e. a research proxy). Symptom when violated: the
#     run fires green, model_calls land, but 0 completions reach the proxy —
#     the exact degenerate first/second Motion 21B fires. For a normal :8090
#     launch the two are trivially equal (both :8090) so this is a no-op; it
#     only bites on a worker repoint where the seat PVID wasn't matched.
PVID_EP=$(PG "select rtrim(endpoint,'/') from model_profile_versions where id='$PVID';" 2>/dev/null || true)
WKR_EP=$(docker exec agora-app-worker sh -c 'printenv AGORA_MODEL_BASE_URL' 2>/dev/null | sed 's:/*$::')
[ -n "${PVID_EP:-}" ] || fail "could not read seat PVID $PVID endpoint from model_profile_versions"
[ "${PVID_EP}" = "${WKR_EP}" ] || fail "seat PVID endpoint ($PVID_EP) != worker AGORA_MODEL_BASE_URL ($WKR_EP) — seats would open per-call direct gateways, bypassing the boot gateway/proxy"
note "11b. seat PVID endpoint == worker default ($PVID_EP)"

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

# EXP REQ 02: optional per-seat auditor brief. Copied into the container
# and forwarded as AGORA_DEBATE_AUDITOR_BRIEF_FILE (fail-closed in the
# driver if set but unreadable / without SEAT_ENFORCE).
BRIEF_ENV_ARGS=()
if [ -n "${AGORA_DEBATE_AUDITOR_BRIEF_FILE:-}" ]; then
  [ -f "$AGORA/$AGORA_DEBATE_AUDITOR_BRIEF_FILE" ] || fail "auditor brief file not found: $AGORA/$AGORA_DEBATE_AUDITOR_BRIEF_FILE"
  docker cp "$AGORA/$AGORA_DEBATE_AUDITOR_BRIEF_FILE" agora-app-api:/tmp/debate-$MOTION-brief.md
  BRIEF_ENV_ARGS=(-e "AGORA_DEBATE_AUDITOR_BRIEF_FILE=/tmp/debate-$MOTION-brief.md")
  note "auditor brief: ${AGORA_DEBATE_AUDITOR_BRIEF_FILE} (evidence-auditor seat only)"
fi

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

# ADR-0084 (2026-12-13, motion-18 30/30 closeout): client disconnect CANCELS
# the run — it does not just detach the viewer. The driver is fired as a
# backgrounded host `docker exec` client (the container-side driver SURVIVES
# client death — probe-verified in motion 18: reparented, keeps running); the
# watchdog below binds the run's lifetime to this client:
#   * run goes terminal -> wait the 3-predicate drain (run -> activations ->
#     room archived), the same drain the motion-18 harness proved;
#   * client dies first (SIGKILL / host timeout / operator close) AND the run
#     is still live after a grace window -> issue the graceful operator-stop
#     (§15.4, the path method 2 proved), then the same drain;
#   * teardown stuck (run terminal, activations drained, room unarchived for
#     >600s) -> issue the archive command directly (the driver's own teardown
#     endpoint) so a crashed driver cannot pin the next pre-flight's point 8.
# The DRAIN_BOUND_S bound counts from CLIENT DEATH, not from fire: while the
# client is alive and the run is active, the operator is watching and the
# run's own wall/cap bounds it (normal 1-2h operation, unchanged).
# Opt-out (the marked durable case, ADR-0084): AGORA_DEBATE_DETACHED=1
# restores the pre-ADR-0084 semantics (fire, wait on the client, never stop)
# for intentional fire-and-forget launches. Note: the motion-18 harness's
# method-1 (hard client kill) measurements predate this watchdog; reproducing
# the pre-ADR orphan semantics requires AGORA_DEBATE_DETACHED=1.
EXEC_ARGS=(-e AGORA_DEBATE_API="http://127.0.0.1:8400"
  -e AGORA_DEBATE_PROFILE_VERSION_ID="$PVID"
  -e AGORA_DEBATE_MOTION="$MOTION"
  -e AGORA_DEBATE_MOTION_PATH="/tmp/debate-$MOTION.md"
  -e AGORA_DEBATE_OUT="$CONT_OUT")

if [ "${AGORA_DEBATE_DETACHED:-0}" = "1" ]; then
  note "ADR-0084: AGORA_DEBATE_DETACHED=1 — marked durable case (pre-ADR semantics: no stop-on-disconnect)"
  docker exec \
    "${EXEC_ARGS[@]}" \
    "${ARM_ENV_ARGS[@]}" \
    "${SEAT_ENV_ARGS[@]}" \
    "${BRIEF_ENV_ARGS[@]}" \
    "${SHORT_ENV_ARGS[@]}" \
    agora-app-api python /tmp/debate_session.py &
  EXEC_PID=$!
  wait "$EXEC_PID" || rc=$?
else
  docker exec \
    "${EXEC_ARGS[@]}" \
    "${ARM_ENV_ARGS[@]}" \
    "${SEAT_ENV_ARGS[@]}" \
    "${BRIEF_ENV_ARGS[@]}" \
    "${SHORT_ENV_ARGS[@]}" \
    agora-app-api python /tmp/debate_session.py &
  EXEC_PID=$!
  note "driver fired (host exec client pid=$EXEC_PID); ADR-0084 watchdog armed"

  # Discover this motion's run + room. Point 7 guarantees 0 active runs
  # pre-fire, so the newest active forum_session run is ours — the same
  # discovery (with title-marker check) the motion-18 harness uses.
  RUN_ID=""; ROOM_ID=""
  for _ in $(seq 1 24); do
    ROW=$(PG "select r.id, r.room_id, rm.title from runs r join rooms rm on rm.id = r.room_id where r.state in ('active','awaiting_operator') and r.kind = 'forum_session' order by r.started_at desc limit 1;" 2>/dev/null || true)
    if [ -n "$ROW" ]; then
      RUN_ID="${ROW%%|*}"; _rest="${ROW#*|}"; ROOM_ID="${_rest%%|*}"; _title="${_rest#*|}"
      case "$_title" in
        *"$MOTION"*) ;;
        *) note "WARNING: run $RUN_ID title '$_title' lacks marker '$MOTION' (watching anyway)" ;;
      esac
      break
    fi
    sleep 5
  done
  if [ -z "$RUN_ID" ]; then
    note "WARNING: no active forum_session run appeared within 120 s — skipping the watchdog (client-failure path)"
    wait "$EXEC_PID" || rc=$?
  else
    note "watching run $RUN_ID (room $ROOM_ID)"
    DISCONNECT_GRACE_S="${AGORA_DEBATE_DISCONNECT_GRACE_S:-90}"
    DRAIN_BOUND_S="${AGORA_DEBATE_DRAIN_BOUND_S:-1800}"
    ARCHIVE_GRACE_S="${AGORA_DEBATE_ARCHIVE_GRACE_S:-600}"
    CLIENT_DEAD_AT=""; STOPPED=0; UNARCHIVED_AT=""
    while :; do
      NOW=$(date +%s)
      if [ -n "$CLIENT_DEAD_AT" ] && [ $((NOW - CLIENT_DEAD_AT)) -gt "$DRAIN_BOUND_S" ]; then
        fail "ADR-0084: run $RUN_ID did not drain within ${DRAIN_BOUND_S}s of the client dying (stop issued: $STOPPED) — RED: unbounded run"
      fi
      STATE=$(PG "select state::text from runs where id = '$RUN_ID';" 2>/dev/null || true)
      if [ -z "$STATE" ]; then sleep 15; continue; fi
      case "$STATE" in
        active|awaiting_operator)
          if ! kill -0 "$EXEC_PID" 2>/dev/null; then
            if [ -z "$CLIENT_DEAD_AT" ]; then
              CLIENT_DEAD_AT=$NOW
              note "ADR-0084: host exec client gone (run still $STATE) — ${DISCONNECT_GRACE_S}s grace before stop"
            fi
            if [ $((NOW - CLIENT_DEAD_AT)) -ge "$DISCONNECT_GRACE_S" ] && [ "$STOPPED" -eq 0 ]; then
              TOK=$(docker exec agora-app-worker sh -c 'printenv AGORA_OPERATOR_TOKEN' 2>/dev/null || true)
              if [ -z "$TOK" ]; then
                fail "ADR-0084: could not read AGORA_OPERATOR_TOKEN from the worker"
              fi
              CODE="000"
              for _attempt in 1 2 3; do
                IKEY=$(cat /proc/sys/kernel/random/uuid)
                CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST \
                  -H "Authorization: Bearer $TOK" -H "Idempotency-Key: $IKEY" \
                  -H 'Content-Type: application/json' -d '{}' \
                  "http://127.0.0.1:18400/api/rooms/$ROOM_ID/commands/stop" 2>/dev/null || echo 000)
                if [ "$CODE" = "200" ] || [ "$CODE" = "422" ]; then break; fi
                note "ADR-0084: stop attempt $_attempt returned HTTP $CODE — retrying in 30s"
                sleep 30
              done
              if [ "$CODE" = "200" ] || [ "$CODE" = "422" ]; then
                STOPPED=1
                note "ADR-0084: client disconnected, run still $STATE -> graceful operator-stop issued (HTTP $CODE)"
              else
                fail "ADR-0084: graceful stop failed after 3 attempts (last HTTP $CODE) — RED: the run cannot be cancelled"
              fi
            fi
          fi
          ;;
        *)
          NA=$(PG "select count(*) from activations where state in ('queued','running');" 2>/dev/null || true)
          if [ "$NA" != "0" ]; then
            note "ADR-0084: run terminal ($STATE) but $NA activation(s) still reconciling — waiting"
            sleep 15; continue
          fi
          RA=$(PG "select count(*) from rooms where id = '$ROOM_ID' and archived_at is null;" 2>/dev/null || true)
          if [ "$RA" != "0" ]; then
            if [ -z "$UNARCHIVED_AT" ]; then UNARCHIVED_AT=$NOW; fi
            if [ $((NOW - UNARCHIVED_AT)) -ge "$ARCHIVE_GRACE_S" ]; then
              TOK=$(docker exec agora-app-worker sh -c 'printenv AGORA_OPERATOR_TOKEN' 2>/dev/null || true)
              IKEY=$(cat /proc/sys/kernel/random/uuid)
              CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST \
                -H "Authorization: Bearer $TOK" -H "Idempotency-Key: $IKEY" \
                -H 'Content-Type: application/json' -d '{}' \
                "http://127.0.0.1:18400/api/rooms/$ROOM_ID/commands/archive" 2>/dev/null || echo 000)
              if [ "$CODE" = "200" ] || [ "$CODE" = "201" ] || [ "$CODE" = "204" ] || [ "$CODE" = "422" ]; then
                note "ADR-0084: teardown stuck -> room archived directly (HTTP $CODE)"
              else
                note "ADR-0084: direct archive attempt HTTP $CODE (will retry after another ${ARCHIVE_GRACE_S}s)"
              fi
              UNARCHIVED_AT=$NOW
            fi
            sleep 15; continue
          fi
          break
          ;;
      esac
      sleep 15
    done
    note "ADR-0084: drain complete (run terminal, 0 live activations, room archived; final run state=$STATE)"
    # Bounded reap: if the container-side driver is hung in post-stop teardown
    # the client will not exit — after the reap bound proceed to the output
    # pull (outputs may be partial) rather than blocking forever. Killing the
    # host exec client after drain is safe: run terminal + room archived means
    # the driver's full pipeline (transcript -> telemetry -> metrics ->
    # archive) already landed; a still-alive client is a hung tail.
    REAP_BOUND_S="${AGORA_DEBATE_REAP_BOUND_S:-300}"
    REAP_KILLED=0
    W_END=$(( $(date +%s) + REAP_BOUND_S ))
    while kill -0 "$EXEC_PID" 2>/dev/null; do
      if [ "$(date +%s)" -ge "$W_END" ]; then
        note "WARNING: host exec client still alive ${REAP_BOUND_S}s after drain — killing the exec client (driver teardown hung; outputs may be partial)"
        kill -KILL "$EXEC_PID" 2>/dev/null || true
        REAP_KILLED=1
        break
      fi
      sleep 5
    done
    CLIENT_RC=0
    wait "$EXEC_PID" || CLIENT_RC=$?
    # A client death the watchdog caused (bounded reap after a complete drain)
    # is a self-inflicted success — the drain (run terminal + room archived)
    # is the success criterion, not the client's exit code.
    if [ "$REAP_KILLED" -eq 1 ]; then CLIENT_RC=0; fi
    # ADR-0084 policy: a client death that the watchdog bounded (stop issued,
    # drain complete) is a SUCCESS — the bounded stop is the whole point.
    # A driver failure with no stop (natural failure path) propagates its rc.
    if [ "$STOPPED" -eq 1 ] || [ "$CLIENT_RC" -eq 0 ]; then
      rc=0
    else
      rc=$CLIENT_RC
    fi
  fi
fi
rc=${rc:-0}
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
