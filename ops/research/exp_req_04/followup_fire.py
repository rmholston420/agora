"""EXP REQ 04 Phase 1.5 follow-up live fire (GO-gated, exclusive :8090).

Scope (frozen, design 2026-12-27): debate-factuality only,
24 draws/arm x 4 arms (S0/S1/S2/S1-P) = 96 draws, powered at
`followup_verdict`'s draws_per_arm=24. S2 threshold frozen at
0.0 (top-3 BM25, volume-preserving — the module default, so S2
keeps S0's context volume and changes only distractor content;
a positive threshold would shrink volume and confound the test).

Fire rules (fail-closed): `--live` required for real model calls
(without it, fixture transport only); refuses on placeholder
gold ids; every draw salts the prompt head uniquely (prefix-cache
rule); max_tokens defaults to 2048 (thinking-model budget rule).
Writes per-draw records plus the followup verdict to --out.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from exp_req_04 import driver
from exp_req_04.corpus import real_tasks
from exp_req_04.followup import (
    ARMS,
    DEFAULT_DRAWS_PER_ARM,
    S1P_PROMPT_ADDITION,
    evidence_for_followup,
    followup_verdict,
    summarize_followup,
)
from exp_req_04.phase15 import PassRecord, score_pass, validate_gold_ids

TASK_ID = "debate-factuality"
S2_THRESHOLD = 0.0  # frozen 2026-12-27: top-3 BM25, volume-preserving


def build_followup_prompt(*, arm: str, question: str, evidence, draw: int) -> str:
    salt = hashlib.sha256(f"{arm}|{question}|{draw}".encode()).hexdigest()[:16]
    evidence_block = "\n".join(
        f"[{p.passage_id}] {p.title}\n{p.abstract}" for p in evidence
    )
    prompt = (
        f"[draw {salt}] "
        "You are the analyst. Answer the question using only the "
        "evidence passages below. Cite passage IDs as [p-XXXX]. "
        "If the question cannot be answered from the evidence, "
        'reply exactly: {"abstain": true}.\n\n'
        f"Question: {question}\n\nEvidence:\n{evidence_block}\n\n"
        'Reply as JSON: {"answer": "...", "cited": ["p-XXXX", ...]}'
    )
    if arm == "S1-P":
        prompt += f"\n\n{S1P_PROMPT_ADDITION}"
    return prompt


def fire(*, draws: int = DEFAULT_DRAWS_PER_ARM, transport=None) -> dict:
    tasks = real_tasks()
    issues = validate_gold_ids(tasks)
    if issues:
        raise SystemExit(f"refusing to fire: {issues}")
    task = next((t for t in tasks if t.task_id == TASK_ID), None)
    if task is None:
        raise SystemExit(f"follow-up task {TASK_ID!r} not in real_tasks()")
    passages_by_id = {p.passage_id: p for p in driver.load_passages()}
    transport = transport or driver._fixture_transport
    triples = []
    for arm in ARMS:
        evidence = evidence_for_followup(
            arm, task, passages_by_id, s2_threshold=S2_THRESHOLD
        )
        for draw in range(draws):
            text = transport(
                build_followup_prompt(
                    arm=arm, question=task.question, evidence=evidence, draw=draw
                )
            )
            answer, cited, abstained = driver.parse_response(text)
            record = PassRecord(
                arm=arm, task_id=task.task_id, answer=answer,
                cited_passage_ids=cited, abstained=abstained,
            )
            triples.append((arm, record, score_pass(record, task), task))
    summaries = summarize_followup(triples)
    verdict = followup_verdict(summaries, draws_per_arm=draws)
    return {
        "task_id": TASK_ID,
        "draws_per_arm": draws,
        "s2_threshold": S2_THRESHOLD,
        "verdict": verdict,
        "records": [
            {
                "arm": arm, "task_id": rec.task_id, "answer": rec.answer,
                "cited_passage_ids": list(rec.cited_passage_ids),
                "abstained": rec.abstained,
                "correctness": score.correctness,
                "fidelity": score.fidelity,
                "fidelity_failure": score.fidelity_failure,
            }
            for arm, rec, score, _task in triples
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="call :8090 for real")
    parser.add_argument("--base-url", default="http://127.0.0.1:8090/v1")
    parser.add_argument("--model", default="mu_d")
    parser.add_argument("--max-tokens", type=int, default=driver.DEFAULT_MAX_TOKENS)
    parser.add_argument("--draws", type=int, default=DEFAULT_DRAWS_PER_ARM)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    transport: Callable | None = None
    if args.live:
        transport = driver.live_transport(args.base_url, args.model, args.max_tokens)
    payload = fire(draws=args.draws, transport=transport)
    print(f"followup: {len(payload['records'])} draws, verdict={payload['verdict']}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
