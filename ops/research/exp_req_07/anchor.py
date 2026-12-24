"""EXP REQ 07 — anchor measurement (frozen protocol, 2026-12-24).

Measures, CPU-only and read-only:
1. Corpus snapshot from the dev podman DB ``agora-postgres`` (:5435)
   ``passages`` table via ``snapshot_from_rows``.
2. Query mix from session history: user-role messages in
   ``~/.hermes/state.db`` (opened read-only), classified with the
   frozen structural stratifier. Declared bias: the mix is
   agent-generated / operator-to-agent traffic, not a neutral
   operator query log — stated in every report.

Applies the frozen ``decision_rule``. Writes a JSON + Markdown
report under ``ops/research/exp_req_07/anchor-2026-12-24/``.
No GPU, no writes to either database.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
from pathlib import Path

from exp_req_07.snapshot import decision_rule, mix_summary, snapshot_from_rows

REPO = Path(__file__).resolve().parents[3]
STATE_DB = Path.home() / ".hermes" / "state.db"
OUT_DIR = Path(__file__).resolve().parent / "anchor-2026-12-24"
MIN_QUERIES = 100


def fetch_corpus_rows() -> list[dict]:
    """Stream passages via psql (read-only SELECT)."""
    proc = subprocess.run(
        [
            "podman", "exec", "agora-postgres", "psql", "-U", "agora", "-d", "agora",
            "-tA", "-F", "\t",
            "-c", "SELECT text, source_version_id FROM passages;",
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=True,
    )
    rows: list[dict] = []
    for line in proc.stdout.splitlines():
        if "\t" not in line:
            continue
        text, source_version_id = line.rsplit("\t", 1)
        rows.append({"text": text, "source_version_id": source_version_id})
    return rows


def fetch_user_queries(limit: int = 200) -> list[str]:
    """User-role messages from state.db, read-only, oldest first."""
    conn = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT content FROM messages WHERE role='user' AND active=1 "
            "AND content IS NOT NULL AND length(content) BETWEEN 8 AND 500 "
            "ORDER BY timestamp ASC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()
    return [r[0].strip() for r in rows if r[0] and r[0].strip()]


def measure(*, query_limit: int = 200) -> dict:
    snapshot = snapshot_from_rows(fetch_corpus_rows())
    queries = fetch_user_queries(query_limit)
    mix = mix_summary(queries)
    verdict = decision_rule(snapshot, mix)
    return {
        "snapshot": snapshot.to_dict(),
        "queries": {"n": len(queries), "sufficient": len(queries) >= MIN_QUERIES},
        "mix": mix,
        "decision": verdict,
        "bias_declared": (
            "Query mix reconstructed from Hermes session history "
            "(agent-generated / operator-to-agent traffic), not a "
            "neutral operator query log. Re-measure against a real "
            "query log if/when one accumulates."
        ),
        "provenance": "exp-req-07-frozen-protocol-2026-12-24.md",
    }


def main() -> None:
    report = measure()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "anchor.json").write_text(json.dumps(report, indent=2))
    md = (
        "# EXP REQ 07 anchor measurement — 2026-12-24\n\n"
        f"Corpus: {report['snapshot']['passages']} passages, "
        f"~{report['snapshot']['approx_tokens']:,} tokens (chars/4), "
        f"{report['snapshot']['source_versions']} source versions.\n\n"
        f"Query mix: n={report['mix']['n']} (sufficient: "
        f"{report['queries']['sufficient']}), precise-lookup "
        f"{report['mix']['precise_lookup']:.1%}, relational "
        f"{report['mix']['relational']:.1%}, corpus-wide "
        f"{report['mix']['corpus_wide']:.1%}.\n\n"
        f"**Decision: {report['decision']}**\n\n"
        f"Bias (declared): {report['bias_declared']}\n"
    )
    (OUT_DIR / "anchor.md").write_text(md)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
