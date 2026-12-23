"""EXP REQ 13 — synthetic stale-event fixture + calibration anchor.

Decision (2026-12-22): synthetic fixture, NOT production
instrumentation. `library_search` (services/library.py) has no
source-of-truth oracle — staleness is a property of an index
snapshot vs. the source it was built from, and the live library is
synthetic fixture data. A production log would record assertions,
not measurements. This fixture makes staleness operational:

* Source = a set of documents with a version history.
* Index snapshot = documents as of an earlier version.
* Stale event = a query whose top-1 hit under the stale index
  differs from the top-1 hit under the current source (i.e. the
  answer changed after indexing and the index did not).
* Stale-evidence error = the stale top-1 is presented as current
  without a re-anchor check. The anchor measures the rate at
  which exact-first retrieval is stale on the fixture.

The anchor is a fixture property, declared as such — it grounds
the flip rule's <=2% default for the controlled battery, it does
not claim to measure the live platform. N >= 30 stale events
required by the adjudication; default N=60, seeded/deterministic.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent.parent / "docs" / "research" / "exp-req-13-stale-fixture.json"

TOPICS = [
    ("surface code", ["threshold", "decoder", "lattice surgery"]),
    ("multi-agent debate", ["factuality", "reasoning", "consensus"]),
    ("quantum error correction", ["syndrome", "stabilizer", "logical qubit"]),
    ("retrieval augmentation", ["embedding", "reranking", "hybrid search"]),
]

def build(seed: int = 13, n_docs: int = 80, stale_frac: float = 0.5) -> dict:
    rng = random.Random(seed)
    docs = []
    for i in range(n_docs):
        topic, terms = TOPICS[i % len(TOPICS)]
        version = rng.randint(2, 4)
        docs.append({
            "doc_id": f"doc-{i:02d}", "topic": topic, "alias": terms[2],
            "v1_text": f"{topic} {terms[0]} baseline result v1.",
            "current_text": f"{topic} {terms[1]} revised result v{version} supersedes v1.",
            "current_version": version, "indexed_version": 1 if rng.random() < stale_frac else version,
            # v4 revisions are uncommitted (not yet authoritative).
            "uncommitted": version >= 4,
        })
    events = []
    for d in docs:
        if d["indexed_version"] == d["current_version"]:
            continue  # not stale
        # Exact-first top-1 = indexed text; current top-1 = current text.
        # Stale event iff the query term distinguishes them.
        events.append({
            "event_id": f"stale-{len(events):02d}", "doc_id": d["doc_id"],
            "topic": d["topic"], "indexed_version": d["indexed_version"],
            "current_version": d["current_version"],
            "stale_top1": d["v1_text"], "current_top1": d["current_text"],
            "error_without_reanchor": True,
        })
    # Anchor: share of stale events that would error without re-anchor,
    # and the stale-event rate among all docs (the <=2% reference).
    anchor = {
        "n_docs": len(docs), "n_stale_events": len(events),
        "stale_event_rate": len(events) / len(docs),
        "error_rate_without_reanchor": 1.0 if events else 0.0,
        "anchor_le_2pct_passes_on_fixture": len(events) / len(docs) <= 0.02,
        "note": "Fixture anchor only: stale_frac is a construction parameter, "
                "not a platform measurement. Flip rule uses this to require "
                "re-anchoring; the battery must show stale <= anchor under "
                "the fused arm.",
    }
    return {"seed": seed, "docs": docs, "events": events, "anchor": anchor}

def main() -> None:
    fixture = build()
    OUT.write_text(json.dumps(fixture, indent=2))
    print(json.dumps(fixture["anchor"], indent=2))
    assert fixture["anchor"]["n_stale_events"] >= 30, "adjudication requires N>=30 stale events"

if __name__ == "__main__":
    main()
