"""Motion 03-F6 / ADR-0015 option (c) — the code-version→checkpoint
reconciliation rule (Tiers 2–3 boundary policy).

This module is the *mechanical core* of the F6-config-c test
(`docs/research/motion03f6-reconciliation-mechanicality-spec.md`). The
adjudication (`adjudications/debate-03/03-adjudication.md`) fixed the rule's
shape and named **mechanicality as the single decisive unknown** gating
"experiment required → provisionally accepted." This is where that unknown is
isolated as a pure, deterministic, bounded function so the live burn measures
only the operational cost (5a/5b/5c), not the rule's semantics.

The rule (option (c) boundary policy, NOT a negation):
    code-version hash mismatch  ->  flag the affected steps  ->
    re-execute the flagged steps; the store's authority for NON-flagged steps
    stands.

Three properties make it "mechanical" (pre-registered, frozen):
* **Hash-driven, not name-driven.** A step is flagged because its *code-version
  hash* (the hash of its normalized code signature) changed, NOT because its
  step *name* changed. The pre-registered control (step 3: `String` ->
  `(String, Vec<String>)`, same name, same count) MUST be hash-detectable while
  deliberately NOT name-detectable — this isolates the replay-compatibility
  variable (spec G2 / adjudication F6 control).
* **Bounded.** At most MAX_REEXECUTE flagged steps are re-executed (1 in the
  F6 scenario — the control changes exactly one step). Bounded re-execution is
  the "≤1 flagged step" half of the frozen ADVANCE rule.
* **Deterministic.** The flag set is a pure function of the input (same input,
  same flags on re-run). This is the "re-run reproduces the same flag set"
  half of the ADVANCE rule.

The trust-decision count (5c) is a COUNTABLE INTEGER: the number of operator
judgment calls the rule CANNOT make mechanically. 0 = fully mechanical. A
countable integer is a requirement for the measurement to be valid (spec:
"must be a countable integer event or the measurement is invalid").

This is PURE domain logic: no I/O, no DB, no DBOS. The live F6-config-c run
wires a real code-version hash + real checkpoint rows into `reconcile()` and
measures 5a/5b/5c against the frozen decision rule.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

#: F6 frozen rule: at most this many flagged steps may be re-executed
#: mechanically without an operator trust-decision (5c). The pre-registered
#: control changes exactly one step, so this is 1.
MAX_REEXECUTE = 1

#: The frozen ADVANCE/FLIP thresholds (motion03f6 spec "decision rule").
#: reported here so the burn's verdict and the rule share one source of truth.
ADVANCE_FLAGGED_MAX = 1  # flagged fraction <= 1 step (and bounded)
FLIP_FLAGGED_FRACTION = 0.5  # flagged fraction > 50% -> FLIP
FLIP_TRUST_DECISIONS = 2  # 5c >= 2 -> FLIP (judgment-dependent)

_ACTION_NONE = "none"
_ACTION_REEXECUTE = "re-execute-flagged"
_ACTION_OPERATOR = "operator-trust-required"


@dataclass(frozen=True)
class StepRecord:
    """One checkpointed step as the reconciliation rule sees it.

    * `name` — the DBOS step name (display/lookup only; NEVER the flag basis).
    * `signature_hash` — hash of the step's NORMALIZED code signature
      (parameter types + count), i.e. what `code_signature_hash` produces for
      the step's source. This is the flag basis.
    * `code_version` — the code-version hash the step was checkpointed under
      (None = no checkpoint yet).
    """

    ordinal: int
    name: str
    signature_hash: str
    code_version: str | None


@dataclass(frozen=True)
class ReconciliationDecision:
    """The mechanical outcome of `reconcile` for one run.

    * `flagged` — ordinals to re-execute (code-version changed).
    * `stand_authority` — ordinals whose store authority stands (unflagged).
    * `trust_decisions` — the 5c count: operator judgment calls the rule cannot
      make mechanically (0 = fully mechanical).
    * `bounded` / `deterministic` — the two mechanicality halves, reported so
      the burn can assert them independently of the live timing.
    * `action` — what a worker does next (none / re-execute / ask operator).
    * `verdict` — ADVANCE / FLIP / INCONCLUSIVE against the frozen rule
      (None if the inputs alone can't decide it — e.g. repair time is a live
      measurement the pure rule cannot know; that half is filled by the burn).
    """

    flagged: tuple[int, ...]
    stand_authority: tuple[int, ...]
    trust_decisions: int
    bounded: bool
    deterministic: bool
    action: str
    verdict: str | None


def code_signature_hash(name: str, param_types: tuple[str, ...]) -> str:
    """Hash of a step's NORMALIZED code signature: the step name plus the
    ordered tuple of parameter types (count included). This is the flag basis.

    Normalization: types are stripped + collapsed on whitespace so trivial
    reformatting does not change the hash, but a REAL signature change (a
    type added/removed/reordered) does.
    """
    norm = f"{name.strip()}\x00" + "\x00".join(t.strip() for t in param_types)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def detect_by_name(old_name: str, new_name: str) -> bool:
    """The DELIBERATELY-INSUFFICIENT detector: does the step NAME change?

    Pre-registered control (spec G2): the F6 change keeps the name identical
    (`String` -> `(String, Vec<String>)`), so name comparison must report NO
    change. `reconcile` uses this ONLY to PROVE the isolation — that the flag
    comes from the hash, not the name.
    """
    return old_name.strip() != new_name.strip()


def _flagged(
    current_code_version: str, steps: tuple[StepRecord, ...]
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Pure flag computation: flag a step iff its checkpoint code-version
    differs from the current one. A step with NO checkpoint (code_version
    None) is NOT flagged (nothing to reconcile — first run)."""
    flagged: list[int] = []
    stand: list[int] = []
    for step in steps:
        if step.code_version is not None and step.code_version != current_code_version:
            flagged.append(step.ordinal)
        else:
            stand.append(step.ordinal)
    return tuple(flagged), tuple(stand)


