#!/usr/bin/env bash
# ADR-0084 watchdog regression test (mock, zero-GPU, ~30s, no containers).
#
# Extracts the ADR-0084 stop-on-disconnect section LIVE from
# ops/research/launch_debate.sh and executes it against scripted fakes
# (docker / curl / PG), so it fails whenever the watchdog's drain,
# graceful-stop, direct-archive, or bounded-reap logic regresses. This is
# the mock harness that validated the watchdog (b16f57e) before it landed.
#
# Run:  bash ops/research/tests/adr0084-watchdog-test.sh
#       (or: bash ops/research/tests/adr0084-watchdog-test.sh <scenario>)
#
# Scenarios:
#   S1-normal-completion       run completes -> 3-predicate drain + clean reap -> rc 0
#   S2-client-death-then-stop  client SIGKILL'd early, run live -> graceful
#                              operator-stop after grace -> drain -> rc 0
#   S3-teardown-stuck-archive  run terminal, room stuck unarchived -> direct
#                              archive command issued -> rc 0
#   S4-stop-fails (NEGATIVE)   stop endpoint 500s, run never drains -> the
#                              watchdog MUST fail closed (non-zero exit). A
#                              PASS here would mean the test is vacuous.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
LAUNCHER="$REPO/ops/research/launch_debate.sh"

# --- Extract the ADR-0084 section live from the launcher (no drift) ------
START="$(grep -n '^# ADR-0084 (2026-12-13, motion-18 30/30 closeout)' "$LAUNCHER" | head -1 | cut -d: -f1)"
if [ -z "$START" ]; then
  echo "RED: ADR-0084 section marker not found in $LAUNCHER" >&2
  exit 1
fi
END="$(grep -n '^note "=== driver exit=' "$LAUNCHER" | head -1 | cut -d: -f1)"
if [ -z "$END" ] || [ "$END" -le "$START" ]; then
  echo "RED: section end marker not found (or before start) in $LAUNCHER" >&2
  exit 1
fi
SECTION="$(sed -n "${START},$((END-1))p" "$LAUNCHER")"
if [ -z "$SECTION" ]; then
  echo "RED: empty ADR-0084 section extract" >&2
  exit 1
fi

# --- Generate a self-contained harness for one scenario -------------------
gen_harness() {
  local scn="$1" out="$2"
  cat > "$out" <<'HEADER'
#!/usr/bin/env bash
set -uo pipefail
HEADER
  echo "SCN=\"$scn\"" >> "$out"
  cat >> "$out" <<'HEADER2'
DIR=$(mktemp -d)
trap 'rm -rf "$DIR"' EXIT
LOGS="$DIR/calls.log"; : > "$LOGS"

MOTION="mockmotion"
HOST_OUT="$DIR/out"
PVID="mock-pvid"
CONT_OUT="/tmp/debate-mockmotion"
ARM_ENV_ARGS=(); SEAT_ENV_ARGS=(); SHORT_ENV_ARGS=()
rc=1
note() { echo "[$(date '+%H:%M:%S')] $*"; }
fail() { echo "RED: $*" >&2; exit 42; }

docker() {
  case "$*" in
    *printenv*AGORA_OPERATOR_TOKEN*) echo "mock-token"; return 0;;
    *debate_session.py*)
      ( sleep "${MOCK_CLIENT_LIFE_S:-5}" ) &
      echo "$!" > "$DIR/client.pid"
      wait "$(cat "$DIR/client.pid")"
      return "${MOCK_CLIENT_RC:-0}"
      ;;
    *) return 0;;
  esac
}

