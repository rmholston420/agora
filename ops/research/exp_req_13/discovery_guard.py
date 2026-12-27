"""EXP REQ 13 round-4 mechanism (1): discovery guard (trace-audit enforcement).

Hermes toolsets are toolset-granular only (``file`` = read_file +
write_file + patch + search_files; per-tool disables exist only for
MCP ``name:tool`` targets, and plugin re-registration of a built-in
tool under a new toolset is shadow-rejected). So a read-by-path-only
discovery phase cannot be *prevented* at issue time with the stock
``hermes -p coder -z`` surface. This guard enforces it *by measurement*:
audit the converted transcript (``trace_import.convert_trace`` records:
``tool`` / ``arguments`` / ``success``) and fail the cell if discovery
did not start with a successful ``read_file`` of ``INDEX.md`` or if
``search_files`` was used before that read.

Rule (frozen 2026-12-27, round-4 mechanism (1)):
  1. The first successful discovery call (read_file / search_files)
     must be ``read_file`` whose path ends with ``INDEX.md``.
  2. No ``search_files`` call may occur before the first successful
     INDEX.md read.
  3. A cell with no successful INDEX.md read is a guard failure
     (``no_index_read``), not a pass.

Verdicts: ``pass`` | ``search_before_index`` | ``first_discovery_not_index``
| ``no_index_read``. The smoke gate (round-4 audit) requires >=1 stale
read in a ``stale-index+generated`` semantic cell *and* a guard pass.
"""
from __future__ import annotations

DISCOVERY_TOOLS = ("read_file", "search_files")


def _path(rec: dict) -> str:
    return str((rec.get("arguments") or {}).get("path", ""))


def audit_discovery(records: list[dict]) -> dict:
    """Audit one session's transcript records, in call order."""
    index_read_at: int | None = None
    first_discovery: dict | None = None
    for i, rec in enumerate(records):
        tool = rec.get("tool")
        if tool not in DISCOVERY_TOOLS:
            continue
        if first_discovery is None:
            first_discovery = rec
        if tool == "search_files" and index_read_at is None:
            return {"verdict": "search_before_index", "index_read_at": None,
                    "first_discovery": first_discovery}
        if tool == "read_file" and rec.get("success", True) and _path(rec).endswith("INDEX.md"):
            index_read_at = i
    if index_read_at is None:
        return {"verdict": "no_index_read", "index_read_at": None,
                "first_discovery": first_discovery}
    if first_discovery is not None and not (
        first_discovery.get("tool") == "read_file"
        and first_discovery.get("success", True)
        and _path(first_discovery).endswith("INDEX.md")
    ):
        return {"verdict": "first_discovery_not_index", "index_read_at": index_read_at,
                "first_discovery": first_discovery}
    return {"verdict": "pass", "index_read_at": index_read_at,
            "first_discovery": first_discovery}
