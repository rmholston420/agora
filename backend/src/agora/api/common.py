"""API layer shared plumbing (spec §16.2; T2.2).

- error mapping: `DomainError` -> stable HTTP status + `{code, message, details?}`;
- Idempotency-Key enforcement for mutation endpoints: duplicate identical
  request -> original response; changed body under the same key -> 409
  (command_receipts, unique (authenticated_scope, idempotency_key));
- 503 `resource_unavailable` for endpoints whose runtime wiring lands in a
  later task (T2.2: run execution, capability runs, synthesis read).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import CommandReceipt, CommandState

#: §16.2 status mapping for stable machine error codes.
_CODE_STATUS: dict[ErrorCode, int] = {
    ErrorCode.idempotency_conflict: 409,
    ErrorCode.version_conflict: 409,
    ErrorCode.control_conflict: 409,
    ErrorCode.not_found: 404,
    ErrorCode.unauthorized: 401,
    ErrorCode.permission_denied: 403,
    ErrorCode.ownership_denied: 403,
    ErrorCode.room_not_in_state: 409,
    ErrorCode.epoch_mismatch: 409,
    ErrorCode.phase_mismatch: 409,
    ErrorCode.resource_unavailable: 503,
    ErrorCode.kill_in_progress: 503,
    ErrorCode.budget_exhausted: 409,
    ErrorCode.budget_denied: 409,
    ErrorCode.deadline_exhausted: 409,
    ErrorCode.validation_error: 422,
    ErrorCode.mode_not_enabled: 422,
    ErrorCode.internal_error: 500,
    # families that arrive as 400/502-style today
    ErrorCode.model_error: 502,
    ErrorCode.model_cancelled: 409,
    # P9.7 / ADR-0042: consequential approvals (state conflicts)
    ErrorCode.consequential_approval_required: 409,
    ErrorCode.consequential_approval_expired: 409,
    ErrorCode.consequential_approval_revoked: 409,
    ErrorCode.tool_denied: 403,
    ErrorCode.tool_unsupported_content_type: 422,
    ErrorCode.tool_policy_error: 400,
    ErrorCode.invalid_batch: 422,
}


def domain_error_response(err: DomainError) -> JSONResponse:
    status = _CODE_STATUS.get(err.code, 500)
    return JSONResponse(status_code=status, content=err.body().to_dict())


def http_error(code: ErrorCode, message: str, details: dict[str, Any] | None = None) -> DomainError:
    """Build a DomainError; the app's single exception handler (main.py) maps
    its code to the HTTP status (`_CODE_STATUS`) and the stable top-level
    `{code, message, details?}` body. One code, one status — no drift."""
    return DomainError(code, message, details=details)


def not_found_http(entity: str) -> DomainError:
    return http_error(ErrorCode.not_found, f"{entity} not found")


def validation_http(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return http_error(ErrorCode.validation_error, message, details)


def unavailable_http(what: str) -> DomainError:
    return http_error(ErrorCode.resource_unavailable, f"{what} not available yet", {"pending": what})


def canonical_json_hash(payload: Any) -> str:
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


# --- Idempotency-Key enforcement (§16.2) ------------------------------------------


def command_effect_key(command_kind: str, idempotency_key: str) -> str:
    """Stable command key within the (single-operator) authenticated scope
    (T2.1: one operator => scope is the operator's identity)."""
    return f"command:operator:{idempotency_key}"


def require_idempotency_key(request: Request) -> str:
    key = request.headers.get("idempotency-key", "").strip()
    if not key:
        raise validation_http("Idempotency-Key header is required for mutation endpoints")
    if len(key) > 128:
        raise validation_http("Idempotency-Key must be at most 128 characters")
    return key


async def store_command_receipt(
    session: AsyncSession,
    *,
    effect_key: str,
    idempotency_key: str,
    request_hash: str,
    command_kind: str,
    original_response: dict[str, Any],
    state: CommandState = CommandState.completed,
    job_ref: str | None = None,
) -> CommandReceipt:
    """Store the operator command receipt (inside the effect transaction).
    Returns the receipt row so callers can reference its id (e.g. the job
    reference for an accepted async command)."""
    receipt = CommandReceipt(
        authenticated_scope="operator",
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        command_kind=command_kind,
        state=state,
        original_response=original_response,
        job_ref=job_ref,
    )
    session.add(receipt)
    await session.flush()
    return receipt


def receipt_conflict() -> DomainError:
    return http_error(
        ErrorCode.idempotency_conflict,
        "Idempotency-Key reused with a different request body",
    )


def receipt_replay(body: dict[str, Any]) -> JSONResponse:
    """Duplicate identical request returns the ORIGINAL response (§16.2)."""
    status = int(body.get("status_code", 200))
    payload = body.get("body") or {}
    return JSONResponse(status_code=status, content=payload)


async def guard_idempotent(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    command_kind: str,
    idempotency_key: str,
    request_hash: str,
) -> CommandReceipt | None:
    """Pre-check: return an existing receipt (caller compares the hash).
    The authoritative uniqueness is the table constraint; this pre-check
    keeps the hot path fast and gives a clean 409/200 split."""
    async with session_factory() as session:
        return (
            await session.execute(
                select(CommandReceipt).where(
                    CommandReceipt.authenticated_scope == "operator",
                    CommandReceipt.idempotency_key == idempotency_key,
                )
            )
        ).scalar_one_or_none()


def resolve_idempotency(existing: CommandReceipt | None, request_hash: str) -> JSONResponse | None:
    """Return a replay response (200) if the key was reused with the SAME
    body, raise 409 if reused with a DIFFERENT body, else None (proceed)."""
    if existing is None:
        return None
    if existing.request_hash == request_hash:
        if existing.original_response is not None:
            return receipt_replay(existing.original_response)
        # Accepted but never completed (async job): re-accept with 202 semantics.
        return JSONResponse(status_code=202, content={"accepted": True, "command_id": existing.id})
    raise receipt_conflict()
