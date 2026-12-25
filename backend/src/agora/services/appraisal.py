"""ADR-0093 GAL appraisal service.

Appraisals are ``Assessment`` rows carrying a rubric-versioned profile.
Publishing a new appraisal supersedes the prior active one for the same
target (never edits it). Rubrics must exist and be active before use.
Blind review masks reviewer identity on read via ``blind_view``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.appraisal import (
    AppraisalError,
    check_verdict_consistency,
    default_rubric_definitions,
    derive_verdict,
)
from agora.core.errors import DomainError, ErrorCode, not_found, validation_error
from agora.core.ids import new_id
from agora.db.models import Assessment, RubricVersion


async def seed_default_rubrics(session: AsyncSession) -> list[RubricVersion]:
    """Insert the initial GAL rubrics if absent; idempotent."""
    created: list[RubricVersion] = []
    for name, definition in default_rubric_definitions().items():
        existing = (
            await session.execute(
                select(RubricVersion).where(
                    RubricVersion.name == name,
                    RubricVersion.version == definition["version"],
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue
        row = RubricVersion(
            id=new_id(),
            name=name,
            version=definition["version"],
            kind=definition["kind"],
            definition=definition,
            status="active",
        )
        session.add(row)
        await session.flush()
        created.append(row)
    return created


async def propose_appraisal(
    session: AsyncSession,
    *,
    target_type: str,
    target_id: str,
    target_version: str | None,
    reviewer: str,
    profile: dict[str, Any],
    rubric_version: str,
    kind: str,
    blind: bool = False,
    rationale: str | None = None,
    verdict: str | None = None,
) -> Assessment:
    """Validate + publish an appraisal, superseding the prior active one.

    `kind` is explicit: source appraisals use target_type "evidence" with
    a source_version id; evidence appraisals use target_type "evidence"
    with an evidence_link id. The rubric kind must match.
    """
    if kind not in ("source", "evidence"):
        raise validation_error(f"unknown appraisal kind: {kind!r}")
    rubric_name = "gal-source" if kind == "source" else "gal-evidence"
    rubric = (
        await session.execute(
            select(RubricVersion).where(
                RubricVersion.name == rubric_name,
                RubricVersion.version == rubric_version,
            )
        )
    ).scalar_one_or_none()
    if rubric is None or rubric.status != "active":
        raise DomainError(
            ErrorCode.validation_error,
            f"rubric version {rubric_version!r} is not an active rubric",
        )
    if rubric.kind != kind:
        raise validation_error(
            f"rubric {rubric_version!r} is kind {rubric.kind!r}, "
            f"but target_type {target_type!r} requires {kind!r}"
        )
    try:
        derived = derive_verdict(profile)
        if verdict is not None:
            check_verdict_consistency(profile, verdict)
    except AppraisalError as exc:
        raise validation_error(str(exc)) from exc
    prior = (
        await session.execute(
            select(Assessment)
            .where(
                Assessment.target_type == target_type,
                Assessment.target_id == target_id,
                Assessment.target_version == target_version,
                Assessment.superseded_by.is_(None),
            )
            .order_by(Assessment.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    row = Assessment(
        id=new_id(),
        target_type=target_type,
        target_id=target_id,
        target_version=target_version,
        reviewer=reviewer,
        verdict=verdict or derived,
        rationale=rationale,
        rubric_version=rubric_version,
        profile=profile,
        blind=blind,
        critical_flags=list(profile.get("critical_flags", [])),
    )
    session.add(row)
    await session.flush()
    if prior is not None and prior.id != row.id:
        prior.superseded_by = row.id
        await session.flush()
    return row


async def list_appraisals(
    session: AsyncSession, *, target_id: str, blind: bool = False
) -> list[dict[str, Any]]:
    """Active (non-superseded) appraisals for a target, oldest first."""
    rows = (
        (
            await session.execute(
                select(Assessment)
                .where(
                    Assessment.target_id == target_id,
                    Assessment.superseded_by.is_(None),
                )
                .order_by(Assessment.created_at)
            )
        )
        .scalars()
        .all()
    )
    out: list[dict[str, Any]] = []
    for row in rows:
        data: dict[str, Any] = {
            "id": row.id,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "target_version": row.target_version,
            "reviewer": row.reviewer,
            "verdict": row.verdict,
            "rubric_version": row.rubric_version,
            "profile": row.profile,
            "blind": row.blind,
        }
        if blind or row.blind:
            data["reviewer"] = "blind"
        out.append(data)
    return out


async def adjudicate(session: AsyncSession, *, assessment_id: str, reviewer: str, note: str) -> Assessment:
    """Record an adjudication note on an appraisal (superseding it)."""
    row = (
        await session.execute(select(Assessment).where(Assessment.id == assessment_id))
    ).scalar_one_or_none()
    if row is None:
        raise not_found("assessment")
    prior_adjudication = dict(row.adjudication or {})
    prior_adjudication.setdefault("rounds", 0)
    prior_adjudication["rounds"] += 1
    prior_adjudication["last"] = {"reviewer": reviewer, "note": note}
    new_row = Assessment(
        id=new_id(),
        target_type=row.target_type,
        target_id=row.target_id,
        target_version=row.target_version,
        reviewer=reviewer,
        verdict=row.verdict,
        rationale=row.rationale,
        rubric_version=row.rubric_version,
        profile=row.profile,
        scope_claim_ids=row.scope_claim_ids,
        critical_flags=row.critical_flags,
        blind=row.blind,
        adjudication=prior_adjudication,
    )
    session.add(new_row)
    await session.flush()
    row.superseded_by = new_row.id
    await session.flush()
    return new_row
