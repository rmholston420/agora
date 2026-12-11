#!/usr/bin/env python3
"""a-1 Tier-2-existence — Arm D orchestrator (the 36 fresh debates).

Arm D is a FRESH re-run of each of the 12 tasks as a full 4-seat debate,
3 seeds each = 36 debates, fired serially on the single :8090 slot via
launch_debate.sh (which runs the 12-pt fail-closed pre-flight before every
debate). The frozen 12 debates are D's BUDGET reference only (d_budget_reference);
D's answers are these fresh re-runs, scored against the frozen gold by the
scorer.

Each (task, seed) fires with a DISTINCT output dir (the driver names files by
the motion id, so sharing a dir across seeds would overwrite):
  container: /tmp/a1-d/<task>-s<seed>
  host:      ops/research/tier2-ablation/d-runs/<task>-s<seed>/
The driver writes <task>-transcript.md / -state.json / -metrics.json there.

Resumable: a (task, seed) is skipped if its transcript + state exist and the
state's final_state is terminal (completed/failed/stopped/operator_stop).
Fail-closed: if a debate's launcher returns non-zero (a RED pre-flight or a
driver error), the run STOPS — it does not plow through the remaining seeds.
At completion it writes d_runs.json (task -> {seed: transcript_path}) for
extract_tier2_d.py -> score_tier2_ablation.py.

The run is LONG (~1.3 days at the measured ~30.9 tok/s). Launch it as a
background process and poll progress.log with a watcher; this script prints a
status line per debate (the ~50-min cadence) and appends to progress.log.

Usage:
  python3 run_tier2_d.py --dry-run     # zero-GPU: enumerate plan + run the
                                       # launcher's 12-pt gate ONCE (task 0)
  python3 run_tier2_d.py               # fire all 36 (background launch)
  python3 run_tier2_d.py --tasks 03 18 # subset (resumable)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
MANIFEST = RESEARCH / "tier2-existence-manifest.json"
MOTIONS = RESEARCH / "motions"
LAUNCHER = RESEARCH / "launch_debate.sh"
DRUNS = HERE / "d-runs"
PROGRESS = DRUNS / "progress.log"
D_RUNS_OUT = HERE / "d_runs.json"
CONT_PREFIX = "/tmp/a1-d"
SEEDS = (0, 1, 2)
TERMINAL = {"completed", "failed", "stopped", "operator_stop"}
# ADR-0083 standing default: bind each member's seat into the frozen standing
# identity (the B'-platform confirmation-draw mode). This matches the
# configuration the frozen D-budget reference debates ran under.
SEAT_ENFORCE = "1"


def log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    PROGRESS.open("a").write(line + "\n")


def charter(task_id: str) -> Path:
    return MOTIONS / f"{task_id}.md"


def host_dir(task_id: str, seed: int) -> Path:
    return DRUNS / f"{task_id}-s{seed}"


def is_done(task_id: str, seed: int) -> bool:
    hd = host_dir(task_id, seed)
    tr, st = hd / f"{task_id}-transcript.md", hd / f"{task_id}-state.json"
    if not (tr.exists() and st.exists()):
        return False
    try:
        return json.loads(st.read_text()).get("final_state") in TERMINAL
    except Exception:
        return False


def plan(tasks: list[str]) -> list[tuple[str, int]]:
    return [(t, s) for t in tasks for s in SEEDS]


def fire_one(task_id: str, seed: int) -> int:
    hd = host_dir(task_id, seed)
    env = dict(os.environ,
               AGORA_DEBATE_OUT=f"{CONT_PREFIX}/{task_id}-s{seed}",
               AGORA_DEBATE_HOST_OUT=str(hd),
               AGORA_DEBATE_SEAT_ENFORCE=SEAT_ENFORCE)
    t0 = time.time()
    log(f"FIRE {task_id} seed{seed} (charter {charter(task_id).name}) -> {hd.name}")
    r = subprocess.run(["bash", str(LAUNCHER), task_id, str(charter(task_id))],
                       env=env)
    dt = time.time() - t0
    # report the token count from the metrics bundle if it landed
    mt = hd / f"{task_id}-metrics.json"
    toks = "?"
    if mt.exists():
        try:
            toks = json.loads(mt.read_text())["model_calls"]["completion_tokens"]
        except Exception:
            toks = "?"
    log(f"DONE {task_id} seed{seed} rc={r.returncode} wall={dt/60:.1f}min "
        f"completion_tokens={toks}")
    return r.returncode


def dry_run(tasks: list[str]) -> int:
    log(f"DRY-RUN a-1 Arm D: {len(tasks)} tasks x {len(SEEDS)} seeds = "
        f"{len(tasks)*len(SEEDS)} debates (zero-GPU; NOT firing)")
    # run the launcher's 12-pt gate ONCE (task 0) — read-only, confirms the
    # fail-closed boundary is green before a real fire.
    first = tasks[0]
    env = dict(os.environ, PRE_FLIGHT_ONLY="1", AGORA_DEBATE_SEAT_ENFORCE=SEAT_ENFORCE)
    r = subprocess.run(["bash", str(LAUNCHER), first, str(charter(first))], env=env)
    if r.returncode != 0:
        log(f"DRY-RUN pre-flight gate for {first} returned {r.returncode} — "
            f"RESOLVE before firing")
        return r.returncode
    log(f"DRY-RUN pre-flight gate for {first} GREEN (12-pt all clear)")
    # enumerate the plan
    done = sum(1 for t, s in plan(tasks) if is_done(t, s))
    todo = [(t, s) for t, s in plan(tasks) if not is_done(t, s)]
    log(f"plan: {len(todo)} to fire, {done} already done (resumable). First 6:")
    for t, s in todo[:6]:
        log(f"  {t} seed{s}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true",
                    help="zero-GPU: enumerate plan + run the 12-pt gate once")
    ap.add_argument("--tasks", nargs="*", default=None,
                    help="task subset (default: all 12 from the manifest)")
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text())
    all_tasks = [t["id"] for t in manifest["tasks"]]
    tasks = args.tasks or all_tasks
    missing = [t for t in tasks if not charter(t).exists()]
    if missing:
        log(f"RED: no charter for task(s) {missing} — aborting (fail-closed)")
        return 1
    DRUNS.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        return dry_run(tasks)

    log(f"=== a-1 Arm D fire: {len(tasks)} tasks x {len(SEEDS)} seeds = "
        f"{len(tasks)*len(SEEDS)} debates (serial, ~1.3 d) ===")
    rows: dict[str, dict[str, str]] = {}
    for t, s in plan(tasks):
        if is_done(t, s):
            log(f"SKIP {t} seed{s} (already terminal)")
        else:
            rc = fire_one(t, s)
            if rc != 0:
                log(f"FAIL-CLOSED: {t} seed{s} launcher rc={rc} — STOPPING "
                    f"(do not plow through; investigate the RED)")
                return rc
        hd = host_dir(t, s)
        rows.setdefault(t, {})[str(s)] = str(hd / f"{t}-transcript.md")

    D_RUNS_OUT.write_text(json.dumps(rows, indent=2, ensure_ascii=False))
    n = sum(len(v) for v in rows.values())
    log(f"=== Arm D COMPLETE: {n}/{len(tasks)*len(SEEDS)} debates -> {D_RUNS_OUT} "
        f"(next: extract_tier2_d.py --runs {D_RUNS_OUT}, then re-score) ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
