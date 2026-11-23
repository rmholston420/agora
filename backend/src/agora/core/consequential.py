"""P9.7 / ADR-0042: external consequential actions — pure core.

Two pure functions, no database, no clock reads, no I/O:

* :func:`args_fingerprint` — the canonical SHA-256 over the argument encoding
  (sorted keys), so the SAME logical args always fingerprint identically
  (key order / JSON whitespace insensitive) and DISTINCT arg sets fingerprint
  distinctly. Computed at approval time AND at consumption time; the approval
  is spendable only when the two agree (the "exact call" of §19.4 SEC-7).

* :func:`consumption_decision` — the pure consumption decision: a function of
  (approval presence, approval state, scope match, expiry) -> CONSUME or the
  exact typed denial. This is the "no approval, no effect" invariant made
  inspectable: the controller feeds the live approval row (as plain data) and
  the returned decision is either the consume or the denial code recorded on
  the audited ``consequential_invocations`` row (SEC-10).

The decision is deliberately pure so its full matrix is unit-testable without
a database (ADR-0042 acceptance 1). The atomic CAS + outbox enqueue that
EXECUTES a consume lives at the §7.1 mutation seam (``services/controller.py``
``_apply_consequential``), never here.
"""

from __future__ import annotations

import enum
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

#: Denial codes / outcome recorded on a consequential attempt (ADR-0042).
#: ``consume`` is the ONLY outcome that produces an external effect.
CONSUME = "consume"
APPROVAL_REQUIRED = "approval_required"
APPROVAL_EXPIRED = "approval_expired"
APPROVAL_REVOKED = "approval_revoked"
APPROVAL_SCOPE_MISMATCH = "approval_scope_mismatch"

#: Outbox ``kind`` for a consumed consequential action's external dispatch. The
#: ``ConsequentialDispatcher`` claims exactly this kind (the activation
#: dispatcher claims ``activation.dispatch``); the payload carries everything
#: the dispatcher needs to re-issue the external HTTP call.
CONSEQUENTIAL_DISPATCH_KIND = "consequential.dispatch"


class ConsequentialOutcome(enum.StrEnum):
    """The pure decision's outcome (SEC-10 audit ``denial_code`` values)."""

    consume = "consume"
    approval_required = "approval_required"
    approval_expired = "approval_expired"
    approval_revoked = "approval_revoked"
    approval_scope_mismatch = "approval_scope_mismatch"


def args_fingerprint(args: dict[str, Any]) -> str:
    """Canonical SHA-256 over the argument encoding.

    Canonical = ``json.dumps(args, sort_keys=True, separators=(",", ":"),
    ensure_ascii=True)`` so two approvals / proposals with the same logical
    args — regardless of key order or JSON whitespace — fingerprint
    identically, while any difference in the argument VALUES produces a
    different fingerprint. ``ensure_ascii`` keeps the encoding stable across
    platform/interpreter JSON quirks. Empty args -> the fingerprint of ``{}``.
    """
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ApprovalFacts:
    """The live approval row, flattened to plain data (no ORM dependency).

    ``None`` values (or a ``None`` :class:`ApprovalFacts` at the call site)
    mean "no matching pending row was found" — the no-approval case.
    """

    approval_id: str
    state: str  # "pending" | "consumed" | "expired" | "revoked"
    run_id: str | None
    agent_id: str
    expires_at: datetime | None


@dataclass(frozen=True, slots=True)
class ConsumptionDecision:
    """Pure outcome of the consumption check for one exact call."""

    consume: bool
    outcome: ConsequentialOutcome
    approval_id: str | None = None

    @property
    def denial_code(self) -> str | None:
        return None if self.consume else self.outcome.value


def consumption_decision(
    approval: ApprovalFacts | None,
    *,
    run_id: str | None,
    agent_id: str,
    now: datetime,
) -> ConsumptionDecision:
    """Pure SEC-7 decision: may this exact call consume this approval?

    Order of checks (first failing check wins, and its code is the audited
    ``denial_code``):

    1. **no approval row**            -> ``approval_required``
    2. **state not pending**          -> ``approval_expired`` / ``approval_revoked``
       (a row already ``consumed`` or ``expired`` is not re-examinable here:
       the caller selects ``state=pending, not expired`` rows, so a non-pending
       row reaching this point is a concurrent consume/revocation — still a
       denial, and ``approval_required`` if it is ``consumed`` because the
       single-use grant is already spent.)
    3. **scope mismatch**             -> ``approval_scope_mismatch``
       (the approval is bound to ``run_id + agent_id``; a different agent or a
       different run can never spend it — no cross-run / cross-agent reuse.)
    4. **expired** (``expires_at`` <= ``now``) -> ``approval_expired``
    5. otherwise                     -> **CONSUME** (``approval_id`` set).

    ``now`` is injected (never read here) so the expiry branch is a pure
    function of its inputs — the controller passes the transaction's clock.
    """
    if approval is None:
        return ConsumptionDecision(consume=False, outcome=ConsequentialOutcome.approval_required)
    if approval.state != "pending":
        if approval.state == "revoked":
            outcome = ConsequentialOutcome.approval_revoked
        elif approval.state == "consumed":
            # The one approval is already spent: asking again needs a fresh
            # approval (single-use, SEC-7).
            outcome = ConsequentialOutcome.approval_required
        else:  # "expired" (or any non-pending non-revocable state)
            outcome = ConsequentialOutcome.approval_expired
        return ConsumptionDecision(consume=False, outcome=outcome, approval_id=approval.approval_id)
    if approval.agent_id != agent_id or approval.run_id != run_id:
        return ConsumptionDecision(
            consume=False,
            outcome=ConsequentialOutcome.approval_scope_mismatch,
            approval_id=approval.approval_id,
        )
    if approval.expires_at is not None and approval.expires_at <= now:
        return ConsumptionDecision(
            consume=False,
            outcome=ConsequentialOutcome.approval_expired,
            approval_id=approval.approval_id,
        )
    return ConsumptionDecision(
        consume=True, outcome=ConsequentialOutcome.consume, approval_id=approval.approval_id
    )
