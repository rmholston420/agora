"""T8.3 live-debate defect: a polling slot-acquirer must not hold the
gate's asyncio lock while waiting — ``release()`` needs it.

The live debate run (01a20a09) produced ``GateTimeoutError: no slot
freed within 3600.0s`` with ``AGORA_GLOBAL_INFERENCE_SLOTS=1``. Root
cause: ``InferenceGate.acquire`` held ``self._lock`` for the whole
polling loop. With two concurrent dispatches the sequence was:

1. activation A acquires slot 0, dispatches (a normal ~1-2 min 27B call)
2. activation B starts polling — and holds ``self._lock`` for its whole
   polling lifetime
3. A's ``finally: release()`` blocks on ``self._lock`` — the advisory
   unlock never executes while B polls
4. B's in-process ``_held`` check ALSO skips slot 0 (A's release cannot
   clear it), so B polls to the 3600 s bound -> "workflow dead"
5. B's timeout frees the lock; A's release then lands (the slot became
   free exactly one timeout-cycle later)

So the gate self-deadlocked on every 2+ concurrent dispatch under
single-slot capacity — i.e. every live debate, independent of model
speed (a 180 s model timeout can never explain a 3600 s hold).

Pure unit test: a fake dedicated connection (the existing T8.2 test
injects ``gate._conn`` the same way) whose try-lock succeeds for the
first holder and the polling acquirer must be unblocked by a 100 ms
release — with a 5 s bound, the buggy lock scope times out.
"""

from __future__ import annotations

import asyncio

import pytest

from agora.runtime.gate import GateTimeoutError, InferenceGate
from agora.settings import AgoraSettings


def _settings(**kw: object) -> AgoraSettings:
    return AgoraSettings(_env_file=None, **kw)  # type: ignore[call-arg]


class _FakeConn:
    """One logical advisory slot: try-lock succeeds iff unheld."""

    def __init__(self) -> None:
        self.held_by: asyncio.Task[None] | None = None
        self._closed = False

    def is_closed(self) -> bool:
        return self._closed

    async def fetchval(self, sql: str, key: int) -> bool:
        if sql.startswith("SELECT pg_try_advisory_lock"):
            if self.held_by is None or (self.held_by is not None and self.held_by.done()):
                self.held_by = asyncio.current_task()
                return True
            return False
        if sql.startswith("SELECT pg_advisory_unlock"):
            self.held_by = None
            return True
        raise AssertionError(f"unexpected sql: {sql}")

    async def close(self) -> None:
        self._closed = True


async def test_release_unblocks_polling_acquirer() -> None:
    s = _settings(AGORA_GATE_ACQUIRE_TIMEOUT_S=5.0, AGORA_GLOBAL_INFERENCE_SLOTS=1)
    gate = InferenceGate(s)
    conn = _FakeConn()
    gate._conn = conn  # type: ignore[assignment]

    slot_a = await gate.acquire(timeout_s=5.0)  # holder A

    async def holder_a() -> None:
        await asyncio.sleep(0.1)
        await gate.release(slot_a)

    async def poller_b() -> int:
        # B starts polling 30 ms in, while A still holds the slot.
        await asyncio.sleep(0.03)
        return await gate.acquire(timeout_s=5.0)

    ta = asyncio.create_task(holder_a())
    tb = asyncio.create_task(poller_b())
    slot_b = 0
    try:
        slot_b = await asyncio.wait_for(asyncio.shield(tb), timeout=3.0)
    except TimeoutError:
        # The buggy behavior: B polls to its bound while A's release
        # is stuck behind B's own lock hold.
        ta.cancel()
        tb.cancel()
        pytest.fail(
            "polling acquirer was not unblocked by a prompt release — "
            "acquire() holds the gate lock for its whole polling loop"
        )
    await ta
    assert slot_b == slot_a  # the one slot
    # The poller (tb) is the current holder in both the fake conn and the
    # gate's in-process set — A's release unblocked it promptly.
    assert conn.held_by is tb
    assert gate.held_slots() == [slot_b]
    await gate.release(slot_b)
    assert conn.held_by is None
    assert gate.held_slots() == []


async def test_two_successive_releases_do_not_deadlock() -> None:
    # Regression shape for the 80-activation debate: rapid
    # acquire/release cycling by two tasks must never wedge the gate.
    s = _settings(AGORA_GATE_ACQUIRE_TIMEOUT_S=2.0, AGORA_GLOBAL_INFERENCE_SLOTS=1)
    gate = InferenceGate(s)
    gate._conn = _FakeConn()  # type: ignore[assignment]

    done = 0

    async def worker() -> None:
        nonlocal done
        for _ in range(5):
            slot = await gate.acquire(timeout_s=2.0)
            await asyncio.sleep(0.01)
            await gate.release(slot)
            done += 1

    await asyncio.wait_for(asyncio.gather(worker(), worker()), timeout=5.0)
    assert done == 10
    assert gate.held_slots() == []
    # Guard against the timeout path having been exercised at all.
    try:
        slot = await gate.acquire(timeout_s=1.0)
    except GateTimeoutError as exc:
        pytest.fail(f"gate wedged after cycling: {exc}")
    await gate.release(slot)
