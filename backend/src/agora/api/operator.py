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

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from agora.db.session import session_scope
from agora.services import operator_backlog, operator_drain, operator_preflight

router = APIRouter(tags=["operator"])


class DrainRequest(BaseModel):
    """Fail-closed: dry_run defaults True; mutation needs dry_run=False
    AND confirm=True. Budget reset is opt-in."""

    dry_run: bool = True
    confirm: bool = False
    fail_queued_activations: bool = True
    consume_open_wakes: bool = True
    reset_today_budgets: bool = False
    max_rows: int = Field(default=operator_drain.DEFAULT_MAX_ROWS, ge=1)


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


@router.post("/api/operator/drain")
async def drain(request: Request, body: DrainRequest) -> Any:
    """Drain queued activations / open wake_items / (opt-in) today's
    global_social spend. Dry-run by default; 400 without confirm, 409
    when a live run or oversized count refuses."""
    if not body.dry_run and not body.confirm:
        raise HTTPException(
            status_code=400, detail="mutation requires confirm=true (dry_run defaults to true)"
        )
    opts = operator_drain.DrainOptions(
        dry_run=body.dry_run,
        fail_queued_activations=body.fail_queued_activations,
        consume_open_wakes=body.consume_open_wakes,
        reset_today_budgets=body.reset_today_budgets,
        max_rows=body.max_rows,
    )
    async with session_scope(request.app.state.session_factory) as session:
        result = await operator_drain.drain(session, opts=opts)
    if result["refusals"]:
        raise HTTPException(status_code=409, detail=result)
    return result
