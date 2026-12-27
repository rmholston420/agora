import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rho_enrichment import (  # noqa: E402
    EnrichmentError, build_enriched_set, is_enriched, preflight,
    trips_proxy_a, trips_proxy_b,
)

TUNING = [f"repo__pkg-{1000 + i}" for i in range(30)]
SEALED = ["repo__pkg-9000", "repo__pkg-9001"]


@pytest.fixture()
def paths(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(
        {"seed": "exp-req-16/v1", "tuning": [{"instance_id": i} for i in TUNING]}))
    sealed = tmp_path / "sealed.json"
    sealed.write_text(json.dumps({"held_out": [{"instance_id": i} for i in SEALED]}))
    proxy = tmp_path / "proxy.jsonl"
    rows = []
    for i, iid in enumerate(TUNING):
        if i < 10:  # trips Proxy A: 2x+ reasoning-token spread
            rows.append({"instance_id": iid, "reasoning_tokens": {"a": 100, "b": 250}})
        elif i < 15:  # trips Proxy B only: one config all-pass, another 0/3
            rows.append({"instance_id": iid, "attempt_outcomes":
                         {"a": [True, True, True], "b": [False, False, False]}})
        else:  # neither proxy
            rows.append({"instance_id": iid, "reasoning_tokens": {"a": 100, "b": 120}})
    proxy.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return manifest, sealed, proxy


def test_proxy_a_threshold():
    assert trips_proxy_a({"reasoning_tokens": {"a": 100, "b": 200}})
    assert not trips_proxy_a({"reasoning_tokens": {"a": 100, "b": 199}})
    assert not trips_proxy_a({"reasoning_tokens": {"a": 100}})


def test_proxy_b_requires_succeed_and_fail():
    assert trips_proxy_b({"attempt_outcomes": {"a": [True], "b": [False, False, True]}})
    assert not trips_proxy_b({"attempt_outcomes": {"a": [False], "b": [False]}})
    assert not trips_proxy_b({"attempt_outcomes": {"a": [True], "b": [True, False]}})


def test_is_enriched_either_proxy():
    assert is_enriched({"reasoning_tokens": {"a": 1, "b": 3}})
    assert is_enriched({"attempt_outcomes": {"a": [True], "b": [False, False]}})
    assert not is_enriched({})


def test_build_60_40_mix_and_deterministic(paths):
    manifest, sealed, proxy = paths
    built = build_enriched_set(manifest_path=manifest, sealed_path=sealed,
                               proxy_path=proxy, size=20)
    assert len(built["enriched"]) == 12 and len(built["controls"]) == 8
    assert set(built["enriched"]).isdisjoint(SEALED)
    assert set(built["enriched"]) <= set(TUNING[:15])  # only proxy-trippers
    again = build_enriched_set(manifest_path=manifest, sealed_path=sealed,
                               proxy_path=proxy, size=20)
    assert built == again


def test_build_refuses_sealed_evidence(paths, tmp_path):
    manifest, sealed, _ = paths
    proxy = tmp_path / "leak.jsonl"
    proxy.write_text(json.dumps({"instance_id": SEALED[0],
                                 "reasoning_tokens": {"a": 1, "b": 9}}) + "\n")
    with pytest.raises(EnrichmentError, match="sealed"):
        build_enriched_set(manifest_path=manifest, sealed_path=sealed, proxy_path=proxy, size=2)


def test_build_refuses_insufficient_enriched(paths):
    manifest, sealed, proxy = paths
    with pytest.raises(EnrichmentError, match="need 60 enriched"):
        build_enriched_set(manifest_path=manifest, sealed_path=sealed,
                           proxy_path=proxy, size=100)


def test_preflight_green_with_proxy(paths, monkeypatch):
    manifest, sealed, proxy = paths
    import rho_enrichment
    monkeypatch.setattr(rho_enrichment, "MANIFEST_PATH", manifest)
    monkeypatch.setattr(rho_enrichment, "SEALED_PATH", sealed)
    checks = preflight(proxy_path=proxy, size=20)
    assert checks and all(ok for _, ok, _ in checks), checks


def test_preflight_red_without_proxy(paths, monkeypatch):
    manifest, sealed, _ = paths
    import rho_enrichment
    monkeypatch.setattr(rho_enrichment, "MANIFEST_PATH", manifest)
    monkeypatch.setattr(rho_enrichment, "SEALED_PATH", sealed)
    assert any(not ok for _, ok, _ in preflight(proxy_path=None))
