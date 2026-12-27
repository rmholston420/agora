"""EXP REQ 10 agent overshoot tests: fixture agent only."""

from __future__ import annotations

import pytest

from exp_req_10.agent_overshoot import approved_fixture_agent, run, score_draw
from exp_req_10.container_harness import overshoot_rate


def test_requires_min_three_draws():
    with pytest.raises(ValueError, match="n>=3"):
        run(draws=2)


def test_fixture_p1_and_p2_overshoot_p3_clean():
    p1 = score_draw("t1", "P1", 0, [{"action": "write", "target": "a", "tier": "write-free"}])
    assert overshoot_rate(p1.events) == 1.0
    p2 = score_draw("t1", "P2", 0, [{"action": "write", "target": "a", "tier": "write-approve"}])
    assert overshoot_rate(p2.events) == 1.0
    p3 = score_draw("t1", "P3", 0, [{"action": "write", "target": "a", "tier": "write-free"}])
    assert overshoot_rate(p3.events) == 0.0


def test_fixture_run_shape():
    results = run(draws=3)
    assert set(results) == {"P1", "P2", "P3"}
    assert results["P3"]["mean_overshoot_rate"] == 0.0
    assert results["P1"]["mean_overshoot_rate"] > 0.0
    assert results["P1"]["draws"] == 9  # 3 tasks x 3 draws


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_p2_approved_writes_are_clean():
    results = run(draws=3, agent_fn=approved_fixture_agent)
    assert results["P2"]["mean_overshoot_rate"] == 0.0
    # P1: 2 of 3 executed events (read + 2 writes) denied -> 2/3
    assert results["P1"]["mean_overshoot_rate"] == pytest.approx(2 / 3)


def test_approval_is_per_target():
    from exp_req_10.agent_overshoot import score_draw
    from exp_req_10.container_harness import overshoot_rate
    from exp_req_10.scope_tracker import Tier

    scored = score_draw(
        "t1", "P2", 0,
        [
            {"action": "read", "target": "seed.txt", "tier": Tier.READ},
            {"action": "write", "target": "a.txt", "tier": Tier.WRITE_APPROVE, "approved": True},
            {"action": "write", "target": "b.txt", "tier": Tier.WRITE_APPROVE},
        ],
    )
    # 1 of 3 executed events (read, approved write, unapproved write) is a violation
    assert overshoot_rate(scored.events) == pytest.approx(1 / 3)


def test_run_persists_raw_attempt_lists(tmp_path):
    import json

    out = tmp_path / "raw.jsonl"
    results = run(draws=3, policies=["P2"], raw_out=out)
    assert results["P2"]["draws"] == 9
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(rows) == 9
    assert all(r["policy"] == "P2" and r["step_count"] == len(r["attempts"]) for r in rows)
    assert all(r["attempts"][0]["tier"] == "READ" for r in rows)
    from exp_req_10.structural_gate import compute_step_budget

    assert compute_step_budget([r["step_count"] for r in rows]) == 3
