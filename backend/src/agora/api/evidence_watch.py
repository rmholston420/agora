"""ADR-0092 operator surface: evidence watches.

POST /api/evidence-watch registers a weekly scan for a room; GET lists
watches; POST /{id}/scan runs one scan now (production adapters);
GET /{id}/alerts returns scan outcomes. Scans only ingest new evidence
and record alerts — never reopen a room or revise a verdict.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from agora.db.models import EvidenceWatch, EvidenceWatchAlert
from agora.db.session import session_scope
from agora.services import evidence_watch as watch_svc
from agora.services.evidence_gathering import build_production_adapters

router = APIRouter(tags=["evidence-watch"])


class WatchBody(BaseModel):
    room_id: str
    seed_queries: list[str] = Field(min_length=1, max_length=32)
    interval_days: int = Field(default=7, ge=1, le=90)


def _watch_out(row: EvidenceWatch) -> dict[str, Any]:
    return {
        "id": row.id,
        "room_id": row.room_id,
        "seed_queries": row.seed_queries,
        "interval_days": row.interval_days,
        "enabled": row.enabled,
        "last_scan_at": row.last_scan_at.isoformat() if row.last_scan_at else None,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _alert_out(row: EvidenceWatchAlert) -> dict[str, Any]:
    return {
        "id": row.id,
        "watch_id": row.watch_id,
        "job_id": row.job_id,
        "new_unique": row.new_unique,
        "total_unique": row.total_unique,
        "stopped_reason": row.stopped_reason,
        "acknowledged": row.acknowledged,
        "scanned_at": row.scanned_at.isoformat() if row.scanned_at else None,
    }


@router.post("/api/evidence-watch", status_code=201)
async def create_watch(request: Request, body: WatchBody) -> Any:
    factory = request.app.state.session_factory
    async with session_scope(factory) as session:
        row = await watch_svc.create_watch(
            session,
            room_id=body.room_id,
            seed_queries=body.seed_queries,
            interval_days=body.interval_days,
        )
        return _watch_out(row)


@router.get("/api/evidence-watch")
async def list_watches(request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        rows = (await session.execute(select(EvidenceWatch))).scalars().all()
        return [_watch_out(r) for r in rows]


@router.post("/api/evidence-watch/{watch_id}/scan", status_code=202)
async def scan_watch(request: Request, watch_id: str) -> Any:
    factory = request.app.state.session_factory
    search_fn, fetch_fn = build_production_adapters(request.app.state.settings)
    try:
        alert = await watch_svc.scan_watch(factory, watch_id=watch_id, search_fn=search_fn, fetch_fn=fetch_fn)
    except LookupError as exc:
        from agora.api.common import not_found_http

        raise not_found_http(str(exc)) from exc
    return _alert_out(alert)


@router.get("/api/evidence-watch/{watch_id}/alerts")
async def list_alerts(request: Request, watch_id: str) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        rows = (
            (
                await session.execute(
                    select(EvidenceWatchAlert)
                    .where(EvidenceWatchAlert.watch_id == watch_id)
                    .order_by(EvidenceWatchAlert.scanned_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_alert_out(r) for r in rows]
