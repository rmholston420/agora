#!/usr/bin/env bash
# EXP REQ 01 pilot fire — 2026-12-23. Seed 20261223, arm order per motion: 02: T,F ; 05: T,F
set -u
cd ~/dev/agora
PY=backend/.venv/bin/python
LOG=docs/research/exp-req-01/pilot-fire-log.md
{
echo "# EXP REQ 01 pilot fire — 2026-12-23"
echo
echo "- Seed: 20261223; arm order per motion: 02=T,F 05=T,F (draws 1-2 each)"
echo "- Evidence: docs/research/exp-req-01/evidence/ (02 full 90,186; 05 head-trimmed to combined 120,000)"
echo "- Lane: Bolt :8092, retry4 DONE 2026-12-23 05:13, :8092 systemd unit active"
echo
} > "$LOG"
fail=0
for spec in "02 T 1" "02 F 1" "02 T 2" "02 F 2" "05 T 1" "05 F 1" "05 T 2" "05 F 2"; do
  set -- $spec; motion=$1; arm=$2; draw=$3
  outdir="docs/research/exp-req-01/$motion-$arm-$draw"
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
echo "[$(date '+%F %T')] PILOT DONE fail=$fail" | tee -a "$LOG"
exit $fail
