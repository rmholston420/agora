"""Synthetic conflict corpus for claim-routed verification (B7).

The frozen Leg 2 corpus has 171 papers and zero conflicting
single-polarity pairs, so a live fire there would measure nothing.
This corpus is SYNTHETIC and labeled as such: it exists to exercise
the routing logic end-to-end (detection, priority, threshold, bounded
revision) before any real corpus with genuine conflicts is assembled.
Claims are in the `exp_req_08.claim_routed.Claim` shape.
"""
from __future__ import annotations

from exp_req_08.claim_routed import Claim

# Three polarity conflicts (same fingerprint, opposing polarity),
# one shared-source conflict (same source, opposing verdicts), and
# two controls that must NOT conflict.
CONFLICT_CLAIMS: list[Claim] = [
    Claim("f-dosing", "Higher dose improves remission.", "supports", "synth-a", "supported"),
    Claim("f-dosing", "Higher dose does not improve remission.", "refutes", "synth-b", "refuted"),
    Claim("f-duration", "Longer courses reduce relapse.", "supports", "synth-c", "supported"),
    Claim("f-duration", "Longer courses increase relapse.", "refutes", "synth-d", "refuted"),
    Claim("f-combo", "Combination therapy outperforms monotherapy.", "supports", "synth-e", "supported"),
    Claim("f-combo", "Combination therapy underperforms monotherapy.", "refutes", "synth-f", "refuted"),
    # Shared source, opposing verdicts (same polarity, so NOT a polarity conflict).
    Claim("f-adherence", "Adherence predicts outcome.", "supports", "synth-shared", "supported"),
    Claim("f-adherence", "Adherence predicts outcome.", "supports", "synth-shared", "refuted"),
    # Controls: single claim, and two agreeing claims on one fingerprint.
    Claim("f-control-1", "Water is wet.", "supports", "synth-g", "supported"),
    Claim("f-control-2", "Ice is cold.", "supports", "synth-h", "supported"),
    Claim("f-control-2", "Ice is cold.", "supports", "synth-i", "supported"),
]


def load_synthetic_corpus() -> list[Claim]:
    """Return a fresh copy of the synthetic conflict corpus."""
    return list(CONFLICT_CLAIMS)
