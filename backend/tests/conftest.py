"""Offline guard pytest wiring (spec §21.1, T0.6).

Ordinary tests (unit/integration/api) run with network DENIED: any TCP
connection to a destination other than the designated database is blocked,
even when environment variables point at real services (e.g. :8090).
Explicit live invocations (`-m live_model` / `-m live_net`) are excluded from
ordinary runs by addopts AND gated here: they skip unless the operator has
authorized via AGORA_LIVE=1 + AGORA_LIVE_AUTH (see agora.live_preflight).
Policy lives in `agora.offline_guard` so it is importable without pytest.
"""

from __future__ import annotations

import asyncio
import os
import socket

import pytest

from agora.live_preflight import LiveNotAuthorized, require_live
from agora.offline_guard import guarding_socket_create_connection


@pytest.fixture(autouse=True)
def offline_guard(request, monkeypatch):
    markers = {m.name for m in request.node.iter_markers()}
    if markers & {"live_model", "live_net"}:
        # Explicit live invocation path: proceed only with operator authorization.
        try:
            require_live("model" if "live_model" in markers else "net")
        except LiveNotAuthorized as e:
            pytest.skip(f"live invocation not authorized: {e}")
        yield
        return

    monkeypatch.setattr(
        socket,
        "create_connection",
        guarding_socket_create_connection(socket.create_connection),
        raising=False,
    )
    yield


# ---------------------------------------------------------------------------
# Session-scoped test-room cleanup (shared dev DB hygiene).
#
# The integration suite shares the LIVE dev DB; a full run historically
# left ~600 fixture rooms visible in the GUI (the list UI hides archived
# rooms, so they had to be hand-archived afterwards). This hook snapshots
# the visible room IDs at session start and, at session end, archives
# exactly the rooms the run created — ID-based, so a room the operator
# creates mid-run is never touched. Uses the session's AGORA_DATABASE_URL
# in-process (no psql transport). Non-fatal: any failure just prints a
# warning. Disable with AGORA_TEST_CLEANUP=0.
# ---------------------------------------------------------------------------
_pre_run_room_ids: set[str] | None = None


def _cleanup_url() -> str | None:
    if os.environ.get("AGORA_TEST_CLEANUP", "1") == "0":
        return None
    return os.environ.get("AGORA_DATABASE_URL")


def pytest_sessionstart(session: pytest.Session) -> None:
    global _pre_run_room_ids
    url = _cleanup_url()
    if not url:
        return

    async def _snapshot() -> set[str]:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(url)
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(text("SELECT id::text FROM agora.rooms WHERE archived_at IS NULL"))
                ).fetchall()
        finally:
            await engine.dispose()
        return {row[0] for row in rows}

    try:
        ids = asyncio.run(_snapshot())
        _pre_run_room_ids = ids
        print(f"\n[test cleanup] pre-run visible rooms snapshotted: {len(ids)}")
    except Exception as exc:  # pragma: no cover - best-effort hook
        _pre_run_room_ids = None
        print(f"\n[test cleanup] snapshot failed (cleanup disabled): {exc}")


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    pre_run = _pre_run_room_ids
    if not isinstance(pre_run, set):
        return
    url = _cleanup_url()
    if not url:
        return

    async def _archive() -> tuple[int, int]:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(url)
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(text("SELECT id::text FROM agora.rooms WHERE archived_at IS NULL"))
                ).fetchall()
                visible = {row[0] for row in rows}
                created = visible - pre_run
                if created:
                    placeholders = ",".join(f":id{i}" for i in range(len(created)))
                    params = {f"id{i}": room_id for i, room_id in enumerate(created)}
                    await conn.execute(
                        text(
                            "UPDATE agora.rooms SET archived_at = now(), "
                            "renewal_hold_reason = 'archived' "
                            f"WHERE id::text IN ({placeholders})"
                        ),
                        params,
                    )
                    await conn.commit()
                remaining = (
                    await conn.execute(text("SELECT count(*) FROM agora.rooms WHERE archived_at IS NULL"))
                ).scalar_one()
            return len(created), remaining
        finally:
            await engine.dispose()

    try:
        archived, remaining = asyncio.run(_archive())
        if archived:
            print(f"\n[test cleanup] archived {archived} test room(s); visible: {remaining}")
        else:
            print(f"\n[test cleanup] no test rooms to archive; visible: {remaining}")
    except Exception as exc:  # pragma: no cover - best-effort hook
        print(f"\n[test cleanup] archive failed (continuing): {exc}")
