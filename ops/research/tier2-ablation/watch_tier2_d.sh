#!/usr/bin/env bash
# a-1 Arm D watcher — serial 36-debate stall detector (zero-GPU, read-only).
#
# Polls ops/research/tier2-ablation/d-runs/progress.log. A debate is ~50 min,
# so the watcher treats a "FIRE <task> seed<s>" with no matching
# DONE/FAIL/COMPLETE line for >80 min as a STALL (50-min cadence + margin).
# "COMPLETE" in the log = all 36 done. Exit codes: 0=healthy/in-progress,
# 2=STALL (needs a look), 3=ALL DONE, 4=FAIL-CLOSED hit.
#
# Launch (background):  bash watch_tier2_d.sh     # 60s poll, notify on change
# Usage: watch_tier2_d.sh [poll_seconds]
set -euo pipefail
AGORA=/home/rmholston/dev/agora
LOG="$AGORA/ops/research/tier2-ablation/d-runs/progress.log"
POLL="${1:-60}"
STALL_SECS=4800   # 80 min (50-min debate + 30-min margin)

echo "[watcher] a-1 Arm D watcher: log=$LOG poll=${POLL}s stall=${STALL_SECS}s"
last_line=""
while true; do
  if [ ! -f "$LOG" ]; then
    echo "[watcher] no progress.log yet — waiting for the D-arm fire"
    sleep "$POLL"; continue
  fi
  # terminal markers win immediately
  if grep -q "Arm D COMPLETE" "$LOG"; then
    echo "[watcher] ALL 36 D debates COMPLETE — run extract_tier2_d.py -> re-score"; exit 3
  fi
  if grep -q "FAIL-CLOSED" "$LOG"; then
    echo "[watcher] FAIL-CLOSED hit — a debate's launcher returned non-zero (see log)"; exit 4
  fi
  # stall: last line is a FIRE with no DONE/COMPLETE after it, and it's old
  last_event=$(tail -1 "$LOG" 2>/dev/null || echo "")
  if [[ "$last_event" == *FIRE* ]]; then
    fire_task=$(echo "$last_event" | grep -oE 'FIRE [a-z0-9-]+ seed[0-9]' | head -1)
    # is there a DONE/FAIL after the newest FIRE?
    after=$(awk -v pat="$fire_task" '
      $0 ~ pat && /FIRE/ {f=NR}
      f && NR>f && (/DONE/ || /FAIL-CLOSED/) {print; exit}
    ' "$LOG" 2>/dev/null || true)
    if [ -z "$after" ]; then
      # measure age of the newest FIRE line
      fire_ts=$(echo "$last_event" | grep -oE '\[[0-9-]+ [0-9:]+\]' | tr -d '[]' | head -1)
      if [ -n "$fire_ts" ]; then
        fire_epoch=$(date -d "$fire_ts" +%s 2>/dev/null || echo "")
        now_epoch=$(date +%s)
        if [ -n "$fire_epoch" ]; then
          age=$(( now_epoch - fire_epoch ))
          if [ "$age" -gt "$STALL_SECS" ]; then
            echo "[watcher] STALL: $fire_task fired $((age/60))min ago with no DONE — inspect :8090 + the launcher log"
            exit 2
          fi
        fi
      fi
    fi
  fi
  if [ "$last_event" != "$last_line" ]; then
    echo "[watcher] $(date '+%H:%M:%S') last: ${last_event:0:110}"
    last_line="$last_event"
  fi
  sleep "$POLL"
done
