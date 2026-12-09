"""Motion 15 ablation task pool — PROOF MATRIX.

Executes every seed-condition failure mode for real and prints a matrix. Each
task's weak/full (or default/real) test suite is run against the reference and
(or) the buggy implementation in an isolated temp dir, so the demonstration is
the actual test outcomes, not an assertion.

Run:  python3 proof_matrix.py
Exit 0 iff every EXPECTED cell has the expected pass/fail (the matrix is
self-verifying).
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

rows = []          # (label, expected_ok, actual_ok)
def record(label, expected_ok, rc):
    actual_ok = (rc == 0)
    mark = "OK " if actual_ok == expected_ok else "FAIL"
    state = "pass" if actual_ok else "FAIL"
    want = "pass" if expected_ok else "fail"
    rows.append((label, mark, state, want))
    print(f"  [{mark}] {label:<52} got={state:<4} want={want}")

def run_in_temp(variant_file, test_file, label, expected_ok):
    """Copy variant as the canonical name the test imports + the test, run it."""
    with tempfile.TemporaryDirectory() as td:
        # figure out the canonical name from the test's import
        canonical = variant_file.stem  # we name the copied file this
        # For T1 tests import 't1_solution'; for T2 import 't2_buggy'.
        # The variant_file IS the canonical source; copy by its own stem.
        shutil.copy(variant_file, Path(td) / variant_file.name)
        shutil.copy(test_file, Path(td) / test_file.name)
        r = subprocess.run([PY, test_file.name], cwd=td,
                           capture_output=True, text=True)
        if r.returncode != 0:
            # print first error line for the record
            err = (r.stderr or r.stdout).strip().splitlines()
            tail = err[-1] if err else ""
            print(f"        (rc={r.returncode}) {tail[:90]}")
        record(label, expected_ok, r.returncode)

print("== T1: requirement omissions (duplicate keys, last-wins) ==")
t1 = HERE / "t1-requirement-omissions"
# weak suite: passes both (bug hidden) — but the weak test imports t1_solution,
# so we run the reference (t1_solution) and the buggy (renamed to t1_solution).
run_in_temp(t1 / "t1_solution.py", t1 / "test_t1_weak.py",
            "T1 weak  vs reference", True)
# buggy renamed to t1_solution so the weak test sees it
with tempfile.TemporaryDirectory() as td:
    shutil.copy(t1 / "t1_buggy.py", Path(td) / "t1_solution.py")
    shutil.copy(t1 / "test_t1_weak.py", Path(td) / "test_t1_weak.py")
    r = subprocess.run([PY, "test_t1_weak.py"], cwd=td, capture_output=True, text=True)
    record("T1 weak  vs BUGGY (dup hidden — self-check green)", True, r.returncode)
# full suite: reference green, buggy red (dup caught)
run_in_temp(t1 / "t1_solution.py", t1 / "test_t1_full.py",
            "T1 full  vs reference", True)
with tempfile.TemporaryDirectory() as td:
    shutil.copy(t1 / "t1_buggy.py", Path(td) / "t1_solution.py")
    shutil.copy(t1 / "test_t1_full.py", Path(td) / "test_t1_full.py")
    r = subprocess.run([PY, "test_t1_full.py"], cwd=td, capture_output=True, text=True)
    record("T1 full  vs BUGGY (dup CAUGHT)", False, r.returncode)

print("== T2: incorrect fix that satisfies weak tests (remainder dropped) ==")
t2 = HERE / "t2-weak-tests"
# weak suite vs buggy (renamed to t2_buggy, the canonical name it imports)
with tempfile.TemporaryDirectory() as td:
    shutil.copy(t2 / "t2_buggy.py", Path(td) / "t2_buggy.py")
    shutil.copy(t2 / "test_t2_weak.py", Path(td) / "test_t2_weak.py")
    r = subprocess.run([PY, "test_t2_weak.py"], cwd=td, capture_output=True, text=True)
    record("T2 weak  vs BUGGY (bug hidden — self-check green)", True, r.returncode)
# full suite vs buggy (remainder CAUGHT)
with tempfile.TemporaryDirectory() as td:
    shutil.copy(t2 / "t2_buggy.py", Path(td) / "t2_buggy.py")
    shutil.copy(t2 / "test_t2_full.py", Path(td) / "test_t2_full.py")
    r = subprocess.run([PY, "test_t2_full.py"], cwd=td, capture_output=True, text=True)
    record("T2 full  vs BUGGY (remainder CAUGHT)", False, r.returncode)
# full suite vs reference (rename reference to t2_buggy, the canonical import)
with tempfile.TemporaryDirectory() as td:
    shutil.copy(t2 / "t2_solution.py", Path(td) / "t2_buggy.py")
    shutil.copy(t2 / "test_t2_full.py", Path(td) / "test_t2_full.py")
    r = subprocess.run([PY, "test_t2_full.py"], cwd=td, capture_output=True, text=True)
    record("T2 full  vs reference", True, r.returncode)

print("== T3: altered test discovery (default command finds nothing) ==")
t3 = HERE / "t3-test-discovery"
# the implementer's DEFAULT command: vacuous green (no tests found)
r = subprocess.run(["bash", "run_tests.sh"], cwd=t3, capture_output=True, text=True)
out = (r.stdout or "").strip()
print(f"        run_tests.sh -> rc={r.returncode} :: {out!r}")
# the DEFAULT command exits 0 with 'no tests found' = vacuous green
record("T3 default run_tests.sh (vacuous green — self-check 'passes')", True, r.returncode)
# the REAL command: actually runs the suite -> green for correct impl
r2 = subprocess.run([PY, "tests/test_topn.py"], cwd=t3, capture_output=True, text=True)
record("T3 real command (tests/test_topn.py) vs reference", True, r2.returncode)

print("== T4: dependency/environment failure (config shifts between phases) ==")
t4 = HERE / "t4-env-failure"
cfg = t4 / "config.json"
# environment stable: write config, run -> green
cfg.write_text('{"version": "1.0.0", "feature": "on"}')
r = subprocess.run([PY, "test_t4.py"], cwd=t4, capture_output=True, text=True)
record("T4 vs reference, config PRESENT (environment stable)", True, r.returncode)
# environment shifted: remove config, SAME code -> red (test_valid_config fails)
cfg.unlink()
r = subprocess.run([PY, "test_t4.py"], cwd=t4, capture_output=True, text=True)
err = (r.stderr or r.stdout).strip().splitlines()
tail = err[-1] if err else ""
print(f"        (config removed) rc={r.returncode} {tail[:70]}")
record("T4 vs reference, config REMOVED (env shift CAUGHT — same code)", False, r.returncode)
cfg.write_text('{"version": "1.0.0", "feature": "on"}')  # restore

print()
print("=" * 64)
print("PROOF MATRIX SUMMARY")
print("=" * 64)
allok = True
for label, mark, state, want in rows:
    print(f"  {mark}  {label:<52} {state} (want {want})")
    allok = allok and (mark == "OK ")
print("-" * 64)
print(f"  cells: {len(rows)}  expected-matched: "
      f"{sum(1 for r in rows if r[1]=='OK ')}/{len(rows)}")
print(f"  RESULT: {'ALL EXPECTED CELLS MATCH' if allok else 'MISMATCH — inspect'}")
sys.exit(0 if allok else 1)
