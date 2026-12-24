"""EXP REQ 04 — real gold-passage registration from the frozen corpus.

Replaces the ``gold-*`` placeholder IDs in phase15.TASKS with real
``p-XXXX`` IDs from ``docs/research/exp-req-08-corpus/passages.jsonl``
(477 passages, built 2026-12-22, OpenAlex). Gold selection is
deterministic (keyword scoring over title+abstract, stable tie-break
by passage id) so the registration is reproducible from the frozen
corpus alone — pre-registered, never in the prompt.

The unanswerable task (asteroid-mining ETF) keeps an empty gold set:
its correct behaviour is abstention, and any citation is a fidelity
failure.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from exp_req_04.phase15 import TASKS, Task

REPO = Path(__file__).resolve().parents[3]
CORPUS_PATH = REPO / "docs" / "research" / "exp-req-08-corpus" / "passages.jsonl"

# Per-task topical terms; a passage scores by term hits in
# title + abstract. Keep this list as the pre-registration record.
TASK_TERMS: dict[str, tuple[str, ...]] = {
    "debate-factuality": (
        "multi-agent debate",
        "multiagent debate",
        "factuality",
        "debate",
        "reasoning",
        "language models",
    ),
    "surface-code-threshold": (
        "surface code",
        "threshold",
        "decoder",
        "error rate",
        "quantum",
    ),
}


@dataclass(frozen=True)
class Passage:
    pid: str
    title: str
    abstract: str


def load_corpus(path: Path = CORPUS_PATH) -> list[Passage]:
    passages: list[Passage] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            passages.append(
                Passage(pid=d["id"], title=d.get("title", ""), abstract=d.get("abstract", ""))
            )
    return passages


def select_gold(
    task_id: str, passages: list[Passage], n: int = 2
) -> tuple[str, ...]:
    """Top-n passages by deterministic keyword score for a task."""
    terms = TASK_TERMS.get(task_id)
    if not terms:
        return ()
    scored: list[tuple[int, str]] = []
    for p in passages:
        haystack = (p.title + " " + p.abstract).lower()
        score = sum(haystack.count(term) for term in terms)
        if score:
            scored.append((score, p.pid))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return tuple(pid for _, pid in scored[:n])


def real_tasks(path: Path = CORPUS_PATH) -> tuple[Task, ...]:
    """phase15.TASKS with placeholder gold IDs replaced by real ones."""
    passages = load_corpus(path)
    out: list[Task] = []
    for task in TASKS:
        if not task.answerable:
            out.append(task)
        else:
            out.append(
                Task(
                    task_id=task.task_id,
                    question=task.question,
                    answerable=True,
                    gold_passage_ids=select_gold(task.task_id, passages),
                )
            )
    return tuple(out)
