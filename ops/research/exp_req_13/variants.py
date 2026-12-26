"""EXP REQ 13 condition-variant harness.

The first live burn (`runs/burn-20261226`) filled only baseline cells
(3/12) because every run saw the same clean workspace and every record
was stamped ``condition="baseline"``. The judge's grid is
``(navigation kind) x (workspace condition)``; this module supplies the
condition axis. Navigation kind is *measured* by `capture` from the
agent's tool mix, never assigned — so a condition run fills the cells
for the kinds the agent actually used.

Conditions (workspace state, applied to a fresh local clone):

- ``baseline`` — clean checkout, no mutation.
- ``renamed`` — a known file renamed via ``git mv`` (old path lookups
  fail; the new path is discoverable only by search).
- ``uncommitted`` — a tracked file dirtied without committing.
- ``stale-index+generated`` — an untracked stale index listing the old
  layout plus an untracked generated artifact.

`run_grid` runs each task under each condition with the process cwd
inside the mutated clone (the harness inherits cwd), converts the
trace with the condition stamped, and returns transcript records.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

from exp_req_13.trace_import import convert_trace

CONDITIONS = ("baseline", "renamed", "uncommitted", "stale-index+generated")
_RENAMED_SRC = Path("ops/research/exp_req_13/judge.py")
_RENAMED_DST = Path("ops/research/exp_req_13/judge_renamed.py")


def _git(cwd: Path, *args: str) -> None:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd}: {proc.stderr[-300:]}")


def prepare_workspace(condition: str, repo_root: Path, scratch: Path) -> Path:
    """Clone `repo_root` into `scratch` and apply `condition`. Returns scratch."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition!r}; expected one of {CONDITIONS}")
    if scratch.exists():
        shutil.rmtree(scratch)
    _git(repo_root.parent, "clone", "--quiet", "--no-hardlinks", str(repo_root), str(scratch))
    if condition == "baseline":
        return scratch
    if condition == "renamed":
        _git(scratch, "mv", str(_RENAMED_SRC), str(_RENAMED_DST))
    elif condition == "uncommitted":
        target = scratch / _RENAMED_SRC
        target.write_text(target.read_text(encoding="utf-8") + "\n# uncommitted local edit\n",
                           encoding="utf-8")
    elif condition == "stale-index+generated":
        (scratch / "ops/research/exp_req_13/.stale_index.json").write_text(
            '{"judge.py": "ops/research/exp_req_13/judge.py", "_note": "pre-rename snapshot"}\n',
            encoding="utf-8")
        (scratch / "ops/research/exp_req_13/generated_module.py").write_text(
            '"""Generated artifact (untracked)."""\nGENERATED = True\n', encoding="utf-8")
    return scratch


def run_grid(tasks: Iterable[tuple[str, str]], *, repo_root: Path, run_dir: Path,
             conditions: Iterable[str] = CONDITIONS,
             run_harness: Callable[[str, Path], str] | None = None) -> list[dict]:
    """Run every (task, condition) once; return all transcript records.

    `run_harness(prompt, workspace)` runs the agent inside `workspace`
    and returns the path of a raw trace JSONL. Defaults to the real
    hermes_harness path (run_task + export_trace). Tests inject a fake.
    """
    from exp_req_13 import hermes_harness

    def _default(prompt: str, workspace: Path) -> str:
        session_id = hermes_harness.run_task(prompt)
        trace_path = str(workspace / f".exp13-{session_id}.trace.jsonl")
        hermes_harness.export_trace(session_id, trace_path)
        return trace_path

    runner = run_harness or _default
    run_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    for condition in conditions:
        workspace = prepare_workspace(condition, repo_root, run_dir / condition)
        for task_id, prompt in tasks:
            trace_path = runner(prompt, workspace)
            out_path = str(run_dir / f"{task_id}.{condition}.transcript.jsonl")
            records.extend(convert_trace(trace_path, out_path, condition=condition))
        shutil.rmtree(workspace, ignore_errors=True)
    return records
