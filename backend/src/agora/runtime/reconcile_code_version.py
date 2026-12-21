"""Motion 03-F6 / ADR-0015 option (c) — LIVE code-version checkpoint + recovery
reconciliation wiring (F6-config-c).

The *mechanical core* of the rule is the frozen pure module
``agora.core.reconciliation`` (``reconcile`` / ``code_signature_hash`` /
``detect_by_name`` / ``verify_control`` / ``MAX_REEXECUTE`` / the frozen
ADVANCE·FLIP thresholds) — this module does NOT re-implement any of that
decision logic. It supplies the LIVE machinery the pure core has no I/O for,
so the 2-hour burn measures operational cost (5a/5b/5c + repair wall-time)
rather than re-asserting unit-tested semantics:

* **Checkpointing** — each durable activation step writes one
  ``code_checkpoints`` row keyed ``(activation_id, step_key, ordinal)`` carrying
  the step's *normalized code-signature hash* (``code_signature_hash`` of its
  name + ordered param-type tuple) and the *code-version hash* (the sha256 of
  the running code's step signatures) it was checkpointed under.
* **Reconciliation** — on workflow RECOVERY the runtime re-derives the
  CURRENT code's per-step signatures, reads the activation's checkpoint rows,
  and flags a step iff its stored signature hash differs from the running
  code's. The flag basis is hash-driven, not name-driven: the pre-registered
  F6 control (step 3's signature changes ``String`` -> ``(String, Vec<String>)``,
  same name, same count) is hash-detectable while deliberately NOT
  name-detectable — which is exactly what the frozen ``code_signature_hash``
  encodes (it hashes name + ordered param-types, so a type change changes the
  hash and a name-only change would too, but here the name is invariant so the
  flag comes from the type tuple).
* **Repair** — a flagged step is re-executed by invalidating its
  ``dbos.operation_outputs`` checkpoint row; DBOS's own recovery replay then
  re-executes ONLY that step (non-flagged steps' store authority stands). This
  is the mechanism probe-verified end to end (crash -> PENDING -> invalidate
  flagged step -> recovery replay re-executes exactly the flagged step).

The field map (``docs/research/motion03f6-reconciliation-mechanicality-spec.md``
"Measured internal fields"):
  * **5a** diagnosis events — one ``f6.reconciliation_flagged`` per flagged step.
  * **5b** repair-execution events — one ``f6.repair_invalidated`` per
    invalidated (re-executed) step checkpoint.
  * **5c** trust-decision count — ``f6.reconciliation_trust_decision`` rows: the
    countable-integer operator-judgment calls the rule CANNOT make mechanically
    (0 = fully mechanical; a bounded ADVANCE pass emits none).

The decision (ADVANCE / FLIP / INCONCLUSIVE) is computed by the frozen
``reconcile`` from these measured fields — the burn never re-derives it.

Hermetic: every function takes explicit collaborators (a DBOS DSN, the current
code's signatures, a max-reexecute bound) so the flag + bounded re-execute +
5c logic is testable against the hermetic scratch DB pair with no live worker
and no GPU. The feature flag ``AGORA_FEATURE_F6_CODE_RECONCILE`` (default off)
gates both the checkpoint writes and the recovery reconcile pass, so a normal
dev/prod worker is byte-identical to pre-F6 behavior until the operator opens
the burn.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import inspect
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import asyncpg
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.core.reconciliation import (
    ReconciliationDecision,
    StepRecord,
    code_signature_hash,
    reconcile,
)
from agora.db.models import Activation, ActivationState, CodeCheckpoint
from agora.db.session import session_scope
from agora.settings import AgoraSettings

#: Event types (the 5a/5b/5c field map). These are the durable, countable
#: operator-facing events the burn aggregates — one row per occurrence, so a
#: count is an integer (spec: "must be a countable integer event").
EVENT_RECONCILE_FLAGGED = "f6.reconciliation_flagged"  # 5a (diagnosis)
EVENT_REPAIR_INVALIDATED = "f6.repair_invalidated"  # 5b (repair execution)
EVENT_TRUST_DECISION = "f6.reconciliation_trust_decision"  # 5c (operator judgment)
EVENT_REPAIR_REPAIRED = "f6.repair_repaired"  # repair wall-time anchor


def _utcnow_iso() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat()


def f6_instrumented(
    *,
    get_settings: Callable[[], AgoraSettings],
    get_session_factory: Callable[[], async_sessionmaker[AsyncSession]],
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """A decorator for a durable activation step: write its code-version
    checkpoint after the step body SUCCEEDS.

    Applied UNDER ``@DBOS.step()`` (so the call chain is DBOS wrapper -> this
    wrapper -> the raw step), the checkpoint is committed before DBOS records
    the step's ``operation_outputs`` row — durable in the same order as the
    step's own record, which is exactly what the recovery reconcile reads.
    ``functools.wraps`` preserves the step's ``__name__`` / signature so
    ``current_step_signatures`` (``inspect.signature``) and DBOS's
    ``function_id`` keying are unaffected by the wrapper.

    A step that RAISES is not checkpointed (there is no ``operation_outputs``
    row for it either — DBOS re-executes it on recovery, and the fresh run
    checkpoints under the then-current code). ``checkpoint_step`` is itself
    feature-gated and best-effort, so with the flag closed this decorator is a
    no-op and the step is byte-identical to pre-F6.
    """
    import functools

    def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            result = await fn(*args, **kwargs)
            try:
                activation_id = args[0] if args else kwargs.get("activation_id")
                if activation_id is not None:
                    await checkpoint_step(
                        get_settings(),
                        get_session_factory(),
                        activation_id=activation_id,
                        step_name=fn.__name__,
                    )
            except Exception:  # noqa: BLE001 - checkpoint is best-effort
                pass
            return result

        return wrapper

    return deco


# ---------------------------------------------------------------------------
# Code-version derivation (a genuine per-build hash, NOT a constant)
# ---------------------------------------------------------------------------


def _annotation_to_type(annotation: object) -> str:
    """A parameter annotation -> its canonical type string.

    ``repr`` is used so a REAL signature change — a type added/removed/
    reordered, or an ``str`` -> ``list[str]`` widening like the F6 control's
    ``String`` -> ``(String, Vec<String>)`` — changes the string, while a
    trivial reformat of the source does not. The frozen ``code_signature_hash``
    then collapses whitespace so the two agree.
    """
    return repr(annotation)


def current_step_signatures() -> dict[str, tuple[str, ...]]:
    """The RUNNING code's per-step normalized signatures, derived live.

    Reads the actual parameter annotations of the durable activation step
    functions via ``inspect.signature`` — so this is a genuine per-build value:
    it changes exactly when the running code's step signatures change (which is
    how the mid-run F6 code change becomes detectable: the driver applies the
    step-3 signature change and restarts the worker, which then reads the new
    signature). Returns ``{step_name: (type_name, ...)}`` in step order.
    """
    from agora.runtime import workflow as _wf

    out: dict[str, tuple[str, ...]] = {}
    for name in _wf.ACTIVATION_STEP_ORDER:
        func = getattr(_wf, name)
        params = inspect.signature(func).parameters
        out[name] = tuple(_annotation_to_type(p.annotation) for p in params.values())
    return out


def current_code_version() -> str:
    """The code-version hash of the running code's step signatures.

    A stable per-build value: the sha256 over the ordered
    ``step_name -> param-type-tuple`` map. It is a constant ONLY while the code
    is unchanged; any change to a step's signature changes it. This is the
    "code_version" a checkpoint row records, and the value the recovery
    reconcile compares the running code against.
    """
    canonical = "".join(
        f"{name}\x00" + "".join(t for t in sig) for name, sig in current_step_signatures().items()
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def step_signature_hash(step_name: str, step_signature: dict[str, tuple[str, ...]]) -> str:
    """The frozen ``code_signature_hash`` for one step under the given code."""
    return code_signature_hash(step_name, step_signature.get(step_name, ()))


# ---------------------------------------------------------------------------
# Checkpointing (one CodeCheckpoint row per durable step)
# ---------------------------------------------------------------------------


async def record_step_checkpoint(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    activation_id: str,
    step_name: str,
    code_version: str,
) -> None:
    """Record that one durable step executed under ``code_version``.

    Upsert on the ``(activation_id, step_key, ordinal)`` unique key: the row is
    created on the step's first execution and, when the step re-executes under
    a DIFFERENT code (the flagged repair path), its ``signature_hash`` /
    ``code_version`` are refreshed to the running code's. That refresh is what
    makes the reconciliation STABLE: after a flagged step re-executes under the
    new code, a subsequent recovery reconcile sees the checkpoint matching the
    running code and flags nothing — the step is re-executed exactly once, not
    on every recovery. ``step_key`` is the step's registered name (the DBOS
    ``function_name``) — the identity the recovery pass uses to locate the
    step's ``operation_outputs`` row to invalidate.
    """
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    from agora.runtime import workflow as _wf

    sig_map = current_step_signatures()
    sig_hash = step_signature_hash(step_name, sig_map)
    try:
        ordinal = list(_wf.ACTIVATION_STEP_ORDER).index(step_name)
    except ValueError:
        ordinal = 0
    values = dict(
        activation_id=activation_id,
        step_name=step_name,
        step_key=step_name,
        ordinal=ordinal,
        code_version=code_version,
        signature_hash=sig_hash,
    )
    stmt = pg_insert(CodeCheckpoint).values(id=str(uuid.uuid4()), **values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["activation_id", "step_key", "ordinal"],
        set_={"code_version": code_version, "signature_hash": sig_hash, "step_name": step_name},
    )
    async with session_scope(session_factory) as session:
        await session.execute(stmt)


async def checkpoint_step(
    settings: AgoraSettings,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    activation_id: str,
    step_name: str,
) -> None:
    """The per-step F6 checkpoint hook, awaited as the LAST statement of each
    durable step body.

    Feature-gated: when ``AGORA_FEATURE_F6_CODE_RECONCILE`` is closed it is a
    no-op (byte-identical to pre-F6). When open it writes the checkpoint row
    for this step under the running code's version, committed (via
    ``session_scope``) before the step returns — so the checkpoint is durable
    in the SAME order as the step's own DBOS ``operation_outputs`` record and
    the recovery reconcile can never observe the step without its checkpoint.
    Best-effort: a transient DB error is contained and logged — the checkpoint
    is diagnostic, and a missing checkpoint simply means "nothing to
    reconcile" for that step, so it must NEVER fail the durable step.
    """
    if not settings.AGORA_FEATURE_F6_CODE_RECONCILE:
        return
    try:
        await record_step_checkpoint(
            session_factory,
            activation_id=activation_id,
            step_name=step_name,
            code_version=current_code_version(),
        )
    except Exception as exc:  # noqa: BLE001 - checkpoint is best-effort
        import logging

        logging.getLogger(__name__).warning(
            "F6 code checkpoint skipped for %s on %s: %s",
            step_name,
            activation_id,
            exc,
        )


# ---------------------------------------------------------------------------
# Pure reconciliation (feeds the frozen reconcile; the decision is NOT re-derived)
# ---------------------------------------------------------------------------


#: The sentinel ``code_version`` a StepRecord is given so the frozen
#: ``reconcile``'s scalar comparison reproduces the per-step signature flags
#: exactly: current = "unchanged" => a step is flagged iff its own sentinel is
#: NOT "unchanged", i.e. iff its signature hash changed.
_UNCHANGED = "unchanged"
_FLAGGED = "flagged"


@dataclass(frozen=True)
class ReconcileTarget:
    """One PENDING activation the recovery reconcile may act on."""

    activation_id: str
    room_id: str


def _flagged_by_signature(
    current_signature: dict[str, tuple[str, ...]], checkpoints: list[CodeCheckpoint]
) -> tuple[int, ...]:
    """Flag ordinals whose checkpointed signature hash differs from the running
    code's signature hash for the same step (the hash-driven flag basis).

    A checkpoint with ``signature_hash is None`` (a pre-F6 row) is never
    flagged (nothing to reconcile — matches the frozen rule's None-safe
    semantics).
    """
    ordered = sorted(checkpoints, key=lambda r: (r.ordinal, r.step_key))
    flagged: list[int] = []
    for i, row in enumerate(ordered, start=1):
        current_hash = step_signature_hash(row.step_name, current_signature)
        if row.signature_hash is not None and row.signature_hash != current_hash:
            flagged.append(i)
    return tuple(flagged)


def reconcile_code_version(
    current_signature: dict[str, tuple[str, ...]],
    checkpoints: list[CodeCheckpoint],
    *,
    max_reexecute: int | None = None,
) -> ReconciliationDecision:
    """Apply the FROZEN rule to a checkpoint set under the current code.

    Builds the ``StepRecord`` inputs the frozen ``reconcile`` consumes such that
    its flag set is EXACTLY ``_flagged_by_signature`` (a step flagged iff its
    stored signature hash != the running code's signature hash for that step),
    then lets the frozen rule compute its own ``trust_decisions`` / ``bounded``
    / ``deterministic`` / ``action`` / ``verdict`` on that flag set. No decision
    logic is re-implemented here — the per-step signature comparison is the
    ONLY input, everything else is the frozen core's.
    """
    from agora.core.reconciliation import MAX_REEXECUTE

    if max_reexecute is None:
        max_reexecute = MAX_REEXECUTE
    ordered = sorted(checkpoints, key=lambda r: (r.ordinal, r.step_key))
    if not ordered:
        return reconcile(_UNCHANGED, (), max_reexecute=max_reexecute)
    flagged = _flagged_by_signature(current_signature, ordered)
    records: list[StepRecord] = []
    for i, row in enumerate(ordered, start=1):
        sentinel = _FLAGGED if i in flagged else _UNCHANGED
        records.append(
            StepRecord(
                ordinal=i,
                name=row.step_name,
                signature_hash=row.signature_hash or "",
                code_version=sentinel,
            )
        )
    # current = _UNCHANGED: the frozen _flagged flags a step iff its sentinel
    # code_version != _UNCHANGED, i.e. iff we marked it flagged above.
    return reconcile(_UNCHANGED, tuple(records), max_reexecute=max_reexecute)


# ---------------------------------------------------------------------------
# Live repair: invalidate a flagged step's DBOS checkpoint -> recovery re-runs it
# ---------------------------------------------------------------------------


async def invalidate_step_checkpoints(
    dbos_dsn: str,
    *,
    workflow_id: str,
    step_keys: list[str],
) -> int:
    """Invalidate the DBOS ``operation_outputs`` checkpoint rows for flagged steps.

    DBOS recovery replay re-executes a step only when its ``operation_outputs``
    row is absent (probe-verified: deleting the flagged step's row makes the
    recovery replay re-execute exactly that step; the others replay from the
    store). Returns the number of rows invalidated (the 5b repair count).
    """
    if not step_keys:
        return 0
    conn = await asyncpg.connect(dbos_dsn)
    try:
        result = await conn.execute(
            "DELETE FROM dbos.operation_outputs WHERE workflow_uuid = $1 AND function_name = ANY($2)",
            workflow_id,
            step_keys,
        )
        # asyncpg result is a status string like "DELETE 1".
        return int(result.split()[-1])
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# The durable operator-facing events (5a/5b/5c + repair anchors)
# ---------------------------------------------------------------------------


async def emit_reconcile_events(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    activation_id: str,
    room_id: str,
    flagged_steps: list[tuple[str, int]],
    invalidated: int,
    trust_decisions: int,
    verdict: str | None,
) -> None:
    """Emit the 5a/5b/5c countable-integer events for one reconciliation pass.

    5a: one ``f6.reconciliation_flagged`` per flagged step. 5b: one
    ``f6.repair_invalidated`` per invalidated (re-executed) checkpoint. 5c: one
    ``f6.reconciliation_trust_decision`` per operator-judgment call (0 for a
    fully mechanical bounded pass). A ``f6.repair_repaired`` row carries the
    verdict so the burn can pair it with the repair wall-time.
    """
    from agora.db.models import GlobalAuditEvent

    async with session_scope(session_factory) as session:
        for step_name, ordinal in flagged_steps:
            session.add(
                GlobalAuditEvent(
                    actor_type="system",
                    actor_id="f6-reconcile",
                    event_type=EVENT_RECONCILE_FLAGGED,
                    payload={
                        "activation_id": activation_id,
                        "step_name": step_name,
                        "ordinal": ordinal,
                        "at": _utcnow_iso(),
                    },
                )
            )
        if invalidated > 0:
            session.add(
                GlobalAuditEvent(
                    actor_type="system",
                    actor_id="f6-reconcile",
                    event_type=EVENT_REPAIR_INVALIDATED,
                    payload={
                        "activation_id": activation_id,
                        "room_id": room_id,
                        "invalidated": invalidated,
                        "at": _utcnow_iso(),
                    },
                )
            )
        for _ in range(max(0, trust_decisions)):
            session.add(
                GlobalAuditEvent(
                    actor_type="system",
                    actor_id="f6-reconcile",
                    event_type=EVENT_TRUST_DECISION,
                    payload={
                        "activation_id": activation_id,
                        "room_id": room_id,
                        "at": _utcnow_iso(),
                    },
                )
            )
        session.add(
            GlobalAuditEvent(
                actor_type="system",
                actor_id="f6-reconcile",
                event_type=EVENT_REPAIR_REPAIRED,
                payload={
                    "activation_id": activation_id,
                    "room_id": room_id,
                    "verdict": verdict,
                    "flagged": len(flagged_steps),
                    "invalidated": invalidated,
                    "trust_decisions": trust_decisions,
                    "at": _utcnow_iso(),
                },
            )
        )


async def _pending_workflow_activations(
    session_factory: async_sessionmaker[AsyncSession], dbos_dsn: str
) -> list[ReconcileTarget]:
    """The running activations whose ``act:<id>`` workflow is PENDING (i.e.
    interrupted / in recovery) — the only ones the recovery reconcile can act
    on. A SUCCESS/ERROR workflow is terminal (its steps already ran / raised)
    and DBOS will not replay it, so there is nothing to invalidate there."""
    conn = await asyncpg.connect(dbos_dsn)
    try:
        rows = await conn.fetch("SELECT workflow_uuid FROM dbos.workflow_status WHERE status = 'PENDING'")
        pending = {r["workflow_uuid"] for r in rows}
    finally:
        await conn.close()
    if not pending:
        return []
    from sqlalchemy import select

    out: list[ReconcileTarget] = []
    async with session_scope(session_factory) as session:
        running = (
            (
                await session.execute(
                    select(Activation).where(
                        Activation.state == ActivationState.running,
                        Activation.workflow_id.in_(pending),
                    )
                )
            )
            .scalars()
            .all()
        )
        for a in running:
            if a.workflow_id in pending:
                out.append(ReconcileTarget(activation_id=a.id, room_id=a.room_id))
    return out


@dataclass
class RecoveryReconcileReport:
    """One recovery reconciliation pass summary — assertable in tests/burn."""

    activations: int
    flagged: int
    invalidated: int
    trust: int


async def reconcile_on_recovery(
    session_factory: async_sessionmaker[AsyncSession],
    settings: AgoraSettings,
    *,
    current_signature: dict[str, tuple[str, ...]] | None = None,
    dbos_dsn: str | None = None,
    max_reexecute: int | None = None,
) -> RecoveryReconcileReport:
    """The F6-config-c recovery reconciliation pass.

    For each running activation whose workflow is PENDING, read its
    ``code_checkpoints`` rows, reconcile them against the RUNNING code's step
    signatures via the frozen rule, invalidate the flagged steps' DBOS
    checkpoints (so the recovery replay re-executes ONLY them), and emit the
    5a/5b/5c events. No-op when the feature flag is closed or there is no drift
    (byte-identical to pre-F6 behavior). Idempotent: a re-pass after repair sees
    the checkpoints matching the running code and flags nothing.

    MUST run BEFORE DBOS picks up the PENDING workflow for replay (i.e. before
    ``recover_workflows`` in the worker's startup reconcile) so the flagged
    step's checkpoint is invalidated before the replay reads it.
    """
    report = RecoveryReconcileReport(activations=0, flagged=0, invalidated=0, trust=0)
    if not settings.AGORA_FEATURE_F6_CODE_RECONCILE:
        return report
    from agora.db.session import asyncpg_system_dsn

    dsn = dbos_dsn or asyncpg_system_dsn(settings)
    sig = current_signature if current_signature is not None else current_step_signatures()
    targets = await _pending_workflow_activations(session_factory, dsn)
    for target in targets:
        from sqlalchemy import select

        async with session_scope(session_factory) as session:
            rows = (
                (
                    await session.execute(
                        select(CodeCheckpoint)
                        .where(CodeCheckpoint.activation_id == target.activation_id)
                        .order_by(CodeCheckpoint.ordinal, CodeCheckpoint.step_key)
                    )
                )
                .scalars()
                .all()
            )
        if not rows:
            continue
        decision = reconcile_code_version(sig, list(rows), max_reexecute=max_reexecute)
        if not decision.flagged:
            continue
        report.activations += 1
        report.flagged += len(decision.flagged)
        report.trust += decision.trust_decisions
        ordered = sorted(rows, key=lambda r: (r.ordinal, r.step_key))
        flagged_steps = [(ordered[i - 1].step_name, i) for i in decision.flagged]
        # Bounded repair: invalidate only the flagged steps' checkpoints. A
        # bounded pass (len(flagged) <= max_reexecute) invalidates; a FLIP pass
        # (flagged > max_reexecute) reports its trust decision but does NOT
        # invalidate — operator judgment is required, which is exactly the
        # 5c signal that keeps a FLIP from silently re-executing a majority.
        invalidated = 0
        if decision.bounded:
            step_keys = [name for name, _ in flagged_steps]
            invalidated = await invalidate_step_checkpoints(
                dsn, workflow_id=f"act:{target.activation_id}", step_keys=step_keys
            )
            report.invalidated += invalidated
        await emit_reconcile_events(
            session_factory,
            activation_id=target.activation_id,
            room_id=target.room_id,
            flagged_steps=flagged_steps,
            invalidated=invalidated,
            trust_decisions=decision.trust_decisions,
            verdict=decision.verdict,
        )
    return report


__all__ = [
    "EVENT_RECONCILE_FLAGGED",
    "EVENT_REPAIR_INVALIDATED",
    "EVENT_TRUST_DECISION",
    "EVENT_REPAIR_REPAIRED",
    "ReconcileTarget",
    "RecoveryReconcileReport",
    "current_step_signatures",
    "current_code_version",
    "step_signature_hash",
    "record_step_checkpoint",
    "checkpoint_step",
    "reconcile_code_version",
    "invalidate_step_checkpoints",
    "emit_reconcile_events",
    "reconcile_on_recovery",
]
