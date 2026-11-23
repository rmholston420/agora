"""P9.1 / ADR-0036 — passage embedding backfill.

A separate operator action (NOT part of the migration — migrations must be
model-free): walks `passages` with NULL `embedding` in stable
`(source_version_id, ordinal)` order, batches at most ``MAX_EMBED_BATCH``
texts per embed call, and writes the vectors back. A failing batch leaves
its rows NULL (the FTS leg still covers them — ADR-0036 §4) and the
backfill continues. Idempotent: a re-run only touches still-NULL rows.

Note the `embedding` column is intentionally NOT in the ORM model
(pgvector's SQLAlchemy type renders as an invalid generic type for DDL
here); both read and write go through raw SQL.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.llm.embedder import MAX_EMBED_BATCH, Embedder


@dataclass(frozen=True)
class BackfillResult:
    scanned: int
    embedded: int
    failed_batches: int


async def embed_backfill(
    session: AsyncSession,
    embedder: Embedder,
    *,
    batch_size: int = MAX_EMBED_BATCH,
    max_rows: int = 10_000,
    passage_ids: list[str] | None = None,
) -> BackfillResult:
    """Embed unembedded passages (bounded by ``max_rows`` per call).

    ``passage_ids`` narrows the scope (e.g. one source version's passages);
    None = every still-NULL passage in the room's DB (the operator action)."""
    batch_size = max(1, min(batch_size, MAX_EMBED_BATCH))
    where = "WHERE embedding IS NULL"
    params: dict[str, object] = {"n": max_rows}
    if passage_ids is not None:
        where += " AND id = ANY(:ids)"
        params["ids"] = passage_ids
    fetched = (
        await session.execute(
            text(f"SELECT id, text FROM passages {where} ORDER BY source_version_id, ordinal, id LIMIT :n"),
            params,
        )
    ).all()
    scanned = len(fetched)
    embedded = 0
    failed_batches = 0
    for i in range(0, len(fetched), batch_size):
        chunk = fetched[i : i + batch_size]
        res = await embedder.embed([row.text for row in chunk])
        if res.outcome != "ok" or len(res.vectors) != len(chunk):
            # ADR-0036 §4: a failed batch leaves its rows NULL; the FTS
            # leg still covers them. Continue with the next batch.
            failed_batches += 1
            continue
        for row, vec in zip(chunk, res.vectors, strict=True):
            await session.execute(
                text("UPDATE passages SET embedding = :v WHERE id = :id"),
                {"v": json.dumps(vec), "id": row.id},
            )
        await session.flush()
        embedded += len(chunk)
    return BackfillResult(scanned=scanned, embedded=embedded, failed_batches=failed_batches)


async def unembedded_count(session: AsyncSession) -> int:
    r = await session.execute(text("SELECT count(*) FROM passages WHERE embedding IS NULL"))
    return int(r.scalar_one() or 0)
