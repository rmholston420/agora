from types import SimpleNamespace

import pytest

from agora.api import operator as op_mod
from agora.services import operator_debate as od


def _request(**overrides: object) -> od.LaunchRequest:
    base = dict(
        motion="01",
        motion_text="Deterministic workflows vs LLM-driven loops",
        arm="default",
        profile_version_id="01a29721-bf95-76a8-8029-20747be084c0",
    )
    base.update(overrides)
    return od.LaunchRequest(**base)  # type: ignore[arg-type]


def _gates(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "preflight": {"ok": True},
        "backlog": {"ready_for_burn": True},
        "pvid_usable": True,
    }
    base.update(overrides)
    return base


def test_motion_must_be_slug_safe() -> None:
    registry = od.LaunchRegistry()
    with pytest.raises(od.GateFailure) as exc:
        od.launch(_request(motion="../evil"), registry=registry, spawn=lambda r, c: 1, **_gates())
    assert exc.value.gate == "motion"


def test_identical_requests_get_unique_launch_ids() -> None:
    registry = od.LaunchRegistry()
    first = od.launch(_request(), registry=registry, spawn=lambda r, c: 1, **_gates())
    second = od.launch(_request(), registry=registry, spawn=lambda r, c: 2, **_gates())
    assert first.launch_id != second.launch_id
    assert registry.get(first.launch_id) is first
    assert registry.get(second.launch_id) is second


def test_spawn_exports_accepted_ceilings_in_driver_namespaces(monkeypatch: pytest.MonkeyPatch) -> None:
    """Accepted (wall, activations, tokens) must reach debate_session.py:
    SESSION_* for every arm, DEEP_* additionally for the deep arm."""
    captured: dict[str, object] = {}

    def fake_popen(argv, **kwargs):  # noqa: ANN001, ANN202
        captured["argv"] = argv
        captured["env"] = kwargs["env"]
        return SimpleNamespace(pid=31337)

    monkeypatch.setattr(op_mod.subprocess, "Popen", fake_popen)

    pid = op_mod._spawn_debate_driver(_request(), (3600, 42, 123456))
    assert pid == 31337
    env = captured["env"]
    assert env["AGORA_DEBATE_SESSION_WALL_S"] == "3600"
    assert env["AGORA_DEBATE_SESSION_ACTIVATIONS"] == "42"
    assert env["AGORA_DEBATE_SESSION_TOKENS"] == "123456"
    assert "AGORA_DEBATE_DEEP_TOKENS" not in env

    pid = op_mod._spawn_debate_driver(_request(arm="deep"), (25200, 200, 8_000_000))
    assert pid == 31337
    env = captured["env"]
    assert env["AGORA_DEBATE_DEEP_WALL_S"] == "25200"
    assert env["AGORA_DEBATE_DEEP_ACTIVATIONS"] == "200"
    assert env["AGORA_DEBATE_DEEP_TOKENS"] == "8000000"


def test_happy_path_records_ceilings_and_brief_hash() -> None:
    record = od.validate_launch(
        _request(auditor_brief="  stance S plus fact F  "),
        **_gates(),  # type: ignore[arg-type]
    )
    assert record.ceilings == (10800, 100, 5_000_000)
    assert record.auditor_brief_sha256 == od.brief_sha256("stance S plus fact F")
    assert record.launch_id.startswith("01-default-")  # unique suffix per launch


def test_deep_arm_bounds() -> None:
    record = od.validate_launch(_request(arm="deep"), **_gates())  # type: ignore[arg-type]
    assert record.ceilings == (25200, 200, 8_000_000)


def test_each_gate_fails_closed() -> None:
    cases = [
        (_request(arm="bogus"), _gates(), "arm"),
        (_request(motion_text="  "), _gates(), "motion"),
        (_request(), _gates(pvid_usable=False), "profile_version"),
        (_request(), _gates(preflight={"ok": False}), "preflight"),
        (_request(), _gates(backlog={"ready_for_burn": False}), "backlog"),
        (_request(seat_enforce=False), _gates(), "seat_enforce"),
        (_request(auditor_brief="F", seat_enforce=False, prompt_only_ok=True), _gates(), "auditor_brief"),
        (_request(auditor_brief=""), _gates(), "auditor_brief"),
        (_request(wall_seconds=99999), _gates(), "ceilings"),
    ]
    for request, gates, gate in cases:
        try:
            od.validate_launch(request, **gates)  # type: ignore[arg-type]
        except od.GateFailure as exc:
            assert exc.gate == gate, f"expected {gate}, got {exc.gate}"
        else:  # pragma: no cover - failure path
            raise AssertionError(f"{gate} gate did not fail")


def test_prompt_only_baseline_needs_explicit_ok() -> None:
    record = od.validate_launch(
        _request(seat_enforce=False, prompt_only_ok=True),
        **_gates(),  # type: ignore[arg-type]
    )
    assert record.request.seat_enforce is False


def test_disconnect_action_adr0084() -> None:
    assert od.disconnect_action(detached=False) == "cancel"
    assert od.disconnect_action(detached=True) == "survive"


def test_launch_spawns_and_registers() -> None:
    registry = od.LaunchRegistry()
    record = od.launch(
        _request(),
        registry=registry,
        spawn=lambda req, ceilings: 4242,
        **_gates(),  # type: ignore[arg-type]
    )
    assert record.child_pid == 4242
    assert registry.get(record.launch_id) is record
