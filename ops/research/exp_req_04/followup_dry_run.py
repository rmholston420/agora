#!/usr/bin/env python3
"""EXP REQ 04 Phase 1.5 follow-up dry-run (batch-6 #3, lane-safe).

Full-size wiring check with NO model calls: builds 24 draws x 4 arms
(S0/S1/S2/S1-P) of synthetic PassRecord/Score triples against a
realistic task/passage fixture, exercises every arm's evidence
construction, the answered-fidelity endpoint, summarize_followup and
followup_verdict, and asserts the verdict is powered. The live fire
stays GO-gated; this only proves the fixture plumbing at full size.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_04.followup import (  # noqa: E402
    ARMS, evidence_for_followup, followup_verdict, summarize_followup,
)
from exp_req_04.phase15 import PassRecord, Score, Task  # noqa: E402


@dataclass(frozen=True)
class P:
    passage_id: str
    title: str
    abstract: str


def main() -> int:
    task = Task("t1", "Does multi-agent debate improve factuality of language models?",
                True, ("g1", "g2"))
    passages = {
        "g1": P("g1", "Debate and factuality",
                "Multi-agent debate improves factuality in language models."),
        "g2": P("g2", "Debate conditions",
                "Debate helps factuality under certain conditions."),
        "d1": P("d1", "Ensemble debate",
                "Debate among agents improves factuality."),
        "d2": P("d2", "Asteroid mining", "Asteroid mining ETFs are volatile."),
        "d3": P("d3", "Quantum error correction",
                "Surface codes correct quantum errors."),
        "d4": P("d4", "Cooking", "Slow braises improve flavour."),
    }
    # Evidence shape per arm (gold first; S2 never pads past gold + 3).
    ev = {arm: [p.passage_id for p in evidence_for_followup(arm, task, passages)]
          for arm in ARMS}
    assert ev["S1"] == ["g1", "g2"] and ev["S1-P"] == ["g1", "g2"], ev
    assert ev["S0"] == ["g1", "g2", "d1", "d2", "d3"], ev
    assert ev["S2"][:2] == ["g1", "g2"] and len(ev["S2"]) <= 5, ev

    triples = []
    fails = {"S0": 10, "S1": 5, "S1-P": 5, "S2": 5}
    for arm in ARMS:
        for i in range(24):
            fail = i < fails[arm]
            rec = PassRecord(arm, "t1", "ans", ("g1",), abstained=False)
            triples.append((arm, rec, Score(2, 0.0 if fail else 1.0, fail), task))
    assert len(triples) == 96, len(triples)
    verdict = followup_verdict(summarize_followup(triples))
    print(json.dumps(verdict, indent=2) if (json := __import__("json")) else verdict)
    assert verdict["powered"] is True and verdict["verdict"] == "replicated"
    print("DRY-RUN OK: 96 triples (24/arm x 4 arms), powered, verdict=replicated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
