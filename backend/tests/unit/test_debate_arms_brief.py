"""EXP REQ 02 per-seat auditor brief loader (ops/research/debate_arms.py).

Fail-closed discipline: missing/empty/oversize brief files abort with
SystemExit before any GPU minute is spent.
"""

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[3] / "ops" / "research" / "debate_arms.py"


@pytest.fixture(scope="module")
def arms():
    spec = importlib.util.spec_from_file_location("debate_arms", _PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["debate_arms"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_load_auditor_brief_returns_text_and_sha256(arms, tmp_path):
    f = tmp_path / "brief.md"
    f.write_text("MINORITY-EVIDENCE ITEM: the replication failed.\n")
    text, sha = arms.load_auditor_brief(str(f))
    assert text == "MINORITY-EVIDENCE ITEM: the replication failed."
    assert sha == hashlib.sha256(text.encode()).hexdigest()


def test_load_auditor_brief_missing_file_fails_closed(arms, tmp_path):
    with pytest.raises(SystemExit):
        arms.load_auditor_brief(str(tmp_path / "nope.md"))


def test_load_auditor_brief_empty_fails_closed(arms, tmp_path):
    f = tmp_path / "brief.md"
    f.write_text("   \n")
    with pytest.raises(SystemExit):
        arms.load_auditor_brief(str(f))


def test_load_auditor_brief_over_cap_fails_closed(arms, tmp_path):
    f = tmp_path / "brief.md"
    f.write_text("x" * (arms.MAX_SEAT_BRIEF_CHARS + 1))
    with pytest.raises(SystemExit):
        arms.load_auditor_brief(str(f))


def test_auditor_role_is_auditor_protocol_role(arms):
    # Matched on enum_role, not the charter-derived label (see smoke
    # 01a2a490: "experimental-reviewer" silently matched nothing).
    assert arms.AUDITOR_ROLE == "auditor"
