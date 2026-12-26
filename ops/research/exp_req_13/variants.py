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


def burn_variants(*, repo_root: Path, out_dir: Path, harness_cmd: list[str],
                   require_preflight: bool = True) -> dict:
    """Full EXP REQ 13 grid burn: every task x every condition, live only.

    Each condition gets a fresh mutated clone; the harness subprocess
    runs with cwd inside the clone so `hermes` searches the mutated
    tree, and `EXP13_CONDITION` stamps the transcript records. The
    harness writes transcript records directly (it calls convert_trace
    itself); we validate + capture them into one navigation log, then
    judge. Fixture mode is not offered here — the grid is a live
    measurement; unit tests exercise `run_grid` with a fake harness.
    """
    import json as _json
    import os as _os

    from exp_req_13.burn_driver import TASKS, build_task_records, validate_transcript
    from exp_req_13.capture import capture
    from exp_req_13.judge import judge
    from exp_req_13.navigation_log import load_log, measure_anchor

    if require_preflight:
        from exp_req_13.preflight import preflight

        red = [c.name for c in preflight() if not c.ok]
        if red:
            raise SystemExit(f"preflight RED, burn blocked: {', '.join(red)}")
    # Absolute: prepare_workspace clones with cwd=repo_root.parent,
    # so a relative destination would land outside the out-dir and
    # the returned workspace would not exist at the relative path.
    out_dir = out_dir.resolve()
    repo_root = repo_root.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = str(out_dir / "navigation.jsonl")
    if Path(log_path).exists():
        Path(log_path).unlink()
    for condition in CONDITIONS:
        workspace = prepare_workspace(condition, repo_root, out_dir / condition)
        for task in TASKS:
            transcript_path = str(out_dir / f"{task['task_id']}.{condition}.transcript.jsonl")
            task_file = Path(transcript_path).with_suffix(".task.txt")
            task_file.write_text(task["prompt"], encoding="utf-8")
            env = {**_os.environ, "EXP13_CONDITION": condition}
            subprocess.run(
                [*harness_cmd, str(task_file), transcript_path],
                cwd=workspace, env=env, check=True, capture_output=True, text=True)
            validate_transcript(transcript_path)
            records = [_json.loads(line) for line in Path(transcript_path).read_text(encoding="utf-8").splitlines() if line.strip()]
            capture(records, log_path)
        shutil.rmtree(workspace, ignore_errors=True)
    events = load_log(log_path)
    anchor = measure_anchor(events, synthetic=False)
    report = judge(build_task_records(events), anchor)
    judge_path = str(out_dir / "judge_report.json")
    with open(judge_path, "w", encoding="utf-8") as fh:
        _json.dump(report.to_dict(), fh, indent=2)
    return {"events": len(events), "log_path": log_path,
            "anchor": anchor.to_dict(), "judge": report.to_dict(),
            "judge_report_path": judge_path}


if __name__ == "__main__":  # pragma: no cover
    import argparse
    import json as _json

    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--harness-cmd", nargs="*", default=None)
    parser.add_argument("--repo-root", default=str(Path.home() / "dev/agora"))
    parser.add_argument("--out-dir", default="ops/research/exp_req_13/runs/grid")
    args = parser.parse_args()
    if not args.harness_cmd:
        raise SystemExit("--live requires --harness-cmd")
    result = burn_variants(repo_root=Path(args.repo_root), out_dir=Path(args.out_dir),
                           harness_cmd=args.harness_cmd)
    print(_json.dumps({k: result[k] for k in ("events", "log_path", "anchor")}, indent=2, default=str))
