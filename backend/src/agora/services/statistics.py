"""ADR-0093 statistics service.

Definitions are immutable registry rows; a run freezes a manifest
(room/run/definition/inputs/seed) and executes only allowlisted
plugins. Unapproved definitions and denied plugins never execute.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode, not_found, validation_error
from agora.core.ids import new_id
from agora.core.statistics import PLUGINS, run_plugin
from agora.db.models import ModelDefinition, ModelRun


async def register_definition(
    session: AsyncSession, *, plugin_id: str, version: str, approval_status: str = "unapproved"
) -> ModelDefinition:
    """Register an allowlisted plugin definition; unknown plugins denied.

    Idempotent on (plugin_id, version): re-registering returns the
    existing row (definitions are immutable once registered).
    """
    entry = PLUGINS.get(plugin_id)
    if entry is None:
        raise validation_error(f"plugin {plugin_id!r} is not allowlisted")
    _, input_schema, output_schema = entry
    existing = (
        await session.execute(
            select(ModelDefinition).where(
                ModelDefinition.plugin_id == plugin_id,
                ModelDefinition.version == version,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    row = ModelDefinition(
        id=new_id(),
        plugin_id=plugin_id,
        version=version,
        approval_status=approval_status,
        input_schema=input_schema,
        output_schema=output_schema,
    )
    session.add(row)
    await session.flush()
    return row


async def execute_model_run(
    session: AsyncSession,
    *,
    room_id: str,
    run_id: str,
    definition_id: str,
    inputs: dict[str, Any],
    seed: int | None = None,
    manifest_extra: dict[str, Any] | None = None,
) -> ModelRun:
    """Execute an approved definition and persist its ModelRun."""
    definition = (
        await session.execute(select(ModelDefinition).where(ModelDefinition.id == definition_id))
    ).scalar_one_or_none()
    if definition is None:
        raise not_found("model_definition")
    if definition.approval_status != "approved":
        raise DomainError(
            ErrorCode.validation_error,
            f"model definition {definition_id!r} is {definition.approval_status}, not approved",
        )
    manifest: dict[str, Any] = {
        "room_id": room_id,
        "run_id": run_id,
        "plugin_id": definition.plugin_id,
        "plugin_version": definition.version,
        "definition_id": definition_id,
        "inputs": inputs,
        "seed": seed,
        **(manifest_extra or {}),
    }
    result = run_plugin(definition.plugin_id, inputs)
    row = ModelRun(
        id=new_id(),
        room_id=room_id,
        run_id=run_id,
        definition_id=definition_id,
        manifest=manifest,
        status="completed" if result.get("status") == "ok" else "not_quantifiable",
        seed=seed,
        results=result,
        diagnostics=result.get("diagnostics"),
    )
    session.add(row)
    await session.flush()
    return row
