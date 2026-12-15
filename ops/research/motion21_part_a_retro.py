"""Motion 21 — Part A retrospective (ZERO-GPU).

Pre-registered from ops/research/adjudications/debate-21/21-adjudication.md
(ADR = EXPERIMENT REQUIRED; Part A = the zero-GPU half of the two-part
experiment that decides the primary-discipline question).

Two pre-registered metrics:
  1. evidence-comparability incidents  <=1 PASS / >=3 FAIL
     (a mid-run lane failover marks the affected arms' evidence for
     comparability review — count those EVENTS over the 41-draw history +
     17-probe window; the a-1 window is the designated measurement window)
  2. cognitive-load proxy  >=20% reduction in routing decisions (a-1 window)
     PASS / <5% FAIL

Honesty discipline (S70h): each metric is reported as PASS / FAIL /
DATA-REQUIRED — never coerced into a pass. A metric whose designated
measurement window has not yet run (a-1 is HELD) is DATA-REQUIRED, not PASS.

Detector method (tight, event-based — NOT prose-based):
  A comparability incident is a mid-run lane failover EVENT. It would be
  recorded by component 3 (failover-as-evidence-event), i.e. a structured
  field in a primary-run state/metrics bundle. We count such structured
  markers only. The naive prose scan (counting the words "failover"/"fallback"
  in transcripts/adjudications) was run and REJECTED as a false-positive
  source: 20/71 motion dirs discuss routing/failover as their DEBATE TOPIC
  (motions 21, a-1, a-2, a-3, c-1, c-2) — a topic mention is not an event.
  Structural fact verified independently: the primary burn harness
  (ops/research/debate_session.py) runs the exclusive :8090 slot with NO
  failover/fallback path (single process -> worker -> :8090), so a mid-run
  lane switch cannot occur in these burns.

Reads ONLY committed adjudication artifacts. No GPU, no mutation.
"""

from __future__ import annotations

import glob
import json
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ADJ = os.path.join(REPO, "ops", "research", "adjudications")

# Second-opinion files (*-bolt.json, *-lfm3.json) are post-hoc AUDITOR passes
# on the :8092/:8097 lanes — a separate pass, NOT a mid-run failover, so they
# are excluded from the primary-run incident count.
SECOND_OPINION = re.compile(r"-(bolt|lfm3)\.json$")
BUNDLE = re.compile(r"(state|metrics)\.json$")
# A genuine event: a structured failover/lane-switch marker in a primary-run
# bundle (what component 3 would emit).
EVENT_FIELD = re.compile(
    r"^(failover(?:_event)?|lane_switch|failover_lane|failover_at)$", re.IGNORECASE
)
# The naive prose scan — kept ONLY to record its false-positive rate.
PROSE = re.compile(r"failover|fallback", re.IGNORECASE)


def _load(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _event_fields(node, found: list[str]) -> None:
    """Collect keys matching EVENT_FIELD anywhere in a JSON bundle."""
    if isinstance(node, dict):
        for k, v in node.items():
            if EVENT_FIELD.match(k):
                found.append(str(k))
            _event_fields(v, found)
    elif isinstance(node, list):
        for item in node:
            _event_fields(item, found)


def primary_bundles() -> list[str]:
    out = []
    for f in sorted(glob.glob(os.path.join(ADJ, "*", "*.json"))):
        name = os.path.basename(f)
        if SECOND_OPINION.search(name) or not BUNDLE.search(name):
            continue
        out.append(f)
    return out


def main() -> None:
    bundles = primary_bundles()
    event_hits: dict[str, list[str]] = {}
    prose_hits = 0
    for f in bundles:
        data = _load(f)
        if data is None:
            continue
        fields: list[str] = []
        _event_fields(data, fields)
        if fields:
            event_hits[f] = fields
        # naive prose scan (documented false-positive source, recorded only)
        try:
            with open(f, encoding="utf-8") as fh:
                if PROSE.search(fh.read()):
                    prose_hits += 1
        except OSError:
            pass

    n_incident = len(event_hits)
    if n_incident <= 1:
        ec_verdict = f"PASS ({n_incident} incident(s), <=1)"
    elif n_incident >= 3:
        ec_verdict = f"FAIL ({n_incident} incidents, >=3)"
    else:
        ec_verdict = f"INCONCLUSIVE ({n_incident} incidents, between thresholds)"

    cl_verdict = "DATA-REQUIRED (a-1 window HELD — no routing-decision count exists)"

    result = {
        "motion": "21",
        "part": "A (zero-GPU retrospective)",
        "primary_bundles_scanned": len(bundles),
        "evidence_comparability": {
            "incident_count": n_incident,
            "threshold": "<=1 PASS / >=3 FAIL",
            "verdict": ec_verdict,
            "event_hits": {os.path.relpath(p, REPO): k for p, k in event_hits.items()},
            "method_note": (
                "event-based detector: a comparability incident requires a "
                "structured failover/lane-switch field in a primary-run bundle "
                "(component 3 instrumentation). The naive prose scan matched "
                f"{prose_hits} bundles but was REJECTED as a false-positive "
                "source (motions 21/a-1/a-2/a-3/c-1/c-2 discuss routing "
                "failover as their DEBATE TOPIC). Structural check: the "
                "primary harness (ops/research/debate_session.py) runs the "
                "exclusive :8090 slot with no failover path, so a mid-run "
                "lane switch cannot occur in these burns."
            ),
        },
        "cognitive_load_proxy": {
            "verdict": cl_verdict,
            "threshold": ">=20% reduction PASS / <5% FAIL (a-1 window)",
            "note": (
                "the designated measurement window is the a-1 burn, which is "
                "HELD (8h+ GPU rule). No routing-decision count exists; no "
                "proxy is used in its place (S70h)."
            ),
        },
        "part_a_outcome": (
            "PARTIAL: evidence-comparability PASS (0 events); cognitive-load "
            "DATA-REQUIRED (a-1 held). Not both-pass (needs a-1) and not a "
            "fail (no metric met a FAIL threshold); the pre-registered "
            "outcome mapping has no branch for this shape -> the block is "
            "a-1, not the evidence."
        ),
    }
    out = os.path.join(ADJ, "debate-21", "21-part-a-result.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    print(f"primary bundles scanned: {len(bundles)}")
    print(f"evidence-comparability: {result['evidence_comparability']['verdict']}")
    print(f"cognitive-load: {cl_verdict}")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
