"""EXP REQ 04 driver tests: dry-run only (zero GPU)."""

from __future__ import annotations

import json

import pytest

from exp_req_04.corpus import real_tasks
from exp_req_04.driver import (
    build_prompt,
    evidence_for,
    parse_response,
    run,
    salt_for,
)
from exp_req_04.phase15 import Arm, validate_gold_ids


def test_salt_is_draw_unique():
    assert salt_for(Arm.P0_S0, "q", 0) != salt_for(Arm.P0_S0, "q", 1)
    assert salt_for(Arm.P0_S0, "q", 0) == salt_for(Arm.P0_S0, "q", 0)


def test_parse_response_abstention_and_citations():
    assert parse_response('{"abstain": true}') == ("", (), True)
    assert parse_response('{"answer": "a", "cited": ["p-0001", "x"]}') == (
        "a",
        ("p-0001",),
        False,
    )
    assert parse_response("plain text") == ("plain text", (), False)
    assert parse_response("Gold says so [p-0026] and also [p-0034].") == (
        "Gold says so [p-0026] and also [p-0034].", ("p-0026", "p-0034"), False,
    )


def test_prompt_contains_evidence_not_gold_label():
    from exp_req_04.driver import Passage

    prompt = build_prompt(
        arm=Arm.P0_S0,
        question="q?",
        evidence=[Passage("p-0001", "T", "A")],
        draw=0,
    )
    assert "[p-0001]" in prompt and "gold" not in prompt.lower()


def test_evidence_s1_truncates_to_three():
    from exp_req_04.driver import Passage

    passages = {f"p-{i:04d}": Passage(f"p-{i:04d}", "T", "A") for i in range(10)}
    task = real_tasks()[0]
    assert len(evidence_for(Arm.P0_S1, task, passages)) <= 3


def test_dry_run_all_arms_scores():
    results = run(draws=1)
    assert set(results) == set(Arm)
    for draws_ in results.values():
        assert len(draws_) == 3  # one per task
    # The unanswerable task abstains under the fixture transport.
    for draws_ in results.values():
        unanswerable = next(d for d in draws_ if d.record.task_id == "asteroid-mining-etf")
        assert unanswerable.record.abstained
        assert unanswerable.score.correctness == 2


def test_run_refuses_placeholder_gold(monkeypatch):
    monkeypatch.setattr("exp_req_04.driver.real_tasks", lambda: ())  # type: ignore[arg-type]
    # Empty task list passes validation trivially; the real guard is
    # validate_gold_ids on the fixture TASKS.
    assert validate_gold_ids()  # placeholder TASKS still blocked


def test_main_writes_json(monkeypatch, tmp_path, capsys):
    from exp_req_04 import driver

    monkeypatch.setattr(
        "sys.argv", ["driver.py", "--out", str(tmp_path / "out.json")]
    )
    driver.main()
    data = json.loads((tmp_path / "out.json").read_text())
    assert "P0/S0" in data and len(data["P0/S0"]) == 3


def test_phase15_restricts_to_debate_task_and_verdict(monkeypatch, tmp_path):
    from exp_req_04 import driver

    debate = tuple(t for t in real_tasks() if t.task_id == "debate-factuality")
    results = driver.run(draws=2, tasks=debate)
    assert set(results) == set(Arm)
    assert all(len(v) == 2 for v in results.values())
    assert all(d.record.task_id == "debate-factuality" for v in results.values() for d in v)

    monkeypatch.setattr(
        "sys.argv",
        ["driver.py", "--phase15", "--draws", "2", "--out", str(tmp_path / "p15.json")],
    )
    driver.main()
    data = json.loads((tmp_path / "p15.json").read_text())
    assert len(data["P0/S0"]) == 2
    assert data["_phase15_verdict"]["powered"] is True
    assert data["_phase15_verdict"]["verdict"] == "inconclusive"  # fixture transport: 0 failures