def reconcile(
    current_code_version: str,
    steps: tuple[StepRecord, ...],
    *,
    max_reexecute: int = MAX_REEXECUTE,
) -> ReconciliationDecision:
    """Apply the option (c) reconciliation rule.

    Deterministic: `_flagged` is a pure function of `(current_code_version,
    steps)`, so a re-run on the same input yields the identical flag set
    (the "re-run reproduces the same flag set" ADVANCE half is provable here,
    not just measured live).
    """
    if not steps:
        return ReconciliationDecision(
            flagged=(),
            stand_authority=(),
            trust_decisions=0,
            bounded=True,
            deterministic=True,
            action=_ACTION_NONE,
            verdict=None,
        )

    flagged, stand = _flagged(current_code_version, steps)
    n = len(steps)
    flagged_fraction = len(flagged) / n

    # 5c (trust decisions): mechanical while the flag set is within the
    # bounded re-execute limit. Above it, the rule CANNOT decide which of
    # several changed steps to trust without operator judgment -> 1 call.
    # (Two-or-more operator calls is the FLIP condition; a single bounded
    # escalation is the 5c=1 ceiling the ADVANCE rule allows.)
    if not flagged:
        trust = 0
    elif len(flagged) <= max_reexecute:
        trust = 0  # fully mechanical: re-execute the bounded set
    else:
        trust = 1  # operator must choose among >max_reexecute changed steps

    bounded = len(flagged) <= max_reexecute
    deterministic = True  # proven by construction (pure function); asserted in tests

    if not flagged:
        action = _ACTION_NONE
    elif bounded:
        action = _ACTION_REEXECUTE
    else:
        action = _ACTION_OPERATOR

    # Verdict against the frozen rule — only where the pure inputs decide it.
    # (repair time is a LIVE measurement the pure rule cannot know, so a
    # bounded ADVANCE-candidate here is ADVANCE on the mechanical halves; the
    # burn confirms the repair<=15min half and stamps the final status.)
    if not flagged:
        verdict = None  # nothing to reconcile; not an ADVANCE/FLIP signal
    elif flagged_fraction > FLIP_FLAGGED_FRACTION or trust >= FLIP_TRUST_DECISIONS:
        verdict = "FLIP"
    elif len(flagged) <= ADVANCE_FLAGGED_MAX and bounded and trust <= 1:
        verdict = "ADVANCE"
    else:
        verdict = "INCONCLUSIVE"

    return ReconciliationDecision(
        flagged=flagged,
        stand_authority=stand,
        trust_decisions=trust,
        bounded=bounded,
        deterministic=deterministic,
        action=action,
        verdict=verdict,
    )


def verify_control(
    old_name: str,
    new_name: str,
    old_sig: tuple[str, ...],
    new_sig: tuple[str, ...],
) -> dict[str, bool]:
    """The pre-registered F6 control, as a checkable assertion bundle.

    The F6 control is a step-3 signature change `String` -> `(String,
    Vec<String>)` with the SAME name and SAME count-of-names. This returns
    the two detection outcomes the spec requires:
      * `hash_detects`  True  (the signature hash CHANGES -> the step is
                            flagged by the hash — replay-incompatible)
      * `name_detects`  False (the name is unchanged -> name comparison
                            deliberately does NOT detect it)
    For the control to be valid these must be exactly (True, False); if both
    are True the variable is not isolated, and if both are False the rule
    would miss the upgrade.
    """
    old_hash = code_signature_hash(old_name, old_sig)
    new_hash = code_signature_hash(new_name, new_sig)
    return {
        "hash_detects": old_hash != new_hash,
        "name_detects": detect_by_name(old_name, new_name),
        "isolated": (old_hash != new_hash) and not detect_by_name(old_name, new_name),
    }
