"""EXP REQ 04 Phase 1.5 follow-up (answer-rate-aware) build.

Design: docs/research/exp-req-04-phase15-followup-answer-rate-design-2026-12-27.md
(Freeze 2026-12-27; unfired, GO-gated.)

Self-contained S-axis build; the frozen Phase 1.5 driver/phase15
scorer are NOT modified. Arms (P axis stays descriptive, so arms
are plain S labels):

- ``S0``   frozen control: gold + next 3 non-gold passages by corpus order.
- ``S1``   frozen: gold[:3] only.
- ``S2``   distractor-filtered S0: gold + up to 3 non-gold passages
           passing a BM25 similarity filter against the question.
           Never padded with filtered-out distractors.
- ``S1-P`` S1 evidence + the abstention-penalty prompt addition.

Primary endpoint: answered-fidelity — an abstention on an answerable
task counts as a fidelity failure at the mildest observed fidelity
level (0.4). An abstention is never better than a wrong-but-engaged
answer. Replicates iff powered (24 draws/arm) and S1, S1-P and S2
each beat S0 by >= 2 answered-fidelity failures.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from exp_req_04.phase15 import PassRecord, Score, Task

ARMS: tuple[str, ...] = ("S0", "S1", "S2", "S1-P")
DEFAULT_DRAWS_PER_ARM = 24
ABSTENTION_FIDELITY = 0.4  # mildest observed S0 fidelity failure (Phase 1.5)
S1P_PROMPT_ADDITION = (
    "Answer when any evidence passage is topically relevant to the "
    "question; abstain only when none is."
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def bm25_scores(
    question: str,
    passages: Sequence,
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> dict[str, float]:
    """BM25 score per passage (title + abstract) against the question."""
    docs: dict[str, list[str]] = {}
    for p in passages:
        docs[p.passage_id] = _tokens(f"{p.title} {p.abstract}")
    if not docs:
        return {}
    avg_len = sum(len(d) for d in docs.values()) / len(docs)
    df: dict[str, int] = {}
    for tokens in docs.values():
        for term in set(tokens):
            df[term] = df.get(term, 0) + 1
    n_docs = len(docs)
    query_terms = set(_tokens(question))
    scores: dict[str, float] = {}
    for pid, tokens in docs.items():
        tf: dict[str, int] = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1
        norm = 1.0 - b + b * len(tokens) / avg_len if avg_len else 1.0
        total = 0.0
        for term in query_terms:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n_docs - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5))
            total += idf * tf[term] * (k1 + 1.0) / (tf[term] + k1 * norm)
        scores[pid] = total
    return scores


def evidence_for_followup(
    arm: str,
    task: Task,
    passages: Mapping[str, object],
    *,
    s2_threshold: float = 0.0,
    n_extra: int = 3,
) -> list:
    """Evidence set for a follow-up arm. Gold passages first, in task order."""
    if arm not in ARMS:
        raise ValueError(f"unknown follow-up arm: {arm!r}")
    gold = [passages[g] for g in task.gold_passage_ids if g in passages]
    if arm in ("S1", "S1-P"):
        return gold[:3]
    non_gold = [p for p in passages.values() if p.passage_id not in task.gold_passage_ids]
    if arm == "S0":
        return gold + non_gold[:n_extra]
    # S2: rank non-gold by BM25, keep only scores >= threshold (no padding).
    scores = bm25_scores(task.question, non_gold)
    ranked = sorted(non_gold, key=lambda p: (-scores.get(p.passage_id, 0.0), p.passage_id))
    return gold + [p for p in ranked if scores.get(p.passage_id, 0.0) >= s2_threshold][:n_extra]


def answered_fidelity_failure(
    record: PassRecord, score: Score, task: Task
) -> tuple[bool, float]:
    """(failure, effective fidelity) under the answered-fidelity endpoint.

    Abstention on an answerable task -> failure at ABSTENTION_FIDELITY.
    Abstention on an unanswerable task -> not a failure (fidelity 1.0).
    Answered draws keep the frozen score.
    """
    if record.abstained and task.answerable:
        return True, ABSTENTION_FIDELITY
    return score.fidelity_failure, score.fidelity


@dataclass
class FollowupSummary:
    arm: str
    answered_fidelity_failures: int = 0
    answered: int = 0
    total: int = 0
    mean_correctness: float = 0.0
    conditional_fidelity_failures: int = 0  # original endpoint, continuity only
    _correctness: list[int] = field(default_factory=list, repr=False)

    @property
    def answer_rate(self) -> float:
        return self.answered / self.total if self.total else 0.0


def summarize_followup(triples: Sequence[tuple[str, PassRecord, Score, Task]]) -> dict[str, FollowupSummary]:
    out: dict[str, FollowupSummary] = {}
    for arm, record, score, task in triples:
        s = out.setdefault(arm, FollowupSummary(arm=arm))
        s.total += 1
        s._correctness.append(score.correctness)
        if not record.abstained:
            s.answered += 1
        fail, _eff = answered_fidelity_failure(record, score, task)
        s.answered_fidelity_failures += int(fail)
        s.conditional_fidelity_failures += int(score.fidelity_failure)
    for s in out.values():
        s.mean_correctness = sum(s._correctness) / len(s._correctness) if s._correctness else 0.0
    return out


def followup_verdict(
    summaries: Mapping[str, FollowupSummary], *, draws_per_arm: int = DEFAULT_DRAWS_PER_ARM
) -> dict:
    """Replicates iff powered and S1, S1-P and S2 each beat S0 by >= 2."""
    powered = all(summaries.get(a) and summaries[a].total == draws_per_arm for a in ARMS)
    base = summaries.get("S0")
    margins: dict[str, int | None] = {}
    if base is not None:
        for a in ("S1", "S1-P", "S2"):
            s = summaries.get(a)
            margins[a] = base.answered_fidelity_failures - s.answered_fidelity_failures if s else None
    replicates = bool(
        powered
        and base is not None
        and all(m is not None and m >= 2 for m in margins.values())
    )
    return {
        "powered": powered,
        "verdict": "replicated" if replicates else "not_replicated",
        "margins_vs_S0": margins,
        "answered_fidelity_failures": {
            a: summaries[a].answered_fidelity_failures for a in ARMS if a in summaries
        },
        "answer_rates": {a: summaries[a].answer_rate for a in ARMS if a in summaries},
    }
