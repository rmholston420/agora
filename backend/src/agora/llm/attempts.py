"""Attempt recording into ``model_calls`` (spec §6.2/§10.6, T3.2).

The recorder is the ONLY accounting point: every physical attempt is
persisted (request accounting) with its outcome and reported usage
before the logical decision continues. ``model_calls.request_id`` is
unique per physical dispatch; ``(logical_key, attempt)`` is the stable
identity used by recovery (T3.5) to dedupe replays.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import ModelCall, ModelOutcome
from agora.runtime.fault import activation_id_for_logical_key, arm_if_armed, decision_number_for_logical_key


def logical_key_for(activation_id: str, decision_number: int, repair_number: int = 0) -> str:
    """Stable logical key for one model decision/repair (recovery-dedup)."""
    if repair_number:
        return f"act:{activation_id}:d{decision_number}:r{repair_number}"
    return f"act:{activation_id}:d{decision_number}"


def make_db_recorder(
    session_factory: Callable[[], AsyncSession],
    *,
    profile_version_id: str | None = None,
    context_bundle_id: str | None = None,
) -> Callable[..., Awaitable[None]]:
    """Build the recorder for :class:`~agora.llm.gateway.AttemptRunner`.

    Each call opens a short session, upserts by ``(logical_key, attempt)``
    (a recovery replay must not double-count), and commits.
    """

    async def record(
        *,
        logical_key: str,
        attempt: int,
        profile_model: str,
        outcome: ModelOutcome,
        usage: dict[str, Any] | None = None,
        finish_reason: str | None = None,
        raw_response: str | None = None,
        elapsed_ms: int = 0,
        gpu_started: dict[str, Any] | None = None,
        gpu_ended: dict[str, Any] | None = None,
        effective_settings: dict[str, Any] | None = None,
    ) -> None:
        async with session_factory() as session:
            existing = (
                await session.execute(
                    select(ModelCall).where(
                        ModelCall.logical_key == logical_key, ModelCall.attempt == attempt
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                # Recovery replay: refresh outcome/usage, do not duplicate.
                existing.outcome = outcome
                existing.usage = usage
                existing.finish_reason = finish_reason
                existing.raw_response = raw_response
                # §19.2: refresh the per-attempt GPU snapshots too (a replay
                # re-dispatches the attempt, so its snapshots are new reads).
                existing.gpu_started = gpu_started
                existing.gpu_ended = gpu_ended
                if effective_settings is not None:
                    existing.effective_settings = effective_settings
                if existing.ended_at is None:
                    existing.ended_at = datetime.now(UTC)
            else:
                session.add(
                    ModelCall(
                        logical_key=logical_key,
                        attempt=attempt,
                        request_id=f"req-{logical_key.replace(':', '-')}-a{attempt}",
                        profile_version_id=profile_version_id,
                        context_bundle_id=context_bundle_id,
                        outcome=outcome,
                        usage=usage,
                        finish_reason=finish_reason,
                        raw_response=raw_response,
                        gpu_started=gpu_started,
                        gpu_ended=gpu_ended,
                        effective_settings=effective_settings,
                    )
                )
            await session.commit()
            # T3.8 (T-REC-1): a crash right after the attempt row commits,
            # before the parsed decision is persisted, must be recovered as an
            # interrupted request with a retry. No-op unless this exact point
            # is armed via AGORA_FAULT_POINT (scoped to this activation).
            await arm_if_armed(
                "model_request",
                decision_number=decision_number_for_logical_key(logical_key),
                activation_id=activation_id_for_logical_key(logical_key),
            )

    return record
