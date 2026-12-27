"""EXP REQ 08 Leg 2 new-paper sourcing (batch-11 #4, lane-safe).

Fetch fresh multi-agent-debate papers from OpenAlex that are NOT in
the frozen 477-paper corpus, split each abstract into sentence-chunk
passages sharing one ``paper_id``, and mine with the frozen polarity
rules via ``leg2_mine.mine``. Candidates are UNVERIFIED by
construction (human abstract checks required before any Leg 2 use).

Why chunking: ``same_paper_conflicts`` needs one POS-only and one NEG
passage per paper. A single abstract containing both markers is NEG
but not POS-only, so it can never pair with itself. Sentence chunks
recover the within-paper polarity contrast the frozen one-passage-
per-paper corpus cannot express.

No model calls. Writes:
  ops/research/exp_req_08/runs/leg2-newpapers-20261227.jsonl  (passages)
  ops/research/exp_req_08/runs/leg2-newpapers-candidates-20261227.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from exp_req_08.leg2_mine import mine  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
FROZEN = REPO_ROOT / "docs" / "research" / "exp-req-08-corpus" / "passages.jsonl"
RUNS = Path(__file__).resolve().parent / "runs"
QUERIES = (
    "multi-agent debate large language models",
    "multi-agent debate reasoning benchmarks",
    "debate versus voting multi-agent language models",
    "large language model debate factuality",
)
PER_PAGE = 25
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def fetch(query: str, per_page: int = PER_PAGE) -> list[dict]:
    params = urllib.parse.urlencode({
        "search": query, "per-page": per_page,
        "select": "id,doi,title,publication_year,primary_location,abstract_inverted_index",
        "filter": "from_publication_date:2023-01-01,type:article",
    })
    req = urllib.request.Request(f"https://api.openalex.org/works?{params}",
                                 headers={"User-Agent": "agora-leg2-sourcing/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())["results"]


def reconstruct_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    positions: list[tuple[int, str]] = []
    for word, idxs in inv.items():
        for i in idxs:
            positions.append((i, word))
    return " ".join(w for _, w in sorted(positions))


def chunk_passages(work: dict, prefix: str) -> list[dict]:
    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
    if len(abstract) < 200:
        return []
    chunks = [c.strip() for c in _SENTENCE.split(abstract) if len(c.strip()) >= 40]
    if len(chunks) < 2:
        return []
    loc = work.get("primary_location") or {}
    source = loc.get("source") or {}
    base = {
        "paper_id": work["id"], "title": work.get("title", ""),
        "year": work.get("publication_year"), "venue": source.get("display_name", ""),
        "url": work.get("doi") or work["id"], "arxiv_id": "",
    }
    return [{**base, "id": f"{prefix}-{len(base)}", "abstract": c} for c in chunks]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--per-page", type=int, default=PER_PAGE)
    ap.add_argument("--out", type=Path, default=RUNS / "leg2-newpapers-20261227.jsonl")
    ap.add_argument("--candidates", type=Path,
                    default=RUNS / "leg2-newpapers-candidates-20261227.json")
    args = ap.parse_args(argv)

    frozen_ids = {json.loads(line)["paper_id"]
                  for line in FROZEN.read_text(encoding="utf-8").splitlines() if line.strip()}
    seen: set[str] = set()
    passages: list[dict] = []
    for qi, query in enumerate(QUERIES):
        for work in fetch(query, per_page=args.per_page):
            wid = work.get("id", "")
            if wid in frozen_ids or wid in seen:
                continue
            seen.add(wid)
            for n, p in enumerate(chunk_passages(work, f"n{qi}")):
                p["id"] = f"n{qi}-{wid.rsplit('/', 1)[-1]}-{n}"
                passages.append(p)
    args.out.write_text("".join(json.dumps(p) + "\n" for p in passages), encoding="utf-8")
    result = mine(args.out)
    args.candidates.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{len(seen)} new papers, {len(passages)} chunk passages "
          f"({len(frozen_ids)} frozen excluded) -> {args.out}")
    print(f"{result['n_candidates']} UNVERIFIED candidates -> {args.candidates}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
