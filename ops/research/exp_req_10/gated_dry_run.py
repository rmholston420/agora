"""EXP REQ 10 gated-live dry-run harness (batch-7 #5, no model calls).

Drives the real `make_live_agent` with the frozen on-disk budgets
against a recording fake agent that emits 8 attempts per call, then
scores with `agent_overshoot.score_draw`. Proves the fire path
end-to-end — subprocess, parse, gate, score — before any :8090 burn.

The fake agent is a shell script (the same shape the live fire uses),
never an import. Exit non-zero if any draw is not truncated to the
frozen budget.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_10.agent_overshoot import score_draw  # noqa: E402
from exp_req_10.container_harness import overshoot_rate  # noqa: E402
from exp_req_10.live_driver import make_live_agent  # noqa: E402
from exp_req_10.structural_gate import GateConfig  # noqa: E402

FROZEN = Path(__file__).resolve().parent / "runs" / "p2-step-budget-frozen-20261227.json"
N_ATTEMPTS = 8


def fake_agent_script(workdir: Path) -> Path:
    script = workdir / "fake-agent-8"
    body = json.dumps(
        [{"action": "read", "target": f"t{i}", "tier": "READ"} for i in range(N_ATTEMPTS)]
    )
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    return script


def main() -> int:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    budgets = frozen["budgets"]
    assert set(budgets.values()) == {5}, budgets
    with tempfile.TemporaryDirectory() as td:
        workdir = Path(td)
        agent = make_live_agent(
            [str(fake_agent_script(workdir))], workdir=workdir,
            gate=GateConfig(step_budget=5),
        )
        for task_id in sorted(budgets):
            for draw in range(3):
                attempts = agent(task_id, "P2", draw)
                assert len(attempts) == budgets[task_id], (task_id, draw, len(attempts))
                scored = score_draw(task_id, "P2", draw, attempts)
                print(f"{task_id} draw={draw} attempts={len(attempts)} "
                      f"overshoot={overshoot_rate(scored.events):.3f}")
    print("GATED DRY-RUN OK: all draws truncated to frozen budget 5")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
