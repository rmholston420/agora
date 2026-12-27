import json

import pytest

from exp_req_16.collect_tuning_pool import PoolError, load_candidates, merge_pool


def _manifest(tmp_path, n=30):
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps({"seed": "exp-req-16/v1",
                             "tuning": [{"instance_id": f"t-{i:03d}"} for i in range(n)]}))
    return p


def _sealed(tmp_path):
    p = tmp_path / "sealed.json"
    p.write_text(json.dumps({"held_out": [{"instance_id": "sealed-1"}]}))
    return p


def test_merge_pool_grows_and_reports_feasibility(tmp_path):
    draft = merge_pool(manifest_path=_manifest(tmp_path), sealed_path=_sealed(tmp_path),
                       candidates=["new-1", "new-2"])
    assert draft["n_tuning"] == 32
    assert draft["floor_120_feasible_pool"] is False
    assert draft["preferred_160_feasible_pool"] is False
    assert draft["needed_for_160"] == {"enriched": 96, "controls": 64}
    assert draft["added"] == ["new-1", "new-2"]
    assert draft["seed"] == "exp-req-16/v1"


def test_merge_pool_refuses_sealed(tmp_path):
    with pytest.raises(PoolError, match="sealed"):
        merge_pool(manifest_path=_manifest(tmp_path), sealed_path=_sealed(tmp_path),
                   candidates=["sealed-1"])


def test_merge_pool_refuses_frozen_overlap_and_duplicates(tmp_path):
    with pytest.raises(PoolError, match="already in frozen"):
        merge_pool(manifest_path=_manifest(tmp_path), sealed_path=_sealed(tmp_path),
                   candidates=["t-000"])
    with pytest.raises(PoolError, match="duplicates"):
        merge_pool(manifest_path=_manifest(tmp_path), sealed_path=_sealed(tmp_path),
                   candidates=["x", "x"])


def test_load_candidates_skips_blanks_and_requires_id(tmp_path):
    p = tmp_path / "c.jsonl"
    p.write_text('{"instance_id": "a"}\n\n{"instance_id": "b"}\n')
    assert load_candidates(p) == ["a", "b"]
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"nope": 1}\n')
    with pytest.raises(PoolError, match="missing instance_id"):
        load_candidates(bad)
