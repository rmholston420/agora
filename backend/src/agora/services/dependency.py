"""ADR-0093 dependency-graph service over `dependency_edges`.

Edges are room-scoped. Verified edges require a basis (locator or
rationale) — an unverified suggestion may be recorded without one but
never confers independence. Cycle introduction is rejected.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.dependency import (
    Edge,
    find_cycles,
    stale_claim_versions,
    validate_edge,
)
from agora.core.errors import validation_error
from agora.core.ids import new_id
from agora.db.models import DependencyEdge


async def _room_edges(session: AsyncSession, room_id: str) -> list[Edge]:
    rows = (
        (await session.execute(select(DependencyEdge).where(DependencyEdge.room_id == room_id)))
        .scalars()
        .all()
    )
    return [
        Edge(
            edge_type=row.edge_type,
            source_type=row.source_type,
            source_id=row.source_id,
            target_type=row.target_type,
            target_id=row.target_id,
            verified=row.verified,
        )
        for row in rows
    ]


async def add_edge(
    session: AsyncSession,
    *,
    room_id: str,
    edge_type: str,
    source_type: str,
    source_id: str,
    target_type: str,
    target_id: str,
    basis: dict[str, Any] | None = None,
    verified: bool = False,
    assessor: str = "operator",
) -> DependencyEdge:
    """Persist a dependency edge; reject cycles and basis-less verification."""
    edge = Edge(edge_type, source_type, source_id, target_type, target_id, verified)
    try:
        validate_edge(edge)
    except ValueError as exc:
        raise validation_error(str(exc)) from exc
    if verified and not basis:
        raise validation_error("verified edges require a basis (locator or rationale)")
    existing = await _room_edges(session, room_id)
    if find_cycles([*existing, edge]):
        raise validation_error("edge would create a dependency cycle")
    row = DependencyEdge(
        id=new_id(),
        room_id=room_id,
        edge_type=edge_type,
        source_type=source_type,
        source_id=source_id,
        target_type=target_type,
        target_id=target_id,
        basis=basis,
        verified=verified,
        assessor=assessor,
    )
    session.add(row)
    await session.flush()
    return row


async def room_cycles(session: AsyncSession, *, room_id: str) -> list[list[str]]:
    return find_cycles(await _room_edges(session, room_id))


async def stale_after_change(
    session: AsyncSession, *, room_id: str, changed_type: str, changed_id: str
) -> list[str]:
    """Claim-version ids stale after a verified dependency changed."""
    return stale_claim_versions(await _room_edges(session, room_id), changed_type, changed_id)
