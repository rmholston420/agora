#!/usr/bin/env bash
# Serial supervisor: the 5 deep-arm origin debates, one at a time on the
# single :8090 slot. Resumable + fail-closed.
#
# Uralic (motion 1) is fired by launch_debate.sh separately (it is in flight
# when this supervisor starts). The supervisor WAITS for Uralic's run to reach
# a terminal state, VERIFIES it, then chains motions 2-5:
#   yeneseian-origin -> ket-origin -> altaian-origin -> ashina-origin
#
# Per motion: the launcher re-runs its full 12-point fail-closed pre-flight,
# fires the driver (foreground), auto-archives the room, and pulls outputs.
# This supervisor then VERIFIES each run:
#   (a) launcher rc == 0
#   (b) run.state == 'completed'   (not failed/active)
#   (c) 6 distinct seats fired     (the fanout fix held for this motion)
#   (d) room archived
# On ANY failure it STOPS, writes STOP-<motion>.flag, and exits (so the
# operator/agent is notified and can diagnose + fix + re-launch). It does NOT
# attempt to "fix" — the fix judgment is the operator's.
#
# Resumable: a motion whose run already reached 'completed' is SKIPPED. So
# re-launching this script after a crash/resume continues where it left off.
#
# Env (fire-time), baked to match the Uralic re-fire that was verified healthy:
#   AGORA_DEBATE_ARM=deep AGORA_DEBATE_SEAT_ENFORCE=1
# The deep wall ceiling (25200s) is now the driver default (e98c7e3).
set -u
cd /home/rmholston/dev/agora
AGORA=$(pwd)
LOG=/home/rmholston/.hermes/cache/scratch/debate-series-supervisor.log
FLAGDIR="$AGORA/ops/research/motions"
export AGORA_DEBATE_ARM=deep
export AGORA_DEBATE_SEAT_ENFORCE=1

# Motion 1 (in flight when the supervisor starts) — verified, not re-fired.
URALIC_RUN=01a26b05-bfe9-7659-84ac-97b19546f328
# Motions 2-5 in fire order.
# (2026-12-12 fix: charter is `yeniseian-origin.md` — first supervisor
# launch typed `yeneseian-origin` and the fail-closed STOP caught it.)
MOTIONS="yeniseian-origin ket-origin altaian-origin ashina-origin"

pg() { docker exec -e PGUSER=agora agora-app-postgres psql -tA -F'|' -d agora -c "$1" 2>/dev/null; }
say() { echo "[$(date -u '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"; }

# The prior launcher holds .launch.lock until ITS process exits (docker cp +
# teardown). The run can reach a terminal state a few minutes before that, so
# wait for the lock to free before firing the next motion (else the launcher's
# fail-closed point 9 REDs).
wait_lock() {
  while ! flock -n "$AGORA/.launch.lock" -c 'true' 2>/dev/null; do
    say "launch.lock busy (prior launcher still tearing down); waiting 2 min…"
    sleep 120
  done
  say "launch.lock free."
}

run_of() { # newest run for a room created after $1 (epoch-iso)
  local after="$1"
  pg "select r.id from runs r join rooms rm on rm.id=r.room_id where rm.mode='open_forum' and rm.created_at > '$after' order by r.started_at desc limit 1"
}
verify_run() { # $1=motion  $2=run-id -> 0 if healthy, 1 if not (reason on stderr)
  local motion="$1" run="$2" state seats archived
  state=$(pg "select state from runs where id='$run'")
  seats=$(pg "select count(distinct agent_id) from activations where run_id='$run'")
  archived=$(pg "select archived_at is not null from rooms r where r.id=(select room_id from runs where id='$run')")
  if [ "$state" != "completed" ]; then echo "$motion: run.state=$state (need completed)"; return 1; fi
  if [ "${seats:-0}" -lt 6 ]; then echo "$motion: only ${seats:-0}/6 seats fired (fanout regression?)"; return 1; fi
  if [ "$archived" != "t" ]; then echo "$motion: room not archived"; return 1; fi
  say "VERIFY OK $motion: run=$run state=$state seats=$seats archived=$archived"
  return 0
}

say "SUPERVISOR START (pid $$) motions2-5=$MOTIONS"

# ── 0. wait for Uralic to reach a terminal state (it is in flight) ──
say "waiting for Uralic ($URALIC_RUN) to finish…"
while true; do
  st=$(pg "select state from runs where id='$URALIC_RUN'")
  [ "$st" = "active" ] || [ "$st" = "awaiting_operator" ] || break
  sleep 300
done
say "Uralic terminal: state=$st"
if verify_run uralic-origin "$URALIC_RUN"; then
  say "Uralic VERIFIED — proceeding to chain."
else
  say "STOP: Uralic failed verification."
  date -u '+%s' > "$FLAGDIR/STOP-uralic.flag"; exit 1
fi

# ── 1. chain motions 2-5 ──
for motion in $MOTIONS; do
  charter="ops/research/motions/${motion}.md"
  # resumable + authoritative skip: the driver pulls a per-motion state.json to
  # ops/research/adjudications/debate-<motion>/ at a clean completion. If it's
  # already there, this motion already finished (skip) — so a supervisor restart
  # resumes at the first NOT-yet-completed motion.
  if [ -f "ops/research/adjudications/debate-${motion}/state.json" ]; then
    say "SKIP $motion: state.json already present (completed in a prior run)."
    continue
  fi
  [ -f "$charter" ] || { say "STOP: missing charter $charter"; date -u '+%s' > "$FLAGDIR/STOP-$motion.flag"; exit 1; }

  fire_ts=$(date -u '+%Y-%m-%d %H:%M:%S+00')
  wait_lock
  say "FIRE $motion (pre-flight + driver, ~6h)…"
  bash ops/research/launch_debate.sh "$motion" "$charter" >>"$LOG" 2>&1
  rc=$?
  say "launcher exit=$rc for $motion"

  run=$(run_of "$fire_ts")
  if [ -z "${run:-}" ]; then say "STOP: no run found for $motion after fire"; date -u '+%s' > "$FLAGDIR/STOP-$motion.flag"; exit 1; fi
  if [ "$rc" -ne 0 ]; then say "STOP: launcher rc=$rc for $motion (run=$run)"; date -u '+%s' > "$FLAGDIR/STOP-$motion.flag"; exit 1; fi
  if verify_run "$motion" "$run"; then :; else say "STOP: $motion failed verification (run=$run)"; date -u '+%s' > "$FLAGDIR/STOP-$motion.flag"; exit 1; fi
  say "ADVANCE: $motion done, next in chain."
done

say "SERIES COMPLETE: all 5 origin debates fired + verified."
exit 0
