#!/usr/bin/env bash
# EXP-1 chain launcher — run a set of (motion x arm) cells SEQUENTIALLY on the
# single :8090 slot. Each cell re-runs the full 12-point pre-GPU-burn
# double-check via launch_debate.sh (which fails closed on any red). This
# chain owns the ONE thing the launcher does NOT do: ARCHIVING the cell's room
# after completion. The driver only STOPS the session (debate_session.py:412)
# — it never archives the room — so without per-cell archival the guard #8
# count (<=5 non-archived open_forum/hybrid rooms) climbs 4->5->6 and a
# multi-cell chain ABORTS at cell 3.
#
# Per-cell archival keeps the guard flat: baseline (3) + current cell (1) = 4,
# never trips at 6.
#
# Usage:
#   bash ops/research/run_exp1_chain.sh                 # the 6-cell default set
#   bash ops/research/run_exp1_chain.sh "M2 armA" "M3 armB" ...   # override
#
# Motion id casing MUST match manifest-pilot.json's cells (IE-2 / A-5) so the
# scorer's state.json motion+arm match holds.
set -uo pipefail

AGORA=/home/rmholston/dev/agora
cd "$AGORA"

# Default: the 6 remaining EXP-1 pilot cells (after the B-5 canary trio).
# Order is per-motion (IE-2 fully, then A-5 fully) so each motion's 3-arm
# MES/SC/CR band is computed on adjacent, same-day cells.
DEFAULT_CELLS=(
  "IE-2 default"
  "IE-2 independent_briefs"
  "IE-2 cost_baseline"
  "A-5 default"
  "A-5 independent_briefs"
  "A-5 cost_baseline"
)
if [ "$#" -gt 0 ]; then CELLS=("$@"); else CELLS=("${DEFAULT_CELLS[@]}"); fi

STATUS=ops/research/exp1/chain-status.txt
LOG=ops/research/exp1/chain-run.log
mkdir -p ops/research/exp1
: > "$LOG"

PG() { docker exec agora-app-postgres psql -U agora -d agora -tAc "$1"; }

status() {
  local line="[$(date '+%Y-%m-%d %H:%M:%S %Z')] $*"
  echo "$line" | tee -a "$LOG" > "$STATUS"
}

# Archive the cell's room. Primary = exact room_id from state.json (precise,
# no casing/pattern ambiguity). Fallback = scoped title pattern for the current
# motion (only if state.json was not written but a room was created).
archive_cell_room() {
  local mot="$1" arm="$2" statepath="$3"
  local room_id
  room_id=$(python3 -c "import json,sys;
try: print(json.load(open(sys.argv[1])).get('room_id',''))
except Exception: print('')" "$statepath" 2>/dev/null || echo "")
  if [ -n "$room_id" ]; then
    local tag
    tag=$(PG "update rooms set archived_at=now() where id='$room_id' and archived_at is null;" 2>/dev/null || echo "ERROR")
    # Verify the room actually left the non-archived set (guard #8 is the count
    # of archived_at is null). A "UPDATE 0" (already archived) is fine; anything
    # else is a no-op we must surface.
    local still
    still=$(PG "select count(*) from rooms where id='$room_id' and archived_at is null;" 2>/dev/null || echo "?")
    if [ "${still:-1}" = "0" ]; then
      status "  archived cell room $room_id ($mot/$arm) [$tag]"
    else
      status "  RED: archive no-op for $room_id ($mot/$arm) — still non-archived (tag=${tag})"
    fi
  else
    # NOTE: single-statement -c so it auto-commits. A multi-statement
    # "UPDATE ...; SELECT changes()" runs as ONE transaction — the changes()
    # call can error and roll back the UPDATE (observed 2026-12-08). Read the
    # command tag ("UPDATE N") instead of changes().
    local n
    n=$(PG "update rooms set archived_at=now() where title like 'debate ${mot} %' and archived_at is null;" 2>/dev/null || echo "?")
    status "  WARN: no room_id in $statepath — title-scoped archive for '${mot}' ${n:-?}"
  fi
}

status "=== EXP-1 chain START: ${#CELLS[@]} cells ==="
for i in "${!CELLS[@]}"; do
  cell="${CELLS[$i]}"
  mot="${cell% *}"
  arm="${cell#* }"
  motion_file="ops/research/motions/$(echo "$mot" | tr 'A-Z' 'a-z').md"
  cont_out="/tmp/debate-${mot}-arm-${arm}"
  host_out="ops/research/adjudications/exp1/${mot}-arm-${arm}"
  statepath="$host_out/${mot}-state.json"
  celllog="$host_out/launch.log"

  [ -f "$motion_file" ] || { status "[$((i+1))/${#CELLS[@]}] $mot/$arm — motion file $motion_file MISSING, aborting."; exit 1; }

  guard=$(PG "select count(*) from rooms where mode in ('open_forum','hybrid') and archived_at is null;" 2>/dev/null || echo "?")
  status "[$((i+1))/${#CELLS[@]}] $mot/$arm — guard#8=$guard (baseline before launch)"

  status "[$((i+1))/${#CELLS[@]}] LAUNCH $mot/$arm (arm=${arm})"
  mkdir -p "$host_out"   # redirection target MUST exist before the launcher's own mkdir -p runs
  AGORA_DEBATE_ARM="$arm" \
  AGORA_DEBATE_OUT="$cont_out" \
  AGORA_DEBATE_HOST_OUT="$AGORA/$host_out" \
    bash ops/research/launch_debate.sh "$mot" "$motion_file" > "$celllog" 2>&1
  rc=$?
  cp "$celllog" "$LOG.cell-$mot-$arm" 2>/dev/null || true
  cat "$celllog" >> "$LOG" 2>/dev/null || true

  # PRE-FLIGHT RED = environment broken -> ABORT the whole chain (continuing
  # would burn GPU on an invalid floor). A driver failure (pre-flight GREEN
  # then non-zero rc) = this cell's data point is simply absent -> continue.
  if grep -q 'RED:' "$celllog" 2>/dev/null; then
    status "[$((i+1))/${#CELLS[@]}] $mot/$arm — PRE-FLIGHT RED (env broken). ABORTING chain."
    exit 1
  fi

  if [ "$rc" -ne 0 ]; then
    status "[$((i+1))/${#CELLS[@]}] $mot/$arm — launcher exit=$rc (driver fail; cell data absent, continuing)."
  else
    status "[$((i+1))/${#CELLS[@]}] $mot/$arm — launcher exit=0"
  fi

  archive_cell_room "$mot" "$arm" "$statepath"
  guard2=$(PG "select count(*) from rooms where mode in ('open_forum','hybrid') and archived_at is null;" 2>/dev/null || echo "?")
  status "[$((i+1))/${#CELLS[@]}] $mot/$arm — DONE, guard#8 now=$guard2"
done

status "=== EXP-1 chain COMPLETE ==="
