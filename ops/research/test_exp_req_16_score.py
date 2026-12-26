import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_16_score import compute_rho, load_results, parse_log, summarize


def test_parse_log_extracts_result_lines_only():
    text = (
        "noise line\n"
        "  a__b-1 bucket=valid passed=True attempts=1\n"
        "tuning instances: 1 first-attempt=1.00 multi-attempt=1.00\n"
        "  c__d-2 bucket=task-failure passed=False attempts=3\n"
        "  e__f-3 bucket=infra passed=False attempts=1\n"
    )
    rows = parse_log(text)
    assert [r["instance_id"] for r in rows] == ["a__b-1", "c__d-2", "e__f-3"]
    assert rows[0] == {"instance_id": "a__b-1", "bucket": "valid",
                       "passed": True, "attempts": 1}
    assert rows[2]["bucket"] == "infra"


def test_load_results_json_artifact(tmp_path):
    path = tmp_path / "config_a.json"
    path.write_text('{"config": "config_a", "results": '
                    '[{"instance_id": "x1", "bucket": "valid", '
                    '"passed": true, "attempts": 1}]}')
    config, results = load_results(path)
    assert config == "config_a"
    assert results[0]["passed"] is True


def test_load_results_falls_back_to_log(tmp_path):
    path = tmp_path / "config_b.log"
    path.write_text("  x1 bucket=valid passed=True attempts=2\n")
    config, results = load_results(path)
    assert config == "config_b" and len(results) == 1


def test_summarize_rates_and_buckets():
    rows = [
        {"instance_id": "a", "bucket": "valid", "passed": True, "attempts": 1},
        {"instance_id": "b", "bucket": "valid", "passed": True, "attempts": 2},
        {"instance_id": "c", "bucket": "task-failure", "passed": False, "attempts": 3},
        {"instance_id": "d", "bucket": "infra", "passed": False, "attempts": 1},
    ]
    s = summarize("config_a", rows)
    assert s["first_attempt_rate"] == 0.25
    assert s["multi_attempt_rate"] == 0.5
    assert s["infra"] == 1 and s["task_failure"] == 1


def test_compute_rho_excludes_infra_in_two_plus():
    a = [
        {"instance_id": "x1", "bucket": "valid", "passed": True, "attempts": 1},
        {"instance_id": "x2", "bucket": "task-failure", "passed": False, "attempts": 3},
        {"instance_id": "x3", "bucket": "infra", "passed": False, "attempts": 1},
    ]
    b = [
        {"instance_id": "x1", "bucket": "valid", "passed": True, "attempts": 2},
        {"instance_id": "x2", "bucket": "task-failure", "passed": False, "attempts": 3},
        {"instance_id": "x3", "bucket": "infra", "passed": False, "attempts": 1},
    ]
    rho, eligible = compute_rho([a, b])
    assert eligible == 2 and rho == 0.5  # x1 differs first-attempt; x3 excluded
