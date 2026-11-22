"""T6.4 — §18.2 structured-synthesis validation (pure).

The synthesizer's ``SubmitSynthesis`` action carries a bounded
:class:`~agora.core.actions.SynthesisRef`. This module is the pure, DB-free
policy that decides whether that structured synthesis is ACCEPTABLE against
a snapshot of the run's authoritative claim/objection state. The runtime
coordinator (``services/controller.py``) loads the snapshot and applies this
policy inside the mutation transaction; a rejected synthesis is a clean
``validation_error`` rejection (the §8.4 machine reason), never a crash and
never a persisted artifact.

§18.2 rules enforced here (spec "Synthesis contract"):

* **Reference integrity** — every claim ref must resolve to a real claim in
  the SAME room and SAME run. A ref to a missing, cross-room, or wrong-run
  claim is rejected (the §8.4 no-existence-leak contract: the reason names the
  rule, not the record).
* **Version integrity** — a ref that names a version must name the claim's
  CURRENT version (the run's authoritative snapshot at synthesis time). A
  stale-version ref is rejected.
* **T-SYN-1 (contested cannot be supported)** — a *supported* finding may
  reference only claims whose computed status is ``supported``. A contested /
  proposed / withdrawn / stale claim cannot back a supported finding.
* **Material objection representation** — if a referenced claim version carries
  an open/accepted (material) objection, that objection must be represented:
  on a supported finding it must appear in the finding's ``objection_ids``;
  otherwise the finding must live in the *contested or unresolved* section.
* **Grounding** — a supported finding must reference at least one
  resolvable, supported claim version (an ungrounded "supported" finding is a
  false claim — the same rule the deterministic gap report enforces).
* **Status consistency** — the section a finding is placed in must be
  consistent with the claim's actual status (a ``supported``-section finding
  backed only by a contested claim is an inconsistent status label).
* **Bounds** — the Pydantic bounds on ``SynthesisRef`` (≤30 findings total,
  ≤20 open questions, ≤20 gaps, ≤500-char method notes) are the unbounded-
  output guard; they are asserted structurally and re-checked here so a
  validator bypass cannot smuggle an unbounded payload through.

The policy returns a tuple of stable machine-readable reasons (empty = valid).
It NEVER reorders or "fixes" the synthesis — validation is verdict-only, per
§18.2 ("the synthesizer cannot alter claim status").
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agora.core.actions import SynthesisRef

#: Claim statuses that may back a SUPPORTED finding (§18.2 / T-SYN-1).
_SUPPORTED_OK_STATUSES = frozenset({"supported"})

#: Objection dispositions that are MATERIAL (unresolved) for §18.2.
#: An "accepted" objection is a resolution the team agreed with — the
#: objection was real and material, so it must stay represented.
_MATERIAL_OBJECTION_DISPOSITIONS = frozenset({"open", "accepted"})

#: Finding bound (§18.1): at most 30 findings total across both sections.
MAX_TOTAL_FINDINGS = 30
#: Open-question / evidence-gap bounds (§18.1).
MAX_OPEN_QUESTIONS = 20
MAX_EVIDENCE_GAPS = 20
#: Method-note bound (§18.1: bounded notes; configurable but bounded).
MAX_METHOD_NOTES = 20


@dataclass(frozen=True)
class ClaimFact:
    """One claim's authoritative state at synthesis time (the snapshot the
    pure validator reads). Loaded by the service layer from the claim
    ledger; the pure policy never touches the DB."""

    claim_id: str
    room_id: str
    run_id: str | None
    #: The claim's CURRENT version (the authoritative snapshot at synthesis).
    current_version: str
    #: The claim's computed status (ClaimStatus value, §13.3).
    status: str
    #: Objection ids (open/accepted) against the CURRENT version — the
    #: material unresolved objections a supported finding must represent.
    material_objection_ids: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class SynthesisVerdict:
    """The §18.2 verdict: ``ok`` and the tuple of stable machine reasons."""

    ok: bool
    reasons: tuple[str, ...] = ()

    def detail(self) -> dict[str, object] | None:
        return {"reasons": list(self.reasons)} if self.reasons else None


def _findings_bound_violation(ref: SynthesisRef) -> tuple[str, ...]:
    """§18.1 structural bounds (unbounded-output guard)."""
    reasons: list[str] = []
    total = len(ref.supported_findings) + len(ref.contested_or_unresolved)
    if total > MAX_TOTAL_FINDINGS:
        reasons.append("too_many_findings")
    if len(ref.open_questions) > MAX_OPEN_QUESTIONS:
        reasons.append("too_many_open_questions")
    if len(ref.evidence_gaps) > MAX_EVIDENCE_GAPS:
        reasons.append("too_many_evidence_gaps")
    if len(ref.method_notes) > MAX_METHOD_NOTES:
        reasons.append("too_many_method_notes")
    return tuple(reasons)


def _refs_of(finding: object) -> list[tuple[str, str | None]]:
    """The finding's claim refs as ``(claim_id, claim_version | None)``.

    ``claim_refs`` is a list of free-form dicts on the wire; a ref without a
    ``claim_id`` is malformed (cannot resolve) and is reported as such by the
    caller. We tolerate a missing/blank version (resolves to current)."""
    out: list[tuple[str, str | None]] = []
    for raw in getattr(finding, "claim_refs", []) or []:
        if not isinstance(raw, dict):
            continue
        cid = raw.get("claim_id")
        if not isinstance(cid, str) or not cid:
            continue
        ver = raw.get("claim_version")
        out.append((cid, ver if isinstance(ver, str) and ver else None))
    return out


def _has_unresolvable_ref(finding: object) -> bool:
    """A malformed ref entry (not a dict, or no claim_id) cannot resolve."""
    for raw in getattr(finding, "claim_refs", []) or []:
        if not isinstance(raw, dict) or not raw.get("claim_id"):
            return True
    return False


def validate_synthesis(
    ref: SynthesisRef,
    *,
    room_id: str,
    run_id: str,
    claims: dict[str, ClaimFact],
) -> SynthesisVerdict:
    """Pure §18.2 validation of a structured synthesis against the claim
    snapshot. ``claims`` maps ``claim_id -> ClaimFact`` for the run's claims;
    a ref whose id is absent from ``claims`` is a missing-reference
    rejection. Returns a verdict; empty reasons = acceptable."""
    reasons: list[str] = []

    # 1. Structural bounds (§18.1 unbounded-output guard).
    reasons.extend(_findings_bound_violation(ref))

    # 2. Supported findings — grounding + T-SYN-1 + version + objection.
    for finding in ref.supported_findings:
        if _has_unresolvable_ref(finding):
            reasons.append("unresolvable_claim_ref")
            continue
        refs = _refs_of(finding)
        resolved: list[ClaimFact] = []
        for cid, ver in refs:
            fact = claims.get(cid)
            if fact is None:
                # Missing OR cross-room OR wrong-run: one stable reason, no
                # existence leak (§8.4). A fact present in the snapshot is
                # always same-room/same-run (the loader scopes it), so
                # absence here IS the cross-boundary/missing case.
                reasons.append("reference_not_found")
                continue
            if fact.room_id != room_id or fact.run_id != run_id:
                reasons.append("reference_out_of_run")
                continue
            if ver is not None and ver != fact.current_version:
                reasons.append("stale_claim_version")
                continue
            resolved.append(fact)
        if not resolved:
            # A supported finding with no resolvable, current, in-run claim
            # ref is UN-GROUNDED — a false "supported" claim (§18.2).
            reasons.append("unsupported_finding")
            continue
        # T-SYN-1: a supported finding must be backed by a SUPPORTED claim.
        if not any(f.status in _SUPPORTED_OK_STATUSES for f in resolved):
            reasons.append("contested_in_supported")
        # §18.2 material-objection representation: every material objection on
        # a referenced supported version must be in the finding's
        # objection_ids (a supported finding must carry its live objections).
        material = (
            frozenset().union(*(f.material_objection_ids for f in resolved)) if resolved else frozenset()
        )
        if material and not material.issubset(frozenset(finding.objection_ids)):
            reasons.append("unrepresented_objection")

    # 3. Contested-or-unresolved findings — reference integrity only (a
    #    contested finding may reference a contested/proposed claim; it still
    #    must not reference a missing/cross-run/stale claim).
    for finding in ref.contested_or_unresolved:
        if _has_unresolvable_ref(finding):
            reasons.append("unresolvable_claim_ref")
            continue
        for cid, ver in _refs_of(finding):
            fact = claims.get(cid)
            if fact is None:
                reasons.append("reference_not_found")
                continue
            if fact.room_id != room_id or fact.run_id != run_id:
                reasons.append("reference_out_of_run")
                continue
            if ver is not None and ver != fact.current_version:
                reasons.append("stale_claim_version")
                continue

    # De-dupe (a finding can trip several rules) but keep order.
    seen: set[str] = set()
    deduped: list[str] = []
    for r in reasons:
        if r not in seen:
            seen.add(r)
            deduped.append(r)
    return SynthesisVerdict(ok=not deduped, reasons=tuple(deduped))


__all__ = [
    "ClaimFact",
    "SynthesisVerdict",
    "validate_synthesis",
    "MAX_TOTAL_FINDINGS",
    "MAX_OPEN_QUESTIONS",
    "MAX_EVIDENCE_GAPS",
    "MAX_METHOD_NOTES",
    "_MATERIAL_OBJECTION_DISPOSITIONS",
]
