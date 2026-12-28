"""Tests for exp_req_16_screen_driver (lane-safe: no model calls)."""
import json
from pathlib import Path

import pytest

from exp_req_16_screen_driver import (
    ScreenDriverError, load_done, plan_grid, read_total_tokens, run_screen,
)
from exp_req_16 import proxy_screen


def _usage(path: Path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_read_total_tokens_flat_nested_and_missing(tmp_path):
    flat = tmp_path / "flat.json"
    _usage(flat, {"total_tokens": 4200})
    assert read_total_tokens(flat) == 4200
    nested = tmp_path / "nested.json"
    _usage(nested, {"usage": {"prompt_tokens": 10, "total_tokens": 99}})
    assert read_total_tokens(nested) == 99
    assert read_total_tokens(tmp_path / "absent.json") is None


def test_read_total_tokens_malformed_raises(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ScreenDriverError):
        read_total_tokens(bad)
    neg = tmp_path / "neg.json"
    _usage(neg, {"total_tokens": -1})
    with pytest.raises(ScreenDriverError):
        read_total_tokens(neg)


def test_plan_grid_order_and_done_skip():
    grid = plan_grid(["a__b-1", "c__d-2"], ("config_a", "config_b"), 2,
                     done={("a__b-1", "config_a", 0)})
    assert grid[0] == ("a__b-1", "config_a", 1)
    assert len(grid) == 7


def test_plan_grid_refuses_sealed_and_bad_draws():
    with pytest.raises(ScreenDriverError):
        plan_grid(["a__b-1"], ("config_a",), 1, sealed={"a__b-1"})
    with pytest.raises(ScreenDriverError):
        plan_grid(["a__b-1"], ("config_a",), 0)


def test_run_screen_writes_proxy_screen_compatible_draws(tmp_path):
    def fake(iid, *, config, usage_file):
        _usage(Path(usage_file), {"total_tokens": 1000 if config == "config_a" else 3000})
        return ("valid", config == "config_a")

    out = tmp_path / "draws.jsonl"
    summary = run_screen(["a__b-1"], configs=("config_a", "config_b"), draws=2,
                         out=out, usage_root=tmp_path / "usage",
                         run_fn=fake, sealed=set())
    assert summary == {"planned": 4, "fired": 4, "infra": 0, "passed": 2,
                       "missing_usage": 0}
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    evidence = proxy_screen.collect(rows, sealed_path=_empty_sealed(tmp_path),
                                    manifest_path=_manifest(tmp_path, ["a__b-1"]))
    assert evidence[0]["reasoning_tokens"] == {"config_a": 1000, "config_b": 3000}
    assert evidence[0]["attempt_outcomes"] == {"config_a": [True, True],
                                               "config_b": [False, False]}


def test_run_screen_resume_skips_done_and_marks_infra(tmp_path):
    calls = []

    def fake(iid, *, config, usage_file):
        calls.append((iid, config))
        if config == "config_b":
            return ("infra", False)  # no usage file written
        _usage(Path(usage_file), {"total_tokens": 500})
        return ("valid", True)

    out = tmp_path / "draws.jsonl"
    run_screen(["a__b-1"], configs=("config_a", "config_b"), draws=1,
               out=out, usage_root=tmp_path / "usage", run_fn=fake, sealed=set())
    assert len(calls) == 2
    summary = run_screen(["a__b-1"], configs=("config_a", "config_b"), draws=1,
                         out=out, usage_root=tmp_path / "usage", run_fn=fake, sealed=set())
    assert summary["planned"] == 0 and len(calls) == 2  # nothing re-fired
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    infra_row = next(r for r in rows if r["config"] == "config_b")
    assert "reasoning_tokens" not in infra_row
    assert load_done(out) == {("a__b-1", "config_a", 0), ("a__b-1", "config_b", 0)}


def test_run_screen_missing_usage_counted_not_dropped(tmp_path):
    def fake(iid, *, config, usage_file):
        return ("valid", True)  # writes no usage file

    out = tmp_path / "draws.jsonl"
    summary = run_screen(["a__b-1"], configs=("config_a",), draws=1,
                         out=out, usage_root=tmp_path / "usage", run_fn=fake, sealed=set())
    assert summary["missing_usage"] == 1
    assert "reasoning_tokens" not in json.loads(out.read_text().splitlines()[0])


def _empty_sealed(tmp_path: Path) -> Path:
    p = tmp_path / "sealed.json"
    p.write_text(json.dumps({"held_out": []}), encoding="utf-8")
    return p


def _manifest(tmp_path: Path, ids: list[str]) -> Path:
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps({"seed": "test", "tuning": [{"instance_id": i} for i in ids]}),
                 encoding="utf-8")
    return p


def test_main_refuses_without_live_and_dry_run_works(tmp_path, capsys):
    from exp_req_16_screen_driver import main
    assert main(["--out", str(tmp_path / "d.jsonl"), "--instance", "a__b-1",
                 "--configs", "config_a", "--draws", "1"]) == 2
    assert main(["--dry-run", "--out", str(tmp_path / "d.jsonl"),
                 "--instance", "a__b-1", "--configs", "config_a", "--draws", "2"]) == 0
    assert "a__b-1 config_a draw=1" in capsys.readouterr().out
