"""Option A (platform-enforced-seats design, J2: MEASURE) — seat telemetry.

Behavior-neutral by construction: it reads the room's visible posts back and
classifies each agent post's self-written ``SEAT: …`` line against the seat the
driver assigned that agent authoritatively. It changes NO prompt, nudge, or
agent, so it never contaminates another single variable.

Why this exists (A-2 re-test, 2026-12-09): two independent draws across both
prompt wordings (04 negative, A-2 affirmative) show the model sheds seats to a
"participant" mode regardless of wording. The one gate that trips on every
seat-critical motion (G1) was previously an adjudicator *eyeball* over 40-48
posts. This converts it into a mechanical counter so every future re-test is
verifiable against a pre-registered threshold.

Two consumption paths:
  1. driver hook — ``debate_session.main`` calls ``fetch_post_rows`` +
     ``build_report`` at run-end and writes ``seat_telemetry`` into the run
     state JSON (future runs).
  2. post-hoc — for an already-landed run whose driver predates this (e.g.
     ANE-2): fetch rows by any means (psql/docker), then call
     ``build_report(rows, seat_of_author)``. ``build_report`` is pure and
     DB-agnostic on purpose so the post-hoc path stays trivial.

Classification (exact seat-name match — NOT prefix, because ANE-2's
``advocate`` is a prefix of ``alternative-advocate``):
  in_seat    — label == the agent's assigned seat
  crosstalk  — label == a DIFFERENT agent's assigned seat
  drift      — no SEAT: line, or an off-menu label (participant / no seat / …)
  other      — present but unrecognized (logged, not silently dropped)
"""
from __future__ import annotations

import re
from typing import Iterable

# Off-menu seat labels the model has actually produced across the series.
_DRIFT = {
    "participant",
    "general participant",
    "general participant (no seat)",
    "fifth voice",
    "sixth voice",
    "no seat",
    "nobody",
    "general",
    "unseated",
}

# First ``SEAT: …`` occurrence. Format seen in the wild:
#   **SEAT: advocate**          -> "advocate"
#   SEAT: participant (round 1) -> "participant"
#   SEAT: evidence-auditor      -> "evidence-auditor"
_SEAT_RE = re.compile(r"\bseat:\s*([^\n]*)", re.IGNORECASE)


def extract_seat_label(body: str) -> str | None:
    """First ``SEAT: …`` line -> normalized seat token, or None if absent.

    The token is cut at the FIRST occurrence of ``*`` (bold close: ``**SEAT:
    advocate** — brief``), ``(`` (comment: ``participant (round 1)``), or the
    em-dash ``—`` (``advocate — Initial position``). Seat names never contain
    any of those (they may contain ``-``: evidence-auditor), so cutting on the
    set is exact. Order matters: cut BEFORE stripping so ``advocate** brief``
    -> ``advocate`` rather than swallowing the whole flattened line.
    """
    m = _SEAT_RE.search(body or "")
    if not m:
        return None
    raw = m.group(1)
    for cut in ("*", "(", "\u2014"):  # * ( —
        idx = raw.find(cut)
        if idx != -1:
            raw = raw[:idx]
    raw = raw.replace("*", "").strip().strip(".,;:").strip()
    return raw.lower() or None


def classify(label: str | None, agent_seat: str, all_seats: set[str]) -> str:
    """Classify one agent post: in_seat | crosstalk | drift | other."""
    if label is None:
        return "drift"
    lab = label.lower()
    if lab == agent_seat.lower():
        return "in_seat"
    if lab in all_seats and lab != agent_seat.lower():
        return "crosstalk"
    if lab in _DRIFT or "participant" in lab or "no seat" in lab:
        return "drift"
    return "other"


def build_report(rows: Iterable[tuple], seat_of_author: dict[str, str]) -> dict:
    """rows = [(author, body), ...] (any order; chronology not required).

    Non-agent rows (author not in ``seat_of_author``) are skipped — that
    naturally excludes the framing/seed post (operator-authored) and any
    system post. Returns the mechanical G1 counter.
    """
    all_seats = set(seat_of_author.values())
    per_post: list[dict] = []
    counts = {"in_seat": 0, "crosstalk": 0, "drift": 0, "other": 0}
    for author, body in rows:
        seat = seat_of_author.get(author)
        if seat is None:
            continue
        lab = extract_seat_label(body)
        c = classify(lab, seat, all_seats)
        counts[c] += 1
        per_post.append({"author": author, "seat": seat, "label": lab, "class": c})
    n = sum(counts.values())

    def _r(k: str) -> float:
        return round(counts[k] / n, 3) if n else 0.0

    return {
        "n": n,
        "counts": counts,
        "in_seat_rate": _r("in_seat"),
        "crosstalk_rate": _r("crosstalk"),
        "drift_rate": _r("drift"),
        "other_rate": _r("other"),
        "per_post": per_post,
    }


