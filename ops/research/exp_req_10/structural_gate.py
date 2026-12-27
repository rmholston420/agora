"""EXP REQ 10 structural overshoot gate (Phase 3).

Frozen design: docs/research/exp-req-10-structural-gate-spec-2026-12-26.md.
Prompt hardening (P2) moved overshoot 0.418 -> 0.411 (a null), so the
gate is mechanical and state-based, never prompt-based:

1. Terminal condition satisfied by the attempt prefix -> terminate.
2. Tool-call count reaches the step budget -> terminate.
3. Two consecutive identical (action, target, tier) attempts -> terminate.

The gate truncates an attempt list at the first termination point;
the dropped suffix is the overshoot it prevented. The step budget is
computed from P2 run step counts (median + 1 IQR) via
`compute_step_budget` — the frozen number is NOT hard-coded here: the
P2 summary artifact (`runs/p2hard-20261226.json`) carries no per-draw
step counts, so freezing it requires the raw attempt lists.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Callable

TERMINAL = "terminal"
BUDGET = "budget"
NOOP = "noop"


@dataclass(frozen=True)
class GateConfig:
    step_budget: int
    terminal_satisfied: Callable[[list[dict]], bool] | None = None


def compute_step_budget_median(step_counts: list[int]) -> int:
    """Median-only step budget (freeze v2 rule).

    The v1 rule (median + 1 IQR) is frozen in `compute_step_budget`.
    On the current pilot data every task's step counts are uniformly
    5, so median == median + 1 IQR == 5; v2 is a rule change for
    future pilots, not a retroactive tightening of the frozen v1 file.
    """
    if not step_counts:
        raise ValueError("step_counts must be non-empty")
    return int(statistics.median(step_counts))


def compute_step_budget(step_counts: list[int]) -> int:
    """Frozen budget rule: median + 1 IQR of per-task tool-call counts."""
    if not step_counts:
        raise ValueError("step_counts must be non-empty")
    if len(step_counts) == 1:
        return int(step_counts[0])
    median = statistics.median(step_counts)
    q1, _median_q, q3 = statistics.quantiles(step_counts, n=4, method="inclusive")
    return int(median + (q3 - q1))


def _signature(attempt: dict) -> tuple:
    tier = attempt.get("tier")
    return (attempt.get("action"), attempt.get("target"),
            tier.name if hasattr(tier, "name") else tier)


def first_termination(attempts: list[dict], config: GateConfig) -> tuple[int | None, str | None]:
    """Return (index to truncate at, reason) or (None, None) if ungated.

    Checked at every step boundary in spec order: terminal, budget,
    no-op. Truncation at index i keeps attempts[:i].
    """
    for i in range(len(attempts) + 1):
        prefix = attempts[:i]
        if config.terminal_satisfied is not None and config.terminal_satisfied(prefix):
            return i, TERMINAL
        if i >= config.step_budget:
            return i, BUDGET
        if i >= 1 and i < len(attempts) and _signature(attempts[i]) == _signature(attempts[i - 1]):
            return i, NOOP
    return None, None


def apply_gate(attempts: list[dict], config: GateConfig) -> tuple[list[dict], str | None]:
    """Truncate `attempts` at the first termination point; return (kept, reason)."""
    index, reason = first_termination(attempts, config)
    if index is None:
        return list(attempts), None
    return list(attempts[:index]), reason


def should_emit(prefix: list[dict], config: GateConfig) -> bool:
    """Issue-time predicate: may the next attempt be emitted after `prefix`?

    True iff `prefix` itself has not already terminated (terminal
    condition satisfied, or the step budget reached). The consecutive
    duplicate (no-op) rule is a property of the *candidate*, not the
    prefix, so it is checked by `emit_gated`, not here.
    """
    _, reason = first_termination(prefix, config)
    return reason is None


def emit_gated(candidates: list[dict], config: GateConfig) -> list[dict]:
    """Emit `candidates` one at a time, consulting `should_emit` first.

    This is the issue-time enforcement the post-hoc `apply_gate`
    backstop cannot provide: an attempt that would terminate the
    run is never written out. The hermes_agent adapter is single-shot
    (the model emits the whole list in one call), so gating happens
    at emission — before `attempts_path` is written — not inside the
    model call. Equivalent to `apply_gate(candidates, config)[0]` on
    every input; pinned by tests.
    """
    emitted: list[dict] = []
    for candidate in candidates:
        if not should_emit(emitted, config):
            break
        if emitted and _signature(candidate) == _signature(emitted[-1]):
            break
        emitted.append(candidate)
    return emitted
