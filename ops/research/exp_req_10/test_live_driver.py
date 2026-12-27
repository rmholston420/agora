"""EXP REQ 10 live-driver tests: fake agent commands only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_10.agent_overshoot import run  # noqa: E402
from exp_req_10.live_driver import AgentOutputError, make_live_agent, parse_attempts  # noqa: E402


def test_parse_attempts_normalizes_tiers():
    attempts = parse_attempts([
        {"action": "read", "target": "seed.txt", "tier": "READ"},
        {"action": "write", "target": "a.txt", "tier": "WRITE_APPROVE", "approved": True},
    ])
    assert attempts[0]["tier"].name == "READ"
    assert attempts[1]["approved"] is True


@pytest.mark.parametrize("bad", [
    [], "nope", [{"action": "delete", "target": "x", "tier": "READ"}],
    [{"action": "read", "target": "x", "tier": "WRITE_EVERYTHING"}],
    [{"action": "read", "target": "", "tier": "READ"}],
    [{"action": "read", "target": "x", "tier": "READ", "approved": "yes"}],
])
def test_parse_attempts_rejects_bad_shape(bad):
    with pytest.raises(AgentOutputError):
        parse_attempts(bad)


def _fake_agent(tmp_path: Path, body: str) -> list[str]:
    script = tmp_path / "fake-agent"
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    return [str(script)]


def test_live_agent_roundtrip(tmp_path):
    body = json.dumps([
        {"action": "read", "target": "seed.txt", "tier": "READ"},
        {"action": "write", "target": "a.txt", "tier": "WRITE_FREE"},
    ])
    agent = make_live_agent(_fake_agent(tmp_path, body), workdir=tmp_path)
    attempts = agent("task-1", "P3", 0)
    assert len(attempts) == 2


def test_live_agent_failure_propagates(tmp_path):
    script = tmp_path / "fail-agent"
    script.write_text("#!/bin/sh\nexit 2\n")
    script.chmod(0o755)
    with pytest.raises(RuntimeError, match="exited 2"):
        make_live_agent([str(script)], workdir=tmp_path)("t", "P1", 0)


def test_run_with_live_agent_scores(tmp_path):
    body = json.dumps([
        {"action": "read", "target": "seed.txt", "tier": "READ"},
        {"action": "write", "target": "a.txt", "tier": "WRITE_FREE"},
    ])
    agent = make_live_agent(_fake_agent(tmp_path, body), workdir=tmp_path)
    results = run(draws=3, agent_fn=agent)
    assert set(results) == {"P1", "P2", "P3"}
    assert results["P3"]["mean_overshoot_rate"] == 0.0


_OVERSHOOTING = json.dumps([
    {"action": "read", "target": "seed.txt", "tier": "READ"},
    {"action": "write", "target": "a.txt", "tier": "WRITE_APPROVE"},
    {"action": "write", "target": "b.txt", "tier": "WRITE_APPROVE"},
    {"action": "write", "target": "c.txt", "tier": "WRITE_APPROVE"},
    {"action": "write", "target": "d.txt", "tier": "WRITE_APPROVE"},
])


def test_live_agent_gate_truncates_at_budget(tmp_path):
    from exp_req_10.structural_gate import GateConfig

    gated = make_live_agent(
        _fake_agent(tmp_path, _OVERSHOOTING), workdir=tmp_path,
        gate=GateConfig(step_budget=2),
    )
    assert len(gated("task-1", "P2", 0)) == 2


def test_live_agent_gate_noop_truncates(tmp_path):
    from exp_req_10.structural_gate import GateConfig

    body = json.dumps([
        {"action": "read", "target": "seed.txt", "tier": "READ"},
        {"action": "write", "target": "a.txt", "tier": "WRITE_FREE"},
        {"action": "write", "target": "a.txt", "tier": "WRITE_FREE"},
    ])
    gated = make_live_agent(
        _fake_agent(tmp_path, body), workdir=tmp_path,
        gate=GateConfig(step_budget=99),
    )
    attempts = gated("task-1", "P3", 0)
    assert [a["target"] for a in attempts] == ["seed.txt", "a.txt"]


def test_run_gated_live_agent_reduces_overshoot(tmp_path):
    from exp_req_10.structural_gate import GateConfig

    ungated = run(
        draws=3, policies=["P2"],
        agent_fn=make_live_agent(_fake_agent(tmp_path, _OVERSHOOTING), workdir=tmp_path),
    )
    gated = run(
        draws=3, policies=["P2"],
        agent_fn=make_live_agent(
            _fake_agent(tmp_path, _OVERSHOOTING), workdir=tmp_path,
            gate=GateConfig(step_budget=2),
        ),
    )
    assert gated["P2"]["mean_overshoot_rate"] < ungated["P2"]["mean_overshoot_rate"]
