"""Declared lifecycle contract — EXP REQ 20 calibration anchor.

Single declared source of truth for the activation lifecycle state
machine and its DBOS persistence invariants, derived from the
closed 18/19 motions (declared contracts, never implementation-
derived). Arm B of the EXP REQ 20 ablation models this machine;
Arm A grades against it. If this module and ``db/models.py``
disagree, the test in ``tests/unit/test_lifecycle_contract.py``
fails — drift is a build error, not a silent divergence.

Provenance:
- Motion 18 (CLOSED, ADR-0084): three-class task-lifetime
  hierarchy; structured-primary; orphan_ratio 30-trial.
- Motion 19 (provisionally accepted C1-C5): stable op identity,
  named delivery mode, durable != exactly-once.
- Motion 20 (EXP REQ): calibration anchor = this stack's
  5-state lifecycle state machine + its DBOS persistence layer.

Note on "5-state": the adjudication predates ``rejected_epoch``.
The declared core is 5 states (queued/running/completed/failed/
cancelled); ``rejected_epoch`` is a terminal epoch-guard state
added by the epoch mechanism and is declared here separately.
"""

from __future__ import annotations

from enum import StrEnum

# --- States (mirror ActivationState in agora.db.models) ------------

QUEUED = "queued"
RUNNING = "running"
COMPLETED = "completed"
FAILED = "failed"
CANCELLED = "cancelled"
REJECTED_EPOCH = "rejected_epoch"

CORE_STATES = (QUEUED, RUNNING, COMPLETED, FAILED, CANCELLED)
TERMINAL_STATES = (COMPLETED, FAILED, CANCELLED, REJECTED_EPOCH)
ALL_STATES = CORE_STATES + (REJECTED_EPOCH,)

# --- Allowed transitions -------------------------------------------
# Derived from the runtime transition sites:
#   scheduler.py:487            create -> queued
#   worker.py:238,350           claim queued -> running; reconcile
#   workflow.py:367,387         guard: only queued/running proceed
#   workflow.py:1579-1614       running -> completed
#   worker.py:410,450           running -> cancelled (room stop)
#   epoch guard (workflow.py)   queued/running -> rejected_epoch
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    QUEUED: frozenset({RUNNING, CANCELLED, REJECTED_EPOCH}),
    RUNNING: frozenset({COMPLETED, FAILED, CANCELLED, REJECTED_EPOCH}),
    COMPLETED: frozenset(),
    FAILED: frozenset(),
    CANCELLED: frozenset(),
    REJECTED_EPOCH: frozenset(),
}

# --- Persistence invariants (DBOS layer) ---------------------------
# I1: an activation in queued/running has exactly one corresponding
#     dbos.workflow_status row for its workflow_id; a completed/
#     failed/cancelled activation's row is in a terminal status.
# I2: a wake_item in claimed has exactly one owning_activation_id
#     pointing at a queued/running activation (worker.py:428 resets
#     both atomically on release).
# I3: no activation transitions out of a terminal state (see
#     ALLOWED_TRANSITIONS); scheduler only ever selects
#     queued/running (scheduler.py:212,223,432).
# I4: an activation whose epoch is stale is rejected_epoch, never
#     silently run (epoch guard, workflow.py:387).
# I5: durable != exactly-once (motion 19): a completed activation
#     may be replayed by DBOS recovery; replay must be idempotent
#     via stable op identity, not via state re-transition.
PERSISTENCE_INVARIANTS = ("I1", "I2", "I3", "I4", "I5")


class LifecycleState(StrEnum):
    """Declared lifecycle states (contract mirror of ActivationState)."""

    queued = QUEUED
    running = RUNNING
    completed = COMPLETED
    failed = FAILED
    cancelled = CANCELLED
    rejected_epoch = REJECTED_EPOCH


def is_allowed(from_state: str, to_state: str) -> bool:
    """True iff the contract declares this transition."""
    return to_state in ALLOWED_TRANSITIONS.get(from_state, frozenset())


def is_terminal(state: str) -> bool:
    return state in TERMINAL_STATES
