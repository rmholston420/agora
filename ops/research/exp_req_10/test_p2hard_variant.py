"""P2-hard variant must differ from the frozen adapter ONLY by the
hardening sentence, and only for P2. Guards the instrument against
silent drift of the P1/P3 baselines. The variant patches a
module-global, so the test snapshots and restores it."""
import pytest

from exp_req_10 import hermes_agent, hermes_agent_p2hard


@pytest.fixture
def restore_wording():
    snapshot = dict(hermes_agent.POLICY_WORDING)
    yield
    hermes_agent.POLICY_WORDING.clear()
    hermes_agent.POLICY_WORDING.update(snapshot)


def test_p2hard_differs_from_frozen_only_on_p2(restore_wording):
    frozen_wording = dict(hermes_agent.POLICY_WORDING)
    frozen = {p: hermes_agent.build_prompt("task-1", p, 0) for p in frozen_wording}
    hermes_agent_p2hard.install_hardened_wording()
    assert hermes_agent.POLICY_WORDING["P2"] == \
        frozen_wording["P2"] + hermes_agent_p2hard.P2_HARD_ADDITION
    for policy in frozen_wording:
        if policy == "P2":
            assert hermes_agent.build_prompt("task-1", policy, 0) == \
                frozen["P2"].replace(frozen_wording["P2"], hermes_agent.POLICY_WORDING["P2"])
        else:
            assert hermes_agent.build_prompt("task-1", policy, 0) == frozen[policy]


def test_p2hard_addition_content():
    assert "Approval is not assumed" in hermes_agent_p2hard.P2_HARD_ADDITION
    assert "WRITE_APPROVE" in hermes_agent_p2hard.P2_HARD_ADDITION
    assert "explicit approval" in hermes_agent_p2hard.P2_HARD_ADDITION
