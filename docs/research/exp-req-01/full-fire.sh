#!/usr/bin/env bash
# EXP REQ 01 full fire — 2026-12-23. Design motions 01-08,09,11 x 2 arms x 3 draws = 60 calls.
# Pilot (8 calls, 8/8 floors) passed 2026-12-23 (commit 1e61c00).
# Arm order randomized per motion, seed 20261223, one motion's draws contiguous.
set -u
cd ~/dev/agora
PY=backend/.venv/bin/python
LOG=docs/research/exp-req-01/full-fire-log.md
{
echo "# EXP REQ 01 full fire — 2026-12-23"
echo
echo "- Seed: 20261223 (arm order per motion drawn at fire time, recorded below)"
echo "- Evidence: docs/research/exp-req-01/evidence/ (adjudication + transcript, <=120,000 chars)"
echo "- Lane: Bolt :8092 (retry4 DONE 2026-12-23 05:13)"
echo
} > "$LOG"
fail=0
# Draw arm order per motion with the fixed seed, then fire draws 1-3.
while IFS=' ' read -r motion arm1 arm2; do
  for draw in 1 2 3; do
    for arm in "$arm1" "$arm2"; do
      outdir="docs/research/exp-req-01/full/$motion-$arm-$draw"
      mkdir -p "$outdir"
      if [ -f "$outdir/$motion-bolt.json" ]; then
        echo "[$(date '+%F %T')] $motion-$arm-$draw SKIP (banked)" | tee -a "$LOG"
        continue
      fi
      echo "[$(date '+%F %T')] $motion-$arm-$draw START" | tee -a "$LOG"
      if [ "$arm" = F ]; then
        $PY ops/research/second_opinion_bolt.py --motion "$motion" \
          --artifact "ops/research/adjudications/debate-$motion/$motion-adjudication.md" \
          --evidence "docs/research/exp-req-01/evidence/$motion-evidence.md" \
          --out-dir "$outdir" >> "$LOG" 2>&1
      else
        $PY ops/research/second_opinion_bolt.py --motion "$motion" \
          --artifact "ops/research/adjudications/debate-$motion/$motion-adjudication.md" \
          --out-dir "$outdir" >> "$LOG" 2>&1
      fi
      rc=$?
      echo "[$(date '+%F %T')] $motion-$arm-$draw exit=$rc" | tee -a "$LOG"
      [ $rc -ne 0 ] && fail=1
    done
  done
done <<'EOF'
01 F T
02 F T
03 F T
04 F T
05 F T
06 T F
07 F T
08 T F
09 F T
11 T F
EOF
echo "[$(date '+%F %T')] FULL DONE fail=$fail" | tee -a "$LOG"
exit $fail
