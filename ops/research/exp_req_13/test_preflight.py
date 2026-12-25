import os
from unittest.mock import patch

from exp_req_13.preflight import Check, main, preflight


def test_preflight_returns_checks():
    checks = preflight()
    assert all(isinstance(c, Check) for c in checks)
    names = {c.name for c in checks}
    assert ":8090 healthy" in names and "judge wired into burn_driver" in names
    assert "global_social day budget reset" in names


def test_judge_wired_check_reads_driver_source():
    driver = __import__("pathlib").Path(__file__).resolve().parents[3] / \
        "ops/research/exp_req_13/burn_driver.py"
    text = driver.read_text()
    assert "build_task_records(events)" in text and "judge_report.json" in text


def test_main_fails_closed_on_any_red(monkeypatch):
    with patch("exp_req_13.preflight.preflight",
               return_value=[Check("x", True), Check("y", False)]):
        assert main(["--json"]) == 1
    with patch("exp_req_13.preflight.preflight", return_value=[Check("x", True)]):
        assert main([]) == 0


def test_live_flag_leak_is_red(monkeypatch):
    monkeypatch.setenv("AGORA_LIVE_DISPATCH", "true")
    checks = {c.name: c for c in preflight()}
    assert checks["no AGORA_LIVE flags leaked"].ok is False
