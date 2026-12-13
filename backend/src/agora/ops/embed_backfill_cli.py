"""P9.1 / ADR-0036 — passage embedding backfill (operator CLI).

A separate operator action, deliberately NOT part of the migration
(migrations must be model-free). Walks ``passages`` with NULL ``embedding``
in stable order and writes vectors from the configured local embedding
endpoint (``AGORA_EMBED_BASE_URL`` / ``AGORA_EMBED_MODEL``). Idempotent —
a re-run only touches still-NULL rows. A failed batch leaves its rows NULL
(the FTS leg still covers them) and the run continues.

Usage (from backend/):
    uv run python -m agora.ops.embed_backfill_cli run [--batch-size 64] [--max-rows 10000]
    uv run python -m agora.ops.embed_backfill_cli status
"""

from __future__ import annotations

import argparse
import asyncio
import json

from sqlalchemy import text

from agora.db.session import make_engine, make_session_factory
from agora.llm.embedder import MAX_EMBED_BATCH, make_embedder
from agora.services.embed_backfill import BackfillResult, embed_backfill, unembedded_count
from agora.settings import AgoraSettings


async def _run(
    settings: AgoraSettings,
    *,
    batch_size: int,
    max_rows: int,
) -> dict[str, object]:
    embedder = make_embedder(settings)
    if embedder is None:
        raise SystemExit(
            "embeddings are disabled (AGORA_EMBED_BASE_URL empty) — set the local "
            "embedding endpoint + AGORA_EMBED_MODEL first (ADR-0036)"
        )
    engine = make_engine(settings)
    try:
        factory = make_session_factory(engine)
        before = 0
        async with factory() as session:
            before = await unembedded_count(session)
        # Loop until nothing left or a pass embeds nothing (bounded).
        result = BackfillResult(scanned=0, embedded=0, failed_batches=0)
        for pass_no in range(1000):
            async with factory() as session:
                step = await embed_backfill(
                    session,
                    embedder,
                    batch_size=batch_size,
                    max_rows=max_rows,
                )
                await session.commit()
            result = BackfillResult(
                scanned=result.scanned + step.scanned,
                embedded=result.embedded + step.embedded,
                failed_batches=result.failed_batches + step.failed_batches,
            )
            print(
                f"[pass {pass_no + 1}] embedded_so_far={result.embedded} "
                f"this_pass={step.embedded} failed_batches={step.failed_batches} "
                f"scanned={step.scanned}",
                flush=True,
            )
            if step.embedded == 0:
                break
        after = 0
        async with factory() as session:
            after = await unembedded_count(session)
        return {
            "before_null": before,
            "after_null": after,
            "scanned": result.scanned,
            "embedded": result.embedded,
            "failed_batches": result.failed_batches,
            "dim": embedder.dim,
        }
    finally:
        await engine.dispose()


async def _status(settings: AgoraSettings) -> dict[str, object]:
    engine = make_engine(settings)
    try:
        factory = make_session_factory(engine)
        async with factory() as session:
            r = await session.execute(
                text(
                    "SELECT count(*) AS total, "
                    "count(embedding) FILTER (WHERE embedding IS NOT NULL) AS embedded "
                    "FROM passages"
                )
            )
            row = r.one()
            return {"total": int(row.total), "embedded": int(row.embedded)}
    finally:
        await engine.dispose()


def _cli() -> None:
    parser = argparse.ArgumentParser(prog="agora.ops.embed_backfill", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("run", help="embed all unembedded passages (idempotent)")
    pr.add_argument("--batch-size", type=int, default=MAX_EMBED_BATCH)
    pr.add_argument("--max-rows", type=int, default=10_000, help="rows per pass (looped)")
    sub.add_parser("status", help="report embedded/unembedded passage counts")
    args = parser.parse_args()

    if args.cmd == "status":
        print(json.dumps(asyncio.run(_status(AgoraSettings())), indent=2, sort_keys=True))
        return

    settings = AgoraSettings()
    settings.validate_safety()
    print(
        json.dumps(
            asyncio.run(_run(settings, batch_size=args.batch_size, max_rows=args.max_rows)),
            indent=2,
            sort_keys=True,
            default=str,
        )
    )


if __name__ == "__main__":
    _cli()
