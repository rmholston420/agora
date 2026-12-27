"""Tests for the pilot-screen proxy collector (exp_req_16/proxy_screen.py)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_16.proxy_screen import ScreenError, collect  # noqa: E402
import exp_req_16.rho_enrichment as rho  # noqa: E402

_, TUNING = rho.load_tuning()
IID = TUNING[0]


def _draw(config="config_a", draw=0, tokens=1000, passed=True, iid=IID):
    return {"instance_id": iid, "config": config, "draw": draw,
            "reasoning_tokens": tokens, "passed": passed}


def test_collect_max_tokens_and_all_draws():
    rows = collect([_draw(draw=0, tokens=500), _draw(draw=1, tokens=900),
                    _draw(draw=2, tokens=700, passed=False)])
    assert rows == [{"instance_id": IID,
                     "reasoning_tokens": {"config_a": 900},
                     "attempt_outcomes": {"config_a": [True, True, False]}}]


def test_collect_refuses_non_tuning_and_bad_tokens():
    with pytest.raises(ScreenError):
        collect([_draw(iid="not-in-tuning")])
    with pytest.raises(ScreenError):
        collect([_draw(tokens=-1)])


def test_collect_output_round_trips_through_load_proxy_evidence(tmp_path):
    p = tmp_path / "ev.jsonl"
    rows = collect([_draw(tokens=2000), _draw(config="config_b", tokens=500)])
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    loaded = rho.load_proxy_evidence(p)
    assert loaded[IID]["reasoning_tokens"] == {"config_a": 2000, "config_b": 500}
