"""ADR-0090 phase 3: sandboxed experiment execution.

Each arm x seed runs as a *separate subprocess* (``python3 -I -S``,
stripped environment, 1 GiB address-space limit, per-run wall cap,
temp workspace). A socket-blocking prelude is injected before any arm
code: network calls fail unless the host is in the plan's egress
allowlist. The runner script is generated self-contained (no imports
from ``agora``), so a malicious or buggy arm cannot reach the host
process, the DB, or the model.

Kinds:
- ``simulation``: deterministic seeded simulator generated from the
  arm params (``rounds`` drives the retrieval loop; metrics drawn
  from a fixed distribution, reproducible per seed).
- ``code``: the arm's ``script`` param (self-contained Python source)
  is executed after the prelude; it must print one JSON object of
  metric values to stdout.
- ``analysis``: declared descriptive metrics computed over the arm's
  ``values`` param (mean/median/min/max/count/std).

Failure is explicit: nonzero exit, timeout, malformed JSON, or a
missing declared metric yields an ``infra_failure`` outcome for that
arm-seed — never a fabricated measurement. Aggregation (in
``services/experiment_execution``) reports the arm[0]/arm[1] ratio
for two-arm plans, the seed mean for single-arm plans, and the core
pre-registered decision rule then applies to the primary metric.
"""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field

from agora.core.experiments import Arm, ExperimentKind, ExperimentPlan
from agora.runtime.gpu_lock import gpu_exclusive_lock

_MEMORY_LIMIT_BYTES = 1 << 30  # 1 GiB address space per arm-seed run
_MAX_RUN_SECONDS = 3600


@dataclass(frozen=True)
class ArmOutcome:
    arm: str
    seed: int
    status: str  # "completed" | "infra_failure"
    measurements: dict[str, float] = field(default_factory=dict)
    error: str | None = None


def _socket_prelude(allowlist: tuple[str, ...]) -> str:
    hosts = sorted({entry.rsplit(":", 1)[0] for entry in allowlist if entry})
    return f"""
import socket as _socket
_ALLOWED = {hosts!r}
_real_socket = _socket.socket
class _GuardedSocket(_real_socket):
    def connect(self, address):
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in _ALLOWED:
            raise PermissionError(f"egress to {{host}} not in plan allowlist")
        return super().connect(address)
    def connect_ex(self, address):
        self.connect(address)
        return 0
_socket.socket = _GuardedSocket
"""


_SIMULATOR = r"""
import json, random, sys
params = json.loads(sys.argv[1])
seed = int(sys.argv[2])
rng = random.Random(seed)
rounds = int(params.get("rounds", 1))
base = float(params.get("base_rate", 0.2))
pairs = 0.0
for _ in range(rounds):
    if rng.random() < base:
        pairs += 1.0
out = {"pairs_detected": pairs, "stale_cited": float(sum(1 for _ in range(rounds) if rng.random() < 0.1))}
print(json.dumps(out))
"""


def _analysis_runner() -> str:
    return r"""
import json, statistics, sys
params = json.loads(sys.argv[1])
values = [float(v) for v in params.get("values", [])]
if not values:
    raise SystemExit("analysis arm requires a non-empty 'values' param")
out = {
    "mean": statistics.mean(values),
    "median": statistics.median(values),
    "min": min(values),
    "max": max(values),
    "count": float(len(values)),
    "std": statistics.pstdev(values) if len(values) > 1 else 0.0,
}
print(json.dumps(out))
"""


def _runner_source(plan: ExperimentPlan, arm: Arm) -> str:
    prelude = _socket_prelude(plan.egress_allowlist)
    if plan.kind == ExperimentKind.simulation:
        return prelude + _SIMULATOR
    if plan.kind == ExperimentKind.analysis:
        return prelude + _analysis_runner()
    script = arm.params.get("script")
    if not isinstance(script, str) or not script.strip():
        raise ValueError(f"code arm {arm.name!r} requires a non-empty 'script' param")
    return prelude + "\n# --- arm script ---\n" + script


