"""Per-process room event broadcaster (spec §16.3, T2.3).

One database LISTEN connection per API process feeds bounded room
broadcasters. The event table remains authoritative: notifications are hints
only (step 5 — "never trust notification ordering"), and a periodic poll
recovers lost notifications / listener reconnects (step 6).

Design:
- ``listen``: a single dedicated asyncpg connection on the ``agora.room``
  channel (emitted transactionally by the mutation service, T1.4). Reconnects
  with capped backoff; a dead listener only delays delivery, never loses it,
  because the poller is authoritative.
- ``poll``: every ``poll_interval`` seconds, for each subscribed room, read
  events after the broadcaster's ``last_seq[room]`` and fan them out. This is
  the recovery path — if a notification is lost or the listener reconnects,
  the next poll catches up.
- bounded queues: each subscriber gets a bounded ``asyncio.Queue``. A queue
  that cannot accept a hint disconnects its consumer (step 8) — cursor-based
  recovery on reconnect. The queue only carries wake-up hints; readers always
  re-read the authoritative rows from the event table.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import asyncpg
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from agora.db.models import Event
from agora.settings import AgoraSettings

logger = logging.getLogger("agora.stream")

LISTEN_CHANNEL = "agora.room"


@dataclass(eq=False)
class _Sub:
    q: asyncio.Queue[str]
    drop: bool = False  # True once the queue overflowed (step 8: end the stream)


class RoomBroadcaster:
    """Bounded per-room fan-out, fed by LISTEN hints + authoritative polling."""

    def __init__(
        self,
        session_factory: Any,
        settings: AgoraSettings,
        *,
        poll_interval: float = 1.5,
        queue_max: int = 100,
    ) -> None:
        self._factory = session_factory
        self._settings = settings
        self._poll_interval = poll_interval
        self._queue_max = queue_max
        self._subs: dict[str, set[_Sub]] = defaultdict(set)
        self._last_seq: dict[str, int] = {}
        self._lock = asyncio.Lock()
        self._tasks: list[asyncio.Task[None]] = []
        self._conn: asyncpg.Connection | None = None

    # --- lifecycle ------------------------------------------------------------

    async def start(self) -> None:
        if self._tasks:
            return
        self._tasks = [
            asyncio.create_task(self._listen_loop(), name="agora-stream-listen"),
            asyncio.create_task(self._poll_loop(), name="agora-stream-poll"),
        ]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            with contextlib.suppress(BaseException):
                await t
        self._tasks = []
        if self._conn is not None:
            with contextlib.suppress(Exception):
                await self._conn.close()
            self._conn = None

    # --- subscription ----------------------------------------------------------

    async def register(self, room_id: str) -> _Sub:
        """Subscribe to a room. Returns the subscriber handle: ``.q`` is the
        bounded hint queue, ``.drop`` is set once the queue overflowed (step 8).

        Seeds the high-water mark at registration time: events inserted
        after this call are fanned out by the poller; pre-existing history
        is never scanned. (Seeding on first poll would swallow events
        inserted between register and the first poll.)"""
        async with self._lock:
            q: asyncio.Queue[str] = asyncio.Queue(maxsize=self._queue_max)
            sub = _Sub(q=q)
            self._subs[room_id].add(sub)
        if room_id not in self._last_seq:
            # Best-effort: non-UUID room ids (unit-test fakes) or a transient
            # DB error must not break subscription; the poll fallback seeds.
            with contextlib.suppress(Exception):
                async with self._factory() as session:
                    max_seq = (
                        await session.execute(
                            select(func.max(Event.room_seq)).where(Event.room_id == room_id)
                        )
                    ).scalar_one_or_none()
                self._last_seq[room_id] = int(max_seq or 0)
        return sub

    async def unregister(self, room_id: str, sub: _Sub) -> None:
        async with self._lock:
            subs = self._subs.get(room_id)
            if not subs:
                return
            for s in list(subs):
                if s is sub:
                    subs.discard(s)
            if not subs:
                self._subs.pop(room_id, None)
                # Stop tracking the broadcaster cursor for an unsubscribed room;
                # a fresh subscriber re-catch-ups from its own cursor anyway.
                self._last_seq.pop(room_id, None)

    # --- fan-out ----------------------------------------------------------------

    async def _fanout(self, room_id: str, hint: str) -> None:
        async with self._lock:
            subs = [s for s in list(self._subs.get(room_id, ()))]
        for s in subs:
            try:
                s.q.put_nowait(hint)
            except asyncio.QueueFull:
                # Step 8: the consumer cannot keep up. Mark it for disconnect
                # (the stream checks `drop`) and enqueue the sentinel if room.
                s.drop = True
                logger.info("stream: slow consumer marked for disconnect room=%s", room_id)
                with contextlib.suppress(asyncio.QueueFull):
                    s.q.put_nowait("__disconnect__")

    # --- LISTEN (hints only) ------------------------------------------------------

    async def _listen_loop(self) -> None:
        backoff = 1.0
        while True:
            try:
                conn, closed = await self._connect()
                self._conn = conn
                await conn.add_listener(LISTEN_CHANNEL, self._on_notify)
                backoff = 1.0
                # Hold until the connection terminates (asyncpg 0.32 has no
                # wait_close*; the termination listener signals the event).
                await closed.wait()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - reconnect with backoff
                logger.warning("stream: listener down (%s); retry in %.1fs", exc, backoff)
            finally:
                if self._conn is not None:
                    with contextlib.suppress(Exception):
                        await self._conn.close()
                    self._conn = None
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 15.0)

    async def _connect(self) -> tuple[asyncpg.Connection, asyncio.Event]:
        url = make_url(self._settings.AGORA_DATABASE_URL)
        conn = await asyncpg.connect(
            host=url.host,
            port=url.port or 5432,
            user=url.username,
            password=url.password,
            database=(url.database or "agora"),
            timeout=10,
        )
        closed: asyncio.Event = asyncio.Event()
        if conn.is_closed():
            closed.set()
        conn.add_termination_listener(lambda _c: closed.set())
        return conn, closed

    def _on_notify(self, _conn: Any, _pid: int, _channel: str, payload: str) -> None:
        try:
            msg = json.loads(payload)
            room_id = msg.get("room_id")
        except (ValueError, AttributeError):
            return
        if not room_id:
            return
        # Fire-and-forget fan-out; delivery errors must not kill the listener.
        asyncio.ensure_future(self._fanout(str(room_id), payload))

    # --- poll (authoritative recovery) ---------------------------------------------

    async def _poll_loop(self) -> None:
        while True:
            await asyncio.sleep(self._poll_interval)
            async with self._lock:
                rooms = list(self._subs.keys())
            for room_id in rooms:
                try:
                    await self._poll_room(room_id)
                except Exception as exc:  # noqa: BLE001 - keep polling other rooms
                    logger.warning("stream: poll error room=%s: %s", room_id, exc)

    async def _poll_room(self, room_id: str) -> None:
        # The high-water mark is seeded at register(); if a poll ever runs
        # for an untracked room, seed it now and emit nothing (history is
        # replayed from the event table by clients, in bounded pages).
        if room_id not in self._last_seq:
            async with self._factory() as session:
                max_seq = (
                    await session.execute(
                        select(func.max(Event.room_seq)).where(Event.room_id == room_id)
                    )
                ).scalar_one_or_none()
            self._last_seq[room_id] = int(max_seq or 0)
            return
        async with self._factory() as session:
            rows = (
                (
                    await session.execute(
                        select(Event)
                        .where(Event.room_id == room_id, Event.room_seq > self._last_seq[room_id])
                        .order_by(Event.room_seq)
                    )
                )
                .scalars()
                .all()
            )
        if not rows:
            return
        # One coalesced wake hint per poll; subscribers re-fetch from their
        # own cursor, so per-event hints were pure queue pressure.
        await self._fanout(room_id, json.dumps({"room_id": room_id, "room_seq": rows[-1].room_seq}))
        self._last_seq[room_id] = rows[-1].room_seq
