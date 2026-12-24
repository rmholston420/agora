"""Meta-test: the acceptance suite must pass against the reference app
and fail (import error) against a workspace with no expense_tracker.
This proves the suite tests the workspace, not itself.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ACCEPTANCE = HERE / "acceptance" / "test_acceptance.py"
REFERENCE = HERE / "reference"


def _run(pythonpath: str) -> subprocess.CompletedProcess:
    env = {"PYTHONPATH": pythonpath, "PATH": "/usr/bin:/bin"}
    import os

    env = {**os.environ, "PYTHONPATH": pythonpath}
    return subprocess.run(
        [sys.executable, "-m", "pytest", str(ACCEPTANCE), "-q"],
        capture_output=True, text=True, env=env, timeout=180,
    )


def test_acceptance_passes_against_reference():
    result = _run(str(REFERENCE))
    assert result.returncode == 0, result.stdout + result.stderr


def test_acceptance_fails_without_workspace_package(tmp_path):
    result = _run(str(tmp_path))
    assert result.returncode != 0
    assert "expense_tracker" in result.stdout + result.stderr
