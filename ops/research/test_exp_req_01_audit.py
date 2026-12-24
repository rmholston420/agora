"""EXP REQ 01 audit test: floors re-derived from on-disk outputs."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_01_audit import audit, load_cells  # noqa: E402


def test_sixty_cells_loaded():
    assert len(load_cells()) == 60


def test_floors_match_score_up():
    floors, issues = audit()
    assert issues == []
    assert floors["pairs"] == 30
    assert floors["agreement"] == 0.6
    assert floors["agreement_pass"] is False
    assert floors["thin_claims"] == 156
    assert floors["full_claims"] == 149
    assert floors["flip_pass"] is True
    assert floors["coverage_pass"] is True


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-q"]))
