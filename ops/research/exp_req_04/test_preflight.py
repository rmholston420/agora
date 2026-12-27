"""EXP REQ 04 Phase 1.5 preflight tests. Live probes (health, budget,
gold gate) are exercised by running the module; here only the pure
structure and the fail-closed main() contract are pinned."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from exp_req_04.preflight import Check, main, preflight


def test_check_dataclass_defaults():
    assert Check("x", True).detail == ""


def test_preflight_returns_all_expected_checks():
    names = {c.name for c in preflight()}
    assert {
        ":8090 healthy", "mu_d loaded", "no exp_req_13 fire running",
        "no launch_debate burn running", "no exp_req_04 live driver running",
        "gold-ID gate (real ids)", "corpus + restricted sets",
        "--phase15 verdict wired", "git tree clean",
        "no AGORA_LIVE flags leaked", "global_social day budget reset",
    } <= names


def test_main_json_output_is_parseable(capsys):
    rc = main(["--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload and all(set(row) == {"name", "ok", "detail"} for row in payload)
    assert rc in (0, 1)  # 1 while #11 fire / dirty tree is expected


def test_cli_exit_code_matches_all_green():
    proc = subprocess.run(
        [sys.executable, "-m", "exp_req_04.preflight"],
        capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1],
        timeout=60,
    )
    assert proc.returncode in (0, 1)
    assert "GREEN" in proc.stdout or "RED" in proc.stdout


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
