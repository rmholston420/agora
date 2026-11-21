"""Tool registry and typed arguments (spec §12.1, T5.5).

§12.1: "Tool arguments are discriminated types, not arbitrary dictionaries
passed to implementations." Each tool names a Pydantic argument model (extra
fields forbidden, bounds per the registry table). Parsing never raises — it
returns a stable machine reason so the execution seam can record a typed
denial/failure (§8.4 fixed machine strings).

This module is PURE: no DB, no transport, no clock. The execution seam
(``runtime/tools.py``) owns authorization, caps, budget, and persistence.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

#: §12.1 bounds.
WEB_SEARCH_QUERY_MAX = 300
WEB_SEARCH_LIMIT_MIN = 1
WEB_SEARCH_LIMIT_MAX = 10
LIBRARY_QUERY_MAX = 200
LIBRARY_LIMIT_MIN = 1
LIBRARY_LIMIT_MAX = 20
READ_PASSAGES_MIN = 1
READ_PASSAGES_MAX = 10
FETCH_URL_MAX = 2048


class _ToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class WebSearchArgs(_ToolArgs):
    """``web_search``: query up to 300 chars; results 1–10."""

    query: Annotated[str, Field(min_length=1, max_length=WEB_SEARCH_QUERY_MAX)]
    limit: int = Field(default=10, ge=WEB_SEARCH_LIMIT_MIN, le=WEB_SEARCH_LIMIT_MAX)


class FetchUrlArgs(_ToolArgs):
    """``fetch_url``: one HTTP/HTTPS URL."""

    url: Annotated[str, Field(min_length=1, max_length=FETCH_URL_MAX, pattern="^https?://")]


class LibrarySearchArgs(_ToolArgs):
    """``library_search``: bounded query; limit 1–20."""

    query: Annotated[str, Field(min_length=1, max_length=LIBRARY_QUERY_MAX)]
    limit: int = Field(default=10, ge=LIBRARY_LIMIT_MIN, le=LIBRARY_LIMIT_MAX)


class ReadPassagesArgs(_ToolArgs):
    """``read_passages``: 1–10 passage IDs (the bound is on the RAW list)."""

    passage_ids: list[Annotated[str, Field(min_length=36, max_length=36)]] = Field(
        min_length=READ_PASSAGES_MIN, max_length=READ_PASSAGES_MAX
    )


#: §12.1 registry: tool name -> typed argument model.
TOOL_REGISTRY: dict[str, type[_ToolArgs]] = {
    "web_search": WebSearchArgs,
    "fetch_url": FetchUrlArgs,
    "library_search": LibrarySearchArgs,
    "read_passages": ReadPassagesArgs,
}


def tool_call_logical_key(activation_id: str, decision_number: int) -> str:
    """Stable logical key for one decision's tool call (recovery-dedup)."""
    return f"act:{activation_id}:d{decision_number}:tool"


def parse_tool_args(tool: str, raw: dict[str, Any]) -> tuple[BaseModel | None, str | None]:
    """Parse raw model arguments into the tool's typed model.

    Returns ``(args, None)`` on success or ``(None, machine_reason)`` with a
    FIXED machine string (§8.4): ``unknown_tool`` (not in the registry) or
    ``invalid_arguments`` (a bound/shape violation). Argument content is
    never echoed back in the reason.
    """
    model = TOOL_REGISTRY.get(tool)
    if model is None:
        return None, "unknown_tool"
    try:
        return model.model_validate(raw or {}), None
    except ValidationError:
        return None, "invalid_arguments"


__all__ = [
    "WebSearchArgs",
    "FetchUrlArgs",
    "LibrarySearchArgs",
    "ReadPassagesArgs",
    "TOOL_REGISTRY",
    "parse_tool_args",
    "tool_call_logical_key",
]
