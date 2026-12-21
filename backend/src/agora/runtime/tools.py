"""Durable tool execution step (spec §9.1/§12.1/§11.1/§11.5, T5.5).

§9.1: "if authorized tool request: execute and persist result; continue".
This module is the execution seam between the controller's authorization
and the tool implementations:

    parse (typed args, §12.1)
      -> caps: the run's ``max_tool_calls`` budget (locked count of
         EXECUTED calls; denied calls are recorded but not counted, §11.5)
      -> defense-in-depth authorization recheck (T-INJ-1: only the frozen
         run role + the run's CURRENT phase authorize a tool — passage or
         peer content is data and cannot widen the set)
      -> the tool slot gate (§11.1: 2 concurrent research tool operations,
         cross-process, a DISTINCT advisory-lock base from inference —
         "Activation, inference, and tool capacities are distinct")
      -> execute + persist in ONE transaction: the tool's side effects
         (fetch_url's source version + passages + grant, T5.2) commit
         together with the ToolCall row and its budget reservation
         (§11.5: "reservations are unique per logical operation and
         cannot be released twice"). A crashed step re-runs its body but
         never the side effects: the durable ToolCall row is authoritative
         (reuse), and a recovery re-fetch of a committed version is
         T5.2's typed ``duplicate``.

The denial path (policy rejection at the controller) lives in
``services/controller.py`` — it emits ``tool.denied`` + a denied ToolCall
row without any execution, cap, or budget cost.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from dbos import DBOS
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.budget_scopes import SCOPE_TOOL_CALLS
from agora.core.policy import Phase, Role, authorized_tools
from agora.core.social import ForumRole, PermissionFlag, RunKind, role_allows
from agora.core.tools import FetchUrlArgs, parse_tool_args, tool_call_logical_key, tool_failure_feedback
from agora.db.models import (
    Activation,
    BudgetReservation,
    BudgetReservationState,
    Room,
    Run,
    RunMember,
    ToolCall,
    ToolOutcome,
)
from agora.llm.embedder import make_embedder
from agora.runtime.fault import arm_if_armed
from agora.runtime.gate import InferenceGate
from agora.runtime.reconcile_code_version import f6_instrumented
from agora.services.budgets import ScopeLedger, social_scope_lease, tool_call_scope_refs
from agora.services.mutations import MutationService
from agora.services.tool_exec import ToolDeps, ToolExecResult, execute_tool
from agora.services.visibility import resolve_principal
from agora.settings import AgoraSettings
from agora.tools.browser_fetch import build_web_fetcher
from agora.tools.search import build_search_provider
from agora.tools.transport import FetchResult, web_extract_content_types


# DBOS.step is untyped upstream; this typed wrapper keeps mypy from
# flagging every decorated step as untyped. Decorators use @step().
def step(**kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    return DBOS.step(**kwargs)


#: Distinct advisory-lock base for tool capacity (§11.1: tool and
#: inference capacities are distinct resources).
TOOL_GATE_BASE_KEY = 0xA7A7

#: §11.5 default run limit (used when the frozen budget omits the key).
DEFAULT_MAX_TOOL_CALLS = 300

#: ADR-0066: the SOC 4.2 permission flag that authorizes each research tool.
#: The forum tool gate (SOC 6.1 shared families keep their base gates) is the
#: participant's stored flags — NOT the research ``authorized_tools`` matrix,
#: which needs a research ``Phase`` (a forum run's phase is a ForumPhase).
_TOOL_FLAG_BY_NAME: dict[str, PermissionFlag] = {
    "web_search": PermissionFlag.USE_WEB,
    "fetch_url": PermissionFlag.USE_WEB,
    "library_search": PermissionFlag.USE_LIBRARY,
    "read_passages": PermissionFlag.USE_LIBRARY,
}

#: §11.5: warn once per crossed threshold at 80%.
BUDGET_WARN_FRACTION = 0.8


@dataclass
class ToolStepOut:
    decision_number: int
    #: True when an ok outcome row was (or already was) recorded.
    executed: bool
    outcome: str
    code: str = ""


def _config_get(key: str) -> Any:
    from agora.runtime import workflow as _wf

    return _wf._require(key)


# Motion 03-F6 / ADR-0015 option (c): the code-version checkpoint decorator for
# this durable tool step (a no-op unless AGORA_FEATURE_F6_CODE_RECONCILE is
# open — see reconcile_code_version.checkpoint_step).
_f6 = f6_instrumented(
    get_settings=lambda: _config_get("settings"),
    get_session_factory=lambda: _config_get("session_factory"),
)


def tool_gate_for(settings: AgoraSettings, *, base_key: int = TOOL_GATE_BASE_KEY) -> InferenceGate:
    """The cross-process research-tool capacity gate (§11.1: 2 slots by
    default) — its own dedicated connection, distinct keys from inference."""
    return InferenceGate(settings, base_key=base_key, slots=max(1, int(settings.AGORA_GLOBAL_TOOL_SLOTS)))


@step()
@_f6
async def execute_tool_step(
    activation_id: str, decision_number: int, tool: str, args_raw: dict[str, Any]
) -> ToolStepOut:
    """Execute the one tool requested by this decision (re-entrant)."""
    session_factory = _config_get("session_factory")
    settings: AgoraSettings = _config_get("settings")

    # --- authorize + caps (read-only) --------------------------------------
    async with session_factory() as session:
        activation = (
            await session.execute(select(Activation).where(Activation.id == activation_id))
        ).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == activation.run_id))).scalar_one()
        member = (
            await session.execute(
                select(RunMember).where(
                    RunMember.run_id == activation.run_id, RunMember.agent_id == activation.agent_id
                )
            )
        ).scalar_one()
        role = Role(member.frozen_role.value)
        budget = dict(run.budget or {})
        max_tool_calls = int(budget.get("max_tool_calls", DEFAULT_MAX_TOOL_CALLS))
        if run.kind == RunKind.FORUM_SESSION.value:
            # ADR-0066 D3: a forum run's phase is a ForumPhase — ``Phase(run.phase)``
            # would raise. The tool gate is the participant's stored
            # use_web/use_library flags (SOC 4.2), NOT the research
            # ``authorized_tools(role, phase)`` matrix (which needs a research Phase).
            participation = member.forum_participation or {}
            forum_role = ForumRole(participation.get("role", ForumRole.PARTICIPANT.value))
            perm_list = participation.get("permissions")
            permissions: dict[str, bool] | None = (
                None
                if perm_list is None
                else {flag.value: (flag.value in perm_list) for flag in PermissionFlag}
            )
            tool_flag = _TOOL_FLAG_BY_NAME.get(tool)
            authorized = tool_flag is not None and role_allows(forum_role, permissions, tool_flag)
        else:
            phase = Phase(run.phase)
            authorized = tool in authorized_tools(role, phase)
        executed_before = (
            await session.execute(
                select(func.count())
                .select_from(ToolCall)
                .where(
                    ToolCall.activation_id == activation_id,
                    ToolCall.outcome.not_in([ToolOutcome.denied]),
                )
            )
        ).scalar_one()
    room_id = activation.room_id
    run_id = str(activation.run_id)
    agent_id = activation.agent_id
    logical_key = tool_call_logical_key(activation_id, decision_number)

    if not authorized:
        # Defense in depth: the controller already denied this batch. A
        # replay or a policy change must never turn content into
        # authorization (T-INJ-1). No row, no cap, no budget.
        return ToolStepOut(decision_number, False, "denied", "tool_not_authorized")
    parsed, parse_reason = parse_tool_args(tool, args_raw)
    if parsed is None:
        # A malformed call costs a durable failure row but NO slot and NO
        # budget unit (§11.5).
        return await _persist_failure(
            session_factory,
            activation_id=activation_id,
            decision_number=decision_number,
            room_id=room_id,
            run_id=run_id,
            agent_id=agent_id,
            logical_key=logical_key,
            tool=tool,
            args_raw=args_raw,
            code=parse_reason or "invalid_arguments",
        )
    if executed_before + 1 > max_tool_calls:
        # §11.5: locked/current accounting, not a UI projection.
        return await _persist_failure(
            session_factory,
            activation_id=activation_id,
            decision_number=decision_number,
            room_id=room_id,
            run_id=run_id,
            agent_id=agent_id,
            logical_key=logical_key,
            tool=tool,
            args_raw=args_raw,
            code="budget_exhausted",
        )

    # SOC-9 (ADR-0061 D3): a forum tool call reserves the tool_calls unit on
    # the agent-social + session scopes BEFORE execution (locked/current —
    # the §11 rule: the cap is judged on durable locked rows, not the
    # per-activation count above). A ceiling denial (default session
    # max_tool_calls=0) is the forum's tool block; the row is settled at 1
    # on success, conservatively on a failed execution (no dangling reserved
    # rows). A research_protocol run skips this (the flat path below).
    scope_reservation_key = f"tool:{logical_key}"
    scope_reserved = False
    lease = None
    async with session_factory() as session:
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=datetime.now(UTC))
        if lease is not None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            decision = await ScopeLedger().reserve(
                session,
                room=room,
                run=run,
                reservation_key=scope_reservation_key,
                quantities={SCOPE_TOOL_CALLS: 1},
                scope_refs=tool_call_scope_refs(lease),
                ceilings=lease.ceilings,
            )
            await session.commit()
            scope_reserved = decision.reserved
            if not decision.reserved:
                return await _persist_failure(
                    session_factory,
                    activation_id=activation_id,
                    decision_number=decision_number,
                    room_id=room_id,
                    run_id=run_id,
                    agent_id=agent_id,
                    logical_key=logical_key,
                    tool=tool,
                    args_raw=args_raw,
                    code="budget_exhausted",
                )

    warn = (
        max_tool_calls > 0
        and executed_before / max_tool_calls < BUDGET_WARN_FRACTION
        and (executed_before + 1) / max_tool_calls >= BUDGET_WARN_FRACTION
    )
    deps = ToolDeps(
        search_provider=build_search_provider(settings),
        # Fake mode has no network: fetch_url returns a typed denial.
        # P9.3 / ADR-0038: PDF admission is operator-gated (flag, default
        # off = the §12.3(13) baseline); P9.5 / ADR-0040: isolated-browser
        # rendering is operator-gated the same way. Both are composition
        # (settings), never the model — build_web_fetcher is the single
        # selection point so the tool path and inject-evidence cannot drift.
        fetcher=build_web_fetcher(
            settings,
            content_types=web_extract_content_types(
                allow_pdf=settings.AGORA_FETCH_ALLOW_PDF,
                allow_documents=settings.AGORA_FETCH_ALLOW_DOCUMENTS,
            ),
        ),
        # P9.1 / ADR-0036: the effective library-search mode is operator
        # config (never a model argument); the embedder is None when
        # embeddings are disabled (the default) → fts behavior unchanged.
        embedder=make_embedder(settings),
        search_mode=settings.AGORA_LIBRARY_SEARCH_MODE,
        pdf_max_pages=settings.AGORA_FETCH_PDF_MAX_PAGES,
        doc_max_chapters=settings.AGORA_FETCH_EPUB_MAX_CHAPTERS,
    )

    # --- execute + persist (one transaction under the tool slot) -----------
    gate: InferenceGate | None = _config_get("tool_gate")
    if gate is not None:
        # No explicit timeout_s: inherits the operator-configured
        # AGORA_GATE_ACQUIRE_TIMEOUT_S default (T8.2 defect fix).
        async with gate.slot():
            return await _execute_and_persist(
                session_factory,
                deps,
                activation_id=activation_id,
                decision_number=decision_number,
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                logical_key=logical_key,
                tool=tool,
                args_raw=args_raw,
                parsed=parsed,
                warn=warn,
                scope_reservation_key=scope_reservation_key if scope_reserved else None,
            )
    return await _execute_and_persist(
        session_factory,
        deps,
        activation_id=activation_id,
        decision_number=decision_number,
        room_id=room_id,
        run_id=run_id,
        agent_id=agent_id,
        logical_key=logical_key,
        tool=tool,
        args_raw=args_raw,
        parsed=parsed,
        warn=warn,
        scope_reservation_key=scope_reservation_key if scope_reserved else None,
    )


async def _execute_and_persist(
    session_factory: Callable[[], AsyncSession],
    deps: ToolDeps,
    *,
    activation_id: str,
    decision_number: int,
    room_id: str,
    run_id: str,
    agent_id: str,
    logical_key: str,
    tool: str,
    args_raw: dict[str, Any],
    parsed: Any,
    warn: bool,
    scope_reservation_key: str | None = None,
) -> ToolStepOut:
    """One session/transaction: the tool's side effects, the ToolCall row,
    and the budget reservation stand or fall together. Re-entrant: a
    durable non-denied row for the logical key wins over re-execution."""
    svc: MutationService = _config_get("mutation_service")
    async with session_factory() as session:
        existing = (
            await session.execute(select(ToolCall).where(ToolCall.logical_key == logical_key))
        ).scalar_one_or_none()
        if existing is not None and existing.outcome is not ToolOutcome.denied:
            # §9.3-style reuse: the outcome is durable — a crashed step
            # re-runs the body, never the side effects. Carry the failure
            # code so a replay reports the same machine reason.
            return ToolStepOut(
                decision_number,
                existing.outcome is ToolOutcome.ok,
                existing.outcome.value,
                existing.denial_reason or "",
            )
        principal = await resolve_principal(session, role="agent", activation_id=activation_id)
        exec_result = await _run_tool(session, deps, principal, tool, parsed)
        outcome = ToolOutcome.ok if exec_result.ok else ToolOutcome.failed
        code = "" if exec_result.ok else exec_result.code
        now = datetime.now(UTC)
        session.add(
            ToolCall(
                logical_key=logical_key,
                attempt=1,
                activation_id=activation_id,
                decision_number=decision_number,
                tool_name=tool,
                args=dict(args_raw or {}),
                outcome=outcome,
                # On failure the executor carries no ``result`` — persist
                # actionable recovery guidance instead so it renders into the
                # model's next context (before this it was None and the model
                # retried the identical broken call).
                result=exec_result.result
                if exec_result.ok
                else tool_failure_feedback(tool, code or "failed"),
                refs=exec_result.refs,
                denial_reason=None if outcome is ToolOutcome.ok else (code or None),
                started_at=now,
                ended_at=now,
            )
        )
        if scope_reservation_key is not None:
            # SOC-9 (ADR-0061 D3): a forum tool call reserved the tool_calls
            # unit on the agent-social + session scopes BEFORE execution
            # (execute_tool_step). The scope ledger's own ``scope:<key>``
            # budget_reservations row (written at reserve) is the operation's
            # authority — no SEPARATE flat row is written here; it is settled
            # in the transaction below (1 on success, flagged uncertain on a
            # failed execution — the unit was consumed by the attempt either
            # way, and settlement is the only exit from the reserved state,
            # so no row dangles). Replay idempotent (settle is a no-op). The
            # flat research write below is the research_protocol path
            # (unchanged).
            pass
        elif exec_result.ok:
            # §11.5: a tool-call unit reserved BEFORE execution, settled
            # with the actual usage (1). Unique per logical operation.
            session.add(
                BudgetReservation(
                    run_id=run_id,
                    logical_operation=logical_key,
                    quantities={"max_tool_calls": 1},
                    state=BudgetReservationState.settled,
                    actual={"max_tool_calls": 1},
                    uncertain=False,
                )
            )
        await session.commit()
    if scope_reservation_key is not None:
        # The scope projection settles in its own transaction (mirrors the
        # model path's reserve-then-settle two-transaction structure — the
        # caller owns the commit). A tool call has no token usage, so the
        # tool_calls unit settles at the reserved unit (1); it is flagged
        # uncertain only when the execution failed (the unit was consumed by
        # a failed attempt). usage=None -> no token charge on this row.
        async with session_factory() as session:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
            await ScopeLedger().settle(
                session,
                room=room,
                run=run,
                reservation_key=scope_reservation_key,
                usage=None,
                uncertain=not exec_result.ok,
            )
            await session.commit()
    await svc.record_tool_event(
        room_id=room_id,
        event_type="tool.completed" if outcome is ToolOutcome.ok else "tool.failed",
        effect_key=f"{logical_key}:{'completed' if outcome is ToolOutcome.ok else 'failed'}",
        payload={
            "logical_key": logical_key,
            "tool_name": tool,
            "machine_reason": code,
            "refs": exec_result.refs,
        },
        activation_id=activation_id,
        agent_id=agent_id,
        decision_number=decision_number,
        warn=warn,
    )
    # T-REC-4: crash AFTER the outcome is durable, BEFORE the step
    # checkpoint — recovery must reuse the row, never re-execute.
    await arm_if_armed(
        "tool_completed",
        decision_number=decision_number,
        activation_id=activation_id,
        room_id=room_id,
    )
    # §9.1: result persisted — the NEXT decision's context carries it.
    return ToolStepOut(decision_number, exec_result.ok, outcome.value)


async def _run_tool(
    session: AsyncSession,
    deps: ToolDeps,
    principal: Any,
    tool: str,
    parsed: Any,
) -> ToolExecResult:
    """Run the tool inside the caller's open session/transaction.

    fetch_url is the one tool with domain side effects (source version +
    passages + grant): its fetch is synchronous raw-socket code, so it
    runs off the loop, then ``record_fetch_result`` persists inside the
    same transaction that persists the ToolCall row referencing it.
    """
    if tool == "fetch_url" and isinstance(parsed, FetchUrlArgs):
        if deps.fetcher is None:
            return ToolExecResult(ok=False, code="unsupported_content_type", detail="network disabled")
        fetch: FetchResult = await asyncio.to_thread(deps.fetcher.fetch, parsed.url)
        from agora.services.evidence import record_fetch_result

        if not fetch.ok:
            code = {
                "denied": "fetch_failed",
                "timeout": "timeout",
                "http_error": "http_error",
                "tls_error": "fetch_failed",
                "transfer_error": "fetch_failed",
                "unsupported_content_type": "unsupported_content_type",
                "payload_too_large": "oversize",
            }.get(fetch.outcome.value, "fetch_failed")
            return ToolExecResult(ok=False, code=code, detail=fetch.detail)
        ev = await record_fetch_result(
            session,
            fetch=fetch,
            canonical_url=parsed.url,
            room_id=principal.room_id or "",
            granted_by=principal.agent_id or "",
            run_id=principal.run_id,
            owner_agent_id=principal.agent_id,
            scope="room",
            fetching_activation_id=principal.activation_id,
        )
        if ev.outcome == "ok":
            return ToolExecResult(
                ok=True,
                result={
                    "outcome": "ok",
                    "source_version_id": ev.source_version_id,
                    "passage_count": ev.passage_count,
                    "normalized_length": ev.normalized_length,
                },
                refs={"source_id": ev.source_id, "source_version_id": ev.source_version_id},
            )
        if ev.outcome == "duplicate":
            return ToolExecResult(
                ok=True,
                result={"outcome": "duplicate", "reused_version_id": ev.source_version_id},
                refs={"source_version_id": ev.source_version_id},
            )
        if ev.outcome == "empty":
            return ToolExecResult(ok=False, code="empty")
        if ev.outcome == "oversized":
            return ToolExecResult(ok=False, code="oversize")
        return ToolExecResult(ok=False, code="unsupported_content_type")
    return await execute_tool(session, principal=principal, tool=tool, args=parsed, deps=deps)


async def _persist_failure(
    session_factory: Callable[[], AsyncSession],
    *,
    activation_id: str,
    decision_number: int,
    room_id: str,
    run_id: str,
    agent_id: str,
    logical_key: str,
    tool: str,
    args_raw: dict[str, Any],
    code: str,
) -> ToolStepOut:
    """Durable failure row + ``tool.failed`` for a call that never spent a
    slot or budget unit. Re-entrant like the main path."""
    svc: MutationService = _config_get("mutation_service")
    async with session_factory() as session:
        existing = (
            await session.execute(select(ToolCall).where(ToolCall.logical_key == logical_key))
        ).scalar_one_or_none()
        if existing is not None and existing.outcome is not ToolOutcome.denied:
            return ToolStepOut(
                decision_number,
                existing.outcome is ToolOutcome.ok,
                existing.outcome.value,
                existing.denial_reason or "",
            )
        now = datetime.now(UTC)
        session.add(
            ToolCall(
                logical_key=logical_key,
                attempt=1,
                activation_id=activation_id,
                decision_number=decision_number,
                tool_name=tool,
                args=dict(args_raw or {}),
                outcome=ToolOutcome.failed,
                # §12.1 recovery: persist actionable guidance so it renders
                # into the model's next context (before this it was None and
                # the model retried the identical broken call).
                result=tool_failure_feedback(tool, code),
                denial_reason=code,
                started_at=now,
                ended_at=now,
            )
        )
        await session.commit()
    await svc.record_tool_event(
        room_id=room_id,
        event_type="tool.failed",
        effect_key=f"{logical_key}:failed",
        payload={"logical_key": logical_key, "tool_name": tool, "machine_reason": code, "refs": None},
        activation_id=activation_id,
        agent_id=agent_id,
        decision_number=decision_number,
        warn=False,
    )
    return ToolStepOut(decision_number, False, "failed", code)


__all__ = [
    "execute_tool_step",
    "tool_gate_for",
    "ToolStepOut",
    "TOOL_GATE_BASE_KEY",
    "DEFAULT_MAX_TOOL_CALLS",
    "BUDGET_WARN_FRACTION",
]
