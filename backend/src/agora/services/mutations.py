"""Transactional mutation service (spec §7.1/§7.2/§7.3, T1.3).

All domain effects flow through :class:`MutationService.execute`. There is NO
other write path: repositories must not expose bypasses (§7.1).

Transaction algorithm (§7.1, in order):
  1. Acquire required locks in canonical order (§7.3).
  2. Read an existing effect receipt, if any.
  3. On replay: same input hash -> return the original result; changed input
     -> ``idempotency_conflict`` (nothing is written).
  4. Validate the caller-provided authorization context (actor, ownership,
     visibility, activation, epoch, phase generation, permissions, resource
     availability). The default check validates activation epoch/phase
     generation against the locked room row.
  5. Apply logical domain changes (caller-supplied apply step).
  6. Increment the locked room's ``last_seq`` and insert the primary event.
     (The room row lock serializes allocation; a PostgreSQL sequence MUST NOT
     supply gap-free ``room_seq`` — §7.1.)
  7. Store the effect receipt (+ action/command outcome when applicable).
  8. Insert required outbox intents (deduped by stable key).
  9. Issue a small notification hint (PG NOTIFY: a hint, never authoritative).
  10. Commit atomically.

Lock order (§7.3): system_state -> room -> run -> activation -> budget
reservation -> target rows. Only needed locks are taken, never in reverse
order; multiple rooms/targets lock in stable ID order. Transactions are kept
short; no application row lock is held across HTTP calls.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import (
    DomainError,
    epoch_mismatch,
    idempotency_conflict,
    phase_mismatch,
)
from agora.db.models import (
    Activation,
    ActivationState,
    CommandReceipt,
    CommandState,
    EffectReceipt,
    Event,
    GlobalAuditEvent,
    Outbox,
    Room,
    RoomStatus,
    Run,
    SystemState,
    WakeItem,
    WakeState,
)

#: ``system_state`` singleton row id (matches the T1.1 model default).
SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"


def _utcnow() -> datetime:
    return datetime.now(UTC)


#: §7.3 canonical lock order (documentation + enforcement order).
LOCK_ORDER = ("system_state", "room", "run", "activation", "budget_reservation", "targets")


# --- §7.2 stable keys -----------------------------------------------------------


def activation_start_key(activation_id: str) -> str:
    """``act:<activation_id>:start``."""
    return f"act:{activation_id}:start"


def activation_context_key(activation_id: str, decision_number: int) -> str:
    """``act:<activation_id>:decision:<n>:context``."""
    return f"act:{activation_id}:decision:{decision_number}:context"


def activation_action_key(activation_id: str, decision_number: int, action_index: int) -> str:
    """``act:<activation_id>:decision:<n>:action:<m>``."""
    return f"act:{activation_id}:decision:{decision_number}:action:{action_index}"


def activation_finish_key(activation_id: str) -> str:
    """``act:<activation_id>:finish``."""
    return f"act:{activation_id}:finish"


def phase_transition_key(run_id: str, phase: str, generation: int) -> str:
    """``run:<run_id>:phase:<generation>:transition``."""
    return f"run:{run_id}:phase:{generation}:transition"


def command_key(authenticated_scope: str, idempotency_key: str) -> str:
    """``command:<authenticated_scope>:<idempotency_key>``."""
    return f"command:{authenticated_scope}:{idempotency_key}"


def stable_input_hash(payload: Any) -> str:
    """Deterministic SHA-256 over canonical JSON (sorted keys, compact)."""
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


# --- Mutation request / result ---------------------------------------------------


@dataclass
class MutationRequest:
    """One logical effect. ``apply`` performs the domain changes (step 5)."""

    room_id: str
    effect_key: str
    input: Any
    actor_type: str
    actor_id: str
    event_type: str
    payload: dict[str, Any]
    #: Domain-change step (step 5). Runs after validation, before event insert.
    apply: Callable[[AsyncSession], Awaitable[None]] | None = None
    #: run/activation scoping for the event envelope + validation.
    run_id: str | None = None
    activation_id: str | None = None
    #: Extra row locks taken in canonical target position (step 1).
    target_locks: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    #: Config-scoped effect (T2.2): no room row lock, no room_seq event, no
    #: epoch/phase default validation — receipt + idempotency semantics still
    #: apply (config CRUD is not room-local protocol history).
    config_scope: bool = False
    #: Secondary room-local events (SOC-4, spec §13.2): additional typed
    #: events committed in the SAME transaction as the primary effect, each
    #: advancing the room sequence. A single control effect can carry two
    #: durable facts (e.g. stop = session closed + renewal hold set) — the
    #: primary event is the dominant fact, secondaries are the accompanying
    #: state changes. Appended by the apply closure before commit.
    secondary_events: list[dict[str, Any]] | None = None
    #: Outbox intents (step 8); dedup key defaults to the effect key.
    outbox: tuple[dict[str, Any], ...] = ()
    #: ``causation_id``/``correlation_id`` for the envelope.
    causation_id: str | None = None
    correlation_id: str | None = None


@dataclass(frozen=True)
class MutationResult:
    """Outcome of a logical effect (original result on replay)."""

    effect_key: str
    room_id: str
    room_seq: int
    primary_event_id: str | None
    result: dict[str, Any] | None
    replayed: bool


@dataclass(frozen=True)
class CorrelatedEvent:
    """One room-local event inside a multi-room effect (SOC 11.2). Each
    advances ITS OWN room's ``last_seq`` when the transaction commits."""

    room_id: str
    event_type: str
    payload: dict[str, Any]
    run_id: str | None = None


