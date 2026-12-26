"""Tests for exp_req_16_tuning_dataset (fake fetcher only, no network)."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_16_tuning_dataset import (  # noqa: E402
    DatasetError,
    build_dataset,
    build_from_parquet,
    fetch_record,
    write_dataset,
)

MANIFEST = {
    "tuning": [
        {"instance_id": "a__r-1", "repo": "a/r", "base_commit": "c1", "version": "1.0"},
        {"instance_id": "b__r-2", "repo": "b/r", "base_commit": "c2", "version": "2.0"},
    ]
}


def _fake_fetch(mapping):
    def fetch(instance_id):
        return mapping[instance_id]
    return fetch


def test_build_dataset_matches_identity():
    mapping = {
        "a__r-1": {"instance_id": "a__r-1", "repo": "a/r", "base_commit": "c1", "patch": "p"},
        "b__r-2": {"instance_id": "b__r-2", "repo": "b/r", "base_commit": "c2", "patch": "q"},
    }
    records = build_dataset(MANIFEST, fetch=_fake_fetch(mapping))
    assert [r["instance_id"] for r in records] == ["a__r-1", "b__r-2"]


def test_build_dataset_rejects_repo_mismatch():
    mapping = {"a__r-1": {"instance_id": "a__r-1", "repo": "WRONG", "base_commit": "c1"},
               "b__r-2": {"instance_id": "b__r-2", "repo": "b/r", "base_commit": "c2"}}
    with pytest.raises(DatasetError, match="repo mismatch"):
        build_dataset(MANIFEST, fetch=_fake_fetch(mapping))


def test_build_dataset_rejects_base_commit_mismatch():
    mapping = {"a__r-1": {"instance_id": "a__r-1", "repo": "a/r", "base_commit": "WRONG"},
               "b__r-2": {"instance_id": "b__r-2", "repo": "b/r", "base_commit": "c2"}}
    with pytest.raises(DatasetError, match="base_commit mismatch"):
        build_dataset(MANIFEST, fetch=_fake_fetch(mapping))


def test_build_dataset_rejects_duplicate_manifest_ids():
    bad = {"tuning": [MANIFEST["tuning"][0], dict(MANIFEST["tuning"][0])]}
    with pytest.raises(DatasetError, match="not unique"):
        build_dataset(bad, fetch=_fake_fetch({}))


def test_build_dataset_rejects_empty_manifest():
    with pytest.raises(DatasetError):
        build_dataset({"tuning": []}, fetch=_fake_fetch({}))


def test_fetch_record_parses_single_row():
    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def read(self): return b""
    payload = {"rows": [{"row": {"instance_id": "x-1", "repo": "x/r", "base_commit": "c"}}]}
    # json.load reads from the file-like object; feed it via read()
    resp = FakeResp()
    resp.read = lambda: json.dumps(payload).encode()
    seen = {}

    def opener(url, timeout=60):
        seen["url"] = url
        return resp

    rec = fetch_record("x-1", opener=opener)
    assert rec["instance_id"] == "x-1"
    assert "%22instance_id%22" in seen["url"] or "instance_id" in seen["url"]


def test_fetch_record_rejects_wrong_row_count():
    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def read(self): return json.dumps({"rows": []}).encode()

    with pytest.raises(DatasetError, match="expected exactly 1 row"):
        fetch_record("x-1", opener=lambda url, timeout=60: FakeResp())


def test_build_from_parquet_matches_identity():
    class Table:
        def to_pylist(self):
            return [
                {"instance_id": "a__r-1", "repo": "a/r", "base_commit": "c1", "patch": "p"},
                {"instance_id": "b__r-2", "repo": "b/r", "base_commit": "c2", "patch": "q"},
                {"instance_id": "other", "repo": "x", "base_commit": "z"},  # not requested
            ]
    records = build_from_parquet(
        MANIFEST,
        download=lambda repo, parquet, repo_type: "/fake.parquet",
        read_table=lambda path: Table(),
    )
    assert [r["instance_id"] for r in records] == ["a__r-1", "b__r-2"]


def test_build_from_parquet_missing_id_fails_closed():
    class Table:
        def to_pylist(self):
            return [{"instance_id": "a__r-1", "repo": "a/r", "base_commit": "c1"}]
    with pytest.raises(DatasetError, match="not present"):
        build_from_parquet(
            MANIFEST,
            download=lambda repo, parquet, repo_type: "/fake.parquet",
            read_table=lambda path: Table(),
        )


def test_write_dataset_roundtrip(tmp_path):
    path = tmp_path / "ds.jsonl"
    write_dataset([{"b": 2, "a": 1}, {"a": 3}], path)
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert [json.loads(l) for l in lines] == [{"a": 1, "b": 2}, {"a": 3}]
