"""coder_driver tests: fake `hermes` commands only — no model calls."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_14.battery import FEATURES  # noqa: E402
from exp_req_14.coder_driver import (  # noqa: E402
    _tokens_from_usage,
    build_brief,
    make_coder_driver,
)


def _fake_hermes(tmp_path: Path, body: str) -> str:
    script = tmp_path / "fake-hermes"
    script.write_text(f"#!/bin/sh\necho '{body}'\n")
    script.chmod(0o755)
    return str(script)


def _fake_hermes_usage(tmp_path: Path, usage: dict) -> str:
    """Fake `hermes` that writes a flat --usage-file payload, like the real CLI."""
    script = tmp_path / "fake-hermes-usage"
    script.write_text(
        "#!/bin/sh\n"
        'while [ $# -gt 0 ]; do case "$1" in --usage-file) shift; '
        f'printf %s \'{json.dumps(usage)}\' > "$1";; esac; shift; done\n'
        "echo built\n"
    )
    script.chmod(0o755)
    return str(script)


def test_brief_names_feature_and_contract(tmp_path):
    brief = build_brief(FEATURES[0], "B", tmp_path)
    assert FEATURES[0].fid in brief and "acceptance" in brief


def test_usage_block_wins_over_estimate():
    payload = {"usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500}}
    assert _tokens_from_usage(payload, "x" * 400, "y" * 400) == 1500


def test_estimate_fallback_is_nonzero(tmp_path):
    driver = make_coder_driver(hermes_cmd=_fake_hermes(tmp_path, "done"))
    tokens = driver(FEATURES[0], "A", tmp_path)
    assert tokens > 0


def test_usage_json_from_fake_command(tmp_path):
    driver = make_coder_driver(
        hermes_cmd=_fake_hermes_usage(tmp_path, {"total_tokens": 4200})
    )
    assert driver(FEATURES[1], "A", tmp_path) == 4200


def test_nonzero_exit_raises(tmp_path):
    script = tmp_path / "fail-hermes"
    script.write_text("#!/bin/sh\necho boom >&2\nexit 3\n")
    script.chmod(0o755)
    with pytest.raises(RuntimeError, match="exited 3"):
        make_coder_driver(hermes_cmd=str(script))(FEATURES[0], "A", tmp_path)
