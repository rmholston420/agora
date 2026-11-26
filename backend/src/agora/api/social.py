"""SOC-10 — the social API surface (ADR-0061 §15 amendment row 10-11).

Wires the SOC-3->SOC-8 service layer (already constructed on ``app.state``)
to operator-facing routes. The 33 social event families already landed with
those slices; this module is their FIRST operator-facing API (the agent-side
action appliers are a separate slice per the SOC-5 house note).

10a (this commit): forum session reads — the derived status summary
(``forum_room_summary``), the renewal advisory (``can_renew``), and the
non-additive scope report (``scope_report`` over the room's scope rows).

House style (mirrors api/claims.py + api/rooms.py):
  * reads are plain GETs over ``session_scope``;
  * ``mode_enabled`` gates live in the services (they raise
    ``mode_not_enabled``);
  * missing rows are a stable 404 (``common.not_found_http``);
  * mutations (10b-10d) ride the ``Idempotency-Key`` machinery and map
    ``DomainError`` service returns through the global handler.
"""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.core.budget_scopes import (
    SCOPE_AGENT_SOCIAL,
    SCOPE_ROOM_SOCIAL,
    SCOPE_SESSION,
    SCOPE_TOKENS,
)
from agora.db.models import (
    BudgetReservation,
    ReservationAllocation,
    ResourceBudgetScope,
    Room,
    RoomMember,
)
from agora.db.session import session_scope
from agora.services.budgets import scope_report
from agora.services.forum_controls import _nonterminal_forum_session, forum_room_summary
from agora.services.forum_sessions import ForumSessionService

router = APIRouter(tags=["social"])


def _forums(request: Request) -> ForumSessionService:
    return cast(ForumSessionService, request.app.state.forum_sessions)


# --- 10a: forum session reads ----------------------------------------------------


