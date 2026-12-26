"""EXP REQ 13 real harness: `hermes -p coder -z` + session-trace export.

Contract (harness_contract.py): ``hermes_harness.py <task_file>
<transcript_path>`` — runs the task, writes a validated transcript
JSONL, exits 0 on attempt / non-zero on harness failure.

Path (verified 2026-12-24): one-shot sessions are persisted only in
the *coder profile* store, and ``--usage-file`` carries the
``session_id``. So: run with ``--usage-file``, export the trace with
``hermes -p coder sessions export --format trace --session-id <id>``,
then convert via ``exp_req_13.trace_import.convert_trace``.
``stale`` is never inferred here; success comes only from explicit
non-zero exit markers in ``tool_result`` text (trace_import).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from exp_req_13.trace_import import convert_trace


def run_task(prompt: str, *, profile: str = "coder", hermes: str = "hermes",
             timeout_s: int = 1200) -> str:
    """Run one task; return the session_id from the usage file."""
    with tempfile.TemporaryDirectory(prefix="exp13-") as tmp:
        usage = Path(tmp) / "usage.json"
        proc = subprocess.run(
            [hermes, "-p", profile, "-z", prompt, "--usage-file", str(usage)],
            capture_output=True, text=True, timeout=timeout_s,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"hermes -z exited {proc.returncode}: {proc.stderr[-500:]}")
        payload = json.loads(usage.read_text(encoding="utf-8"))
        session_id = payload.get("session_id", "")
        if not session_id:
            raise RuntimeError("usage file carried no session_id")
        return session_id


def export_trace(session_id: str, trace_path: str, *, profile: str = "coder",
                 hermes: str = "hermes") -> None:
    proc = subprocess.run(
        [hermes, "-p", profile, "sessions", "export", "--format", "trace",
         "--session-id", session_id, trace_path],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"trace export failed: {proc.stderr[-500:]}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print("usage: hermes_harness.py <task_file> <transcript_path>", file=sys.stderr)
        return 2
    task_file, transcript_path = argv
    prompt = Path(task_file).read_text(encoding="utf-8").strip()
    if not prompt:
        print("empty task file", file=sys.stderr)
        return 2
    try:
        session_id = run_task(prompt)
        with tempfile.TemporaryDirectory(prefix="exp13-trace-") as tmp:
            trace_path = str(Path(tmp) / "trace.jsonl")
            export_trace(session_id, trace_path)
            import os as _os

            convert_trace(trace_path, transcript_path,
                          condition=_os.environ.get("EXP13_CONDITION", "baseline"))
    except (RuntimeError, subprocess.SubprocessError, OSError, json.JSONDecodeError) as exc:
        print(f"harness failure: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
