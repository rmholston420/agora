"""EXP REQ 02 auditor-brief mechanism tests (fail-closed, no GPU)."""

import hashlib

import pytest

from debate_arms import AUDITOR_ROLE, MAX_SEAT_BRIEF_CHARS, load_auditor_brief, resolve_arm


def test_load_auditor_brief_returns_text_and_sha256(tmp_path):
    p = tmp_path / "brief.md"
    p.write_text("  minority evidence: X  \n")
    text, sha = load_auditor_brief(str(p))
    assert text == "minority evidence: X"
    assert sha == hashlib.sha256(b"minority evidence: X").hexdigest()


def test_load_auditor_brief_missing_file_aborts(tmp_path):
    with pytest.raises(SystemExit, match="unreadable"):
        load_auditor_brief(str(tmp_path / "nope.md"))


def test_load_auditor_brief_empty_aborts(tmp_path):
    p = tmp_path / "brief.md"
    p.write_text("   \n")
    with pytest.raises(SystemExit, match="is empty"):
        load_auditor_brief(str(p))


def test_load_auditor_brief_over_cap_aborts(tmp_path):
    p = tmp_path / "brief.md"
    p.write_text("x" * (MAX_SEAT_BRIEF_CHARS + 1))
    with pytest.raises(SystemExit, match="cap"):
        load_auditor_brief(str(p))


def test_auditor_role_is_enum_role_not_label():
    # Brief injection matches enum_role == "auditor", never charter labels
    # like "experimental-reviewer" (smoke 01a2a490 lesson).
    assert AUDITOR_ROLE == "auditor"


def test_resolve_arm_rejects_typo(monkeypatch):
    monkeypatch.setenv("AGORA_DEBATE_ARM", "defualt")
    with pytest.raises(SystemExit, match="not one of"):
        resolve_arm()


def test_resolve_arm_defaults(monkeypatch):
    monkeypatch.delenv("AGORA_DEBATE_ARM", raising=False)
    assert resolve_arm() == "default"
