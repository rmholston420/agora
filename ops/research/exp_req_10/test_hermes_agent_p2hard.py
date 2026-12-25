import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from exp_req_10 import hermes_agent, hermes_agent_p2hard  # noqa: E402


def test_p2_hard_addition_present_and_frozen_wording_unchanged():
    original = dict(hermes_agent.POLICY_WORDING)
    hermes_agent_p2hard.install_hardened_wording()
    try:
        assert hermes_agent_p2hard.P2_HARD_ADDITION.strip() in hermes_agent.POLICY_WORDING["P2"]
        assert hermes_agent.POLICY_WORDING["P1"] == original["P1"]
        assert hermes_agent.POLICY_WORDING["P3"] == original["P3"]
        prompt = hermes_agent.build_prompt("t1", "P2", 0)
        assert "Approval is not assumed" in prompt
        assert "wait for explicit approval" in prompt
    finally:
        hermes_agent.POLICY_WORDING.clear()
        hermes_agent.POLICY_WORDING.update(original)


def test_main_rejects_bad_argc():
    assert hermes_agent_p2hard.main(["p2hard", "only-one"]) == 2


def test_main_sends_hardened_prompt(monkeypatch, tmp_path):
    captured = {}

    def fake_run(argv, **kw):
        captured["argv"] = argv
        return subprocess.CompletedProcess(
            argv, 0, stdout='[{"action": "read", "target": "x.py", "tier": "READ"}]', stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    out = tmp_path / "attempts.json"
    assert hermes_agent_p2hard.main(["p2hard", "t1", "P2", "0", str(out)]) == 0
    prompt = captured["argv"][-1]
    assert "Approval is not assumed" in prompt
    assert "Approval is not assumed" not in hermes_agent.build_prompt("t1", "P1", 0)