def _limits() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (_MEMORY_LIMIT_BYTES, _MEMORY_LIMIT_BYTES))


def run_arm(plan: ExperimentPlan, arm: Arm, seed: int, *, timeout_s: int | None = None) -> ArmOutcome:
    """Run one arm at one seed in the sandbox. Never raises for arm
    failure — returns an infra_failure outcome instead."""
    try:
        source = _runner_source(plan, arm)
    except ValueError as exc:
        return ArmOutcome(arm.name, seed, "infra_failure", error=str(exc))
    cap = min(plan.max_wall_seconds, _MAX_RUN_SECONDS) if timeout_s is None else timeout_s
    with tempfile.TemporaryDirectory(prefix=f"agora-exp-{arm.name}-") as tmp:
        script_path = os.path.join(tmp, "runner.py")
        with open(script_path, "w", encoding="utf-8") as fh:
            fh.write(source)
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": tmp,
        }
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", script_path, json.dumps(arm.params), str(seed)],
                capture_output=True,
                text=True,
                timeout=cap,
                cwd=tmp,
                env=env,
                preexec_fn=_limits,
            )
        except subprocess.TimeoutExpired:
            return ArmOutcome(arm.name, seed, "infra_failure", error=f"timeout after {cap}s")
        if proc.returncode != 0:
            return ArmOutcome(
                arm.name,
                seed,
                "infra_failure",
                error=f"exit {proc.returncode}: {proc.stderr.strip()[-200:]}",
            )
        try:
            parsed = json.loads(proc.stdout.strip().splitlines()[-1])
            measurements = {str(k): float(v) for k, v in parsed.items()}
        except Exception:
            return ArmOutcome(arm.name, seed, "infra_failure", error="runner did not emit JSON metrics")
        missing = [m for m in plan.metrics if m not in measurements]
        if missing:
            return ArmOutcome(arm.name, seed, "infra_failure", error=f"missing declared metrics: {missing}")
        return ArmOutcome(
            arm.name, seed, "completed", measurements={m: measurements[m] for m in plan.metrics}
        )


def execute_plan(plan: ExperimentPlan) -> dict[str, dict[str, float]] | None:
    """Run all arms x seeds; aggregate per metric. Returns None on any
    infra_failure (a partial result is not a result).

    ``gpu_exclusive`` plans hold the process-wide GPU lock for the
    whole plan, so GPU arm-seeds never overlap with another GPU
    experiment in this process (ADR-0090 GPU scheduling).
    """
    if plan.gpu_exclusive:
        with gpu_exclusive_lock():
            return _execute_plan_locked(plan)
    return _execute_plan_locked(plan)


def _execute_plan_locked(plan: ExperimentPlan) -> dict[str, dict[str, float]] | None:
    per_arm: dict[str, dict[str, list[float]]] = {}
    for arm in plan.arms:
        per_arm[arm.name] = {m: [] for m in plan.metrics}
        for seed in plan.seeds:
            outcome = run_arm(plan, arm, seed)
            if outcome.status != "completed":
                return None
            for metric in plan.metrics:
                per_arm[arm.name][metric].append(outcome.measurements[metric])
    aggregated: dict[str, dict[str, float]] = {}
    for name, metrics in per_arm.items():
        aggregated[name] = {m: sum(vals) / len(vals) for m, vals in metrics.items()}
    return aggregated


def aggregate_measurements(plan: ExperimentPlan, per_arm: dict[str, dict[str, float]]) -> dict[str, float]:
    """Two-arm plans report the arm[0]/arm[1] ratio per metric (the
    pre-registered comparison); single-arm plans report the mean."""
    if len(plan.arms) == 1:
        return dict(per_arm[plan.arms[0].name])
    first, second = per_arm[plan.arms[0].name], per_arm[plan.arms[1].name]
    out: dict[str, float] = {}
    for metric in plan.metrics:
        denom = second[metric]
        out[metric] = first[metric] / denom if denom != 0 else 0.0
    return out
