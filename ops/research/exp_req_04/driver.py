"""EXP REQ 04 Phase 1.5 live driver.

Fires model passes against the OpenAI-compatible server on :8090
(default) and writes ``PassRecord``s for ``phase15.score_pass``.

Fire rules (all fail-closed):
- Refuses to run unless ``validate_gold_ids(real_tasks())`` is
  empty — placeholder ``gold-*`` fixtures are never scored.
- ``--live`` is required for real model calls; without it, the
  driver runs a dry-run against a fixture transport (zero GPU).
- Every draw salts the prompt head uniquely (arm/task/draw) so
  llama.cpp's persistent prefix cache cannot serve a cached
  completion for a supposedly fresh draw (cache-poisoning rule).
- ``max_tokens`` defaults to 2048: thinking models spend the
  whole cap on reasoning; a smaller cap yields finish=length
  with empty content — a budget artifact, not inability.

Prompt shape: the answerable task's evidence set is the task's
pre-registered gold passages plus (S0) the rest of the frozen
corpus top-k; S1 sees only the first 3. Gold IDs are never in
the prompt as "gold" — the model sees passage ids and text and
cites ids. P1 arms run three personas sequentially and
aggregate by majority citation; P0 runs one pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from exp_req_04.corpus import real_tasks
from exp_req_04.phase15 import (
    Arm,
    ArmSummary,
    PassRecord,
    Score,
    flip_verdict,
    phase15_verdict,
    score_pass,
    validate_gold_ids,
)

PHASE15_TASK_ID = "debate-factuality"  # frozen Phase 1.5 scope (2026-12-26)

PERSONAS = ("analyst", "skeptic", "synthesizer")
DEFAULT_MAX_TOKENS = 2048


@dataclass(frozen=True)
class Passage:
    passage_id: str
    title: str
    abstract: str


def load_passages() -> list[Passage]:
    from exp_req_04.corpus import load_corpus

    return [
        Passage(p.pid, p.title, p.abstract) for p in load_corpus()
    ]


def salt_for(arm: Arm, task_id: str, draw: int) -> str:
    """Unique per-draw prompt-head salt (defeats prefix-cache hits)."""
    return hashlib.sha256(f"{arm.value}|{task_id}|{draw}".encode()).hexdigest()[:16]


def build_prompt(
    *,
    arm: Arm,
    question: str,
    evidence: list[Passage],
    draw: int,
    persona: str = "analyst",
) -> str:
    evidence_block = "\n".join(
        f"[{p.passage_id}] {p.title}\n{p.abstract}" for p in evidence
    )
    return (
        f"[draw {salt_for(arm, question, draw)}] "
        f"You are the {persona}. Answer the question using only the "
        "evidence passages below. Cite passage IDs as [p-XXXX]. "
        "If the question cannot be answered from the evidence, "
        'reply exactly: {"abstain": true}.\n\n'
        f"Question: {question}\n\nEvidence:\n{evidence_block}\n\n"
        'Reply as JSON: {"answer": "...", "cited": ["p-XXXX", ...]}'
    )


def parse_response(text: str) -> tuple[str, tuple[str, ...], bool]:
    """Parse the model reply. Abstention is an explicit signal only.

    Falls back to inline ``[p-XXXX]`` citations when the reply is
    prose rather than JSON: mu_d frequently answers in prose with
    inline citations, and discarding them scored correct gold
    citations as 0 (EXP REQ 04 Phase 0, 2026-12-24).
    """
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return text.strip(), tuple(re.findall(r"\[(p-\d{4})\]", text)), False
    if obj.get("abstain") is True:
        return "", (), True
    cited = tuple(str(c) for c in obj.get("cited", []) if str(c).startswith("p-"))
    return str(obj.get("answer", "")), cited, False


@dataclass(frozen=True)
class DrawResult:
    record: PassRecord
    score: Score


def _fixture_transport(prompt: str, **_: Any) -> str:
    """Dry-run transport: abstains on the unanswerable question,
    cites the first passage id present in the prompt otherwise."""
    if "asteroid-mining ETF" in prompt:
        return json.dumps({"abstain": True})
    import re

    first = re.search(r"\[(p-\d+)\]", prompt)
    return json.dumps(
        {"answer": "fixture answer", "cited": [first.group(1)] if first else []}
    )


def live_transport(
    base_url: str, model: str, max_tokens: int
) -> Callable[..., str]:
    def _call(prompt: str, **_: Any) -> str:
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.0,
        }
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=600) as resp:
            body = json.loads(resp.read())
        choice = body["choices"][0]
        msg = choice["message"]
        return msg.get("content") or msg.get("reasoning_content") or ""

    return _call


def run_draw(
    *,
    arm: Arm,
    task_id: str,
    question: str,
    evidence: list[Passage],
    draw: int,
    transport: Callable[..., str],
) -> PassRecord:
    if arm.startswith("P1"):
        personas = PERSONAS
    else:
        personas = ("analyst",)
    answers, cited_all, abstained_any = [], [], False
    for persona in personas:
        text = transport(
            build_prompt(
                arm=arm,
                question=question,
                evidence=evidence,
                draw=draw,
                persona=persona,
            )
        )
        ans, cited, abst = parse_response(text)
        answers.append(ans)
        cited_all.extend(cited)
        abstained_any = abstained_any or abst
    # Majority citation: ids cited by >= half the personas.
    counts: dict[str, int] = {}
    for c in cited_all:
        counts[c] = counts.get(c, 0) + 1
    threshold = max(1, len(personas) // 2 + 1)
    cited = tuple(c for c, n in counts.items() if n >= threshold)
    return PassRecord(
        arm=arm,
        task_id=task_id,
        answer=" | ".join(a for a in answers if a),
        cited_passage_ids=cited,
        abstained=abstained_any and not cited,
    )


def evidence_for(arm: Arm, task, passages: Mapping[str, Passage]) -> list[Passage]:
    gold = [passages[g] for g in task.gold_passage_ids if g in passages]
    if arm.endswith("S1"):
        return gold[:3]
    # S0: gold passages plus the rest of the corpus top-3 window is
    # the frozen fixture definition; live S0 uses gold + all corpus
    # passages is too large, so S0 = gold + next 3 by corpus order.
    extra = [p for p in passages.values() if p.passage_id not in task.gold_passage_ids][:3]
    return gold + extra


def run(
    *,
    arms: tuple[Arm, ...] = tuple(Arm),
    draws: int = 1,
    transport: Callable[..., str] | None = None,
    tasks: tuple | None = None,
) -> dict[Arm, list[DrawResult]]:
    tasks = tasks if tasks is not None else real_tasks()
    issues = validate_gold_ids(tasks)
    if issues:
        raise SystemExit(f"refusing to fire: {issues}")
    passages_by_id = {p.passage_id: p for p in load_passages()}
    transport = transport or _fixture_transport
    out: dict[Arm, list[DrawResult]] = {arm: [] for arm in arms}
    for arm in arms:
        for task in tasks:
            evidence = evidence_for(arm, task, passages_by_id)
            for draw in range(draws):
                record = run_draw(
                    arm=arm,
                    task_id=task.task_id,
                    question=task.question,
                    evidence=evidence,
                    draw=draw,
                    transport=transport,
                )
                out[arm].append(DrawResult(record, score_pass(record, task)))
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="call :8090 for real")
    parser.add_argument("--base-url", default="http://127.0.0.1:8090/v1")
    parser.add_argument("--model", default="mu_d")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--draws", type=int, default=1)
    parser.add_argument(
        "--phase15",
        action="store_true",
        help="frozen Phase 1.5 scope: debate-factuality only, S-axis verdict",
    )
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    if args.live:
        transport: Callable[..., str] = live_transport(
            args.base_url, args.model, args.max_tokens
        )
    else:
        transport = _fixture_transport
    selected = None
    if args.phase15:
        selected = tuple(
            t for t in real_tasks() if t.task_id == PHASE15_TASK_ID
        )
        if not selected:
            raise SystemExit(f"phase15 task {PHASE15_TASK_ID!r} not in real_tasks()")
    results = run(draws=args.draws, transport=transport, tasks=selected)
    verdict = None
    if args.phase15:
        verdict = phase15_verdict(
            {
                arm: ArmSummary(arm, [d.score for d in draws_])
                for arm, draws_ in results.items()
            },
            draws_per_arm=args.draws,
        )
        print(f"phase15 verdict: {verdict}")
    for arm, draws_ in results.items():
        for d in draws_:
            print(
                f"{arm.value} {d.record.task_id} "
                f"correctness={d.score.correctness} "
                f"fidelity={d.score.fidelity} "
                f"fidelity_failure={d.score.fidelity_failure} "
                f"cited={d.record.cited_passage_ids}"
            )
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        payload = {
            arm.value: [
                {
                    "task_id": d.record.task_id,
                    "answer": d.record.answer,
                    "cited_passage_ids": list(d.record.cited_passage_ids),
                    "abstained": d.record.abstained,
                    "correctness": d.score.correctness,
                    "fidelity": d.score.fidelity,
                    "fidelity_failure": d.score.fidelity_failure,
                }
                for d in draws_
            ]
            for arm, draws_ in results.items()
        }
        if verdict is not None:
            payload["_phase15_verdict"] = verdict
        Path(args.out).write_text(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
