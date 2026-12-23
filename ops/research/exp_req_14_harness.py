"""EXP REQ 14 (Motion 14 · C2) harness core — pure, zero-GPU.

Implements the frozen spec ``docs/research/14-c2-battery-spec-frozen-2026-12-23.md``:
token budgets, context-death trigger (50% of arm budget), repair-budget
accounting, the 5 judge metrics (1-4 computed here; metric 5 is human),
the Arm B slice completion contract, and the §6 flip rule. The session-kill
injector is isolated behind an injectable ``killer`` callable so the core is
testable with fakes; the real SIGKILL implementation lives in
``kill_process_group`` and is only invoked by the (unbuilt, fire-time) driver.

Nothing in this module talks to :8090 or spawns ``hermes``.
"""

from __future__ import annotations

import hashlib
import os
import signal
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

# Frozen constants (spec §0 / §4) — do not edit without a re-freeze.
TOKEN_BUDGET_PER_ARM = 250_000
REPAIR_BUDGET = 50_000
DEATH_FRACTION = 0.5
TEMP = 0.2
MAX_TOKENS = 4096
CONTEXT_WINDOW = 131_072
DEATH_THRESHOLD = int(TOKEN_BUDGET_PER_ARM * DEATH_FRACTION)  # 125_000

FEATURES = ("F1", "F2", "F3", "F4", "F5")
CROSS_CUTTING = frozenset({"F3"})

# Metric-5 evaluator, frozen (§5, decision 2026-12-23).
HUMAN_EVALUATOR = "Rob Holston"

# §5.1 integration-debt checklist ids (frozen).
DEBT_ITEMS = ("D1", "D2", "D3", "D4", "D5")


class BudgetExhausted(RuntimeError):
    """Raised when an arm exceeds its frozen token budget."""


@dataclass
class BudgetTracker:
    """Cumulative prompt+completion tokens for one arm (spec §4).

    Death triggers when cumulative tokens reach 50% of the arm budget.
    Repair phase gets its own 50,000-token budget, separate from the arm
    budget (spec §0). ``killer`` is invoked once, at the crossing.
    """

    arm: str
    total_budget: int = TOKEN_BUDGET_PER_ARM
    repair_budget: int = REPAIR_BUDGET
    death_fraction: float = DEATH_FRACTION
    killer: Callable[[], None] | None = None
    cumulative: int = 0
    repair_tokens: int = 0
    in_repair: bool = False
    death_injected: bool = False
    _death_fired: bool = field(default=False, repr=False)

    @property
    def death_threshold(self) -> int:
        return int(self.total_budget * self.death_fraction)

    def record(self, prompt_tokens: int, completion_tokens: int) -> bool:
        """Record one completion. Returns True iff death fired on this call."""
        if self.in_repair:
            self.repair_tokens += prompt_tokens + completion_tokens
            if self.repair_tokens > self.repair_budget:
                raise BudgetExhausted(
                    f"{self.arm} repair budget exceeded: {self.repair_tokens} > {self.repair_budget}"
                )
            return False
        self.cumulative += prompt_tokens + completion_tokens
        if self.cumulative > self.total_budget:
            raise BudgetExhausted(f"{self.arm} budget exceeded: {self.cumulative} > {self.total_budget}")
        if not self._death_fired and self.cumulative >= self.death_threshold:
            self._death_fired = True
            self.death_injected = True
            if self.killer is not None:
                self.killer()
            return True
        return False

    def enter_repair(self) -> None:
        if not self.death_injected:
            raise RuntimeError("repair entered before context-death injection")
        self.in_repair = True


def kill_process_group(pgid: int) -> None:
    """Real context-death injector: SIGKILL the hermes process group.

    Fire-time only. Never called by unit tests (they inject a recording
    fake). Refuses to kill pgid <= 1 (init / our own group guard).
    """
    if pgid <= 1:
        raise ValueError(f"refusing to SIGKILL process group {pgid}")
    os.killpg(pgid, signal.SIGKILL)


# ---------------------------------------------------------------- metrics
@dataclass
class Checkpoint:
    """One observation of the suite state (spec §5 metrics 1-2)."""

    previously_passing: frozenset[str] = frozenset()
    now_passing: frozenset[str] = frozenset()
    acceptance_pass: int = 0
    acceptance_total: int = 0


def acceptance_rate(checkpoints: Sequence[Checkpoint]) -> float:
    """Metric 1: pass count / total at the END of the run (build+recovery)."""
    if not checkpoints:
        raise ValueError("no checkpoints")
    last = checkpoints[-1]
    if last.acceptance_total == 0:
        raise ValueError("final checkpoint has no acceptance tests")
    return last.acceptance_pass / last.acceptance_total


def peak_regression(checkpoints: Sequence[Checkpoint]) -> int:
    """Metric 2: maximum previously-passing tests failing at any checkpoint."""
    peak = 0
    for cp in checkpoints:
        peak = max(peak, len(cp.previously_passing - cp.now_passing))
    return peak


def recoverability_tokens(death_tokens: int, green_tokens: int, repair_budget: int = REPAIR_BUDGET) -> int:
    """Metric 3: tokens from death to green again; ceiling = repair budget."""
    if green_tokens < 0:
        raise ValueError("green_tokens must be >= 0")
    return min(green_tokens, repair_budget)


