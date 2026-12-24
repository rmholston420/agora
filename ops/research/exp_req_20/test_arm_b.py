from exp_req_20.arm_b import ActivationModel, run_arm_b

from agora.contracts.lifecycle import COMPLETED, QUEUED, RUNNING


def test_arm_b_state_machine_passes():
    assert run_arm_b() is True


def test_model_rejects_terminal_escape():
    m = ActivationModel()
    assert m.transition(RUNNING)
    assert m.transition(COMPLETED)
    assert not m.transition(RUNNING)
    assert m.state == COMPLETED


def test_model_replay_completion_is_idempotent():
    m = ActivationModel()
    m.transition(RUNNING)
    m.transition(COMPLETED)
    m.replay_completion()
    assert m.completion_count == 1
    assert m.state == COMPLETED


def test_model_starts_queued():
    assert ActivationModel().state == QUEUED
