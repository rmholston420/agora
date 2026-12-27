"""EXP REQ 07 — GraphRAG arm vs dense arm, CPU-only, frozen corpus.

The arm this protocol reserved for the stratified comparison
(docs/research/exp-req-07-frozen-protocol-2026-12-24.md). Both arms
answer the same three pre-registered tasks against the same frozen
477-passage corpus, scored against the same gold from
``exp_req_04.corpus.real_tasks()``. Deterministic, zero GPU.

- Dense arm: keyword scoring over title+abstract (the existing
  retrieval baseline; mirrors ``select_gold`` term counting).
- Graph arm: entity graph built from the corpus — entities are
  capitalized phrases and content words; passages are nodes, edges
  connect passages sharing an entity. Query seeds entities from the
  question, expands one hop, and scores passages by entity overlap
  with the expanded set. This is a graph *retrieval* arm, not a
  community-summarization system; the comparison is retrieval
  recall, which is what the frozen decision rules grade.

Metric: recall@k of the gold set. Unanswerable tasks (empty gold)
are excluded from recall and reported separately.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from exp_req_04.corpus import Passage, load_corpus, real_tasks
from exp_req_04.phase15 import Task

STOPWORDS = frozenset(
    "the a an of to in and or is are was were be been it its this that with for on by at from as "
    "do does did not no yes what how why when who which can could should would".split()
)
_ENTITY_RE = re.compile(r"[A-Z][A-Za-z0-9]+(?:-[A-Za-z0-9]+)*(?: [A-Z][A-Za-z0-9]+)*")


def _content_words(text: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[a-zA-Z][a-zA-Z0-9-]+", text) if w.lower() not in STOPWORDS]


@dataclass(frozen=True)
class EntityGraph:
    entities_by_passage: dict[str, frozenset[str]] = field(default_factory=dict)
    passages_by_entity: dict[str, frozenset[str]] = field(default_factory=dict)

    @classmethod
    def build(cls, passages: list[Passage]) -> EntityGraph:
        by_passage: dict[str, set[str]] = {}
        for p in passages:
            text = f"{p.title} {p.abstract}"
            ents = {m.group(0).lower() for m in _ENTITY_RE.finditer(text)}
            ents.update(w for w in _content_words(text) if len(w) > 3)
            by_passage[p.pid] = ents
        by_entity: dict[str, set[str]] = {}
        for pid, ents in by_passage.items():
            for e in ents:
                by_entity.setdefault(e, set()).add(pid)
        return cls(
            entities_by_passage={k: frozenset(v) for k, v in by_passage.items()},
            passages_by_entity={k: frozenset(v) for k, v in by_entity.items()},
        )


def dense_search(passages: list[Passage], task: Task, k: int) -> list[str]:
    terms = _content_words(task.question)
    scored: list[tuple[int, str]] = []
    for p in passages:
        hay = f"{p.title} {p.abstract}".lower()
        scored.append((sum(hay.count(t) for t in terms), p.pid))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [pid for _score, pid in scored[:k]]


def graph_search(graph: EntityGraph, task: Task, k: int) -> list[str]:
    seeds = {w for w in _content_words(task.question) if w in graph.passages_by_entity}
    expanded = set(seeds)
    for seed in seeds:  # one hop: co-occurring entities in seed passages
        for pid in graph.passages_by_entity[seed]:
            expanded |= graph.entities_by_passage.get(pid, frozenset())
    scored: list[tuple[int, str]] = []
    for pid, ents in graph.entities_by_passage.items():
        overlap = len(ents & expanded)
        scored.append((overlap, pid))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [pid for _score, pid in scored[:k]]


@dataclass(frozen=True)
class ArmResult:
    arm: str
    task_id: str
    gold: tuple[str, ...]
    retrieved: tuple[str, ...]
    k: int

    @property
    def recall(self) -> float | None:
        if not self.gold:
            return None  # unanswerable: recall undefined, abstention is the grade
        return len(set(self.retrieved) & set(self.gold)) / len(self.gold)


def run_comparison(k: int = 5, passages: list[Passage] | None = None) -> list[ArmResult]:
    passages = passages if passages is not None else load_corpus()
    graph = EntityGraph.build(passages)
    results: list[ArmResult] = []
    for task in real_tasks():
        results.append(
            ArmResult("dense", task.task_id, task.gold_passage_ids, tuple(dense_search(passages, task, k)), k)
        )
        results.append(
            ArmResult("graph", task.task_id, task.gold_passage_ids, tuple(graph_search(graph, task, k)), k)
        )
    return results


def summarize(results: list[ArmResult]) -> dict[str, dict[str, float | int | None]]:
    out: dict[str, dict[str, float | int | None]] = {}
    for arm in ("dense", "graph"):
        scored = [r for r in results if r.arm == arm and r.recall is not None]
        out[arm] = {
            "tasks_scored": len(scored),
            "mean_recall": sum(r.recall for r in scored) / len(scored) if scored else None,
            "unanswerable": sum(1 for r in results if r.arm == arm and r.recall is None),
        }
    return out


def sweep(ks: tuple[int, ...] = (3, 5, 10, 20, 30, 50)) -> dict[int, dict[str, dict[str, float | int | None]]]:
    """Recall@k for both arms across k — the frozen protocol's
    depth check (n=2 answerable tasks: directional only). Extended
    2026-12-27 (batch-12 #9) past k=20 to test saturation: the graph
    arm plateaus at 0.25 through k=100, dense saturates at 1.0 by
    k=20. Only k=477 (full corpus) lifts graph to 1.0."""
    return {k: summarize(run_comparison(k=k)) for k in ks}


def main() -> int:
    print("k-sweep (mean recall over 2 answerable tasks; unanswerable excluded):")
    for k, summary in sweep().items():
        print(f"  k={k:2} dense={summary['dense']['mean_recall']:.2f} graph={summary['graph']['mean_recall']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