curl() {
  local ep=""
  for a in "$@"; do [[ "$a" == *commands/* ]] && ep="$a"; done
  echo "$ep" >> "$LOGS"
  [[ "$ep" == *commands/archive* ]] && touch "$DIR/archived"
  if [[ "$ep" == *commands/stop* ]]; then
    [ -n "${MOCK_STOP_RC:-}" ] && { echo "$MOCK_STOP_RC"; return 0; }
    touch "$DIR/stopissued"; echo "200"; return 0
  fi
  [[ "$ep" == *commands/archive* ]] && [ -n "${MOCK_ARCHIVE_RC:-}" ] && { echo "$MOCK_ARCHIVE_RC"; return 0; }
  echo "200"
}

PGCALL=0
PG() {
  PGCALL=$((PGCALL+1))
  local q="$1"
  local is_runrow=0 is_state=0 is_act=0 is_room=0
  [[ "$q" == *"select r.id"* ]] && is_runrow=1
  [[ "$q" == *"state::text from runs"* ]] && is_state=1
  [[ "$q" == *"from activations"* ]] && is_act=1
  [[ "$q" == *"archived_at is null"* ]] && is_room=1
  case "$SCN" in
    S1-normal-completion)
      if ((is_runrow)); then echo "run-id-1|room-id-1|debate mockmotion t01 2026"
      elif ((is_state)); then echo "completed"
      elif ((is_act)); then echo "0"
      elif ((is_room)); then echo "0"
      else echo "0"; fi;;
    S2-client-death-then-stop)
      if ((is_runrow)); then echo "run-id-2|room-id-2|debate mockmotion t02 2026"
      elif ((is_state)); then
        # faithful: the run goes terminal only AFTER the stop command is
        # accepted (the mock curl touches stopissued) — not on a poll count,
        # which is fragile against the real section's 15s poll cadence.
        [ -f "$DIR/stopissued" ] && echo "stopped" || echo "active"
      elif ((is_act)); then echo "0"
      elif ((is_room)); then echo "0"
      else echo "0"; fi;;
    S3-teardown-stuck-archive)
      if ((is_runrow)); then echo "run-id-3|room-id-3|debate mockmotion t03 2026"
      elif ((is_state)); then echo "completed"
      elif ((is_act)); then echo "0"
      elif ((is_room)); then
        # faithful: the room stays unarchived until the archive command lands
        [ -f "$DIR/archived" ] && echo "0" || echo "1"
      else echo "0"; fi;;
    S4-stop-fails)
      # NEGATIVE CONTROL: the run never becomes terminal and stop 500s —
      # the watchdog must fail closed, never report success.
      if ((is_runrow)); then echo "run-id-4|room-id-4|debate mockmotion t04 2026"
      elif ((is_state)); then echo "active"
      elif ((is_act)); then echo "0"
      elif ((is_room)); then echo "0"
      else echo "0"; fi;;
    *) echo "unknown scenario $SCN" >&2; return 1;;
  esac
}

export AGORA_DEBATE_DRAIN_BOUND_S=60 AGORA_DEBATE_DISCONNECT_GRACE_S=3 \
       AGORA_DEBATE_ARCHIVE_GRACE_S=6 AGORA_DEBATE_REAP_BOUND_S=8
case "$SCN" in
  S1-normal-completion)      export MOCK_CLIENT_LIFE_S=5;;
  S2-client-death-then-stop) export MOCK_CLIENT_LIFE_S=1 MOCK_CLIENT_RC=137;;
  S3-teardown-stuck-archive) export MOCK_CLIENT_LIFE_S=5 MOCK_ARCHIVE_RC=200;;
  S4-stop-fails)             export MOCK_CLIENT_LIFE_S=1 MOCK_STOP_RC=500;;
esac
HEADER2
  printf '%s\n' "$SECTION" >> "$out"
  cat >> "$out" <<'FOOTER'
echo "=== scenario $SCN finished rc=$rc ==="
echo "=== logged API calls: ==="
cat "$LOGS"
if [ "$SCN" = "S4-stop-fails" ]; then
  if [ "$rc" = "0" ]; then
    echo "SCENARIO $SCN FAIL (vacuous: watchdog reported success on an unbounded run)"
    exit 1
  fi
  echo "SCENARIO $SCN PASS (watchdog failed closed as required)"
  exit 0
fi
test "$rc" = "0" || { echo "SCENARIO $SCN FAIL (rc=$rc)"; exit 1; }
echo "SCENARIO $SCN PASS"
FOOTER
}

SCENARIOS=(S1-normal-completion S2-client-death-then-stop S3-teardown-stuck-archive S4-stop-fails)
if [ -n "${1:-}" ]; then SCENARIOS=("$1"); fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
overall=0
for scn in "${SCENARIOS[@]}"; do
  echo "═══════════════ $scn ═══════════════"
  gen_harness "$scn" "$WORK/harness.sh"
  bash "$WORK/harness.sh" > "$WORK/out.log" 2>&1
  hrc=$?
  tail -12 "$WORK/out.log"
  if [ "$scn" = "S4-stop-fails" ]; then
    # NEGATIVE CONTROL: the watchdog MUST fail closed. hrc 42 = the section's
    # `fail` RED (correct refusal). hrc 0 = watchdog reported success on an
    # unbounded run (vacuous regression). hrc 1 = the footer's vacuous check.
    if [ "$hrc" -eq 42 ]; then
      echo "SCENARIO $scn PASS (watchdog failed closed as required)"
    else
      echo "SCENARIO $scn FAIL (hrc=$hrc; expected 42 = fail-closed RED)"
      overall=1
    fi
  elif [ "$hrc" -eq 0 ]; then
    :
  else
    echo "SCENARIO $scn FAIL (hrc=$hrc)"
    overall=1
  fi
done
echo "═══════════════════════════════════════"
if [ "$overall" = "0" ]; then echo "ALL SCENARIOS PASS"; else echo "ONE OR MORE SCENARIOS FAILED"; fi
exit "$overall"
