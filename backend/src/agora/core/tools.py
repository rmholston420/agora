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


#: One-line arg-shape contract per tool (§12.1), kept next to the bounds so
#: it cannot drift from them. Used for (a) model-facing teaching in the
#: action contract and (b) the actionable feedback a rejected call receives.
_TOOL_ARGS_EXPECTED: dict[str, str] = {
    "web_search": 'args = {"query": str <=300 chars, "limit": 1-10 (default 10)}',
    "fetch_url": (
        'args = {"url": "http(s)://..." <=2048 chars} ONLY — exactly one key, '
        "no other keys are accepted. It extracts text from HTML pages; binary or "
        "unsupported types (e.g. a .pdf link) are rejected — fetch the paper's "
        "HTML abstract/landing page instead."
    ),
    "library_search": 'args = {"query": str <=200 chars, "limit": 1-20 (default 10)}',
    "read_passages": (
        'args = {"passage_ids": 1-10 of the 36-char ids shown in your evidence '
        "section} — never more than 10 per call."
    ),
}


def tool_args_expected(tool: str) -> str:
    """The one-line arg-shape contract for a registered tool (§12.1), or ''
    when the tool is unknown. Trusted server text — never model content."""
    return _TOOL_ARGS_EXPECTED.get(tool, "")


def tool_args_contract_text() -> str:
    """The §12.1 tool-args contract as text — the SINGLE source for the
    argument shapes the model may send per tool.

    Production dispatch embeds this via :func:`agora.core.actions.
    action_schema_text`; the §21.5 capability probe carries the same text
    (it delegates to the same function), so probe and production cannot
    drift — the T7.4 fidelity defect class, applied to tool arguments.
    The live §23.1 benchmark showed the model was never told the arg shapes
    and hallucinated them (``max_chars`` on fetch_url, >10 ids on
    read_passages): 5 of the panel arm's 13 tool failures.
    """
    return " ".join(f"{name}: {expected}" for name, expected in _TOOL_ARGS_EXPECTED.items())


def tool_failure_feedback(tool: str, code: str) -> dict[str, Any]:
    """Actionable, server-generated guidance for a FAILED tool call.

    Persisted on the ToolCall ``result`` so it renders into the model's next
    context (row 8, wrapped as data). Before this, failures persisted
    ``result=None`` and were skipped by the context loader, so the model
    received NO feedback and retried the identical broken call (observed
    on the §23.1 panel arm). The ``machine_reason`` stays the §8.4 fixed
    string; this guidance is trusted server text that tells the model HOW to
    recover — it never echoes the model's own arguments.
    """
    if code == "invalid_arguments":
        guidance = (
            "Your tool arguments were rejected. Send EXACTLY the listed keys, "
            f"within bounds — no extra or invented keys. {tool_args_expected(tool)}"
        )
    elif code == "unknown_tool":
        guidance = "Unknown tool name — use one of the permitted tools in your context."
    elif code == "unsupported_content_type":
        guidance = (
            "That URL is a content type this fetcher can't extract "
            "(e.g. an image, archive, or a document the operator hasn't "
            "enabled). PDF/EPUB/DOCX are fetchable when the operator has "
            "enabled document extraction — if this is one of those, the "
            "fetch was refused for another reason; otherwise fetch the "
            "page's HTML abstract/landing page instead, or choose a "
            "different source."
        )
    elif code == "http_error":
        guidance = "The URL returned an HTTP error — try a different, live source."
    elif code == "budget_exhausted":
        guidance = "Your tool-call budget for this turn is exhausted — proceed with what you have."
    else:
        guidance = "The tool call failed; see machine_reason and choose a different approach."
    return {"outcome": "failed", "machine_reason": code, "guidance": guidance}


__all__ = [
    "WebSearchArgs",
    "FetchUrlArgs",
    "LibrarySearchArgs",
    "ReadPassagesArgs",
    "TOOL_REGISTRY",
    "parse_tool_args",
    "tool_call_logical_key",
    "tool_args_expected",
    "tool_args_contract_text",
    "tool_failure_feedback",
]
