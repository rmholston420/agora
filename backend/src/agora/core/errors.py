"""Domain error codes (spec §5, §7.1, §8.4, T1.2).

`ErrorCode` members are wire-visible identifiers — never rename or reuse.
Error responses carry `{code, message, details?}`; messages must NOT leak
hidden record contents for unauthorized IDs (§8.4).
"""

from __future__ import annotations

import enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

BoundedText = "1..1000"  # (documentation marker; actual constraints live at use sites)


class ErrorCode(enum.StrEnum):
    """Machine-readable error codes. Stable identifiers."""

    # §7.1 idempotency
    idempotency_conflict = "idempotency_conflict"
    # §8.4 controller checks
    unauthorized = "unauthorized"
    not_found = "not_found"
    version_conflict = "version_conflict"
    epoch_mismatch = "epoch_mismatch"
    phase_mismatch = "phase_mismatch"
    permission_denied = "permission_denied"
    resource_unavailable = "resource_unavailable"
    ownership_denied = "ownership_denied"
    # §8.3 batch
    invalid_batch = "invalid_batch"
    # §11 budgets
    budget_exhausted = "budget_exhausted"
    budget_denied = "budget_denied"
    # §11.6 deadlines
    deadline_exhausted = "deadline_exhausted"
    # §15 controls
    control_conflict = "control_conflict"
    room_not_in_state = "room_not_in_state"
    kill_in_progress = "kill_in_progress"
    # §1.4 (ADR-0061): a Deferred room mode is requested before its gate.
    # Unsupported enum values MUST fail explicitly, never silently degrade.
    mode_not_enabled = "mode_not_enabled"
    # §10 model gateway
    model_error = "model_error"
    model_cancelled = "model_cancelled"
    # P9.7 / ADR-0042: consequential actions (SEC-7 exact-call approvals)
    consequential_approval_required = "consequential_approval_required"
    consequential_approval_expired = "consequential_approval_expired"
    consequential_approval_revoked = "consequential_approval_revoked"
    # §12 tools
    tool_denied = "tool_denied"
    tool_unsupported_content_type = "tool_unsupported_content_type"
    tool_policy_error = "tool_policy_error"
    # general
    validation_error = "validation_error"
    internal_error = "internal_error"


class ErrorBody(BaseModel):
    """Wire error body: {code, message, details?}."""

    model_config = ConfigDict(frozen=True)

    code: ErrorCode
    message: str = Field(min_length=1, max_length=1000)
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"code": self.code.value, "message": self.message}
        if self.details is not None:
            d["details"] = self.details
        return d


class DomainError(Exception):
    """Domain error carrying a machine-readable code."""

    def __init__(self, code: ErrorCode, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def body(self) -> ErrorBody:
        return ErrorBody(code=self.code, message=self.message, details=self.details)


# --- Convenience constructors (stable machine-readable messages) ----------------


def idempotency_conflict(key: str) -> DomainError:
    msg = f"effect key replayed with different input: {key}"
    return DomainError(ErrorCode.idempotency_conflict, msg[:1000])


def version_conflict(entity: str, expected: str, actual: str) -> DomainError:
    return DomainError(
        ErrorCode.version_conflict,
        f"{entity} version changed",
        details={"expected": expected, "actual": actual},
    )


def not_found(entity: str) -> DomainError:
    # No ID in the message: unauthorized IDs must not leak record existence.
    return DomainError(ErrorCode.not_found, f"{entity} not found")


def unauthorized() -> DomainError:
    return DomainError(ErrorCode.unauthorized, "insufficient authorization for this operation")


def permission_denied(reason: str) -> DomainError:
    return DomainError(ErrorCode.permission_denied, "permission denied", details={"reason": reason})


def ownership_denied(entity: str) -> DomainError:
    return DomainError(ErrorCode.ownership_denied, f"not the owner of this {entity}")


def epoch_mismatch(expected: int, actual: int) -> DomainError:
    details = {"expected": expected, "actual": actual}
    return DomainError(ErrorCode.epoch_mismatch, "control epoch mismatch", details=details)


def phase_mismatch(expected: str, actual: str) -> DomainError:
    details = {"expected": expected, "actual": actual}
    return DomainError(ErrorCode.phase_mismatch, "phase mismatch", details=details)


def model_error(message: str, *, details: dict[str, Any] | None = None) -> DomainError:
    """Model gateway failure (spec §10.6/§10.7): invalid budget exhausted,
    timeout, HTTP error, or cancelled attempt."""
    return DomainError(ErrorCode.model_error, message, details=details)


def validation_error(message: str, *, details: dict[str, Any] | None = None) -> DomainError:
    """A write-path validation failure (e.g. §18.2 synthesis reference
    integrity): the effect is denied before commit, with stable machine
    reasons in ``details``."""
    return DomainError(ErrorCode.validation_error, message, details=details)


# --- P9.7 / ADR-0042: consequential approval denials (SEC-7) ---------------


def consequential_approval_required(handle: str) -> DomainError:
    """No pending exact-call approval for this handle+args+run+agent. No
    approval, no effect — the proposal is a typed denial, never an effect."""
    return DomainError(
        ErrorCode.consequential_approval_required,
        "no pending approval for this consequential action",
        details={"action_handle": handle},
    )


def consequential_approval_expired(handle: str) -> DomainError:
    """The matching approval is past its expiry (or already spent)."""
    return DomainError(
        ErrorCode.consequential_approval_expired,
        "this consequential action approval is no longer valid",
        details={"action_handle": handle},
    )


def consequential_approval_revoked(handle: str) -> DomainError:
    """The operator revoked the matching approval before it was consumed."""
    return DomainError(
        ErrorCode.consequential_approval_revoked,
        "this consequential action approval was revoked",
        details={"action_handle": handle},
    )
