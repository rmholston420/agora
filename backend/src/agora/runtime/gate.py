"""T3.6 — cross-process inference gate (spec §11.3).

Agora inference capacity is a *physical* resource: at most
``AGORA_GLOBAL_INFERENCE_SLOTS`` (default 1) physical model requests run at
once, **across all worker processes**. A process-local counter or semaphore
is insufficient (spec §11.2), so the gate is PostgreSQL-backed:

* The worker opens ONE dedicated asyncpg connection that is never returned
  to any pool ("Do not return that connection to a pool while it holds the
  lock").
* Each capacity slot is one advisory lock key (``base + i``). Acquiring a
  slot is ``pg_try_advisory_lock`` on the first free key; releasing is
  ``pg_advisory_unlock``. Advisory locks are scoped to the Postgres
  instance, so two workers (two dedicated connections) genuinely cannot both
  hold the single slot (T-SLOT-1).
* Loss of coordination (the dedicated connection drops) is detected on the
  next acquire: the connection is re-opened and the lock re-acquired. A
  request whose lock was silently lost is treated as interrupted at the
  worker level (§9.5 reconciliation), never assumed to have completed.

The gate controls Agora's own clients only — it does not police
Hermes/OpenHands or other external clients sharing the endpoint (operator
preflight remains necessary for live tests, spec §11.3).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg

from agora.db.session import asyncpg_dsn
from agora.settings import AgoraSettings


class GateTimeoutError(RuntimeError):
    """The inference gate could not be acquired within the bound."""


#: Default slot acquisition bound (fallback only). The operative default is
#: ``settings.AGORA_GATE_ACQUIRE_TIMEOUT_S`` — see :meth:`InferenceGate.acquire`
#: — which reads it when no explicit ``timeout_s`` is passed. Kept as a
#: module constant so tests that build a gate without a full settings object
#: still have a sensible bound, and so the §11.3 bound stays importable.
DEFAULT_ACQUIRE_TIMEOUT_S = 600.0


class InferenceGate:
    """§11.3: PostgreSQL advisory-lock gate over Agora inference capacity."""

    def __init__(self, settings: AgoraSettings, *, base_key: int = 0xA6A6, slots: int | None = None) -> None:
        self._settings = settings
        self._base_key = base_key
        # `slots` overrides the settings-derived count (distinct capacities
        # reuse this class: inference reads AGORA_GLOBAL_INFERENCE_SLOTS,
        # the tool gate reads AGORA_GLOBAL_TOOL_SLOTS).
        default = settings.AGORA_GLOBAL_INFERENCE_SLOTS if slots is None else slots
        self._slots = max(1, int(default))
        self._conn: asyncpg.Connection | None = None
        # Slots this gate currently holds on its dedicated connection
        # (one InferenceGate == one dedicated connection == one process's
        # capacity, so in-memory tracking is accurate for this gate).
        self._held: set[int] = set()
        # T8.2 live-run defect fix: the slot-acquire bound is operator-configurable
        # (settings.AGORA_GATE_ACQUIRE_TIMEOUT_S) so single-slot endpoints with
        # slow concurrent generations can wait long enough instead of dying at
        # the old hardcoded 600 s. The module constant stays as the fallback
        # for gate objects built from a settings-like without the field.
        self._default_timeout_s = float(
            getattr(settings, "AGORA_GATE_ACQUIRE_TIMEOUT_S", DEFAULT_ACQUIRE_TIMEOUT_S)
        )
        # A tiny lock serializes acquire/release around the shared dedicated
        # connection (asyncpg connections are not safe for concurrent command
        # execution on one connection).
        self._lock = asyncio.Lock()

    def _key_for(self, slot_index: int) -> int:
        return self._base_key + slot_index

    async def _ensure_conn(self) -> asyncpg.Connection:
        """Return the dedicated connection, re-opening it if it dropped
        (coordination-loss recovery, §11.3). A dropped connection releases
        all its advisory locks, so the in-memory hold set is cleared."""
        conn = self._conn
        if conn is None or conn.is_closed():
            if conn is not None:
                self._held.clear()
            conn = await asyncpg.connect(asyncpg_dsn(self._settings))
            self._conn = conn
        return conn

    async def acquire(self, *, timeout_s: float | None = None) -> int:
        """Acquire one capacity slot. Returns the slot index (advisory key).

        Polls the free slot keys until one is held or the bound is reached
        (Postgres has no "lock any of N keys" primitive). Raises
        :class:`GateTimeoutError` if no slot frees within the bound. When
        ``timeout_s`` is omitted, the operator-configured
        ``AGORA_GATE_ACQUIRE_TIMEOUT_S`` default (instance field) applies.

        T8.3 live-debate defect fix: the polling WAIT (deadline check +
        sleep) happens OUTSIDE ``self._lock``. The original loop held the
        lock for the entire polling lifetime, so a concurrent
        ``release()`` — which also needs the lock — could never run while
        another coroutine on this gate was polling. With
        ``AGORA_GLOBAL_INFERENCE_SLOTS=1`` and two concurrent dispatches
        (every live debate), the waiting acquirer therefore starved the
        gate for a full acquire bound (3600 s) and died with
        ``GateTimeoutError`` even though the holder had released in
        minutes; the live debate 01a20a09 showed exactly this (slot held
        20:11:43→21:11:43 while the 180 s model timeout can never explain
        a 3600 s hold). The lock still serializes the try-lock +
        ``_held.add`` pair (in-process double-count guard) and the
        connection (re)open.
        """
        bound = self._default_timeout_s if timeout_s is None else timeout_s
        deadline = time.monotonic() + max(0.0, bound)
        while True:
            async with self._lock:
                conn = await self._ensure_conn()
                for i in range(self._slots):
                    if i in self._held:
                        continue
                    key = self._key_for(i)
                    got = await conn.fetchval("SELECT pg_try_advisory_lock($1::bigint)", key)
                    if got:
                        self._held.add(i)
                        return i
            if time.monotonic() >= deadline:
                raise GateTimeoutError(
                    f"inference gate: no slot freed within {bound:.1f}s "
                    f"({self._slots} slot(s), base_key={self._base_key:#x})"
                )
            await asyncio.sleep(0.05)

    async def release(self, slot_index: int) -> None:
        """Release one capacity slot (unlock its advisory key)."""
        conn = self._conn
        async with self._lock:
            if conn is not None and not conn.is_closed():
                await conn.fetchval("SELECT pg_advisory_unlock($1::bigint)", self._key_for(slot_index))
            self._held.discard(slot_index)

    @asynccontextmanager
    async def slot(self, *, timeout_s: float | None = None) -> AsyncIterator[int]:
        """Context manager holding one inference slot for its body.

        ``timeout_s=None`` (default) uses the operator-configured
        ``AGORA_GATE_ACQUIRE_TIMEOUT_S`` default."""
        index = await self.acquire(timeout_s=timeout_s)
        try:
            yield index
        finally:
            await self.release(index)

    def held_slots(self) -> list[int]:
        """Which slots this gate currently holds (diagnostics/tests)."""
        return sorted(self._held)

    async def close(self) -> None:
        """Release the dedicated connection (drops any held locks)."""
        conn = self._conn
        if conn is not None and not conn.is_closed():
            await conn.close()
        self._conn = None


__all__ = ["InferenceGate", "GateTimeoutError", "DEFAULT_ACQUIRE_TIMEOUT_S"]
