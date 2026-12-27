"""EXP REQ 13 harness contract: what a live harness must emit.

`burn_driver --live` invokes:

    <harness_cmd> <task_file> <transcript_path>

and then imports the transcript with `capture.import_transcript`.
This module pins that contract:

- argv: exactly two positional args (task file in, transcript
  path out). Exit 0 = task attempted; non-zero = harness failure
  (driver propagates it via `check=True`).
- Transcript: JSONL, one record per tool call, each record a JSON
  object with `tool` (str) and `arguments` (object). Optional:
  `duration_ms` (number), `success` (bool), `session_id` (str),
  `condition` (str), `reanchor_depth` (str), `stale` (bool).
  `stale` is harness-asserted only — never inferred downstream.
- Records must be in call order; duplicate records are preserved
  (they are evidence, not noise).

`validate_transcript` is the pre-import gate: a malformed
transcript raises `TranscriptError` before any event is written
to the navigation log. `reference_harness` is a deterministic
shim (no model, no GPU) that emits a valid transcript for a task
file, so the live path is testable end to end.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REQUIRED_KEYS = {"tool", "arguments"}
OPTIONAL_KEYS = {"duration_ms", "success", "session_id", "condition", "reanchor_depth", "stale", "timestamp", "session_wall_ms"}


class TranscriptError(ValueError):
    """A harness transcript violates the EXP REQ 13 contract."""


def validate_record(record: object, *, line_no: int) -> dict:
    if not isinstance(record, dict):
        raise TranscriptError(f"line {line_no}: record is not a JSON object")
    missing = REQUIRED_KEYS - record.keys()
    if missing:
        raise TranscriptError(f"line {line_no}: missing required keys {sorted(missing)}")
    if not isinstance(record["tool"], str) or not record["tool"]:
        raise TranscriptError(f"line {line_no}: 'tool' must be a non-empty string")
    if not isinstance(record["arguments"], dict):
        raise TranscriptError(f"line {line_no}: 'arguments' must be an object")
    unknown = set(record) - REQUIRED_KEYS - OPTIONAL_KEYS
    if unknown:
        raise TranscriptError(f"line {line_no}: unknown keys {sorted(unknown)}")
    if "duration_ms" in record and not isinstance(record["duration_ms"], (int, float)):
        raise TranscriptError(f"line {line_no}: 'duration_ms' must be a number")
    if "stale" in record and not isinstance(record["stale"], bool):
        raise TranscriptError(f"line {line_no}: 'stale' must be a bool")
    if "success" in record and not isinstance(record["success"], bool):
        raise TranscriptError(f"line {line_no}: 'success' must be a bool")
    return record


def validate_transcript(path: str | Path) -> list[dict]:
    """Parse + validate a transcript; return its records in order.
    Raises TranscriptError on the first violation."""
    records: list[dict] = []
    for line_no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError as exc:
            raise TranscriptError(f"line {line_no}: invalid JSON: {exc.msg}") from exc
        records.append(validate_record(parsed, line_no=line_no))
    if not records:
        raise TranscriptError("transcript is empty")
    return records


def reference_harness(task_file: str, transcript_path: str) -> int:
    """Deterministic shim: emit one exact + one semantic record for
    the task. Stands in for a real agent in tests; no model calls."""
    prompt = Path(task_file).read_text(encoding="utf-8").strip()
    records = [
        {"tool": "search_files", "arguments": {"pattern": prompt[:40]}, "duration_ms": 120.0, "success": True},
        {"tool": "read_file", "arguments": {"path": "backend/src/agora/contracts/lifecycle.py"}, "duration_ms": 40.0, "success": True},
    ]
    Path(transcript_path).write_text(
        "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: harness_contract.py <task_file> <transcript_path>")
    raise SystemExit(reference_harness(sys.argv[1], sys.argv[2]))
