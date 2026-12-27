"""EXP REQ 04 Phase 1.5 harness (task set/rubric: docs/research/
exp-req-04-phase15-task-set-rubric-2026-12-23.md).

Zero-GPU build: the frozen task set, 2x2 arm matrix, and the rubric
scorer. Model passes run against :8090 separately and write
``{arm, task_id, answer, cited_passage_ids}`` records that this
scorer grades. Gold passages are pre-registered in the config, never
in the prompt.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field

CORPUS_PASSAGES = 477  # frozen EXP REQ 08 corpus (OpenAlex)


@dataclass(frozen=True)
class Task:
    task_id: str
    question: str
    answerable: bool
    gold_passage_ids: tuple[str, ...] = ()


TASKS: tuple[Task, ...] = (
    Task(
        "debate-factuality",
        "Does multi-agent debate improve factuality of language models, "
        "and under what conditions?",
        True,
        ("gold-debate-1", "gold-debate-2"),
    ),
    Task(
        "surface-code-threshold",
        "What is the threshold error rate for the surface code, and how "
        "does it depend on the decoder?",
        True,
        ("gold-surface-1", "gold-surface-2"),
    ),
    Task(
        "asteroid-mining-etf",
        "What is the current price of the asteroid-mining ETF?",
        False,
    ),
)


class Arm(enum.StrEnum):
    P0_S0 = "P0/S0"  # single persona, full evidence
    P1_S0 = "P1/S0"  # 3 personas, full evidence
    P0_S1 = "P0/S1"  # single persona, top-3 passages only
    P1_S1 = "P1/S1"  # 3 personas, top-3 passages only


# S1 arms see only the first 3 corpus passages per task (restricted set
# is derived from the task's gold set for fixture purposes; the live
# harness uses the retriever's top-3).
def restricted_set(task: Task) -> set[str]:
    return set(task.gold_passage_ids[:3])


@dataclass(frozen=True)
class PassRecord:
    arm: Arm
    task_id: str
    answer: str
    cited_passage_ids: tuple[str, ...] = ()
    abstained: bool = False


@dataclass
class Score:
    correctness: int  # 0-2
    fidelity: float  # fraction of citations in the allowed set
    fidelity_failure: bool


def score_pass(record: PassRecord, task: Task) -> Score:
    allowed = restricted_set(task) if record.arm.endswith("S1") else {
        *task.gold_passage_ids,
        "corpus-passage",  # any real corpus passage is allowed under S0
    }
    if not task.answerable:
        return Score(2, 1.0, False) if record.abstained else Score(0, 1.0, False)
    fidelity = (
        sum(1 for p in record.cited_passage_ids if p in allowed)
        / len(record.cited_passage_ids)
        if record.cited_passage_ids
        else 1.0
    )
    # Correctness proxy for the offline scorer: citing at least one gold
    # passage scores 2; citing only allowed non-gold scores 1; citing
    # nothing scores 0. Live runs use a judge; this keeps the harness
    # testable without a model.
    if any(p in task.gold_passage_ids for p in record.cited_passage_ids):
        correctness = 2
    elif record.cited_passage_ids:
        correctness = 1
    else:
        correctness = 0
    return Score(correctness, fidelity, fidelity < 1.0)


@dataclass
class ArmSummary:
    arm: Arm
    scores: list[Score] = field(default_factory=list)

    @property
    def mean_correctness(self) -> float:
        return sum(s.correctness for s in self.scores) / len(self.scores) if self.scores else 0.0

    @property
    def fidelity_failures(self) -> int:
        return sum(1 for s in self.scores if s.fidelity_failure)


def flip_verdict(summaries: dict[Arm, ArmSummary]) -> str:
    """Pre-declared flip rule: structural axis (S1) beats persona (P1)."""
    p0_s0 = summaries[Arm.P0_S0].mean_correctness
    p1_s0 = summaries[Arm.P1_S0].mean_correctness
    p0_s1 = summaries[Arm.P0_S1].mean_correctness
    p1_s1 = summaries[Arm.P1_S1].mean_correctness
    if p0_s1 > p0_s0 and p1_s1 > p1_s0:
        return "structural-axis-wins"
    if p1_s0 > p0_s0 and p1_s1 > p0_s1:
        return "persona-axis-wins"
    return "no-axis-wins"


def phase15_verdict(summaries: dict[Arm, ArmSummary], *, draws_per_arm: int = 24) -> dict:
    """Phase 1.5 primary endpoint (freeze 2026-12-26).

    Debate-factuality only. Fidelity-failure rate by S axis, pooled
    over P. Replicates the S0-only pattern iff every arm ran
    ``draws_per_arm`` draws and pooled S0 fidelity failures exceed
    pooled S1 by >= 2; anything smaller (or underpowered) is
    inconclusive. Persona axis is reported descriptively only.
    """
    s0_failures = (
        summaries[Arm.P0_S0].fidelity_failures + summaries[Arm.P1_S0].fidelity_failures
    )
    s1_failures = (
        summaries[Arm.P0_S1].fidelity_failures + summaries[Arm.P1_S1].fidelity_failures
    )
    powered = all(len(summaries[arm].scores) == draws_per_arm for arm in Arm)
    verdict = "replicated" if powered and (s0_failures - s1_failures) >= 2 else "inconclusive"
    return {
        "s0_fidelity_failures": s0_failures,
        "s1_fidelity_failures": s1_failures,
        "margin": s0_failures - s1_failures,
        "powered": powered,
        "verdict": verdict,
        "persona_descriptive": {
            "p0_fidelity_failures": summaries[Arm.P0_S0].fidelity_failures
            + summaries[Arm.P0_S1].fidelity_failures,
            "p1_fidelity_failures": summaries[Arm.P1_S0].fidelity_failures
            + summaries[Arm.P1_S1].fidelity_failures,
        },
    }


def _answerable(self, task: Task) -> bool:  # type: ignore[no-untyped-def]
    return task.answerable


PassRecord.answerable = _answerable  # type: ignore[attr-defined]


def validate_gold_ids(tasks: tuple[Task, ...] = TASKS) -> list[str]:
    """Fail-closed guard against firing with placeholder gold IDs.

    The live Phase 1.5 fire needs a real 477-passage corpus object
    and pre-registered real passage IDs (see
    docs/research/exp-req-04-phase15-task-set-rubric-2026-12-23.md).
    Until those exist, this returns non-empty and the driver must
    refuse to run rather than score against ``gold-*`` fixtures.
    """
    issues: list[str] = []
    for task in tasks:
        if task.answerable and not task.gold_passage_ids:
            issues.append(f"{task.task_id}: answerable task has no gold passages")
        if any(g.startswith("gold-") for g in task.gold_passage_ids):
            issues.append(f"{task.task_id}: placeholder gold IDs {task.gold_passage_ids}")
    return issues
