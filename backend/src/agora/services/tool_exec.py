"""Durable tool execution service (spec §12.1/§12.5/§11.5, T5.5).

One logical tool call per (activation, decision). This module is the
ACCESS-AUTHORITATIVE read side of the agent tools: it runs one parsed,
authorized tool against a single open session and returns a stable,
JSON-serializable result envelope. It does NOT own the authorization
decision (the controller's policy gate already made it, and the execution
seam re-checks it defensively — T-INJ-1: passage/peer content must never
be able to authorize a tool; only the frozen role + current phase do), nor
persistence (the DBOS step in ``runtime/tools.py`` owns the ToolCall row,
the budget reservation, and the events — one transaction).

Guarantees:
* Argument parsing and access checks raise nothing: every failure path
  returns a typed envelope with a stable ``code`` (§8.4 fixed machine
  strings; no argument/record content echoed back).
* ``fetch_url`` persists its source version + passages + grant inside the
  caller's open transaction (``evidence.record_fetch_result``) — the
  caller commits or rolls back, so a crash never leaves a half-version.
* ``read_passages`` / ``library_search`` reuse the T5.4 services; the
  unified not_found covers unknown AND denied IDs (§8.4 no existence leak).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.tools import (
    FetchUrlArgs,
    LibrarySearchArgs,
    ReadPassagesArgs,
    WebSearchArgs,
)
from agora.services import library
from agora.services.evidence import record_fetch_result
from agora.services.visibility import Principal
from agora.tools.search import SearchProvider
from agora.tools.transport import Fetcher


@dataclass(frozen=True)
class ToolExecResult:
    """Typed visible outcome for one tool call. ``ok`` carries ``result``;
    failures carry a stable ``code`` and no record content."""

    ok: bool
    result: dict[str, Any] | None = None
    code: str = ""
    detail: str = ""
    refs: dict[str, Any] | None = None


@dataclass(frozen=True)
class ToolDeps:
    """Collaborators the executor needs (injected by the execution seam)."""

    search_provider: SearchProvider
    # ADR-0040 (P9.5): the web-extraction transport is the operator's choice
    # (protocol, not a concrete class — HardenedFetcher or BrowserFetcher).
    # None in fake mode: fetch_url is a typed denial.
    fetcher: Fetcher | None = None
    # P9.1 / ADR-0036: hybrid-search collaborators. `embedder` is None when
    # embeddings are disabled (the default) and `search_mode` is the
    # operator-configured effective mode (default "fts" = T5.4 behavior).
    embedder: Any = None
    search_mode: str = "fts"
    # P9.3 / ADR-0038: §12.3(14) page budget for PDF extraction when the
    # operator-gated fetcher admitted an application/pdf body.
    pdf_max_pages: int = 200
    # ADR-0082: §12.3(14) chapter budget for EPUB extraction when the
    # operator-gated fetcher admitted an EPUB/DOCX body (magic-byte classed).
    doc_max_chapters: int = 200


async def execute_tool(
    session: AsyncSession,
    *,
    principal: Principal,
    tool: str,
    args: Any,
    deps: ToolDeps,
) -> ToolExecResult:
    """Execute one parsed, already-authorized tool call. Never raises for
    tool-level failures — returns a typed envelope instead."""
    if isinstance(args, WebSearchArgs):
        return await _web_search(deps, args)
    if isinstance(args, FetchUrlArgs):
        return await _fetch_url(session, principal, deps, args)
    if isinstance(args, LibrarySearchArgs):
        return await _library_search(session, principal, args, deps)
    if isinstance(args, ReadPassagesArgs):
        return await _read_passages(session, principal, args)
    # Unreachable: parse_tool_args only yields registered models.
    return ToolExecResult(ok=False, code="unknown_tool")


async def _web_search(deps: ToolDeps, args: WebSearchArgs) -> ToolExecResult:
    res = await deps.search_provider.search(args.query, args.limit)
    if res.outcome != "ok":
        return ToolExecResult(ok=False, code=res.code or res.outcome, detail=res.detail)
    hits = [{"title": h.title, "url": h.url, "snippet": h.snippet} for h in res.hits]
    return ToolExecResult(ok=True, result={"outcome": "ok", "hits": hits})


async def _fetch_url(
    session: AsyncSession, principal: Principal, deps: ToolDeps, args: FetchUrlArgs
) -> ToolExecResult:
    if deps.fetcher is None:
        # Fake mode: no network exists. A typed denial, never a crash.
        return ToolExecResult(ok=False, code="unsupported_content_type", detail="network disabled")
    # HardenedFetcher.fetch is synchronous raw-socket code — keep it off
    # the event loop.
    fetch = await asyncio.to_thread(deps.fetcher.fetch, args.url)
    if not fetch.ok:
        code = {
            "denied": "fetch_failed",
            "timeout": "timeout",
            "http_error": "http_error",
            "tls_error": "fetch_failed",
            "transfer_error": "fetch_failed",
            "unsupported_content_type": "unsupported_content_type",
            "payload_too_large": "oversize",
        }.get(fetch.outcome.value, "fetch_failed")
        return ToolExecResult(ok=False, code=code, detail=fetch.detail)
    ev = await record_fetch_result(
        session,
        fetch=fetch,
        canonical_url=args.url,
        room_id=principal.room_id or "",
        granted_by=principal.agent_id or "",
        run_id=principal.run_id,
        owner_agent_id=principal.agent_id,
        scope="room",
        fetching_activation_id=principal.activation_id,
        pdf_max_pages=deps.pdf_max_pages,
        doc_max_chapters=deps.doc_max_chapters,
    )
    if ev.outcome == "ok":
        return ToolExecResult(
            ok=True,
            result={
                "outcome": "ok",
                "source_version_id": ev.source_version_id,
                "passage_count": ev.passage_count,
                "normalized_length": ev.normalized_length,
            },
            refs={"source_id": ev.source_id, "source_version_id": ev.source_version_id},
        )
    if ev.outcome == "duplicate":
        return ToolExecResult(
            ok=True,
            result={"outcome": "duplicate", "reused_version_id": ev.source_version_id},
            refs={"source_version_id": ev.source_version_id},
        )
    if ev.outcome == "empty":
        return ToolExecResult(ok=False, code="empty")
    if ev.outcome == "oversize":
        return ToolExecResult(ok=False, code="oversize")
    if ev.outcome == "pdf_error":
        return ToolExecResult(ok=False, code="pdf_error", detail=ev.detail)
    return ToolExecResult(ok=False, code="unsupported_content_type")


async def _library_search(
    session: AsyncSession, principal: Principal, args: LibrarySearchArgs, deps: ToolDeps
) -> ToolExecResult:
    hits = await library.library_search(
        session,
        principal,
        args.query,
        limit=args.limit,
        mode=deps.search_mode,
        embedder=deps.embedder,
    )
    return ToolExecResult(ok=True, result={"outcome": "ok", "hits": hits})


async def _read_passages(
    session: AsyncSession, principal: Principal, args: ReadPassagesArgs
) -> ToolExecResult:
    from agora.core.errors import DomainError

    try:
        passages = await library.read_passages(session, principal, list(args.passage_ids))
    except DomainError as exc:
        # Unified not_found for unknown AND denied (§8.4) — the bound
        # violation (validation_error) is a malformed call, keep its code.
        if exc.code.value == "not_found":
            return ToolExecResult(ok=False, code="not_found")
        return ToolExecResult(ok=False, code="invalid_arguments")
    return ToolExecResult(ok=True, result={"outcome": "ok", "passages": passages})


__all__ = ["ToolExecResult", "ToolDeps", "execute_tool"]
