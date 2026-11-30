#!/usr/bin/env python3
"""SDX T-SDX-45: rebuild all dynamics projections from the event log.

Spec §10.3: "No backfill is needed for social history: projections are
rebuilt from the event log by `scripts/sdx_rebuild_projections.py`, which is
idempotent."

The projection (`sdx_interaction_edges`) and the metric snapshots
(`sdx_dynamics_metrics`) are PURE functions of committed durable state
(posts / reactions / outbox mention stream / stances) plus the formula
version — so a full rebuild re-derives every edge and every metric row from
the same committed state the incremental `dynamics_recompute` worker pass
maintains (spec §9.1: "Rerunning them yields identical rows (same
`inputs_digest`)").

The script drives the SAME `DynamicsRecompute.run_pass` the worker tick-loop
uses (the recompute pass is the single implementation of the projection —
rebuild and incremental share it, so they cannot drift):

  * no args            — rebuild every eligible forum room (the full set);
  * --room <id>        — rebuild ONE room (the room_ids filter run_pass
                         exposes for the T-SDX-45 rebuild path);
  * --list             — print the eligible rooms and exit (no writes).

Idempotency (T-SDX-42 / T-SDX-45): the edge upserts are
`ON CONFLICT ... DO UPDATE` to the SAME derived weight, and the metric
snapshot unique constraint `(room, scope, metric_key, inputs_digest,
formula_version)` suppresses duplicate rows — so a second run on unchanged
state writes ZERO new rows (verified by the summary below).

Run with the dev stack up (the dev DB on 127.0.0.1:5435, env from
.env.local — the same load path as scripts/seed-dev.py):

    uv run python ../scripts/sdx_rebuild_projections.py
    uv run python ../scripts/sdx_rebuild_projections.py --room <room_id>
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend" / "src"))

# .env.local carries AGORA_DATABASE_URL + AGORA_OPERATOR_TOKEN (dev-up.sh
# writes it) — setdefault so an explicit environment always wins.
ENV_LOCAL = REPO / ".env.local"
if ENV_LOCAL.exists():
    for line in ENV_LOCAL.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip())

from sqlalchemy import func, select, text  # noqa: E402

from agora.db.models import Room, SdxDynamicsMetric, SdxInteractionEdge  # noqa: E402
from agora.db.session import make_engine, make_session_factory  # noqa: E402
from agora.services.dynamics_recompute import FORMULA_VERSION, DynamicsRecompute  # noqa: E402
from agora.settings import load_settings  # noqa: E402

#: Forum/hybrid rooms not archived and not on renewal hold (the same
#: candidate filter run_pass applies — spec §7.2 cadence scope).
_CANDIDATE_ROOMS_SQL = text(
    """
    SELECT id FROM rooms
    WHERE mode IN ('open_forum', 'hybrid')
      AND archived_at IS NULL
      AND renewal_hold_reason IS NULL
    ORDER BY id
    """
)


async def _eligible_rooms(session_factory, room_id: str | None) -> list[str]:
    if room_id is not None:
        return [room_id]
    async with session_factory() as s:
        rows = (await s.execute(_CANDIDATE_ROOMS_SQL)).scalars()
        return [str(r) for r in rows]


async def _counts(session_factory, room_ids: list[str]) -> dict[str, int]:
    """Edge + metric row counts for the target rooms (before/after diff)."""
    async with session_factory() as s:
        n_edges = (
            await s.execute(
                select(func.count())
                .select_from(SdxInteractionEdge)
                .where(SdxInteractionEdge.room_id.in_(room_ids))
            )
        ).scalar_one()
        n_metrics = (
            await s.execute(
                select(func.count(SdxDynamicsMetric.id)).where(SdxDynamicsMetric.room_id.in_(room_ids))
            )
        ).scalar_one()
    return {"edges": int(n_edges), "metrics": int(n_metrics)}


async def _mode_of(session_factory, room_id: str) -> str:
    async with session_factory() as s:
        return str(
            ((await s.execute(select(Room.mode).where(Room.id == room_id))).scalar_one_or_none()) or "?"
        )


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--room", help="rebuild a single room (default: all eligible rooms)")
    parser.add_argument("--list", action="store_true", help="print eligible rooms and exit")
    args = parser.parse_args(argv)

    settings = load_settings()
    if not settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
        print("AGORA_FEATURE_SOCIAL_DYNAMICS is off — no SDX projections exist to rebuild (§10.3).")
        return 0
    engine = make_engine(settings, pool="null")
    session_factory = make_session_factory(engine)
    recompute = DynamicsRecompute(settings, session_factory)

    try:
        rooms = await _eligible_rooms(session_factory, args.room)
        if args.list:
            for r in rooms:
                print(f"{r}  ({await _mode_of(session_factory, r)})")
            print(f"{len(rooms)} eligible room(s)")
            return 0
        if not rooms:
            print("No eligible rooms — nothing to rebuild.")
            return 0

        print(f"Rebuilding projections for {len(rooms)} room(s) (formula {FORMULA_VERSION}):")
        before = await _counts(session_factory, rooms)
        for i, room_id in enumerate(rooms, 1):
            report = await recompute.run_pass(room_ids={room_id})
            if report.disabled:
                print("  flag off mid-run — aborting (no writes)")
                return 0
            if report.held:
                print("  global hold (thermal/scheduling) — nothing resumed (T-SDX-41)")
                return 0
            print(
                f"  [{i}/{len(rooms)}] {room_id}: "
                f"edges={report.edges_upserted} new_metrics={report.metrics_written} "
                f"snapshot_events={report.snapshot_events}"
            )
        after = await _counts(session_factory, rooms)
    finally:
        await engine.dispose()

    print(
        "Projection rows: edges "
        f"{before['edges']}→{after['edges']} "
        f"(+{after['edges'] - before['edges']}), metrics "
        f"{before['metrics']}→{after['metrics']} "
        f"(+{after['metrics'] - before['metrics']})."
    )
    print(
        "Idempotent: a second run on unchanged state writes 0 new rows "
        "(unique (scope, metric_key, inputs_digest, formula_version) + edge upsert)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main(sys.argv[1:])))
