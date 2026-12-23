"""Operator preflight: native, read-only transport checks (ADR-0041 §21.5).

``GET /api/operator/preflight?pvid=<seat PVID>[&worker_url=<worker base URL>]``

Mirrors the two DB-only gates of ``ops/research/preflight.py`` so a burn
driver stops shelling out to a script against the packaged postgres. The
default ``worker_url`` is this process's ``AGORA_MODEL_BASE_URL``; pass the
worker's explicitly when API and worker are configured differently (the
Motion 21B lesson: the check only bites when the two are compared).

Read-only and idempotent: always HTTP 200 with ``{"ok": ...}`` — callers
gate on the body, not the status. Authenticated by the auth+CSRF middleware
(operator bearer or session cookie), like every other router.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from agora.db.session import session_scope
from agora.services import operator_backlog, operator_preflight

router = APIRouter(tags=["operator"])


@router.get("/api/operator/preflight")
async def preflight(request: Request, pvid: str, worker_url: str | None = None) -> Any:
    """Transport preflight for a seat PVID against a worker base URL."""
    if not pvid.strip():
        return {"ok": False, "pvid": pvid, "checks": []}
    effective = worker_url or request.app.state.settings.AGORA_MODEL_BASE_URL
    async with session_scope(request.app.state.session_factory) as session:
        return await operator_preflight.run_transport_preflight(session, pvid=pvid, worker_url=effective)


@router.get("/api/operator/backlog")
async def backlog(request: Request) -> Any:
    """Drain pre-check: queued/running activations, open wake_items,
    nonterminal runs, and today's global_social spend. Read-only."""
    async with session_scope(request.app.state.session_factory) as session:
        return await operator_backlog.fetch_backlog(session)
