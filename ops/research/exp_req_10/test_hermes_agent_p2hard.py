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
    assert hermes_agent_p2hard.main(["only-one"]) == 2
