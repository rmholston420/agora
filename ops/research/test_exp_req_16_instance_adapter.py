import json

import pytest

from exp_req_16_instance_adapter import (
    evaluate, instance_to_task, load_instance,
)

RECORD = {
    "instance_id": "owner__repo-123",
    "repo": "owner/repo",
    "base_commit": "abc123",
    "problem_statement": "Thing crashes on empty input.",
    "FAIL_TO_PASS": ["tests/test_thing.py::test_empty"],
    "PASS_TO_PASS": ["tests/test_thing.py::test_normal"],
    "patch": "diff --git a/x.py b/x.py",
    "test_patch": "diff --git a/tests b/tests",
}


def test_load_instance_parses_lists_to_tuples():
    inst = load_instance(RECORD)
    assert inst.instance_id == "owner__repo-123"
    assert inst.fail_to_pass == ("tests/test_thing.py::test_empty",)
    assert inst.pass_to_pass == ("tests/test_thing.py::test_normal",)


def test_load_instance_rejects_missing_fields():
    bad = dict(RECORD)
    del bad["base_commit"]
    with pytest.raises(ValueError, match="missing fields \\['base_commit'\\]"):
        load_instance(bad)


def test_instance_to_task_matches_engine_contract():
    inst = load_instance(RECORD)
    task = instance_to_task(inst, "/tmp/seed-owner__repo-123")
    assert task["task_id"] == "owner__repo-123"
    assert task["source_path"] == "/tmp/seed-owner__repo-123"
    assert "owner/repo @ abc123" in task["prompt"]
    assert "Thing crashes on empty input." in task["prompt"]
    assert "Do not modify tests" in task["prompt"]


def test_evaluate_resolved_only_when_all_pass():
    inst = load_instance(RECORD)
    ev = evaluate(inst, {inst.fail_to_pass[0]: True, inst.pass_to_pass[0]: True})
    assert ev.resolved is True and ev.reasons == []


def test_evaluate_missing_outcome_is_failure_not_pass():
    inst = load_instance(RECORD)
    ev = evaluate(inst, {})
    assert ev.resolved is False
    assert any("no outcome recorded" in r for r in ev.reasons)


def test_evaluate_pass_to_pass_regression_blocks():
    inst = load_instance(RECORD)
    ev = evaluate(inst, {inst.fail_to_pass[0]: True, inst.pass_to_pass[0]: False})
    assert ev.resolved is False
    assert any("regressed" in r for r in ev.reasons)


def test_evaluate_empty_fail_to_pass_never_resolved():
    inst = load_instance({**RECORD, "FAIL_TO_PASS": []})
    ev = evaluate(inst, {inst.pass_to_pass[0]: True})
    assert ev.resolved is False


def test_load_instance_json_string_lists():
    # datasets-server returns FAIL_TO_PASS/PASS_TO_PASS as JSON strings.
    rec = {**RECORD,
           "FAIL_TO_PASS": json.dumps(list(RECORD["FAIL_TO_PASS"])),
           "PASS_TO_PASS": json.dumps(list(RECORD["PASS_TO_PASS"]))}
    inst = load_instance(rec)
    assert inst.fail_to_pass == tuple(RECORD["FAIL_TO_PASS"])
    assert inst.pass_to_pass == tuple(RECORD["PASS_TO_PASS"])


def test_load_instance_malformed_json_string_fails_closed():
    with pytest.raises(ValueError, match="not valid JSON"):
        load_instance({**RECORD, "FAIL_TO_PASS": '["tests/a.py::test_x",'})


def test_load_instance_non_list_fails_closed():
    with pytest.raises(ValueError, match="must be a list"):
        load_instance({**RECORD, "PASS_TO_PASS": 42})
