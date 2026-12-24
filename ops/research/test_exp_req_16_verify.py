"""EXP REQ 16 seal-verifier tests (read-only, tmp copies only)."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_16_verify import MANIFEST, SEALED, verify  # noqa: E402


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(tmp_path: Path, manifest: dict, sealed: dict) -> tuple[Path, Path]:
    m = tmp_path / "manifest.json"
    s = tmp_path / "sealed.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    s.write_text(json.dumps(sealed), encoding="utf-8")
    return m, s


def test_real_files_pass():
    assert verify() == []


def test_tampered_count_fails(tmp_path):
    manifest, sealed = _load(MANIFEST), _load(SEALED)
    manifest["tuning"] = manifest["tuning"][:-1]
    m, s = _write(tmp_path, manifest, sealed)
    assert any("tuning count" in i for i in verify(m, s))


def test_overlap_fails(tmp_path):
    manifest, sealed = _load(MANIFEST), _load(SEALED)
    sealed["held_out"][0] = copy.deepcopy(manifest["tuning"][0])
    m, s = _write(tmp_path, manifest, sealed)
    assert any("overlap" in i for i in verify(m, s))


def test_missing_banner_fails(tmp_path):
    manifest, sealed = _load(MANIFEST), _load(SEALED)
    del sealed["SEALED"]
    m, s = _write(tmp_path, manifest, sealed)
    assert any("SEALED" in i for i in verify(m, s))


def test_seed_mismatch_fails(tmp_path):
    manifest, sealed = _load(MANIFEST), _load(SEALED)
    sealed["seed"] = "other"
    m, s = _write(tmp_path, manifest, sealed)
    assert any("seed" in i for i in verify(m, s))


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-q"]))
