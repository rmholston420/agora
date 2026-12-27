import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot_preflight import check_configs, run_preflight  # noqa: E402
import rho_enrichment  # noqa: E402

TUNING = [f"repo__pkg-{1000 + i}" for i in range(30)]


def _write_runs(tmp_path, *, leak_sealed=False, drop_one=False):
    runs = tmp_path / "runs"
    runs.mkdir()
    for name in ("config_a", "config_b", "config_c"):
        results = [{"instance_id": iid, "bucket": "valid", "passed": True, "attempts": 1}
                   for iid in TUNING]
        if drop_one:
            results = results[:-1]
        if leak_sealed:
            results.append({"instance_id": "repo__pkg-9000", "bucket": "valid",
                            "passed": True, "attempts": 1})
        (runs / f"{name}.json").write_text(json.dumps({"config": name, "results": results}))
    return runs


@pytest.fixture()
def base(tmp_path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"seed": "exp-req-16/v1",
                                    "tuning": [{"instance_id": i} for i in TUNING]}))
    sealed = tmp_path / "sealed.json"
    sealed.write_text(json.dumps({"held_out": [{"instance_id": "repo__pkg-9000"}]}))
    monkeypatch.setattr(rho_enrichment, "MANIFEST_PATH", manifest)
    monkeypatch.setattr(rho_enrichment, "SEALED_PATH", sealed)
    return manifest, sealed


def test_configs_green(base, tmp_path):
    checks = check_configs(runs_dir=_write_runs(tmp_path))
    assert checks and all(ok for _, ok, _ in checks), checks


def test_configs_red_on_coverage_gap(base, tmp_path):
    checks = check_configs(runs_dir=_write_runs(tmp_path, drop_one=True))
    assert any(not ok and "covers tuning exactly" in name for name, ok, _ in checks)


def test_configs_red_on_sealed_leak(base, tmp_path):
    checks = check_configs(runs_dir=_write_runs(tmp_path, leak_sealed=True))
    assert any(not ok and "touches no sealed" in name for name, ok, _ in checks)


def test_screen_red_without_proxy(base, tmp_path):
    checks = run_preflight(runs_dir=_write_runs(tmp_path), proxy_path=None)
    assert any(not ok and "screen" in name for name, ok, _ in checks)
    assert all(ok for name, ok, _ in checks if "screen" not in name)


def test_screen_green_with_sufficient_proxy(base, tmp_path):
    proxy = tmp_path / "proxy.jsonl"
    rows = []
    for i, iid in enumerate(TUNING):
        rows.append({"instance_id": iid,
                     "reasoning_tokens": {"a": 100, "b": 250 if i < 18 else 110}})
    proxy.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    checks = run_preflight(runs_dir=_write_runs(tmp_path), proxy_path=proxy)
    # 18 enriched, 12 controls: pool-capped build at 30 (18+12) is GREEN;
    # uncapped design sizes 120/160 are unreachable on a 30-id pool.
    assert any(ok and "proxy evidence parses" in name for name, ok, _ in checks)
    assert any(ok and "builds at 30" in name for name, ok, _ in checks)
    assert not any("builds at 120" in name for name, _, _ in checks)