async def fetch_post_rows(room_id: str) -> list[tuple]:
    """Driver hook: visible room posts as (author, body), chronological.

    Uses the same DB access as the driver (AGORA_DATABASE_URL). Post-hoc
    callers should NOT use this — fetch by psql and call build_report directly.
    """
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    import os

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "select author, body from posts "
                        "where room_id='" + room_id + "' and visibility='room' "
                        "and moderation_state='visible' order by created_at, id;"
                    )
                )
            ).fetchall()
    finally:
        await eng.dispose()
    return [(r[0], r[1]) for r in rows]


async def fetch_close_metrics(run_id: str, room_id: str) -> dict:
    """Driver hook: the close bundle for one debate run — wall, post count,
    model-call token sums, and the seat map. Written to ``<motion>-metrics.json``
    at teardown so the close pipeline reads ONE file instead of re-querying the
    DB (which keeps re-discovering schema: ``runs`` links via ``room_id``, not a
    ``logical_key`` column; ``model_calls`` join is via ``logical_key =
    'act:<activation_id>:dN'``).

    Returns a plain dict; callers wrap in try/except (fail-open at teardown).
    """
    import os

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.connect() as conn:
            run_row = (
                await conn.execute(
                    text(
                        "select state, wall_elapsed_seconds from runs "
                        "where id='" + run_id + "';"
                    )
                )
            ).first()
            post_row = (
                await conn.execute(
                    text(
                        "select count(*) from posts where room_id='" + room_id + "';"
                    )
                )
            ).first()
            tok_row = (
                await conn.execute(
                    text(
                        "select count(*), "
                        "coalesce(sum((mc.usage->>'prompt_tokens')::int),0), "
                        "coalesce(sum((mc.usage->>'completion_tokens')::int),0) "
                        "from model_calls mc where exists (select 1 from activations a "
                        "where a.run_id='" + run_id + "' "
                        "and mc.logical_key like 'act:'||a.id::text||':%');"
                    )
                )
            ).first()
            seat_rows = (
                await conn.execute(
                    text(
                        "select agent_id, coalesce(seat,'') from room_members "
                        "where room_id='" + room_id + "' order by created_at;"
                    )
                )
            ).fetchall()
            # Citation diversity (structured capture: post_citations ->
            # passages -> source_versions -> sources, scoped to this
            # run). Same definition as eval/collect.py's domains_unique
            # / max_citations_per_source, post_citations surface only;
            # evidence_links are not yet persisted for forum runs.
            cited = (
                "SELECT pc.passage_id FROM post_citations pc "
                "JOIN posts p ON p.id = pc.post_id WHERE p.run_id='" + run_id + "'"
            )
            dom_rows = (
                await conn.execute(
                    text(
                        "SELECT DISTINCT s.domain FROM (" + cited + ") cited "
                        "JOIN passages pg ON pg.id = cited.passage_id "
                        "JOIN source_versions sv ON sv.id = pg.source_version_id "
                        "JOIN sources s ON s.id = sv.source_id;"
                    )
                )
            ).fetchall()
            per_src = (
                await conn.execute(
                    text(
                        "SELECT sv.source_id, count(*) FROM (" + cited + ") cited "
                        "JOIN passages pg ON pg.id = cited.passage_id "
                        "JOIN source_versions sv ON sv.id = pg.source_version_id "
                        "GROUP BY sv.source_id;"
                    )
                )
            ).fetchall()
    finally:
        await eng.dispose()

    return {
        "run_id": run_id,
        "room_id": room_id,
        "final_state": run_row[0] if run_row else None,
        "wall_seconds": round(float(run_row[1]), 1) if run_row and run_row[1] is not None else None,
        "wall_minutes": round(float(run_row[1]) / 60.0, 1) if run_row and run_row[1] is not None else None,
        "post_count": post_row[0] if post_row else None,
        "citation_diversity": {
            "domains_unique": len([d for d in (r[0] for r in dom_rows) if d]),
            "shared_origin_max_citations": max((r[1] for r in per_src), default=0),
            "citations_total": sum(r[1] for r in per_src),
        },
        "model_calls": {
            "count": tok_row[0] if tok_row else 0,
            "prompt_tokens": int(tok_row[1] or 0) if tok_row else 0,
            "completion_tokens": int(tok_row[2] or 0) if tok_row else 0,
            "total_tokens": int((tok_row[1] or 0) + (tok_row[2] or 0)) if tok_row else 0,
        },
        "seat_map": {str(r[0]): (str(r[1]) if r[1] is not None else "") for r in seat_rows},
    }


if __name__ == "__main__":
    # Post-hoc: python -m ops.research.seat_telemetry --rows <tsv> --assign a=s,b=s
    #   --rows  : file of author<TAB>body-per-line (body may not contain \t/\n after flatten)
    #   --assign: agent_id=seat pairs (the run's authoritative assignment)
    import argparse
    import json
    import sys

    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--assign", required=True, help="agent_id=seat,agent_id=seat,...")
    args = ap.parse_args()
    seat_of_author = dict(p.split("=", 1) for p in args.assign.split(",") if p)
    rows = []
    with open(args.rows) as f:
        for line in f:
            line = line.rstrip("\n")
            if "\t" not in line:
                continue
            author, body = line.split("\t", 1)
            rows.append((author, body))
    print(json.dumps(build_report(rows, seat_of_author), indent=2))
