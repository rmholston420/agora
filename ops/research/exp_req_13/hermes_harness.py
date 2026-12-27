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
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from exp_req_13.trace_import import convert_trace


def run_task(prompt: str, *, profile: str = "coder", hermes: str = "hermes",
             timeout_s: int = 1200) -> tuple[str, float]:
    """Run one task; return (session_id from the usage file, wall-clock ms)."""
    t0 = time.monotonic()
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
        return session_id, (time.monotonic() - t0) * 1000.0


def export_trace(session_id: str, trace_path: str, *, profile: str = "coder",
                 hermes: str = "hermes") -> None:
    proc = subprocess.run(
        [hermes, "-p", profile, "sessions", "export", "--format", "trace",
         "--session-id", session_id, trace_path],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"trace export failed: {proc.stderr[-500:]}")


def fetch_event_durations(session_id: str, db_path: str | Path | None = None) -> list[float] | None:
    """Per-event durations (ms since the session's first user message).

    `hermes sessions export --format trace` stamps the session start on
    every line, so the export carries no per-event timing. The coder
    profile `state.db` does: distinct epoch-float timestamps per
    message. Tool messages, in rowid order, align 1:1 with transcript
    records. Returns None on any failure (missing DB, no rows) so the
    caller can keep the export-derived values instead of crashing.
    """
    if db_path is None:
        import os as _os

        db_path = Path(_os.environ.get(
            "EXP13_STATE_DB",
            Path.home() / ".hermes" / "profiles" / "coder" / "state.db"))
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT timestamp FROM messages "
                "WHERE session_id = ? AND role = 'user' ORDER BY rowid LIMIT 1",
                (session_id,)).fetchone()
            if not row or row[0] is None:
                return None
            t0 = float(row[0])
            rows = conn.execute(
                "SELECT timestamp FROM messages "
                "WHERE session_id = ? AND role = 'tool' ORDER BY rowid",
                (session_id,)).fetchall()
        finally:
            conn.close()
    except (sqlite3.Error, OSError, ValueError):
        return None
    if not rows:
        return None
    try:
        return [(float(ts[0]) - t0) * 1000.0 for ts in rows]
    except (TypeError, ValueError):
        return None


def _postprocess_transcript(transcript_path: str, *, session_wall_ms: float,
                            durations: list[float] | None) -> bool:
    """Stamp session_wall_ms; replace duration_ms when DB timings align.

    Returns True when per-event durations were applied (count matches
    the transcript record count). A count mismatch leaves the
    export-derived values untouched rather than guessing alignment.
    """
    lines = Path(transcript_path).read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    applied = bool(durations) and len(durations) == len(records)
    for i, record in enumerate(records):
        record["session_wall_ms"] = round(float(session_wall_ms), 1)
        if applied:
            record["duration_ms"] = round(float(durations[i]), 1)
    Path(transcript_path).write_text(
        "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return applied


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
        session_id, wall_ms = run_task(prompt)
        with tempfile.TemporaryDirectory(prefix="exp13-trace-") as tmp:
            trace_path = str(Path(tmp) / "trace.jsonl")
            export_trace(session_id, trace_path)
            import os as _os

            convert_trace(trace_path, transcript_path,
                          condition=_os.environ.get("EXP13_CONDITION", "baseline"))
            # TTFF: the trace export stamps one timestamp per session, so
            # per-event durations come from the profile state.db instead.
            durations = fetch_event_durations(session_id)
            if not _postprocess_transcript(transcript_path, session_wall_ms=wall_ms,
                                           durations=durations):
                print("harness warning: state.db timings unavailable; "
                      "duration_ms left export-derived", file=sys.stderr)
    except (RuntimeError, subprocess.SubprocessError, OSError, json.JSONDecodeError) as exc:
        print(f"harness failure: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