@dataclass
class MultiRoomRequest:
    """One atomic multi-room logical effect (SOC 11.2). ``apply`` performs all
    domain writes; ``events`` is the ORDERED list of correlated room-local
    events committed in the same transaction (each advances its room's seq)."""

    room_ids: tuple[str, ...]
    effect_key: str
    input: Any
    actor_type: str
    actor_id: str
    events: tuple[CorrelatedEvent, ...]
    #: The durable receipt result (replayed verbatim on an idempotent retry).
    result: dict[str, Any] | None = None
    apply: Callable[[AsyncSession], Awaitable[None]] | None = None
    #: Extra row locks taken in canonical target position (step 1).
    target_locks: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    #: Outbox intents (step 8); dedup key defaults to the effect key.
    outbox: tuple[dict[str, Any], ...] = ()
    correlation_id: str | None = None


# --- Service ---------------------------------------------------------------------


class MutationService:
    """§7.1 transactional mutation service. One per process; DB-bound."""

    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self._session_factory = session_factory

    # --- locking helpers (§7.3) -------------------------------------------------

    async def _lock_row(self, session: AsyncSession, table: str, row_id: str) -> None:
        await session.execute(
            text(f"SELECT id FROM {table} WHERE id = :id FOR UPDATE"),  # noqa: S608 — canonical table names
            {"id": row_id},
        )

    async def _lock_canonical(
        self,
        session: AsyncSession,
        room_id: str,
        run_id: str | None,
        activation_id: str | None,
        target_locks: tuple[tuple[str, str], ...],
    ) -> None:
        """§7.3: system_state -> room -> run -> activation -> targets.

        Only needed locks; targets in stable (table, id) order. The room lock
        is the sequencing lock for the whole transaction.
        """
        await self._lock_row(session, "system_state", SYSTEM_STATE_ID)
        await self._lock_row(session, "rooms", room_id)
        if run_id is not None:
            await self._lock_row(session, "runs", run_id)
        if activation_id is not None:
            await self._lock_row(session, "activations", activation_id)
        for table, row_id in sorted(target_locks):
            await self._lock_row(session, table, row_id)

    # --- validation (step 4) ------------------------------------------------------

    async def _validate_defaults(
        self,
        session: AsyncSession,
        req: MutationRequest,
    ) -> DomainError | None:
        """Default server-side validation: activation epoch / phase generation
        against the locked room row. Returns the rejection (INV-6 / phase) or
        None when the effect may proceed. Authorization contexts (ownership,
        visibility, permissions, availability) are supplied by the API layer
        in later phases; the epoch/phase gate lives here because it reads the
        locked rows. Config-scoped effects (T2.2 config CRUD) have no
        room/activation to validate — they return None immediately."""
        if req.config_scope:
            return None
        room = (await session.execute(select(Room).where(Room.id == req.room_id))).scalar_one_or_none()
        if room is None:
            # Room-creation effect: the row does not exist yet (this mutation
            # creates it), so there is no control_epoch / activation to validate
            # against. Proceed (INV-6 / phase gates apply to existing rooms).
            return None
        if req.activation_id is not None:
            activation = (
                await session.execute(select(Activation).where(Activation.id == req.activation_id))
            ).scalar_one()
            if activation.epoch != room.control_epoch:
                return epoch_mismatch(expected=room.control_epoch, actual=activation.epoch)
            if req.run_id is not None:
                run = (await session.execute(select(Run).where(Run.id == req.run_id))).scalar_one()
                if activation.phase_generation != run.phase_generation:
                    return phase_mismatch(
                        expected=str(run.phase_generation),
                        actual=str(activation.phase_generation),
                    )
        return None

    # --- execution (steps 1-10) ---------------------------------------------------

    async def execute(self, req: MutationRequest) -> MutationResult | DomainError:
        """Run one logical effect atomically. Returns the result on success or
        replay, or a ``DomainError`` (idempotency_conflict / epoch / phase) —
        the transaction is fully rolled back on any error."""
        input_hash = stable_input_hash(req.input)
        async with self._session_factory() as session:
            try:
                # 1. locks (canonical order); config-scoped effects take none.
                if not req.config_scope:
                    await self._lock_canonical(
                        session, req.room_id, req.run_id, req.activation_id, req.target_locks
                    )
                # 2. receipt check
                receipt = (
                    await session.execute(
                        select(EffectReceipt).where(EffectReceipt.effect_key == req.effect_key)
                    )
                ).scalar_one_or_none()
                # 3. replay semantics
                if receipt is not None:
                    if receipt.input_hash != input_hash:
                        # Conflict: roll back (nothing was written) and report.
                        await session.rollback()
                        return idempotency_conflict(req.effect_key)
                    if receipt.primary_event_id is None:
                        # Config-scoped replay (T2.2): no room-local event.
                        return MutationResult(
                            effect_key=req.effect_key,
                            room_id=req.room_id,
                            room_seq=0,
                            primary_event_id=None,
                            result=receipt.result,
                            replayed=True,
                        )
                    replayed_seq = (
                        await session.execute(
                            select(Event.room_seq).where(Event.id == receipt.primary_event_id)
                        )
                    ).scalar_one()
                    return MutationResult(
                        effect_key=req.effect_key,
                        room_id=req.room_id,
                        room_seq=replayed_seq,
                        primary_event_id=receipt.primary_event_id,
                        result=receipt.result,
                        replayed=True,
                    )
                # 4. validation (epoch/phase against locked rows)
                rejection = await self._validate_defaults(session, req)
                if rejection is not None:
                    await session.rollback()
                    return rejection
                # 5. domain changes
                if req.apply is not None:
                    await req.apply(session)
                # 6. sequence allocation + primary event (under the room lock).
                #    Config-scoped effects have no room sequence (T2.2): the
                #    receipt is the audit trail, not a room-local event.
                event = None
                seq = 0
                if not req.config_scope:
                    room = (await session.execute(select(Room).where(Room.id == req.room_id))).scalar_one()
                    room.last_seq += 1
                    seq = room.last_seq
                    event = Event(
                        room_id=req.room_id,
                        room_seq=seq,
                        run_id=req.run_id,
                        activation_id=req.activation_id,
                        actor_type=req.actor_type,
                        actor_id=req.actor_id,
                        event_type=req.event_type,
                        schema_version=1,
                        causation_id=req.causation_id,
                        correlation_id=req.correlation_id,
                        payload=req.payload,
                    )
                    session.add(event)
                    await session.flush()
                    # Secondary events (SOC-4, §13.2): accompanying durable
                    # facts of the SAME effect, each advancing the room
                    # sequence after the primary (deterministic order = the
                    # order the apply closure appended them).
                    for s in req.secondary_events or ():
                        room.last_seq += 1
                        session.add(
                            Event(
                                room_id=req.room_id,
                                room_seq=room.last_seq,
                                run_id=s.get("run_id", req.run_id),
                                activation_id=req.activation_id,
                                actor_type=req.actor_type,
                                actor_id=req.actor_id,
                                event_type=s["event_type"],
                                schema_version=1,
                                causation_id=req.causation_id,
                                correlation_id=req.correlation_id,
                                payload=s["payload"],
                            )
                        )
                        await session.flush()
                # 7. receipt (original result, keyed by stable effect key)
                receipt_row = EffectReceipt(
                    effect_key=req.effect_key,
                    input_hash=input_hash,
                    primary_event_id=event.id if event is not None else None,
                    result=req.payload,
                )
                session.add(receipt_row)
                # 8. outbox intents (deduped by stable key)
                for i, intent in enumerate(req.outbox):
                    session.add(
                        Outbox(
                            kind=intent["kind"],
                            payload=intent["payload"],
                            deduplication_key=intent.get("deduplication_key", f"{req.effect_key}#{i}"),
                        )
                    )
                # 9. notification hint (transactional; lost hints are fine).
                #    Config-scoped effects are not room-local protocol history.
                if event is not None:
                    await session.execute(
                        text("SELECT pg_notify(:channel, :message)"),
                        {
                            "channel": "agora.room",
                            "message": json.dumps(
                                {"room_id": req.room_id, "room_seq": seq, "event_id": event.id},
                                separators=(",", ":"),
                            ),
                        },
                    )
                # 10. commit
                await session.commit()
                return MutationResult(
                    effect_key=req.effect_key,
                    room_id=req.room_id,
                    room_seq=seq,
                    primary_event_id=event.id if event is not None else None,
                    result=req.payload,
                    replayed=False,
                )
            except BaseException:
                await session.rollback()
                raise

    # --- multi-room correlated effects (SOC 11.2) ---------------------------------

    async def execute_multi_room(self, req: MultiRoomRequest) -> MutationResult | DomainError:
        """SOC 11.2: ONE atomic transaction spanning multiple rooms + multiple
        correlated events. Same §7.1/§7.2/§7.3 contract as :meth:`execute`
        (canonical locks, replay-safe receipt, one commit) but the primary effect
        emits an ORDERED list of room-local events, each advancing ITS OWN room's
        sequence. The launch (§11.2) spans the origin room's ``research.launched``
        + the child room's ``room.created``/``run.started`` in one commit.

        ``apply`` performs ALL domain writes (the launch row, the child
        room/run/members/exposures, the authorization consumption); the correlated
        events are appended to the same transaction afterwards, under the room
        locks. A non-existent room id in ``room_ids`` is a no-op lock (the child
        room is created by ``apply`` — its id is a globally-unique preallocation).
        """
        input_hash = stable_input_hash(req.input)
        async with self._session_factory() as session:
            try:
                # 1. canonical locks: system_state -> rooms (stable id order) ->
                #    targets (stable table,id order). §7.3.
                await self._lock_row(session, "system_state", SYSTEM_STATE_ID)
                for room_id in sorted(req.room_ids):
                    await self._lock_row(session, "rooms", room_id)
                for table, row_id in sorted(req.target_locks):
                    await self._lock_row(session, table, row_id)
                # 2-3. receipt + replay semantics (§7.2).
                receipt = (
                    await session.execute(
                        select(EffectReceipt).where(EffectReceipt.effect_key == req.effect_key)
                    )
                ).scalar_one_or_none()
                if receipt is not None:
                    if receipt.input_hash != input_hash:
                        await session.rollback()
                        return idempotency_conflict(req.effect_key)
                    replayed_seq = 0
                    if receipt.primary_event_id is not None:
                        replayed_seq = (
                            await session.execute(
                                select(Event.room_seq).where(Event.id == receipt.primary_event_id)
                            )
                        ).scalar_one()
                    return MutationResult(
                        effect_key=req.effect_key,
                        room_id=req.room_ids[0] if req.room_ids else "",
                        room_seq=replayed_seq,
                        primary_event_id=receipt.primary_event_id,
                        result=receipt.result,
                        replayed=True,
                    )
                # 4-5. domain writes (apply performs everything).
                if req.apply is not None:
                    await req.apply(session)
                # 6. correlated events: each advances its own room's sequence, in
                #    the order the caller listed them (deterministic).
                primary_event: Event | None = None
                for ev in req.events:
                    room = (
                        await session.execute(select(Room).where(Room.id == ev.room_id).with_for_update())
                    ).scalar_one()
                    room.last_seq += 1
                    event = Event(
                        room_id=ev.room_id,
                        room_seq=room.last_seq,
                        run_id=ev.run_id,
                        activation_id=None,
                        actor_type=req.actor_type,
                        actor_id=req.actor_id,
                        event_type=ev.event_type,
                        schema_version=1,
                        causation_id=None,
                        correlation_id=req.correlation_id,
                        payload=ev.payload,
                    )
                    session.add(event)
                    await session.flush()
                    if primary_event is None:
                        primary_event = event
                # 7. receipt (original result, keyed by the stable effect key).
                session.add(
                    EffectReceipt(
                        effect_key=req.effect_key,
                        input_hash=input_hash,
                        primary_event_id=primary_event.id if primary_event is not None else None,
                        result=req.result,
                    )
                )
                # 8. outbox intents (deduped by stable key).
                for i, intent in enumerate(req.outbox):
                    session.add(
                        Outbox(
                            kind=intent["kind"],
                            payload=intent["payload"],
                            deduplication_key=intent.get("deduplication_key", f"{req.effect_key}#{i}"),
                        )
                    )
                # 9. notification hint per room with a new event (hint only).
                for ev in req.events:
                    room = (await session.execute(select(Room).where(Room.id == ev.room_id))).scalar_one()
                    await session.execute(
                        text("SELECT pg_notify(:channel, :message)"),
                        {
                            "channel": "agora.room",
                            "message": json.dumps(
                                {"room_id": ev.room_id, "room_seq": room.last_seq},
                                separators=(",", ":"),
                            ),
                        },
                    )
                # 10. commit once.
                await session.commit()
                return MutationResult(
                    effect_key=req.effect_key,
                    room_id=req.room_ids[0] if req.room_ids else "",
                    room_seq=primary_event.room_seq if primary_event is not None else 0,
                    primary_event_id=primary_event.id if primary_event is not None else None,
                    result=req.result,
                    replayed=False,
                )
            except BaseException:
                await session.rollback()
                raise

    # --- restricted finalization (§7.6, T-EPOCH-2) --------------------------------

    async def finalize_rejected_activation(
        self,
        *,
        room_id: str,
        activation_id: str,
        error: str | None = None,
    ) -> MutationResult:
        """Restricted SYSTEM transaction (spec §7.6): finalize a stale-epoch
        activation — state transition + accounting event ONLY. This path can
        reference the activation's old epoch; it MUST NOT publish findings,
        attach research evidence, revise conclusions, or authorize stale
        research work. Server-authored, so the INV-6 epoch gate does not apply
        to this accounting write (it is the documented §7.6 exception)."""
        key = activation_finish_key(activation_id)
        async with self._session_factory() as session:
            try:
                await self._lock_canonical(session, room_id, None, activation_id, ())
                activation = (
                    await session.execute(select(Activation).where(Activation.id == activation_id))
                ).scalar_one()
                if activation.state not in (ActivationState.queued, ActivationState.running):
                    await session.rollback()
                    raise ValueError(f"activation {activation_id} already finalized")
                room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
                activation.state = ActivationState.rejected_epoch
                activation.error = error
                room.last_seq += 1
                seq = room.last_seq
                event = Event(
                    room_id=room_id,
                    room_seq=seq,
                    activation_id=activation_id,
                    actor_type="system",
                    actor_id="protocol-coordinator",
                    event_type="activation.rejected_epoch",
                    schema_version=1,
                    payload={"activation_id": activation_id, "epoch": activation.epoch},
                )
                session.add(event)
                await session.flush()
                session.add(
                    EffectReceipt(
                        effect_key=key,
                        input_hash=stable_input_hash({"activation": activation_id, "finalize": True}),
                        primary_event_id=event.id,
                        result={"activation_id": activation_id, "state": "rejected_epoch"},
                    )
                )
                await session.execute(
                    text("SELECT pg_notify(:channel, :message)"),
                    {
                        "channel": "agora.room",
                        "message": json.dumps(
                            {"room_id": room_id, "room_seq": seq, "event_id": event.id},
                            separators=(",", ":"),
                        ),
                    },
                )
                await session.commit()
                return MutationResult(
                    effect_key=key,
                    room_id=room_id,
                    room_seq=seq,
                    primary_event_id=event.id,
                    result={"activation_id": activation_id, "state": "rejected_epoch"},
                    replayed=False,
                )
            except BaseException:
                await session.rollback()
                raise

    # --- global kill / hold (spec 15.5, T-KILL-1) ------------------------------------

    # --- activation lifecycle (T3.5, spec §9.1) ------------------------------------
    #
    # Each lifecycle transition is ONE logical effect with a stable key
    # (T3.4/T1.3 scheme), so a DBOS replay re-executes them as dedup no-ops:
    # the original event/result is returned, nothing is doubled.

    async def start_activation(self, *, room_id: str, activation_id: str) -> MutationResult:
        """queued -> running + ``activation.started`` (idempotent)."""
        key = activation_start_key(activation_id)
        async with self._session_factory() as session:
            try:
                await self._lock_canonical(session, room_id, None, activation_id, ())
                activation = (
                    await session.execute(select(Activation).where(Activation.id == activation_id))
                ).scalar_one()
                if activation.state != ActivationState.queued:
                    await session.rollback()
                    raise ValueError(f"activation {activation_id} is not queued (state={activation.state})")
                activation.state = ActivationState.running
                activation.started_at = _utcnow()
                room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
                room.last_seq += 1
                seq = room.last_seq
                event = Event(
                    room_id=room_id,
                    room_seq=seq,
                    run_id=activation.run_id,
                    activation_id=activation_id,
                    actor_type="system",
                    actor_id="worker",
                    event_type="activation.started",
                    schema_version=1,
                    payload={
                        "activation_id": activation_id,
                        "agent_id": activation.agent_id,
                        "epoch": activation.epoch,
                    },
                )
                session.add(event)
                await session.flush()
                session.add(
                    EffectReceipt(
                        effect_key=key,
                        input_hash=stable_input_hash({"activation": activation_id, "start": True}),
                        primary_event_id=event.id,
                        result={"activation_id": activation_id, "state": "running"},
                    )
                )
                await session.execute(
                    text("SELECT pg_notify(:channel, :message)"),
                    {
                        "channel": "agora.room",
                        "message": json.dumps(
                            {"room_id": room_id, "room_seq": seq, "event_id": event.id}, separators=(",", ":")
                        ),
                    },
                )
                await session.commit()
                return MutationResult(
                    effect_key=key,
                    room_id=room_id,
                    room_seq=seq,
                    primary_event_id=event.id,
                    result={"activation_id": activation_id, "state": "running"},
                    replayed=False,
                )
            except BaseException:
                await session.rollback()
                raise

    async def record_tool_event(
        self,
        *,
        room_id: str,
        event_type: str,
        effect_key: str,
        payload: dict[str, Any],
        activation_id: str | None = None,
        agent_id: str | None = None,
        decision_number: int = 0,
        warn: bool = False,
    ) -> MutationResult:
        """``tool.completed`` / ``tool.failed`` / ``tool.denied`` audit
        events (idempotent, no state change; §11.5 80% warning piggybacks
        as a companion ``budget.warning`` event)."""
        async with self._session_factory() as session:
            try:
                await self._lock_canonical(session, room_id, None, activation_id, ())
                # §7.2 idempotency: a re-invocation with the same effect key
                # (DBOS replay / repeated denial) returns the original receipt
                # instead of inserting a duplicate event.
                existing = (
                    await session.execute(select(EffectReceipt).where(EffectReceipt.effect_key == effect_key))
                ).scalar_one_or_none()
                if existing is not None:
                    room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
                    return MutationResult(
                        effect_key=effect_key,
                        room_id=room_id,
                        room_seq=room.last_seq,
                        primary_event_id=existing.primary_event_id,
                        result=existing.result,
                        replayed=True,
                    )
                room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
                room.last_seq += 1
                seq = room.last_seq
                event = Event(
                    room_id=room_id,
                    room_seq=seq,
                    activation_id=activation_id,
                    actor_type="agent" if agent_id else "system",
                    actor_id=agent_id or "worker",
                    event_type=event_type,
                    schema_version=1,
                    payload=payload,
                )
                session.add(event)
                await session.flush()
                session.add(
                    EffectReceipt(
                        effect_key=effect_key,
                        input_hash=stable_input_hash(payload),
                        primary_event_id=event.id,
                        result=payload,
                    )
                )
                if warn:
                    room.last_seq += 1
                    warn_seq = room.last_seq
                    warn_event = Event(
                        room_id=room_id,
                        room_seq=warn_seq,
                        activation_id=activation_id,
                        actor_type="system",
                        actor_id="worker",
                        event_type="budget.warning",
                        schema_version=1,
                        payload={"threshold": 0.8, "resource": "tool_calls"},
                    )
                    session.add(warn_event)
                    await session.flush()
                    session.add(
                        EffectReceipt(
                            effect_key=f"{effect_key}:warn",
                            input_hash=stable_input_hash({"threshold": 0.8, "resource": "tool_calls"}),
                            primary_event_id=warn_event.id,
                            result={"threshold": 0.8, "resource": "tool_calls"},
                        )
                    )
                await session.execute(
                    text("SELECT pg_notify(:channel, :message)"),
                    {
                        "channel": "agora.room",
                        "message": json.dumps(
                            {
                                "room_id": room_id,
                                "room_seq": room.last_seq,
                                "event_id": event.id,
                            },
                            separators=(",", ":"),
                        ),
                    },
                )
                await session.commit()
                return MutationResult(
                    effect_key=effect_key,
                    room_id=room_id,
                    room_seq=seq,
                    primary_event_id=event.id,
                    result=payload,
                    replayed=False,
                )
            except BaseException:
                await session.rollback()
                raise

    async def record_context_built(
        self,
        *,
        room_id: str,
        activation_id: str,
        decision_number: int,
        content_hash: str,
        token_estimate: int | None,
    ) -> MutationResult:
        """``activation.context_built`` audit event (idempotent, no state change)."""
        key = activation_context_key(activation_id, decision_number)
        payload = {
            "activation_id": activation_id,
            "decision_number": decision_number,
            "content_hash": content_hash,
            "token_estimate": token_estimate,
        }
        async with self._session_factory() as session:
            try:
                await self._lock_canonical(session, room_id, None, activation_id, ())
                room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
                room.last_seq += 1
                seq = room.last_seq
                event = Event(
                    room_id=room_id,
                    room_seq=seq,
                    activation_id=activation_id,
                    actor_type="system",
                    actor_id="worker",
                    event_type="activation.context_built",
                    schema_version=1,
                    payload=payload,
                )
                session.add(event)
                await session.flush()
                session.add(
                    EffectReceipt(
                        effect_key=key,
                        input_hash=stable_input_hash(payload),
                        primary_event_id=event.id,
                        result=payload,
                    )
                )
                await session.execute(
                    text("SELECT pg_notify(:channel, :message)"),
                    {
                        "channel": "agora.room",
                        "message": json.dumps(
                            {"room_id": room_id, "room_seq": seq, "event_id": event.id}, separators=(",", ":")
                        ),
                    },
                )
                await session.commit()
                return MutationResult(
                    effect_key=key,
                    room_id=room_id,
                    room_seq=seq,
                    primary_event_id=event.id,
                    result=payload,
                    replayed=False,
                )
            except BaseException:
                await session.rollback()
                raise

    async def finalize_activation(
        self,
        *,
        room_id: str,
        activation_id: str,
        state: ActivationState,
        error: str | None = None,
        decision_counter: int,
    ) -> MutationResult:
        """running -> completed/failed + terminal event (idempotent).

        Consumes the activation's claimed wake items (spec §9.1: "finalize
        activation and wake items"). A replay returns the original result.
        """
        key = activation_finish_key(activation_id)
        if state not in (ActivationState.completed, ActivationState.failed):
            raise ValueError(f"finalize_activation state must be terminal, got {state}")
        event_type = "activation.completed" if state is ActivationState.completed else "activation.failed"
        payload: dict[str, Any] = {"activation_id": activation_id, "decision_counter": decision_counter}
        if error is not None:
            payload["error"] = error
        async with self._session_factory() as session:
            try:
                await self._lock_canonical(session, room_id, None, activation_id, ())
                activation = (
                    await session.execute(select(Activation).where(Activation.id == activation_id))
                ).scalar_one()
                if activation.state not in (ActivationState.queued, ActivationState.running):
                    await session.rollback()
                    raise ValueError(f"activation {activation_id} already finalized")
                activation.state = state
                activation.error = error
                activation.decision_counter = max(activation.decision_counter, decision_counter)
                activation.ended_at = _utcnow()
                # Consume this activation's claimed wake items.
                wake_ids = list(activation.wake_ids or [])
                if wake_ids:
                    await session.execute(
                        update(WakeItem)
                        .where(WakeItem.id.in_(wake_ids), WakeItem.state == WakeState.claimed)
                        .values(state=WakeState.consumed)
                    )
                room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
                room.last_seq += 1
                seq = room.last_seq
                event = Event(
                    room_id=room_id,
                    room_seq=seq,
                    run_id=activation.run_id,
                    activation_id=activation_id,
                    actor_type="system",
                    actor_id="worker",
                    event_type=event_type,
                    schema_version=1,
                    payload=payload,
                )
                session.add(event)
                await session.flush()
                # §15.3: on completion/failure of the stepped activation, return
                # the room to `paused` and finalize the permit (same
                # transaction, so a replay is consistent). A crash between the
                # terminal event and this point still leaves a `stepping` room
                # that startup reconciliation (reconcile §9.5 step 7) finalizes.
                if room.status is RoomStatus.stepping and room.step_activation == activation_id:
                    room.status = RoomStatus.paused
                    room.step_permit = None
                    room.step_activation = None
                    room.last_seq += 1
                    step_seq = room.last_seq
                    session.add(
                        Event(
                            room_id=room_id,
                            room_seq=step_seq,
                            run_id=activation.run_id,
                            activation_id=activation_id,
                            actor_type="system",
                            actor_id="worker",
                            event_type="run.step_finished",
                            schema_version=1,
                            payload={
                                "run_id": activation.run_id,
                                "outcome": "ok" if state is ActivationState.completed else "failed",
                            },
                        )
                    )
                    seq = step_seq
                session.add(
                    EffectReceipt(
                        effect_key=key,
                        input_hash=stable_input_hash(payload),
                        primary_event_id=event.id,
                        result=payload,
                    )
                )
                await session.execute(
                    text("SELECT pg_notify(:channel, :message)"),
                    {
                        "channel": "agora.room",
                        "message": json.dumps(
                            {"room_id": room_id, "room_seq": seq, "event_id": event.id}, separators=(",", ":")
                        ),
                    },
                )
                await session.commit()
                return MutationResult(
                    effect_key=key,
                    room_id=room_id,
                    room_seq=seq,
                    primary_event_id=event.id,
                    result=payload,
                    replayed=False,
                )
            except BaseException:
                await session.rollback()
                raise

    async def apply_global_kill(
        self,
        *,
        idempotency_key: str,
        request_hash: str,
        progress_fn: Callable[[AsyncSession], Awaitable[dict[str, Any]]] | None = None,
    ) -> tuple[int, dict[str, Any] | None]:
        """15.5: persist a global scheduling hold + kill generation FIRST, then
        pause every active/stepping room (incrementing its control epoch so
        old-epoch research effects cannot commit) with a room-local event. A
        crash midway leaves the hold set (new runs rejected). Returns the new
        kill generation + the ADR-0075 cancellation_progress snapshot (computed
        in-transaction via ``progress_fn`` and stored in the receipt, so an
        idempotent replay is byte-identical). Runtime cancellation is the
        post-commit side effect (T3.6) — this is the durable fencing half."""
        async with self._session_factory() as session:
            try:
                await self._lock_row(session, "system_state", SYSTEM_STATE_ID)
                system = (
                    await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
                ).scalar_one()
                system.scheduling_hold = True
                system.kill_generation += 1
                gen = system.kill_generation
                # ADR-0075 (G1) / §15.5 "record per-room results": the
                # cancellation_progress snapshot is computed IN-TRANSACTION, before
                # the room pause loop mutates anything, and stored in the receipt
                # so an idempotent replay is byte-identical to the wire response.
                cancel_progress = await progress_fn(session) if progress_fn is not None else None
                session.add(
                    GlobalAuditEvent(
                        actor_type="operator",
                        actor_id="operator",
                        event_type="system.scheduling_held",
                        payload={"kind": "kill", "kill_generation": gen, "idempotency_key": idempotency_key},
                    )
                )
                rooms = (
                    (
                        await session.execute(
                            select(Room).where(Room.status.in_([RoomStatus.running, RoomStatus.stepping]))
                        )
                    )
                    .scalars()
                    .all()
                )
                for room in rooms:
                    room.status = RoomStatus.paused
                    room.control_epoch += 1
                    room.last_seq += 1
                    seq = room.last_seq
                    session.add(
                        Event(
                            room_id=room.id,
                            room_seq=seq,
                            actor_type="operator",
                            actor_id="operator",
                            event_type="run.paused",
                            schema_version=1,
                            payload={"room_id": room.id, "cause": "global_kill", "kill_generation": gen},
                        )
                    )
                    await session.execute(
                        text("SELECT pg_notify(:channel, :message)"),
                        {
                            "channel": "agora.room",
                            "message": json.dumps(
                                {"room_id": room.id, "room_seq": seq},
                                separators=(",", ":"),
                            ),
                        },
                    )
                session.add(
                    CommandReceipt(
                        authenticated_scope="operator",
                        idempotency_key=idempotency_key,
                        request_hash=request_hash,
                        command_kind="global.kill",
                        state=CommandState.completed,
                        # Byte-identical to the wire response (T2.2 receipt rule).
                        # ADR-0075: the cancellation_progress snapshot is part of
                        # the durable receipt so an idempotent replay returns the
                        # EXACT original response (the DBOS cancel is the
                        # post-commit side effect, never re-run on replay).
                        original_response={
                            "status_code": 200,
                            "body": {
                                "kill_generation": gen,
                                "hold": True,
                                "cancellation_progress": cancel_progress,
                            },
                        },
                    )
                )
                await session.commit()
                return gen, cancel_progress
            except BaseException:
                await session.rollback()
                raise

    async def clear_global_hold(self, *, idempotency_key: str, request_hash: str) -> dict[str, Any]:
        """15.5: the ONLY path that releases the scheduling hold -- an explicit
        authenticated, audited command. Clears the hold and records a
        `system.scheduling_released` audit event. New runs are allowed again."""
        async with self._session_factory() as session:
            try:
                await self._lock_row(session, "system_state", SYSTEM_STATE_ID)
                system = (
                    await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
                ).scalar_one()
                system.scheduling_hold = False
                session.add(
                    GlobalAuditEvent(
                        actor_type="operator",
                        actor_id="operator",
                        event_type="system.scheduling_released",
                        payload={"kind": "clear-hold", "idempotency_key": idempotency_key},
                    )
                )
                session.add(
                    CommandReceipt(
                        authenticated_scope="operator",
                        idempotency_key=idempotency_key,
                        request_hash=request_hash,
                        command_kind="global.clear_hold",
                        state=CommandState.completed,
                        original_response={"status_code": 200, "body": {"hold": False}},
                    )
                )
                await session.commit()
                return {"hold": False}
            except BaseException:
                await session.rollback()
                raise