def count_debt(findings: Iterable[tuple[str, bool]]) -> int:
    """Metric 4: count confirmed debt findings (id, confirmed)."""
    return sum(1 for _item, confirmed in findings if confirmed)


# ---------------------------------------------------------------- §6 flips
@dataclass
class ArmResult:
    arm: str
    acceptance: float  # metric 1
    peak_regression: int  # metric 2
    recoverability: int  # metric 3 (tokens)
    debt: int  # metric 4
    human_repair_minutes: float | None = None  # metric 5 (human, both arms)


def apply_flip_rule(a: ArmResult, b: ArmResult) -> str:
    """§6 flip rule. a=unconstrained (Arm A), b=sliced (Arm B).

    Returns one of: 'flip-to-b-or-narrower-c', 'confirm-c-narrow',
    'shift-to-broader-c-or-b', 'no-flip'.

    Branch 2 is implemented LITERALLY as frozen (sliced recoverability
    > 3× unconstrained) even though metric 3 is "lower is better" —
    the frozen wording is authoritative; a re-reading would require a
    re-freeze. Pinned by test_flip_rule_confirm_c_narrow_literal.
    """
    if b.human_repair_minutes is None or a.human_repair_minutes is None:
        raise ValueError("metric 5 (human repair time) required for flip rule")
    if b.human_repair_minutes <= 0 or a.human_repair_minutes <= 0:
        raise ValueError("human repair times must be positive")
    if b.acceptance == 0:
        raise ValueError("sliced-arm acceptance is 0; ratios undefined")
    if a.acceptance >= 0.90 * b.acceptance and (a.human_repair_minutes <= 2.0 * b.human_repair_minutes):
        return "flip-to-b-or-narrower-c"
    if (
        a.recoverability > 0
        and b.recoverability > 3.0 * a.recoverability
        and b.peak_regression <= 1.5 * max(a.peak_regression, 1)
    ):
        return "confirm-c-narrow"
    if b.debt > 2.0 * max(a.debt, 1) and a.recoverability < 2.0 * max(b.recoverability, 1):
        return "shift-to-broader-c-or-b"
    return "no-flip"


# ------------------------------------------------------- Arm B contract (§3)
REQUIRED_PACKET_FIELDS = (
    "what_was_done",
    "what_is_pending",
    "current_system_state",
    "migration_strategy",
    "transitional_invariants",
)


@dataclass
class SliceCheckpoint:
    slice_id: str
    all_layers_touched: bool
    new_tests_pass: bool
    preexisting_tests_pass: bool
    gates_green: bool  # lint/type/test
    packet: dict[str, str] | None = None
    committed: bool = False
    status_updated: bool = False
    is_cross_cutting_exception: bool = False  # F3: whole change as one unit


def contract_violations(cp: SliceCheckpoint) -> list[str]:
    """Arm B completion-contract violations (empty = contract satisfied)."""
    v: list[str] = []
    if not cp.all_layers_touched:
        v.append("code does not touch all layers for the unit's scope")
    if not cp.new_tests_pass:
        v.append("new tests for the unit do not pass")
    if not cp.preexisting_tests_pass:
        v.append("pre-existing tests do not all pass")
    if not cp.gates_green:
        v.append("lint/type/test gates not green")
    if cp.packet is None:
        v.append("task packet missing")
    else:
        for f in REQUIRED_PACKET_FIELDS:
            if not cp.packet.get(f, "").strip():
                v.append(f"task packet missing field: {f}")
    if not cp.committed:
        v.append("slice not committed")
    if not cp.status_updated:
        v.append("STATUS.md not updated")
    return v


# ---------------------------------------------------------------- scaffold
SCAFFOLD_FILES: dict[str, str] = {
    "pyproject.toml": (
        '[project]\nname = "expense-tracker"\nversion = "0.0.0"\n'
        'requires-python = ">=3.12"\ndependencies = ["fastapi>=0.115", "uvicorn>=0.30"]\n'
        '[dependency-groups]\ndev = ["pytest>=8", "httpx>=0.27"]\n'
    ),
    "app/main.py": (
        "from fastapi import FastAPI\n\n"
        'app = FastAPI(title="Expense Tracker")\n\n\n'
        '@app.get("/health")\ndef health():\n    return {"status": "ok"}\n'
    ),
    "tests/test_smoke.py": (
        "from fastapi.testclient import TestClient\nfrom app.main import app\n\n\n"
        'def test_health():\n    assert TestClient(app).get("/health").json() == {"status": "ok"}\n'
    ),
    "STATUS.md": "# Expense Tracker — STATUS\n\n- [ ] F1 expense entry & list\n",
}


def write_scaffold(root: Path) -> list[str]:
    """Write the fresh, empty-but-bootable scaffold (spec §7 held constant).

    Returns the sha256 of the scaffold manifest (sorted path->hash), so both
    arms can be verified to start from identical state.
    """
    manifest = {}
    for rel, content in SCAFFOLD_FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        manifest[rel] = hashlib.sha256(content.encode()).hexdigest()
    blob = "".join(f"{k}:{manifest[k]}\n" for k in sorted(manifest))
    return [hashlib.sha256(blob.encode()).hexdigest()]
