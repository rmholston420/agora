"""EXP REQ 16 live-runner adapter tests: fake commands only."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from live_runner import container_arm_command, make_runner, smoke_check  # noqa: E402


def _script(tmp_path: Path, body: str, name: str = "fake-runner") -> list[str]:
    script = tmp_path / name
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(0o755)
    return [str(script)]


def test_exit_code_mapping(tmp_path):
    assert make_runner(_script(tmp_path, "exit 0"))({"instance_id": "x"}) == ("valid", True)
    assert make_runner(_script(tmp_path, "exit 1", "fail"))({"instance_id": "x"}) == ("valid", False)
    assert make_runner(_script(tmp_path, "exit 2", "crash"))({"instance_id": "x"}) == ("infra", False)


def test_timeout_is_infra(tmp_path):
    runner = make_runner(_script(tmp_path, "sleep 5"), timeout_s=0.2)
    assert runner({"instance_id": "x"}) == ("infra", False)


def test_missing_command_is_infra():
    assert make_runner(["/nonexistent/runner-xyz"])({"instance_id": "x"}) == ("infra", False)


def test_instance_id_appended(tmp_path):
    script = tmp_path / "echo-id"
    script.write_text('#!/bin/sh\n[ "$1" = "tuning-42" ] || exit 2\nexit 0\n')
    script.chmod(0o755)
    assert make_runner([str(script)])({"instance_id": "tuning-42"}) == ("valid", True)


def test_container_arm_command_pins_network_and_image(tmp_path):
    argv = container_arm_command(workspace=tmp_path)
    assert argv[:3] == ["podman", "run", "--rm"]
    assert argv[argv.index("--network") + 1] == "slirp4netns"
    assert "mcl-agent-runtime:3.0.0" in argv
    assert f"{tmp_path}:/workspace:Z" in argv


def test_smoke_check_spawn_only():
    assert smoke_check(["/bin/true"]) is True
    assert smoke_check(["/nonexistent/runner-xyz"]) is False


def test_empty_command_rejected():
    with pytest.raises(ValueError):
        make_runner([])
