"""EXP REQ 08 Leg 1 — per-round cited-source telemetry extractor.

Read-only, behavior-neutral: reads a run's activations, post citations
and model-call usage back and derives the per-round series the trigger
definition needs (see ``docs/research/exp-req-08-trigger-telemetry-2026-12-23.md``).

``build_series`` / ``detect_saturation`` are pure and DB-agnostic (same
pattern as ``seat_telemetry.build_report``) so they are unit-testable
and usable post-hoc from rows fetched by any means. ``fetch_run_series``
is the live-DB path (SQLAlchemy async, ``AGORA_DATABASE_URL``).

Round = activation sequence within the run (``started_at`` order,
``created_at``/``id`` tie-break). ``activations.epoch`` is the control
epoch (pause/resume bumps), NOT a round counter.

Effective source = a distinct ``sources.id`` actually *cited* by a post
in the run (post_citations -> passages -> source_versions -> sources).
Retrieved-but-uncited passages do not count.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence

# Row shapes (tuples, DB-agnostic):
#   activations: (activation_id: str, started_at: datetime|None, created_at: datetime)
#   citations:   (activation_id: str|None, source_id: str)  -- one per citation
#   calls:       (activation_id: str, prompt_tokens: int, completion_tokens: int)


def _round_rank(activations: Sequence[tuple]) -> dict[str, int]:
    """activation_id -> 1-based round rank, chronological order."""
    ordered = sorted(
        activations,
        key=lambda r: (r[1] is None, r[1], r[2], r[0]),
    )
    return {row[0]: i + 1 for i, row in enumerate(ordered)}


def build_series(
    activations: Sequence[tuple],
    citations: Iterable[tuple],
    calls: Iterable[tuple],
) -> dict:
    """Per-round cited-source + token series for one run.

    Returns ``{"rounds": [...], "summary": {...}}``. Each round entry:
    ``round, activation_id, citations, distinct_sources, new_sources,
    new_source_rate (None when the round has no citations),
    prompt_tokens, completion_tokens, total_tokens``.
    Citations whose post has no activation_id are excluded from rounds
    and counted in ``summary["unassigned_citations"]``.
    """
    rank = _round_rank(activations)
    by_round: dict[int, list[str]] = {}
    unassigned = 0
    for activation_id, source_id in citations:
        r = rank.get(activation_id) if activation_id else None
        if r is None:
            unassigned += 1
        else:
            by_round.setdefault(r, []).append(source_id)

    tokens: dict[str, list[int]] = {}
    for activation_id, prompt, completion in calls:
        agg = tokens.setdefault(activation_id, [0, 0])
        agg[0] += int(prompt or 0)
        agg[1] += int(completion or 0)

    seen: set[str] = set()
    rounds: list[dict] = []
    for activation_id, _started, _created in sorted(activations, key=lambda r: rank[r[0]]):
        r = rank[activation_id]
        cited = by_round.get(r, [])
        distinct = set(cited)
        new = distinct - seen
        seen |= distinct
        prompt, completion = tokens.get(activation_id, [0, 0])
        rounds.append(
            {
                "round": r,
                "activation_id": activation_id,
                "citations": len(cited),
                "distinct_sources": len(distinct),
                "new_sources": len(new),
                "new_source_rate": (round(len(new) / len(distinct), 4) if distinct else None),
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": prompt + completion,
            }
        )
    return {
        "rounds": rounds,
        "summary": {
            "rounds": len(rounds),
            "citation_bearing_rounds": sum(1 for r in rounds if r["citations"] > 0),
            "distinct_sources_total": len(seen),
            "total_prompt_tokens": sum(r["prompt_tokens"] for r in rounds),
            "total_completion_tokens": sum(r["completion_tokens"] for r in rounds),
            "unassigned_citations": unassigned,
        },
    }


def detect_saturation(
    series: dict,
    theta: float = 0.3,
    window: int = 2,
    min_round: int = 8,
) -> dict:
    """Saturation test from ``build_series`` output.

    Fires when ``new_source_rate < theta`` for ``window`` consecutive
    citation-bearing rounds, evaluated only at/after ``min_round``.
    Returns ``{"saturated": bool, "first_saturated_round": int|None}``.
    Parameters are candidates only — freezing needs arm telemetry
    (trigger doc §3); do not adopt these values.
    """
    streak = 0
    for r in series["rounds"]:
        if r["new_source_rate"] is None or r["round"] < min_round:
            continue  # discourse round, or pre-floor: neither extends nor breaks
        if r["new_source_rate"] < theta:
            streak += 1
            if streak >= window:
                return {"saturated": True, "first_saturated_round": r["round"]}
        else:
            streak = 0
    return {"saturated": False, "first_saturated_round": None}


async def fetch_run_series(run_id: str) -> dict:
    """Live-DB fetch + ``build_series`` for one run (AGORA_DATABASE_URL)."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.connect() as conn:
            activations = [
                tuple(r)
                for r in (
                    await conn.execute(
                        text("select id, started_at, created_at from activations where run_id = :run_id"),
                        {"run_id": run_id},
                    )
                ).fetchall()
            ]
            citations = [
                tuple(r)
                for r in (
                    await conn.execute(
                        text(
                            "select p.activation_id, s.id from post_citations pc "
                            "join posts p on p.id = pc.post_id "
                            "join passages pa on pa.id = pc.passage_id "
                            "join source_versions sv on sv.id = pa.source_version_id "
                            "join sources s on s.id = sv.source_id "
                            "where p.run_id = :run_id"
                        ),
                        {"run_id": run_id},
                    )
                ).fetchall()
            ]
            calls = [
                tuple(r)
                for r in (
                    await conn.execute(
                        text(
                            "select cb.activation_id, "
                            "coalesce(sum((mc.usage->>'prompt_tokens')::int), 0), "
                            "coalesce(sum((mc.usage->>'completion_tokens')::int), 0) "
                            "from model_calls mc "
                            "join context_bundles cb on cb.id = mc.context_bundle_id "
                            "where cb.activation_id in "
                            "(select id from activations where run_id = :run_id) "
                            "group by cb.activation_id"
                        ),
                        {"run_id": run_id},
                    )
                ).fetchall()
            ]
    finally:
        await eng.dispose()
    return build_series(activations, citations, calls)


if __name__ == "__main__":  # pragma: no cover - manual live probe
    import asyncio
    import json
    import sys

    run_id = sys.argv[1] if len(sys.argv) > 1 else "01a20b9f-2f5a-747f-8015-fabe9f73efe7"
    print(json.dumps(asyncio.run(fetch_run_series(run_id)), indent=2, default=str))
