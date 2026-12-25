"""ADR-0093 / GAL qualitative appraisal core (pure, no I/O).

Rubrics are versioned dimension sets. A source appraisal uses S1-S5
plus the SU sentinel; an evidence appraisal uses E1-E4 plus EU.
Dimension values are met / partial / unmet / not_applicable / unknown.
The GAL claim-confidence ladder lives on the appraisal profile only —
``ClaimVersion.confidence`` (low/medium/high) is untouched.

Verdict consistency is mechanical: a profile carrying critical flags
may only be published as verdict ``critical``; any ``unmet`` dimension
caps the verdict at ``unsupported`` unless a critical flag forces
``critical``. Supersession is a service concern (new row +
``superseded_by``), never an in-place edit.
"""

from __future__ import annotations

from typing import Any

SOURCE_DIMS: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5")
EVIDENCE_DIMS: tuple[str, ...] = ("E1", "E2", "E3", "E4")
SENTINELS: dict[str, str] = {"source": "SU", "evidence": "EU"}

DIMENSION_VALUES: frozenset[str] = frozenset({"met", "partial", "unmet", "not_applicable", "unknown"})
# Dimensions whose `unmet` value is a critical defect regardless of flags.
CRITICAL_DIMS: frozenset[str] = frozenset({"S1", "E1"})

CONFIDENCE_LADDER: tuple[str, ...] = (
    "high",
    "moderate",
    "low",
    "very_low",
    "unresolved",
    "unassessed",
)

VALID_KINDS: frozenset[str] = frozenset({"source", "evidence"})


class AppraisalError(ValueError):
    """Raised when a profile or verdict violates the appraisal contract."""


def required_dimensions(kind: str) -> tuple[str, ...]:
    """The exact dimension set for a rubric kind, sentinel included."""
    if kind not in VALID_KINDS:
        raise AppraisalError(f"unknown appraisal kind: {kind!r}")
    dims = SOURCE_DIMS if kind == "source" else EVIDENCE_DIMS
    return (*dims, SENTINELS[kind])


def validate_profile(kind: str, profile: dict[str, Any]) -> None:
    """Validate a dimension profile against the kind's rubric contract."""
    required = required_dimensions(kind)
    dims = profile.get("dimensions")
    if not isinstance(dims, dict):
        raise AppraisalError("profile.dimensions must be an object")
    missing = [d for d in required if d not in dims]
    extra = [d for d in dims if d not in required]
    if missing:
        raise AppraisalError(f"profile missing dimensions: {missing}")
    if extra:
        raise AppraisalError(f"profile has unknown dimensions: {extra}")
    for name, value in dims.items():
        if value not in DIMENSION_VALUES:
            raise AppraisalError(
                f"dimension {name} has invalid value {value!r} (allowed: {sorted(DIMENSION_VALUES)})"
            )
    confidence = profile.get("confidence")
    if confidence is not None and confidence not in CONFIDENCE_LADDER:
        raise AppraisalError(f"invalid confidence {confidence!r}")
    flags = profile.get("critical_flags", [])
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        raise AppraisalError("profile.critical_flags must be a list of strings")


def derive_verdict(profile: dict[str, Any]) -> str:
    """Derive the only consistent verdict for a validated profile."""
    validate_profile("source" if "S1" in profile.get("dimensions", {}) else "evidence", profile)
    dims: dict[str, str] = profile["dimensions"]
    if profile.get("critical_flags") or any(dims.get(d) == "unmet" for d in CRITICAL_DIMS):
        return "critical"
    if any(v == "unmet" for v in dims.values()):
        return "unsupported"
    if any(v in ("partial", "unknown") for v in dims.values()):
        return "qualified"
    return "supported"


def check_verdict_consistency(profile: dict[str, Any], verdict: str) -> None:
    """Reject a verdict that contradicts the profile it claims to summarize."""
    expected = derive_verdict(profile)
    if verdict != expected:
        raise AppraisalError(f"verdict {verdict!r} inconsistent with profile (expected {expected!r})")


def blind_view(assessment: dict[str, Any]) -> dict[str, Any]:
    """Return a copy with reviewer identity masked for blind review."""
    view = dict(assessment)
    view["reviewer"] = "blind"
    return view


def default_rubric_definitions() -> dict[str, dict[str, Any]]:
    """Seed definitions for the initial GAL rubrics (version 1.0.0)."""
    return {
        "gal-source": {
            "version": "1.0.0",
            "kind": "source",
            "dimensions": list(required_dimensions("source")),
            "values": sorted(DIMENSION_VALUES),
            "critical_dims": sorted(CRITICAL_DIMS & set(SOURCE_DIMS)),
            "status": "active",
        },
        "gal-evidence": {
            "version": "1.0.0",
            "kind": "evidence",
            "dimensions": list(required_dimensions("evidence")),
            "values": sorted(DIMENSION_VALUES),
            "critical_dims": sorted(CRITICAL_DIMS & set(EVIDENCE_DIMS)),
            "status": "active",
        },
    }