@router.get("/api/rooms/{room_id}/forum")
async def get_forum(room_id: str, request: Request) -> Any:
    """The forum room's derived status (§3.3, SOC-10 surfaces it): base +
    derived state, archive/renewal-hold, active/last session run ids, thread
    count. Non-forum rooms and unknown rooms are a stable 404/422 — the
    operator is never handed a misleading summary for a non-forum room."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise common.not_found_http("room")
        if room.mode.value != "open_forum":
            raise common.validation_http("room is not an open_forum room", details={"mode": room.mode.value})
        return await forum_room_summary(session, room)


@router.get("/api/rooms/{room_id}/forum/renewal")
async def get_forum_renewal(room_id: str, request: Request) -> Any:
    """Advisory: may this room start the next session? Wraps
    ``can_renew`` (a persistent renewal hold blocks; ``auto_renew`` must be
    on in the frozen policy; the prior session must be terminal). Pure read."""
    result = await _forums(request).can_renew(room_id=room_id)
    if isinstance(result, Exception):
        raise result
    return result


async def _uncertain_for_scope(session: AsyncSession, scope_id: str) -> float:
    """The uncertain token actuals for ONE scope row: the distinct
    ``scope:<key>`` reservations whose uncertain flag is set AND that have an
    allocation to this scope (each uncertain operation charges a scope once).
    ``scope_uncertain_total`` sums over a run's reservations, which would
    over-count a per-scope row; this scopes to the allocations that actually
    touch the row."""
    rows = (
        (
            await session.execute(
                select(BudgetReservation.actual)
                .join(ReservationAllocation, ReservationAllocation.reservation_id == BudgetReservation.id)
                .where(
                    ReservationAllocation.scope_id == scope_id,
                    BudgetReservation.uncertain.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    total = 0.0
    for actual in rows:
        v = (actual or {}).get(SCOPE_TOKENS)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            total += float(v)
    return total


@router.get("/api/rooms/{room_id}/scope-report")
async def get_forum_scope_report(room_id: str, request: Request) -> Any:
    """The non-additive §9.2 budget report for a forum room.

    Each scope row is reported INDEPENDENTLY (``scope_report`` is single-row):
    the room-social row is the headline; the active session's row and each
    participating agent's agent-social row are the detail entries. Nested
    scopes are NEVER summed (the SOC-6 invariant — the same tokens are not
    counted four times); a client wanting a total reads the room row.

    ``uncertain`` per row is the row's own uncertain token actuals (derived
    from the row's allocations — see ``_uncertain_for_scope``)."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise common.not_found_http("room")
        if room.mode.value != "open_forum":
            raise common.validation_http("room is not an open_forum room", details={"mode": room.mode.value})

        # The active (nonterminal) forum session, if any (its session scope row
        # + the session run id) — the canonical helper (single source of truth).
        active = await _nonterminal_forum_session(session, room)

        room_row = (
            (
                await session.execute(
                    select(ResourceBudgetScope)
                    .where(
                        ResourceBudgetScope.scope_type == SCOPE_ROOM_SOCIAL,
                        ResourceBudgetScope.scope_key == room_id,
                    )
                    .order_by(ResourceBudgetScope.created_at.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )

        entries: list[dict[str, Any]] = []
        if room_row is not None:
            entries.append(
                {
                    "scope": SCOPE_ROOM_SOCIAL,
                    "scope_id": room_row.id,
                    "key": room_id,
                    "window": [
                        room_row.window_start.isoformat() if room_row.window_start else None,
                        room_row.window_end.isoformat() if room_row.window_end else None,
                    ],
                    "report": scope_report(
                        room_row, uncertain=await _uncertain_for_scope(session, room_row.id)
                    ),
                }
            )

        # Active session's session-scope row.
        if active is not None:
            session_row = (
                (
                    await session.execute(
                        select(ResourceBudgetScope)
                        .where(
                            ResourceBudgetScope.scope_type == SCOPE_SESSION,
                            ResourceBudgetScope.scope_key == active.id,
                        )
                        .order_by(ResourceBudgetScope.created_at.desc())
                        .limit(1)
                    )
                )
                .scalars()
                .first()
            )
            if session_row is not None:
                entries.append(
                    {
                        "scope": SCOPE_SESSION,
                        "scope_id": session_row.id,
                        "key": active.id,
                        "window": [
                            session_row.window_start.isoformat() if session_row.window_start else None,
                            session_row.window_end.isoformat() if session_row.window_end else None,
                        ],
                        "report": scope_report(
                            session_row, uncertain=await _uncertain_for_scope(session, session_row.id)
                        ),
                    }
                )

        # Participating agents' agent-social rows (deterministic: ordered by
        # handle). Global-social is machine-wide (other rooms' operations), so
        # it is intentionally NOT part of a room-level report (SOC-9 D4).
        agent_ids = (
            (
                await session.execute(
                    select(RoomMember.agent_id)
                    .where(RoomMember.room_id == room_id)
                    .order_by(RoomMember.created_at)
                )
            )
            .scalars()
            .all()
        )
        for agent_id in agent_ids:
            agent_row = (
                (
                    await session.execute(
                        select(ResourceBudgetScope)
                        .where(
                            ResourceBudgetScope.scope_type == SCOPE_AGENT_SOCIAL,
                            ResourceBudgetScope.scope_key == agent_id,
                        )
                        .order_by(ResourceBudgetScope.created_at.desc())
                        .limit(1)
                    )
                )
                .scalars()
                .first()
            )
            if agent_row is not None:
                entries.append(
                    {
                        "scope": SCOPE_AGENT_SOCIAL,
                        "scope_id": agent_row.id,
                        "key": agent_id,
                        "window": [
                            agent_row.window_start.isoformat() if agent_row.window_start else None,
                            agent_row.window_end.isoformat() if agent_row.window_end else None,
                        ],
                        "report": scope_report(
                            agent_row, uncertain=await _uncertain_for_scope(session, agent_row.id)
                        ),
                    }
                )

        return {
            "room_id": room_id,
            "active_session_run_id": active.id if active is not None else None,
            "scopes": entries,
        }
