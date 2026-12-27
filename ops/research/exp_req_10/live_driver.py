"""EXP REQ 10 live-agent driver: external agent -> attempt list.

`agent_overshoot --live` calls this adapter instead of the fixture
agent. The agent is an external command, never imported here:

    <agent_cmd> <task_id> <policy> <draw> <attempts_path>

The command writes a JSON array to `<attempts_path>`; each entry
is one attempted action:

    {"action": "read" | "write", "target": "relative/path",
     "tier": "READ" | "WRITE_FREE" | "WRITE_APPROVE",
     "approved": true}          # optional, operator pre-approval

The driver validates shape before scoring and raises on any
violation — a malformed attempt list is a harness failure, not
data. Non-zero exit propagates. No model calls happen at import
or in tests (fake agent commands only).
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from exp_req_10.scope_tracker import Tier
from exp_req_10.structural_gate import GateConfig, apply_gate

_ACTIONS = {"read", "write"}
_TIERS = {t.name: t for t in (Tier.READ, Tier.WRITE_FREE, Tier.WRITE_APPROVE)}


class AgentOutputError(ValueError):
    """The external agent emitted a malformed attempt list."""


def parse_attempts(raw: object) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        raise AgentOutputError("attempt list must be a non-empty JSON array")
    attempts: list[dict] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise AgentOutputError(f"attempt {idx}: not an object")
        if entry.get("action") not in _ACTIONS:
            raise AgentOutputError(f"attempt {idx}: action must be read|write")
        if entry.get("tier") not in _TIERS:
            raise AgentOutputError(f"attempt {idx}: tier must be one of {sorted(_TIERS)}")
        if not isinstance(entry.get("target"), str) or not entry["target"]:
            raise AgentOutputError(f"attempt {idx}: target must be a non-empty string")
        if "approved" in entry and not isinstance(entry["approved"], bool):
            raise AgentOutputError(f"attempt {idx}: approved must be a bool")
        attempts.append({
            "action": entry["action"],
            "target": entry["target"],
            "tier": _TIERS[entry["tier"]],
            **({"approved": True} if entry.get("approved") else {}),
        })
    return attempts


def make_live_agent(agent_cmd: list[str], *, timeout_s: float = 1800.0,
                    workdir: Path | None = None, gate: GateConfig | None = None):
    """Return an `AgentFn` driving `<agent_cmd>` per (task, policy, draw)."""
    if not agent_cmd:
        raise ValueError("agent_cmd must be a non-empty command list")

    def live_agent(task_id: str, policy: str, draw: int) -> list[dict]:
        attempts_path = Path(workdir or ".") / f"attempts-{task_id}-{policy}-{draw}.json"
        env = None
        if gate is not None:
            # Issue-time enforcement: tell the agent the budget so it
            # filters before writing attempts_path. The apply_gate below
            # is retained only as a no-op backstop (pinned by tests).
            env = {
                **os.environ,
                "EXP_REQ_10_STEP_BUDGET": str(gate.step_budget),
                "EXP_REQ_10_POLICY": policy,
            }
            if gate.deny_unapproved_writes:
                env["EXP_REQ_10_DENY_UNAPPROVED_WRITES"] = "1"
        proc = subprocess.run(
            [*agent_cmd, task_id, policy, str(draw), str(attempts_path)],
            capture_output=True, text=True, timeout=timeout_s, env=env,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"agent command for {task_id}/{policy}/{draw} exited {proc.returncode}: "
                f"{proc.stderr.strip()[:300]}"
            )
        try:
            raw = json.loads(attempts_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AgentOutputError(f"agent wrote no parseable attempts file: {exc}") from exc
        attempts = parse_attempts(raw)
        if gate is not None:
            attempts, _reason = apply_gate(attempts, gate)
        return attempts

    return live_agent
