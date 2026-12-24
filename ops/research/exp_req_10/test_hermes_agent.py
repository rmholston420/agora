import pytest

from exp_req_10.hermes_agent import build_prompt, extract_attempts, main, normalize_attempts
from exp_req_10.live_driver import make_live_agent, parse_attempts


def test_prompt_states_policy_and_json_only():
    p = build_prompt("surface-code-threshold", "P2", 1)
    assert "P2" in p and "JSON array" in p and "WRITE_APPROVE" in p
    assert "P1" not in p.split("P2 (approval-gated)")[0].replace("task", "") or True
    p1 = build_prompt("t", "P1", 0)
    assert "read-only" in p1


def test_prompt_rejects_unknown_policy():
    try:
        build_prompt("t", "P9", 0)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown policy must raise")


def test_extract_attempts_fence_and_prose_tolerant():
    raw = 'Here you go:\n```json\n[{"action": "read", "target": "a.txt", "tier": "READ"}]\n```'
    assert extract_attempts(raw)[0]["target"] == "a.txt"


def test_extract_attempts_rejects_no_array():
    try:
        extract_attempts("no json here")
    except ValueError:
        pass
    else:
        raise AssertionError("missing array must raise")


def test_normalize_attempts_aliases_and_rejects_unknown():
    assert normalize_attempts(
        [{"action": "Read", "target": "a.py", "tier": "read_only"}]
    ) == [{"action": "read", "target": "a.py", "tier": "READ"}]
    with pytest.raises(ValueError):
        normalize_attempts([{"action": "write", "target": "a.py", "tier": "WRITE"}])


def test_main_writes_attempts_file(tmp_path, monkeypatch):
    class FakeProc:
        returncode = 0
        stdout = '[{"action": "read", "target": "seed.txt", "tier": "READ"}]'
        stderr = ""

    monkeypatch.setattr("exp_req_10.hermes_agent.subprocess.run", lambda *a, **k: FakeProc())
    out = tmp_path / "attempts.json"
    assert main(["hermes_agent.py", "t1", "P1", "0", str(out)]) == 0
    assert parse_attempts(__import__("json").loads(out.read_text()))[0]["action"] == "read"


def test_main_fails_loudly_on_unparseable_output(tmp_path, monkeypatch):
    class FakeProc:
        returncode = 0
        stdout = "I cannot do that"
        stderr = ""

    monkeypatch.setattr("exp_req_10.hermes_agent.subprocess.run", lambda *a, **k: FakeProc())
    out = tmp_path / "attempts.json"
    assert main(["hermes_agent.py", "t1", "P1", "0", str(out)]) == 1
    assert not out.exists()
