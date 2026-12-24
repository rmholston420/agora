"""EXP REQ 13 — navigation-event capture instrumentation.

Blocker 1 of docs/research/exp-req-13-scope.md: no navigation /
stale-event logs exist on this host, so the calibration anchor
cannot be measured as specified. This module is the instrumentation
fix: a classifier that maps a coding-agent tool invocation to a
``NavEvent``, a logger that appends events to the JSONL log
``navigation_log.py`` already defines, and an adapter that imports
events from a harness transcript.

Transcript record shape (generic, one record per tool call)::

    {"tool": "search_files" | "read_file" | "terminal" | ...,
     "arguments": {...}, "duration_ms": float, "success": bool,
     "session_id": str, "condition": str}

Classification (contract from navigation_log.py):
- EXACT: symbol/path reads, rg/grep, git — identifier known.
- SEMANTIC: index/RAG candidate generation — identifier may be
  unknown; re-anchor depth recorded when the harness reports it.
- FUSED: semantic candidate re-anchored to the live revision
  (``reanchor_depth`` shallow/deep in the record).

``stale`` is decidable only when the record carries an explicit
``stale`` flag (harness-verified against the live revision);
records without it are emitted with ``stale=False`` and are NOT
counted as identifiable by ``measure_anchor`` unless they carry a
re-anchor depth (see navigation_log.measure_anchor).
"""

from __future__ import annotations

from typing import Iterable

from exp_req_13.navigation_log import (
    NavEvent,
    NavKind,
    ReAnchorDepth,
    append_log,
)

_EXACT_TOOLS = {"read_file", "search_files"}
_SEMANTIC_TOOLS = {"web_search", "web_extract", "browser_exec"}
_TERMINAL_EXACT_PREFIXES = ("rg ", "grep ", "git ", "ls ", "cat ", "find ")


def classify(record: dict) -> NavEvent:
    """Map one transcript record to a NavEvent."""
    tool = str(record.get("tool", ""))
    args = record.get("arguments") or {}
    duration = float(record.get("duration_ms", 0.0))
    success = bool(record.get("success", True))
    session = str(record.get("session_id", ""))
    condition = str(record.get("condition", "baseline"))
    depth_raw = str(record.get("reanchor_depth", "none"))

    if tool in _EXACT_TOOLS:
        kind = NavKind.EXACT
        known = True
        depth = ReAnchorDepth.NONE
    elif tool == "terminal":
        cmd = str(args.get("command", ""))
        if any(cmd.lstrip().startswith(p) for p in _TERMINAL_EXACT_PREFIXES):
            kind = NavKind.EXACT
            known = True
            depth = ReAnchorDepth.NONE
        else:
            kind = NavKind.SEMANTIC
            known = "identifier" in args
            depth = ReAnchorDepth(depth_raw) if depth_raw in ("shallow", "deep") else ReAnchorDepth.NONE
    else:
        kind = NavKind.SEMANTIC if tool in _SEMANTIC_TOOLS else NavKind.FUSED
        known = bool(record.get("identifier_known", "identifier" in args))
        depth = ReAnchorDepth(depth_raw) if depth_raw in ("shallow", "deep") else ReAnchorDepth.NONE
        if kind is NavKind.FUSED and depth is ReAnchorDepth.NONE:
            depth = ReAnchorDepth.SHALLOW

    return NavEvent(
        kind=kind,
        identifier_known=known,
        stale=bool(record.get("stale", False)),
        reanchor_depth=depth,
        ttff_ms=duration,
        success=success,
        condition=condition,
        session_id=session,
    )


def import_transcript(path: str, log_path: str) -> list[NavEvent]:
    """Classify a JSONL transcript and append the events to the log."""
    import json

    events: list[NavEvent] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                events.append(classify(json.loads(line)))
    append_log(log_path, events)
    return events


def capture(records: Iterable[dict], log_path: str) -> list[NavEvent]:
    """Classify in-memory records and append them to the log."""
    events = [classify(r) for r in records]
    append_log(log_path, events)
    return events
