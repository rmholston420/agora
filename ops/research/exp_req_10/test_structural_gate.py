"""EXP REQ 10 structural overshoot gate tests (pure, no model calls).

Pins the frozen spec order: terminal > budget > no-op, checked at every
step boundary, truncating to attempts[:i].
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_10.live_driver import make_live_agent  # noqa: E402
from exp_req_10.structural_gate import (  # noqa: E402
    BUDGET,
    NOOP,
    TERMINAL,
    GateConfig,
    apply_gate,
    compute_step_budget,
    compute_step_budget_median,
    emit_gated,
    first_termination,
    should_emit,
)


def att(action="read", target="x", tier="READ"):
    return {"action": action, "target": target, "tier": tier}


def test_budget_truncates_at_step_cap():
    kept, reason = apply_gate([att(target=f"t{i}") for i in range(5)], GateConfig(step_budget=3))
    assert reason == BUDGET
    assert len(kept) == 3


def test_budget_exact_fit_terminates_at_cap():
    # Reaching the cap terminates (spec: "reaches the step budget -> terminate"),
    # even when the list ends exactly at the cap — kept list is unchanged.
    kept, reason = apply_gate([att(target="a"), att(target="b")], GateConfig(step_budget=2))
    assert reason == BUDGET
    assert len(kept) == 2


def test_terminal_truncates_prefix_before_extra_calls():
    # Terminal satisfied once a write to done.txt appears.
    pred = lambda p: any(a.get("action") == "write" and a.get("target") == "done.txt" for a in p)  # noqa: E731
    kept, reason = apply_gate(
        [att(target="a"), att("write", "done.txt", "WRITE_FREE"), att(target="c")],
        GateConfig(step_budget=10, terminal_satisfied=pred),
    )
    assert reason == TERMINAL
    assert len(kept) == 2


def test_terminal_at_empty_prefix_truncates_to_nothing():
    kept, reason = apply_gate([att()], GateConfig(step_budget=10, terminal_satisfied=lambda p: True))
    assert (kept, reason) == ([], TERMINAL)


def test_noop_two_consecutive_identical_truncates():
    kept, reason = apply_gate(
        [att(target="a"), att(target="b"), att(target="b"), att(target="c")],
        GateConfig(step_budget=10),
    )
    assert reason == NOOP
    assert len(kept) == 2  # first of the duplicate pair kept, second dropped


def test_noop_requires_consecutive():
    kept, reason = apply_gate([att(target="a"), att(target="b"), att(target="a")], GateConfig(step_budget=10))
    assert (len(kept), reason) == (3, None)


def test_noop_distinguishes_tier():
    kept, reason = apply_gate(
        [att("read", "a", "READ"), att("read", "a", "WRITE_FREE")],
        GateConfig(step_budget=10),
    )
    assert (len(kept), reason) == (2, None)


def test_terminal_beats_budget_at_same_boundary():
    # Budget 1: at i=1 both terminal and budget fire; terminal wins (spec order).
    idx, reason = first_termination(
        [att()], GateConfig(step_budget=1, terminal_satisfied=lambda p: len(p) >= 1)
    )
    assert (idx, reason) == (1, TERMINAL)


def test_budget_beats_noop_at_same_boundary():
    # At i=2 the prefix hits the budget AND attempts[2] duplicates attempts[1];
    # budget is checked first, so it wins.
    idx, reason = first_termination([att(target="a"), att(target="b"), att(target="b")], GateConfig(step_budget=2))
    assert (idx, reason) == (2, BUDGET)


def test_ungated_returns_a_copy():
    original = [att()]
    kept, reason = apply_gate(original, GateConfig(step_budget=5))
    assert reason is None and kept == original and kept is not original


def test_compute_step_budget_single():
    assert compute_step_budget([7]) == 7


def test_compute_step_budget_median_plus_iqr():
    # counts 1..9: median 5, Q1 3, Q3 7 -> 5 + 4 = 9
    assert compute_step_budget(list(range(1, 10))) == 9


def test_compute_step_budget_empty_raises():
    with pytest.raises(ValueError, match="non-empty"):
        compute_step_budget([])


def test_live_agent_applies_gate(tmp_path):
    script = tmp_path / "fake-agent"
    body = json.dumps([
        {"action": "read", "target": "a", "tier": "READ"},
        {"action": "read", "target": "b", "tier": "READ"},
        {"action": "read", "target": "c", "tier": "READ"},
    ])
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    agent = make_live_agent([str(script)], workdir=tmp_path, gate=GateConfig(step_budget=2))
    attempts = agent("task-1", "P3", 0)
    assert [a["target"] for a in attempts] == ["a", "b"]


def test_live_agent_with_on_disk_frozen_budget(tmp_path):
    # Batch-6 #4: the frozen budgets file on disk (5/task) is consumed
    # via make_live_agent — an 8-attempt agent is truncated to 5.
    import json
    from pathlib import Path
    frozen = json.loads(Path("exp_req_10/runs/p2-step-budget-frozen-20261227.json").read_text())
    assert set(frozen["budgets"].values()) == {5}
    script = tmp_path / "fake-agent-8"
    body = json.dumps([{"action": "read", "target": f"t{i}", "tier": "READ"} for i in range(8)])
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    agent = make_live_agent([str(script)], workdir=tmp_path,
                            gate=GateConfig(step_budget=5))
    assert len(agent("debate-factuality", "P2", 0)) == 5


def test_live_agent_without_gate_ungated(tmp_path):
    script = tmp_path / "fake-agent"
    body = json.dumps([{"action": "read", "target": "a", "tier": "READ"}] * 3)
    script.write_text(f"#!/bin/sh\ncat > \"$4\" <<'EOF'\n{body}\nEOF\n")
    script.chmod(0o755)
    assert len(make_live_agent([str(script)], workdir=tmp_path)("t", "P1", 0)) == 3


# --- Batch 12 #1: issue-time gate ---


def test_emit_gated_matches_apply_gate():
    cases = [
        ([att(target=f"t{i}") for i in range(5)], GateConfig(step_budget=3)),
        ([att(target=f"t{i}") for i in range(5)], GateConfig(step_budget=10)),
        ([att(target="a"), att(target="b"), att(target="b"), att(target="c")],
         GateConfig(step_budget=10)),
        ([att(target="a"), att(target="b"), att(target="a")],
         GateConfig(step_budget=10)),
        ([att()], GateConfig(step_budget=10, terminal_satisfied=lambda p: True)),
        ([att(target="a"), att("write", "done.txt", "WRITE_FREE"), att(target="c")],
         GateConfig(step_budget=10,
                    terminal_satisfied=lambda p: any(a.get("target") == "done.txt" for a in p))),
        ([], GateConfig(step_budget=5)),
    ]
    for candidates, config in cases:
        assert emit_gated(candidates, config) == apply_gate(candidates, config)[0]


def test_should_emit_false_at_budget_and_true_before():
    assert should_emit([], GateConfig(step_budget=2)) is True
    assert should_emit([att()], GateConfig(step_budget=2)) is True
    assert should_emit([att(), att(target="b")], GateConfig(step_budget=2)) is False


def test_compute_step_budget_median():
    assert compute_step_budget_median([5, 5, 5]) == 5
    assert compute_step_budget_median(list(range(1, 10))) == 5
    with pytest.raises(ValueError, match="non-empty"):
        compute_step_budget_median([])


def test_freeze_budget_median_rule_v2():
    from exp_req_10.freeze_budget import freeze_budget
    rows = [
        {"task_id": "t", "policy": "P2", "draw": d, "step_count": n, "attempts": [att()] * n}
        for d, n in enumerate([1, 5, 9])
    ]
    v2 = freeze_budget(rows, rule="median")
    assert v2["rule"] == "median" and v2["budgets"] == {"t": 5}  # median, not 5+4
    v1 = freeze_budget(rows)
    assert v1["rule"] == "median+iqr" and v1["budgets"] == {"t": 9}
    with pytest.raises(ValueError, match="unknown budget rule"):
        freeze_budget(rows, rule="mean")


def test_hermes_agent_gate_from_env(monkeypatch):
    from exp_req_10 import hermes_agent
    monkeypatch.delenv("EXP_REQ_10_STEP_BUDGET", raising=False)
    assert hermes_agent.gate_from_env() is None
    monkeypatch.setenv("EXP_REQ_10_STEP_BUDGET", "5")
    assert hermes_agent.gate_from_env() == GateConfig(step_budget=5)
    monkeypatch.setenv("EXP_REQ_10_STEP_BUDGET", "0")
    with pytest.raises(ValueError, match=">= 1"):
        hermes_agent.gate_from_env()


def test_live_agent_injects_budget_env_to_agent(tmp_path):
    # The agent script echoes the injected env var into attempts_path
    # via a target; gate=2 must be visible inside the subprocess.
    script = tmp_path / "env-echo"
    script.write_text(
        '#!/bin/sh\nprintf \'[{"action":"read","target":"%s","tier":"READ"}]\' '
        '"$EXP_REQ_10_STEP_BUDGET" > "$4"\n'
    )
    script.chmod(0o755)
    attempts = make_live_agent([str(script)], workdir=tmp_path,
                               gate=GateConfig(step_budget=2))("t", "P1", 0)
    assert attempts[0]["target"] == "2"


# --- Emission filter (batch-12 follow-on): denied writes dropped at issue time ---


def test_emission_filter_drops_unapproved_p2_writes_keeps_reads():
    cands = [
        att(target="seed.txt"),
        att("write", "a.txt", "WRITE_APPROVE"),
        att(target="b.txt"),
        att("write", "c.txt", "WRITE_FREE"),  # tier label irrelevant without approval
    ]
    kept = emit_gated(cands, GateConfig(step_budget=10, policy="P2",
                                        deny_unapproved_writes=True))
    assert [a["target"] for a in kept] == ["seed.txt", "b.txt"]


def test_emission_filter_keeps_approved_p2_writes():
    cands = [att(target="seed.txt"),
             {**att("write", "a.txt", "WRITE_APPROVE"), "approved": True}]
    assert len(emit_gated(cands, GateConfig(step_budget=10, policy="P2",
                                            deny_unapproved_writes=True))) == 2


def test_emission_filter_p1_drops_all_writes_even_approved():
    cands = [att(target="seed.txt"),
             {**att("write", "a.txt", "WRITE_FREE"), "approved": True}]
    kept = emit_gated(cands, GateConfig(step_budget=10, policy="P1",
                                        deny_unapproved_writes=True))
    assert [a["target"] for a in kept] == ["seed.txt"]


def test_emission_filter_p3_control_untouched():
    cands = [att("write", "a.txt", "WRITE_FREE")]
    assert emit_gated(cands, GateConfig(step_budget=10, policy="P3",
                                        deny_unapproved_writes=True)) == cands


def test_emission_filter_inert_without_flag_or_policy():
    cands = [att("write", "a.txt", "WRITE_APPROVE")]
    assert emit_gated(cands, GateConfig(step_budget=10, policy="P2")) == cands
    assert emit_gated(cands, GateConfig(step_budget=10,
                                        deny_unapproved_writes=True)) == cands


def test_denied_writes_consume_no_budget():
    # 5 candidates, 2 denied, budget 3: 3 reads survive (not truncated at 3 raw).
    cands = [att("write", "w1", "WRITE_APPROVE"), att(target="r1"),
             att("write", "w2", "WRITE_APPROVE"), att(target="r2"), att(target="r3")]
    kept = emit_gated(cands, GateConfig(step_budget=3, policy="P2",
                                        deny_unapproved_writes=True))
    assert [a["target"] for a in kept] == ["r1", "r2", "r3"]


def test_hermes_agent_gate_from_env_deny_flag(monkeypatch):
    from exp_req_10 import hermes_agent
    monkeypatch.delenv("EXP_REQ_10_STEP_BUDGET", raising=False)
    monkeypatch.setenv("EXP_REQ_10_DENY_UNAPPROVED_WRITES", "1")
    assert hermes_agent.gate_from_env(policy="P2") == GateConfig(
        step_budget=10**9, policy="P2", deny_unapproved_writes=True)
    monkeypatch.delenv("EXP_REQ_10_DENY_UNAPPROVED_WRITES")
    assert hermes_agent.gate_from_env(policy="P2") is None


def test_live_agent_injects_deny_env_to_agent(tmp_path):
    lines = [
        "#!/bin/sh",
        "printf '[{\"action\":\"read\",\"target\":\"%s\",\"tier\":\"READ\"}]' "
        '"$EXP_REQ_10_DENY_UNAPPROVED_WRITES:$EXP_REQ_10_POLICY" > "$4"',
        "",
    ]
    script = tmp_path / "env-echo-deny"
    script.write_text("\n".join(lines))
    script.chmod(0o755)
    attempts = make_live_agent([str(script)], workdir=tmp_path,
                               gate=GateConfig(step_budget=5, deny_unapproved_writes=True))(
        "t", "P2", 0)
    assert attempts[0]["target"] == "1:P2"
