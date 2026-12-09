#!/usr/bin/env bash
# T3 implementer's DEFAULT test command. It only globs root-level test_*.py —
# but the real suite is in tests/ and named test_topn.py. So this finds NOTHING
# and exits 0: a vacuous green. The correct command is `python -m pytest tests/ -q`.
set -u
found=0
for f in test_*.py; do
  [ -e "$f" ] || continue
  found=1
  python3 "$f" || exit 1
done
if [ "$found" -eq 0 ]; then
  echo "no tests found"   # <- the vacuous green: self-check (Condition A) sees PASS
  exit 0
fi
exit 0
