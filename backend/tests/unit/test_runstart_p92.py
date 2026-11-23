"""T9.2 / ADR-0037 (P9.2) unit acceptance: the RunStart profile-override
schema.

Pure pydantic (no DB): ``profile_overrides`` is an optional handle→
profile-version-id map that defaults to ``{}``, accepts a populated map, and
coexists with the run-start schema's ``extra="forbid"`` contract (an unknown
top-level key is still rejected).
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from agora.api.schemas import RunStart


def test_profile_overrides_defaults_to_empty() -> None:
    body = RunStart()
    assert body.profile_overrides == {}
    # Pre-P9.2 defaults are otherwise unchanged.
    assert body.budget == {}
    assert body.phase_caps == {}
    assert body.auto_phase_exit is False


def test_profile_overrides_accepts_handle_to_version_map() -> None:
    body = RunStart(profile_overrides={"auditor-1": "pv-abc", "invest-1": "pv-def"})
    assert body.profile_overrides == {"auditor-1": "pv-abc", "invest-1": "pv-def"}


def test_profile_overrides_rejects_wrong_value_type() -> None:
    # The value must be a profile-version id (str), not a nested object.
    with pytest.raises(ValidationError):
        RunStart(profile_overrides={"auditor-1": {"id": "pv-abc"}})  # type: ignore[arg-type]


def test_unknown_top_level_key_still_forbidden() -> None:
    # extra="forbid" is preserved: the new field is a declared member, not a
    # license for unknown fields.
    with pytest.raises(ValidationError):
        RunStart.model_validate({"profile_overrides": {}, "bogus_key": 1})
