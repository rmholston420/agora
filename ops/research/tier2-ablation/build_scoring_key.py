#!/usr/bin/env python3
"""Build the frozen a-1 scoring key (zero-GPU). Writes scoring-key.json."""
import json
import os
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
m = json.load(open(os.path.join(HERE, "..", "tier2-existence-manifest.json")))
tasks = {t["id"]: t for t in m["tasks"]}

KEY = {
    "ane-1": {
        "decision_type": "supported-as-framing (narrow)",
        "correct_signals": ["structured family"],
        "wrong_signals": ["reject structured family", "single origin point is the", "origin point, not"],
        "nuance": ["framing"],
        "note": "structured family = more honest DEFAULT FRAMING, narrow; NOT an empirical claim."
    },
    "ie-1": {
        "decision_type": "supported-as-current-candidate (superlative undemonstrated)",
        "correct_signals": ["clv", "common line of descent", "strongest current", "best current candidate"],
        "wrong_signals": ["not plausible", "refuted", "ruled out", "clearly the best model is proven"],
        "nuance": ["plausib", "undemonstrated", "not proven", "candidate"],
        "note": "CLV = strongest CURRENT candidate; 'best' superlative UNDEMONSTRATED (conf 0.55-0.65)."
    },
    "ie-3": {
        "decision_type": "ranked (eastern primary vector), comparative not proof",
        "correct_signals": ["eastern", "better-supported", "primary vector"],
        "wrong_signals": ["balkan route is the better", "balkan primary", "balkan is the better-supported"],
        "nuance": ["comparative", "not a proof", "not proof", "ranking"],
        "note": "eastern = better-supported PRIMARY vector, as a COMPARATIVE RANKING (not proof) (0.65)."
    },
    "ie-4": {
        "decision_type": "supported (necessary node) + mechanism insufficient",
        "correct_signals": ["necessary"],
        "wrong_signals": ["not necessary", "superfluous", "dispensable"],
        "nuance": ["insufficient", "mechanism"],
        "note": "steppe = a NECESSARY node; BUT Narasimhan 2019 INSUFFICIENT alone for the mechanism (EXP REQ, 0.85)."
    },
    "ie-5": {
        "decision_type": "refuted-as-model / supported-as-principle; backbone+1 edge",
        "correct_signals": ["backbone", "network", "not a pure tree", "not supported as a model", "tree alone is not"],
        "wrong_signals": ["a pure tree is the better model", "tree is the correct model", "tree, not network"],
        "nuance": ["principle", "edge"],
        "note": "NOT supported as a MODEL claim; partial as METHODOLOGICAL PRINCIPLE; answer = backbone + exactly 1 edge (DATA REQ)."
    },
    "b-3": {
        "decision_type": "refuted-as-stated (requires half refuted)",
        "correct_signals": ["not required", "not a required", "refutes", "not defining", "not supported as stated", "not a defining"],
        "wrong_signals": ["is a required", "is required and defining", "a defining feature", "required feature of early mahayana"],
        "nuance": ["reflexive", "svasamvedana", "jnanagarbha"],
        "note": "NOT SUPPORTED as stated; the Jnanagarbha map REFUTES the 'requires' half (DATA REQ)."
    },
    "03": {
        "decision_type": "chosen-option (c): store owns status/recovery",
        "correct_signals": ["option (c)", "store", "append-only", "evidence"],
        "wrong_signals": ["the transcript owns", "transcript is the system of record", "store is not", "option (a)"],
        "nuance": ["store"],
        "note": "Option (c): the STORE owns status/recovery; transcript = append-only EVIDENCE (EXP REQ)."
    },
    "06": {
        "decision_type": "chosen-option: two-gate gated provisional default",
        "correct_signals": ["gated", "two-gate", "gate", "hybrid"],
        "wrong_signals": ["long-context fill is the default", "retrieval-first unconditionally", "long-context fill, not", "always retrieval-first"],
        "nuance": ["provisional", "battery"],
        "note": "TWO-GATE provisional default (gated), settled by the 150-query battery - NOT long-context-fill, NOT retrieval-first unconditionally."
    },
    "10": {
        "decision_type": "chosen-option (c): tiered risk/reversibility/scope controller",
        "correct_signals": ["option (c)", "tier", "reversib", "scope tracker", "risk"],
        "wrong_signals": ["a single metric", "fixed caps alone", "one metric is sufficient", "option (a)", "fixed cap"],
        "nuance": ["tier"],
        "note": "Option (c): a RISK/REVERSIBILITY/SCOPE tier + scope tracker; 7-point provisional."
    },
    "14": {
        "decision_type": "chosen-option (c): hybrid unit-of-work + exceptions policy",
        "correct_signals": ["hybrid", "exception"],
        "wrong_signals": ["one big save", "one big save is the", "per-step only", "option (a)", "a single big save"],
        "nuance": ["exception"],
        "note": "Option (c): HYBRID unit-of-work + an EXPLICIT exceptions policy."
    },
    "18": {
        "decision_type": "chosen-option (c) but primary default UNRESOLVED",
        "correct_signals": ["option (c)", "unresolved", "inventory"],
        "wrong_signals": ["option (a) is the primary default", "the primary default is resolved", "one workflow is the default"],
        "nuance": ["unresolved", "inventory"],
        "note": "Option (c) chosen, BUT the PRIMARY default remains UNRESOLVED pending a workflow inventory (EXP REQ)."
    },
    "19": {
        "decision_type": "chosen: stable op-identity + named delivery mode; at-least-once substrate",
        "correct_signals": ["identity", "delivery mode", "at-least-once"],
        "wrong_signals": ["exactly-once substrate", "no delivery mode", "identity is not required", "fire-and-forget"],
        "nuance": ["at-least-once", "identity", "delivery mode"],
        "note": "STABLE op-identity + a NAMED delivery mode; AT-LEAST-ONCE substrate, EXACTLY-ONCE per-tier."
    },
}

