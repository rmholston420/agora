"""Convert a `hermes sessions export --format trace` JSONL file into the
transcript records `capture.import_transcript` classifies.

Trace shape (verified 2026-12-24 against a real export): one JSON object per
line; assistant messages carry ``content`` blocks of ``type: tool_use`` with
``name``/``input``; the following user message carries ``tool_result`` blocks
keyed by ``tool_use_id``. Success is inferred only from an explicit non-zero
exit marker in the tool_result text (``exit 1`` / ``exit=1``); absence of a
marker means success. ``stale`` is never inferred here -- it stays
harness-asserted, per capture.py.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path


def _parse_ts(value) -> datetime | None:
    """Parse an ISO-8601 trace timestamp (``Z`` suffix ok); None if unusable."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))  # noqa: FURB162 — Z handling for py<3.11
    except ValueError:
        return None

_NONZERO_EXIT = re.compile(r"exit(?:\s|=)\s*[1-9]\d*")


def _blocks(message: dict) -> list[dict]:
    content = message.get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _result_text(content) -> str:
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return str(content)


def convert_trace(trace_path: str, out_path: str, *, condition: str = "baseline") -> list[dict]:
    """Write transcript records for every tool_use in the trace; return them.

    ``condition`` stamps every record (the EXP REQ 13 workspace-state
    condition: baseline / renamed / uncommitted / stale-index+generated);
    the baseline-only burn used the default. Never inferred from the trace.
    """
    pending: list[tuple[str, dict]] = []  # (tool_use id, record) in call order
    results: dict[str, str] = {}
    first_ts: datetime | None = None
    for line in Path(trace_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        ts = _parse_ts(obj.get("timestamp"))
        if first_ts is None:
            first_ts = ts
        for block in _blocks(obj.get("message", {})):
            if block.get("type") == "tool_result":
                results[str(block.get("tool_use_id", ""))] = _result_text(block.get("content", ""))
            elif block.get("type") == "tool_use":
                pending.append(
                    (
                        str(block.get("id", "")),
                        {
                            "tool": str(block.get("name", "")),
                            "arguments": block.get("input") or {},
                            "session_id": str(obj.get("sessionId", "")),
                            "condition": condition,
                            "timestamp": ts.isoformat() if ts else None,
                        },
                    )
                )
    records: list[dict] = []
    for call_id, record in pending:
        text = results.get(call_id, "")
        record["success"] = not bool(_NONZERO_EXIT.search(text))
        # duration_ms: time from the trace's first line (the prompt) to this
        # tool_use — the first event's value is TTFF (time to first file).
        ts = _parse_ts(record.get("timestamp"))
        record["duration_ms"] = (
            (ts - first_ts).total_seconds() * 1000.0
            if ts and first_ts else 0.0
        )
        records.append(record)
    Path(out_path).write_text(
        "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8"
    )
    return records
