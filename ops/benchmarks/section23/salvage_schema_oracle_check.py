"""Zero-GPU oracle cross-check (ADR-SDX-039): my S1 oracle in
``salvage_schema_live_ab.should_recover_offline`` must AGREE with the
COMMITTED ``parse_forum_batch(schema_salvage=True)`` on all 140 real class-(c)
raws since 2026-12-01 (packaged DB). A disagreement would mean the live A/B's
"should recover" prediction is wrong."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/rmholston/dev/agora/backend/src")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import asyncpg  # noqa: E402
from agora.core.forum_actions import _forum_batch_model, parse_forum_batch  # noqa: E402
from salvage_schema_live_ab import should_recover_offline  # noqa: E402


def _dsn():
    raw = open("/tmp/worker_dburl.txt").read().strip()
    return raw.replace("+asyncpg", "").replace("@postgres:", "@172.25.0.3:")


def _content(raw):
    if not raw:
        return None
    try:
        env = json.loads(raw)
        ch = env.get("choices") or []
        return (ch[0].get("message") or {}).get("content") if ch else None
    except Exception:
        return raw


async def main():
    conn = await asyncpg.connect(_dsn())
    try:
        rows = await conn.fetch(
            "select raw_response from model_calls where started_at >= '2026-12-01' "
            "and logical_key like 'act:%' order by started_at"
        )
        model = _forum_batch_model(True)
        n_c = oracle = committed = mismatch = 0
        for r in rows:
            c = _content(r["raw_response"])
            if c is None:
                continue
            try:
                model.model_validate(json.loads(c))
                continue  # class (a) valid
            except Exception:
                pass
            try:
                json.loads(c)
            except Exception:
                continue  # class (b) decode-fail
            n_c += 1
            o, _ = should_recover_offline(c)
            b, _err = parse_forum_batch(c, sdx=True, schema_salvage=True)
            if o:
                oracle += 1
            if b is not None:
                committed += 1
            if (b is not None) != o:
                mismatch += 1
                print(f"MISMATCH committed={'ok' if b else 'None'} oracle={o} len={len(c)}")
        print(f"class_c={n_c} oracle_recover={oracle} committed_recover={committed} mismatches={mismatch}")
        return 0 if mismatch == 0 else 1
    finally:
        await conn.close()


sys.exit(asyncio.run(main()))
