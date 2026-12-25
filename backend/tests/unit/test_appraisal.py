"""INT-EV-03 appraisal core tests (pure)."""

from __future__ import annotations

import pytest

from agora.core.appraisal import (
    AppraisalError,
    check_verdict_consistency,
    derive_verdict,
    validate_profile,
)

SOURCE_PROFILE = {
    "dimensions": {
        "S1": "met",
        "S2": "met",
        "S3": "partial",
        "S4": "met",
        "S5": "met",
        "SU": "met",
    },
    "confidence": "moderate",
}


def test_source_profile_valid_and_derives_qualified() -> None:
    validate_profile("source", SOURCE_PROFILE)
    assert derive_verdict(SOURCE_PROFILE) == "qualified"


def test_missing_dimension_rejected() -> None:
    bad = {"dimensions": {"S1": "met"}}
    with pytest.raises(AppraisalError, match="missing dimensions"):
        validate_profile("source", bad)


def test_invalid_value_rejected() -> None:
    bad = {"dimensions": {**SOURCE_PROFILE["dimensions"], "S2": "excellent"}}
    with pytest.raises(AppraisalError, match="invalid value"):
        validate_profile("source", bad)


def test_critical_flag_forces_critical() -> None:
    profile = {
        **SOURCE_PROFILE,
        "critical_flags": ["retraction_notice"],
    }
    assert derive_verdict(profile) == "critical"
    with pytest.raises(AppraisalError, match="inconsistent"):
        check_verdict_consistency(profile, "supported")


def test_unmet_critical_dim_forces_critical() -> None:
    profile = {"dimensions": {**SOURCE_PROFILE["dimensions"], "S1": "unmet"}}
    assert derive_verdict(profile) == "critical"


def test_unmet_noncritical_caps_at_unsupported() -> None:
    profile = {"dimensions": {**SOURCE_PROFILE["dimensions"], "S4": "unmet"}}
    assert derive_verdict(profile) == "unsupported"


def test_all_met_derives_supported() -> None:
    profile = {
        "dimensions": {
            "E1": "met",
            "E2": "met",
            "E3": "met",
            "E4": "met",
            "EU": "met",
        }
    }
    validate_profile("evidence", profile)
    assert derive_verdict(profile) == "supported"


def test_invalid_confidence_rejected() -> None:
    bad = {**SOURCE_PROFILE, "confidence": "certain"}
    with pytest.raises(AppraisalError, match="invalid confidence"):
        validate_profile("source", bad)
