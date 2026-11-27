"""T3.8 — deterministic crash fault points for the real-SIGKILL harness.

Spec §21.4: ``kill-worker-test.sh`` uses **SIGKILL against real fake-mode
worker processes and SQL/API assertions, not mocked exceptions alone**.

A fault point is a precise in-flight moment inside a durable step. When a
run is *armed* for a given point (env ``AGORA_FAULT_POINT == <point>``),
reaching it:

  1. signals the parent test (writes the path named by
     ``AGORA_FAULT_SIGNAL``), and
  2. blocks (in a worker thread) until the parent ``SIGKILL``s the process.

The partial state committed by the step up to that point is already durable
(each step commits its own rows before the hook fires), so the ``SIGKILL``
cannot roll it back — a fresh recovery worker reconciles from that exact
committed state. The hook is a **no-op** unless armed, so it never affects
normal runs or the ordinary test suite.

Armed points (mapped to spec §21.4 fault points / §21.3 recovery tests):

  ``model_request``     after the inference attempt row is recorded, before
                        the parsed decision is persisted (crash during
                        inference → T-REC-1).
  ``domain_committed``  after the action batch is committed, before the
                        DBOS step checkpoint (crash after domain commit /
                        before checkpoint → T-REC-2).
  ``enqueued``          after the outbox row is enqueued, before it is
                        acknowledged (crash after enqueue / before
                        acknowledge → T-REC-3).
  ``control``           after a control command's durable effect has
                        committed, before the HTTP response is returned
                        (crash during a control command → control recovery;
                        the effect is idempotent and the persistent hold is
                        never cleared on restart).
  ``global_kill``       after the global kill's durable effect (scheduling
                        hold + kill generation + every running/stepping room
                        paused with its epoch bump, one transaction) has
                        committed, before the HTTP response is returned
                        (crash during a global kill → T-KILL-1: the hold
                        persists; a re-send of the same idempotency key
                        replays the original response without re-bumping the
                        generation).

Scoping: the fault env is process-global, and the shared dev database
accumulates leftover work across runs — an unscoped fault could fire for a
*different* activation's workflow before the one under test. So each fault
can be scoped to a specific entity (the harness scopes every fault to the
activation it seeded):

  ``AGORA_FAULT_DECISION=<n>``    restricts a point to one decision number.
  ``AGORA_FAULT_ACTIVATION=<id>`` restricts a point to one activation id
                                  (extracted from the logical key ``
                                  act:<activation>:d<n>[:r<m>]`` for the
                                  model hook; the controller / dispatcher
                                  carry their activation id directly).

A hook fires only when the point matches AND every set scope matches the
value it carries. A scope the hook cannot supply (``None``) does not match,
so a scoped fault never fires for the wrong entity. Points that carry no
such value (e.g. ``control``) ignore the scope they do not receive.
"""

from __future__ import annotations

import asyncio
import os
import time

#: Name of the env var that arms a specific fault point for a run.
FAULT_POINT_ENV = "AGORA_FAULT_POINT"
#: Name of the env var naming the file the worker writes to signal "at point".
SIGNAL_FILE_ENV = "AGORA_FAULT_SIGNAL"
#: Name of the env var scoping a fault point to one decision number.
FAULT_DECISION_ENV = "AGORA_FAULT_DECISION"
#: Name of the env var scoping a fault point to one activation id.
FAULT_ACTIVATION_ENV = "AGORA_FAULT_ACTIVATION"
#: Name of the env var scoping a fault point to one room id (control hooks).
FAULT_ROOM_ENV = "AGORA_FAULT_ROOM"

#: Long block so the parent has time to SIGKILL; SIGKILL is unconditional so
#: the sleep is never actually waited out.
_BLOCK_S = 3600


def _armed_decision() -> int | None:
    raw = os.environ.get(FAULT_DECISION_ENV, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _armed_activation() -> str | None:
    return os.environ.get(FAULT_ACTIVATION_ENV, "").strip() or None


def decision_number_for_logical_key(logical_key: str) -> int | None:
    """Decision number encoded in a stable logical key, or None.

    Key format (llm.attempts.logical_key_for): ``act:<activation>:d<n>`` or
    ``act:<activation>:d<n>:r<m>``.
    """
    try:
        parts = logical_key.removeprefix("act:").split(":")
        return int(parts[1].removeprefix("d"))
    except (IndexError, ValueError):
        return None


def activation_id_for_logical_key(logical_key: str) -> str | None:
    """Activation id encoded in a stable logical key, or None."""
    try:
        return logical_key.removeprefix("act:").split(":")[0]
    except (IndexError, ValueError):
        return None


def _armed_room() -> str | None:
    return os.environ.get(FAULT_ROOM_ENV, "").strip() or None


def is_armed(
    point: str,
    *,
    decision_number: int | None = None,
    activation_id: str | None = None,
    room_id: str | None = None,
) -> bool:
    """True when this run is armed to crash at ``point`` and every set scope
    is verifiable by the hook and equal. A scope the hook cannot supply
    (carries ``None``) fails the match, so a scoped fault never fires for the
    wrong entity; a scope the run did not set imposes no constraint."""
    if os.environ.get(FAULT_POINT_ENV) != point:
        return False
    return (
        _scope_ok(_armed_decision(), decision_number)
        and _scope_ok(_armed_activation(), activation_id)
        and _scope_ok(_armed_room(), room_id)
    )


def _scope_ok(scoped: str | int | None, carried: str | int | None) -> bool:
    """A set scope must be carried and equal; an unset scope is no constraint."""
    if scoped is None:
        return True
    return carried is not None and carried == scoped


def _block_forever() -> None:
    # Sleep in a tight, interruptible-by-SIGKILL loop. SIGKILL cannot be
    # caught, so the process dies the instant the parent sends it.
    deadline = time.monotonic() + _BLOCK_S
    while time.monotonic() < deadline:
        time.sleep(0.2)


async def arm_if_armed(
    point: str,
    *,
    decision_number: int | None = None,
    activation_id: str | None = None,
    room_id: str | None = None,
) -> None:
    """Signal + block when this run is armed for ``point``; else no-op.

    Call this *after* the step's own rows have committed so the partial state
    is durable and survives the SIGKILL. Never raises when unarmed.
    """
    if not is_armed(point, decision_number=decision_number, activation_id=activation_id, room_id=room_id):
        return
    signal = os.environ.get(SIGNAL_FILE_ENV)
    if signal:
        # Write the signal last so the parent only proceeds to kill once the
        # worker is definitely blocked at the point.
        with open(signal, "w", encoding="utf-8") as fh:
            fh.write(f"{point}\n")
    await asyncio.to_thread(_block_forever)


def fault_env_for(
    point: str,
    signal_path: str,
    *,
    decision: int | None = None,
    activation: str | None = None,
    room: str | None = None,
) -> dict[str, str]:
    """Build the env additions that arm a subprocess for ``point``."""
    env = {FAULT_POINT_ENV: point, SIGNAL_FILE_ENV: signal_path}
    if decision is not None:
        env[FAULT_DECISION_ENV] = str(decision)
    if activation is not None:
        env[FAULT_ACTIVATION_ENV] = activation
    if room is not None:
        env[FAULT_ROOM_ENV] = room
    return env