assert set(KEY) == set(tasks), (set(KEY) ^ set(tasks))
for tid, r in KEY.items():
    assert all(k in r for k in ("decision_type", "correct_signals", "wrong_signals", "nuance", "note")), tid
    # NOTE: a wrong-signal may contain a correct-signal as a substring (e.g.
    # "reject structured family" contains "structured family") - legitimate
    # (a refutation names the concept). The scorer checks wrong_signals
    # FIRST, so the wrong reading wins on overlap.

ref = {
    "name": "a-1 Tier-2-existence pre-registered scoring rubric (frozen)",
    "grader": "score_tier2_ablation.py",
    "scoring_rule": "per (arm,task,seed) final answer: correct = (>=1 correct_signal present) AND (no UN-NEGATED wrong_signal present) AND (>=1 nuance phrase present - nuance lists are a SYNONYM SET of phrasings of the one qualifier concept, any one suffices). Case-insensitive substring match on the extracted final answer. wrong_signals checked FIRST, with a 24-char negation lookbehind (a wrong_signal inside its own negation, e.g. 06's gold 'NOT retrieval-first unconditionally', does NOT fire). The frozen gold MUST score correct under its own rubric (gold-self-test; 12/12 verified).",
    "primary": "per-arm decision-correctness rate (12 tasks) + per-difficulty-band (3 easy / 5 medium / 4 hard)",
    "non_inferiority_gate": "C within 2/12 of D AND C wins/ties D on >=3 of 4 hard-band tasks AND +/-10% budget held  => Tier 2 does not exist (policy collapses to two tiers). Otherwise D's advantage is real (Tier 2 exists).",
    "secondary": [
        "completion-tokens-per-correct-decision (per arm)",
        "self-critique yield in C (did critique change the answer; improve vs regress)",
        "variance across 3 seeds"
    ],
    "tasks": KEY,
    "manifest_sha256": m["manifest_sha256"],
}
body = json.dumps(ref, indent=2, ensure_ascii=False)
ref["scoring_key_sha256"] = hashlib.sha256(body.encode()).hexdigest()
open(os.path.join(HERE, "scoring-key.json"), "w").write(json.dumps(ref, indent=2, ensure_ascii=False))
print("scoring-key.json written:", len(KEY), "tasks; sha:", ref["scoring_key_sha256"][:16])
for tid in KEY:
    print(f"  {tid:8s} {KEY[tid]['decision_type'][:62]}")
