"""Shared scoping for the integration suite's global-scan isolation sweeps.

INCIDENT 2026-12-02 (attempt-6 r7 invalidation): the autouse ``test_isolation``
sweeps are GLOBAL by design — they neutralize a production global scan for a
disposable hermetic scratch DB. When a session fell onto the shared dev DB
(scratch disabled, or a leaked non-loopback URL), the same global sweep swept a
LIVE benchmark's runs and idled its rooms.

The ADR-SDX-025 loopback guard (``_db_target_guard.py``) now aborts the
non-loopback case. This helper is the defense-in-depth for the loopback
fallback (``AGORA_TEST_SCRATCH=0`` / scratch setup failure, where the shared
dev DB is loopback and the guard permits it): it bounds every sweep to rooms
created *after this test session started* (``rooms.created_at >= :t0``).

Effect by path:
- **hermetic scratch (normal):** the scratch DB is created fresh per session,
  so every room already has ``created_at >= _T0`` and the sweep is a no-op —
  the 3001-test full suite is unchanged.
- **shared dev-DB fallback:** rooms created *before* the session (a live dev
  run or a benchmark arm) are excluded, so the sweep can no longer touch them.
  Rooms created *during* the session (this suite's own, fresh per test) are
  still cleaned, preserving the ``considered == 0`` / ``finalized == 1``
  isolation the sweeps exist for.

``_T0`` is captured at import. pytest collects (imports) these test modules at
session start, before any fixture runs and before any room is created, so
``_T0`` is reliably earlier than every room the session owns.
"""

from __future__ import annotations

from datetime import UTC, datetime

#: Wall-clock bound: rooms created before this instant are NOT test-owned for
#: this session (they belong to a prior session or a live dev/benchmark run)
#: and must never be swept. Captured at import (= pytest collection start).
_T0_DT: datetime = datetime.now(UTC)

#: SQL fragment — the subquery selecting this session's room ids. Splice it
#: into each sweep's ``IN (...)`` / room filter and pass :func:`t0_param`.
#: ``created_at`` is timestamptz; SQLAlchemy binds the tz-aware ``:t0`` to it
#: directly (no timezone ambiguity).
TEST_ROOM_IDS_SUBQUERY = "SELECT id FROM rooms WHERE created_at >= :t0"


def t0_param() -> dict:
    """Named param dict for use with :data:`TEST_ROOM_IDS_SUBQUERY`."""
    return {"t0": _T0_DT}
