"""Panel export tests: parse the frozen packs, guard drift."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_09_11_12.panel_export import (  # noqa: E402
    export_json,
    parse_packs,
    render_handout,
)


def test_real_packs_parse_with_preregistered_counts():
    packs = parse_packs()
    assert {k: len(v["tasks"]) for k, v in packs.items()} == {"09": 4, "11": 4, "12": 3}
    assert packs["12"]["panel_gate"] == "n>=6/arm"
    assert all("Flip rule" not in v["flip_rule"] for v in packs.values())


def test_drifted_pack_is_refused(tmp_path):
    bad = tmp_path / "packs.md"
    bad.write_text(
        "# packs\n\n## EXP REQ 09 — X\n- Primary metrics: time\n- Flip rule: x\n  1. only task\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="expected 4 tasks"):
        parse_packs(bad)


def test_export_roundtrip_and_handout(tmp_path):
    packs = export_json(out=tmp_path / "packs.json")
    assert len(packs) == 3
    handout = render_handout(packs)
    assert "EXP REQ 12" in handout and "n>=6/arm" in handout
