"""Activations read endpoints (spec §16.2, T4.4).

- GET ``/api/activations?room_id=&agent_id=&state=`` — the activity list
  (one row per activation, with the agent handle and attempt/context
  counts so the timeline can group and summarize without N+1 fetches).
- GET ``/api/activations/{id}`` — the activation inspector: the EXACT
  persisted context bundles (rendered messages, request settings,
  selection/truncation manifest, hashes, renderer version, token counts),
  every physical model attempt with its outcome and raw escaped output
  (spec §9.3/§10.2 — repair attempts are visible here), tool calls,
  action outcomes, and the room events the activation produced.

Read-only: no §7.1 effects, no idempotency (GET). The inspector displays
STORED content — never a reconstruction from mutable records (§10.2).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import String, and_, func, or_, select

from agora.api import common
from agora.db.models import (
    ActionOutcome,
    Activation,
    Agent,
    ContextBundle,
    Event,
    ModelCall,
    Room,
    Run,
    ToolCall,
)
from agora.db.session import session_scope

router = APIRouter(tags=["activations"])


def _ts(value: Any) -> str | None:
    return value.isoformat() if hasattr(value, "isoformat") else (str(value) if value is not None else None)


def _activation_out(a: Activation, handle: str | None, *, calls: int, bundles: int) -> dict[str, Any]:
    return {
        "id": a.id,
        "room_id": a.room_id,
        "run_id": a.run_id,
        "agent_id": a.agent_id,
        "handle": handle,
        "epoch": a.epoch,
        "phase_generation": a.phase_generation,
        "state": a.state.value if hasattr(a.state, "value") else str(a.state),
        "decision_counter": a.decision_counter,
        "model_calls": calls,
        "context_bundles": bundles,
        "error": a.error,
        "started_at": _ts(a.started_at),
        "ended_at": _ts(a.ended_at),
        "created_at": _ts(a.created_at),
    }


@router.get("/api/activations", response_model=dict[str, Any])
async def list_activations(
    request: Request,
    room_id: str | None = None,
    agent_id: str | None = None,
    state: str | None = None,
    cursor: str | None = None,
    limit: int = 50,
) -> Any:
    """Activation list (§16.2): ``?room_id=&agent_id=&state=`` filters,
    newest first. Pagination defaults to 50, maximum 500 (§16.2).

    Cursor (``?cursor=<activation id>``) is a keyset on the row ``id`` —
    the same house pattern as ``list_claims``: pass the ``next_cursor`` of a
    prior page to fetch the next. Without it ``has_more`` is advertised but
    page 2+ is unreachable (audit G3)."""
    if limit < 1:
        raise common.validation_http("limit must be >= 1")
    limit = min(limit, 500)
    async with session_scope(request.app.state.session_factory) as session:
        if room_id is not None:
            r = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if r is None:
                raise common.not_found_http("room")
        if agent_id is not None:
            a = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
            if a is None:
                raise common.not_found_http("agent")
        q = select(Activation).order_by(Activation.created_at.desc(), Activation.id.desc())
        if room_id is not None:
            q = q.where(Activation.room_id == room_id)
        if agent_id is not None:
            q = q.where(Activation.agent_id == agent_id)
        if state is not None:
            q = q.where(func.lower(Activation.state.cast(String)) == state.lower())
        if cursor is not None:
            # Keyset on (created_at DESC, id DESC): only rows strictly AFTER the
            # anchor in newest-first order. The row-value is compared ascending
            # (row values are always in column order), so "<" selects the older
            # half of the tie-broken ordering. A cursor naming a row that has
            # since been filtered out (or vanished) simply matches nothing.
            anchor = (
                (await session.execute(select(Activation).where(Activation.id == cursor))).scalars().first()
            )
            if anchor is not None:
                # Strictly older than the anchor in newest-first order:
                # (created_at, id) DESC — either an earlier created_at, or the
                # same created_at with an earlier id. A cursor naming a row that
                # has since been filtered out (or vanished) simply matches nothing.
                q = q.where(
                    or_(
                        Activation.created_at < anchor.created_at,
                        and_(Activation.created_at == anchor.created_at, Activation.id < anchor.id),
                    )
                )
        rows = (await session.execute(q.limit(limit + 1))).scalars().all()
        has_more = len(rows) > limit
        rows = rows[:limit]
        handles: dict[str, str] = {}
        call_counts: dict[str, int] = {}
        bundle_counts: dict[str, int] = {}
        if rows:
            handles = dict(
                (
                    await session.execute(
                        select(Agent.id, Agent.handle).where(Agent.id.in_([a.agent_id for a in rows]))
                    )
                ).all()
            )
            bundle_counts = dict(
                (
                    await session.execute(
                        select(ContextBundle.activation_id, func.count(ContextBundle.id))
                        .where(ContextBundle.activation_id.in_([a.id for a in rows]))
                        .group_by(ContextBundle.activation_id)
                    )
                ).all()
            )
            # model_calls keys are `act:<uuid>[:d<N>[:r<M>]]`; the `act:<uuid>:`
            # prefix is unique per activation (UUID), so group attempts by the
            # activation id extracted from the key (covers d-N and r-M rows).
            key_like = or_(*[ModelCall.logical_key.like(f"act:{a.id}:%") for a in rows])
            keys = (
                await session.execute(
                    select(ModelCall.logical_key, func.count(ModelCall.id))
                    .where(key_like)
                    .group_by(ModelCall.logical_key)
                )
            ).all()
            for key, n in keys:
                act_id = key[len("act:") : key.index(":", len("act:"))]
                call_counts[act_id] = call_counts.get(act_id, 0) + n

    return {
        "activations": [
            _activation_out(
                a, handles.get(a.agent_id), calls=call_counts.get(a.id, 0), bundles=bundle_counts.get(a.id, 0)
            )
            for a in rows
        ],
        "limit": limit,
        "next_cursor": rows[-1].id if rows else None,
        "has_more": has_more,
    }


@router.get("/api/activations/{activation_id}", response_model=dict[str, Any])
async def get_activation(activation_id: str, request: Request) -> Any:
    """Activation inspector (§16.2): exact contexts and attempts.

    Returns the activation, its agent/run, every EXACT context bundle
    (persisted messages + request settings + manifest + hashes, §10.2),
    every physical model attempt (outcome + raw output, escaped by the
    client — raw JSON/model text is NEVER rendered as HTML, §17.3),
    tool calls, action outcomes, and the room events this activation
    produced (the activity stream for one activation)."""
    async with session_scope(request.app.state.session_factory) as session:
        act = (
            await session.execute(select(Activation).where(Activation.id == activation_id))
        ).scalar_one_or_none()
        if act is None:
            raise common.not_found_http("activation")
        agent = (await session.execute(select(Agent).where(Agent.id == act.agent_id))).scalars().first()
        run = (
            (await session.execute(select(Run).where(Run.id == act.run_id))).scalars().first()
            if act.run_id
            else None
        )
        bundles = (
            (
                await session.execute(
                    select(ContextBundle)
                    .where(ContextBundle.activation_id == activation_id)
                    .order_by(ContextBundle.decision_number, ContextBundle.repair_number)
                )
            )
            .scalars()
            .all()
        )
        # Attempt rows are keyed act:<id>:d<N>[:r<M>]; fetch every key that
        # could belong to this activation (decisions seen on bundles plus
        # the decision counter, repairs 0..2 per decision — §9.3 budget).
        max_decision = max([b.decision_number for b in bundles] + [act.decision_counter])
        keys = [f"act:{activation_id}"]
        for d in range(max_decision + 1):
            keys.append(f"act:{activation_id}:d{d}")
            for r in range(1, 3):
                keys.append(f"act:{activation_id}:d{d}:r{r}")
        calls = (
            (
                await session.execute(
                    select(ModelCall)
                    .where(ModelCall.logical_key.in_(keys))
                    .order_by(ModelCall.logical_key, ModelCall.attempt)
                )
            )
            .scalars()
            .all()
        )
        tools = (
            (
                await session.execute(
                    select(ToolCall)
                    .where(ToolCall.activation_id == activation_id)
                    .order_by(ToolCall.decision_number, ToolCall.attempt)
                )
            )
            .scalars()
            .all()
        )
        outcomes = (
            (
                await session.execute(
                    select(ActionOutcome)
                    .where(ActionOutcome.activation_id == activation_id)
                    .order_by(ActionOutcome.decision_number, ActionOutcome.action_key)
                )
            )
            .scalars()
            .all()
        )
        events = (
            (
                await session.execute(
                    select(Event).where(Event.activation_id == activation_id).order_by(Event.room_seq)
                )
            )
            .scalars()
            .all()
        )

    return {
        "activation": _activation_out(
            act,
            agent.handle if agent else None,
            calls=len(calls),
            bundles=len(bundles),
        ),
        "run": (
            {
                "id": run.id,
                "state": run.state.value if hasattr(run.state, "value") else str(run.state),
                "phase": run.phase,
                "phase_generation": run.phase_generation,
                "round": run.round,
            }
            if run
            else None
        ),
        "context_bundles": [
            {
                "id": b.id,
                "decision_number": b.decision_number,
                "repair_number": b.repair_number,
                "messages": b.messages,
                "request_settings": b.request_settings,
                "manifest": b.manifest,
                "content_hash": b.content_hash,
                "renderer_version": b.renderer_version,
                "token_count": b.token_count,
                "token_estimate": b.token_estimate,
                "created_at": _ts(b.created_at),
            }
            for b in bundles
        ],
        "model_calls": [
            {
                "id": c.id,
                "logical_key": c.logical_key,
                "attempt": c.attempt,
                "request_id": c.request_id,
                "context_bundle_id": c.context_bundle_id,
                "outcome": c.outcome.value if hasattr(c.outcome, "value") else str(c.outcome),
                "usage": c.usage,
                "finish_reason": c.finish_reason,
                "effective_settings": getattr(c, "effective_settings", None),
                "raw_response": c.raw_response,
                "started_at": _ts(c.started_at),
                "ended_at": _ts(c.ended_at),
            }
            for c in calls
        ],
        "tool_calls": [
            {
                "id": t.id,
                "logical_key": t.logical_key,
                "attempt": t.attempt,
                "decision_number": t.decision_number,
                "tool_name": t.tool_name,
                "args": t.args,
                "authorization": t.authorization,
                "denial_reason": t.denial_reason,
                "result": t.result,
                "refs": t.refs,
                "outcome": t.outcome.value if hasattr(t.outcome, "value") else str(t.outcome),
            }
            for t in tools
        ],
        "action_outcomes": [
            {
                "id": o.id,
                "decision_number": o.decision_number,
                "action_key": o.action_key,
                "input_hash": o.input_hash,
                "state": o.state,
                "machine_reason": o.machine_reason,
                "result_ref": o.result_ref,
            }
            for o in outcomes
        ],
        "events": [
            {
                "id": e.id,
                "room_seq": e.room_seq,
                "event_type": e.event_type,
                "actor_type": e.actor_type,
                "actor_id": e.actor_id,
                "payload": e.payload,
                "created_at": _ts(e.created_at),
            }
            for e in events
        ],
    }
