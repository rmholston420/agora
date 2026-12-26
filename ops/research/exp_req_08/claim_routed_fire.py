"""Claim-routed verification fire driver (B7).

Runs `claim_routed.route` over the frozen Leg 2 corpus: claims are
derived from passage polarity markers (same POS/NEG regexes as
gold_materialize), verification is an injected `verify_fn`.
Fixture mode: deterministic verifier, zero model calls. Live mode:
`hermes -p coder -z` with the conflict's passages as evidence, and
fail-closed unless the replication result file exists with
`gate_pass` true — claim-routed verification is only authorized
once the replication fire has scored (see the design doc's gate).
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from exp_req_08.claim_routed import Claim, route
from exp_req_08.gold_materialize import NEG, POS, CORPUS, load_passages

ROOT = Path(__file__).resolve().parents[2]


def claims_from_passages(passages: list[dict]) -> list[Claim]:
    claims = []
    for p in passages:
        text = p.get("abstract", "") + " " + p.get("title", "")
        is_pos, is_neg = bool(POS.search(text)), bool(NEG.search(text))
        if is_pos == is_neg:  # mixed or neutral: no polarity claim
            continue
        claims.append(Claim(fingerprint=str(p["id"]), text=text[:200],
                            polarity="supports" if is_pos else "refutes",
                            # paper_id is the shared-source key: multiple
                            # passages per paper can carry conflicting
                            # polarity, which detect_conflicts routes.
                            source_id=str(p.get("paper_id", p["id"]))))
    return claims


def fixture_verify(conflict):
    """Deterministic: the first claim's polarity wins, with an
    evidence link from its source. Never used live."""
    return "supported" if conflict.claims[0].polarity == "supports" else "refuted"


def fixture_revise(conflict, outcome):
    return {"fingerprint": conflict.fingerprint, "outcome": outcome,
            "evidence_link": f"{conflict.claims[0].source_id}:fixture"}


def live_verify(passages_by_id):
    def verify(conflict):
        evidence = "\n".join(
            f"[{c.source_id}] {passages_by_id.get(c.source_id, {}).get('abstract', '')}"
            for c in conflict.claims)
        prompt = (f"Two claims conflict (kind={conflict.kind}). "
                  f"Evidence:\n{evidence}\n"
                  "Reply with exactly one word: supported, refuted, or inconclusive.")
        proc = subprocess.run(["hermes", "-p", "coder", "-z", prompt],
                              capture_output=True, text=True, timeout=300)
        verdict = proc.stdout.strip().lower().split()[0] if proc.stdout.strip() else "inconclusive"
        return verdict if verdict in ("supported", "refuted", "inconclusive") else "inconclusive"
    return verify


def gate_ok(path: str | Path) -> bool:
    try:
        return json.loads(Path(path).read_text())["gate_pass"] is True
    except Exception:
        return False


def run_claim_routed(*, live: bool = False, threshold: int = 3,
                     replication_result: str | None = None) -> dict:
    if live and not gate_ok(replication_result or ""):
        raise SystemExit("claim-routed fire blocked: replication result "
                         "missing or gate_pass != true")
    passages = load_passages(CORPUS)
    claims = claims_from_passages(passages)
    if live:
        by_id = {str(p["id"]): p for p in passages}
        verify, revise = live_verify(by_id), fixture_revise
    else:
        verify, revise = fixture_verify, fixture_revise
    result = route(claims, verify, threshold=threshold, revise_fn=revise)
    return {"n_claims": len(claims), "verification_calls": result.verification_calls,
            "verified": result.verified, "unresolved": len(result.unresolved),
            "revisions": result.revisions, "concessions": result.concessions,
            "live": live}


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--threshold", type=int, default=3)
    parser.add_argument("--replication-result",
                        default=str(ROOT / "ops/research/exp_req_08/runs/replication-2026-12-25.json"))
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    report = run_claim_routed(live=args.live, threshold=args.threshold,
                              replication_result=args.replication_result)
    text = json.dumps(report, indent=2, default=str)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
