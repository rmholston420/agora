"""T3.5 — durable activation workflow (spec §9).

One DBOS workflow per activation, ID ``act:<activation_id>``. The body is a
deterministic sequence of durable steps:

    start_activation
      -> for decision in 1..MAX_DECISIONS (bounded, no busy-loop, §9.1):
           build_context  (visibility-filtered load + exact bundle persist)
           run_model      (bounded AttemptRunner dispatch + ModelResponse)
           commit_batch   (ActionController.execute_batch)
      -> finalize_activation

Recovery semantics (spec §9.3/§9.5):

* A crash mid-step means the step body re-executes on recovery (its DBOS
  checkpoint was not written). Each step is therefore side-effect-safe:
  - ``build_context``: pure render + upsert keyed by
    (activation, decision, repair) — re-run is a no-op.
  - ``run_model``: first reads the persisted ``ModelResponse`` — a completed
    parsed decision is REUSED after replay, even if its DBOS step checkpoint
    was not yet written (§9.3). A fresh physical dispatch gets a new
    request ID recorded on ``model_calls`` (§9.5: a recovered request
    receives a new physical request ID).
  - ``commit_batch``: the controller's effects dedup through the T1.3
    mutation service (effect_key + stable_input_hash) — re-committing an
    identical action is a no-op; a CHANGED action for the same effect key
    raises ``idempotency_conflict`` (handled, reported, not a crash).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from dbos import DBOS
from opentelemetry import trace
from pydantic import TypeAdapter
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.actions import ToolRequest, action_schema_text
from agora.core.budget_scopes import SCOPE_TOKENS
from agora.core.budgets import TOKEN_DIM
from agora.core.context import build_context_bundle
from agora.core.errors import DomainError, ErrorCode
from agora.core.forum_actions import (
    ForumRead,
    ListTopicsRead,
    ReadBallotRead,
    ReadProposalRead,
    ReadThreadRead,
    SearchForumRead,
    forum_action_schema_text,
    parse_forum_batch,
)
from agora.core.ids import new_id
from agora.core.policy import Role, format_batch_error, parse_batch
from agora.core.social import FORUM_READS_PER_ACTIVATION, RunKind, participation_identity
from agora.core.tools import tool_call_logical_key
from agora.db.models import (
    Activation,
    ActivationState,
    AgentReadCursor,
    ContextBundle,
    Event,
    ModelOutcome,
    ModelResponse,
    Post,
    Room,
    Run,
    RunMember,
    Thread,
    ToolCall,
    ToolOutcome,
)
from agora.llm.attempts import logical_key_for, make_db_recorder
from agora.llm.capability_tests import mode_response_format
from agora.llm.gateway import (
    AttemptRunner,
    GatewayResult,
    LiveGateway,
    ModelRequest,
)
from agora.runtime.context_loader import load_context_inputs, model_settings_for
from agora.runtime.gate import InferenceGate
from agora.runtime.reconcile_code_version import f6_instrumented
from agora.runtime.tools import ToolStepOut, execute_tool_step
from agora.services.budgets import (
    BudgetLedger,
    ScopeLedger,
    model_reservation_key,
    research_exhausted,
    social_scope_lease,
)
from agora.services.controller import ActionController
from agora.services.forum_controller import ForumActionController
from agora.services.moderation import ModerationService
from agora.services.mutations import MutationService
from agora.services.proposals_ballots import ProposalBallotService
from agora.services.research_publication import ResearchPublicationService
from agora.services.stances import StanceService
from agora.settings import AgoraSettings, endpoint_in_trust_domain
from agora.telemetry import otel


# DBOS.step is untyped upstream; this typed wrapper keeps mypy from
# flagging every decorated step as untyped. Decorators use @step().
def step(**kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    return DBOS.step(**kwargs)


#: Pinned workflow compatibility version (spec §9.6): a breaking change to
#: step order/identity must bump this; incompatible startup is blocked by
#: the recovery reconcile (T3.7).
WORKFLOW_VERSION = "1.0.0"

#: Motion 03-F6 / ADR-0015 option (c): the activation's DURABLE step sequence,
#: in workflow-execution order — the single source of truth for the F6
#: code-version checkpoint (``reconcile_code_version``) so the checkpoint's
#: per-step ordinal and the code-version hash (over these steps' signatures)
#: are derived from the same list the workflow actually runs. The decision
#: loop re-enters build/run/commit per decision (same function, fresh ordinal
#: per call) — this list names the distinct durable steps, in order.
ACTIVATION_STEP_ORDER: tuple[str, ...] = (
    "start_activation_step",
    "build_context_step",
    "run_model_step",
    "commit_batch_step",
    "execute_tool_step",
    "execute_forum_read_step",
    "finalize_activation_step",
    "finalize_rejected_epoch_step",
)

#: §10.2 safety margin: tested window - (reserved output + margin) is the
#: data budget.
SAFETY_MARGIN_TOKENS = 512

#: Platform instructions (§10.1 row 1): the fixed, trusted platform frame.
PLATFORM_INSTRUCTIONS = (
    "You are an agent in an Agora research debate room. Act per your role instructions and the action schema."
)

# The action grammar is the shared :func:`agora.core.actions.action_schema_text`
# (T7.4 / §21.5) — the exact schema the capability probe carries. It is passed
# to build_context_step at dispatch time so probe and production never drift.

# Module-level collaborators, injected by configure(). DBOS step/workflow
# registration requires the same function objects across DBOS instances, so
# the steps are module-level and read the shared config (probed in T3.5).
_config: dict[str, Any] = {}


def configure(
    *,
    session_factory: Callable[[], AsyncSession],
    mutation_service: MutationService,
    gateway: Any,
    settings: AgoraSettings,
    gate: InferenceGate | None = None,
    tool_gate: InferenceGate | None = None,
    budget_ledger: BudgetLedger | None = None,
    gpu_snapshot: Callable[[], Any] | None = None,
    live_capability_ok: bool = False,
) -> None:
    """Inject the DB-bound collaborators the steps use (worker + tests)."""
    _config["session_factory"] = session_factory
    _config["mutation_service"] = mutation_service
    _config["gateway"] = gateway
    _config["settings"] = settings
    _config["gate"] = gate
    _config["tool_gate"] = tool_gate
    _config["budget_ledger"] = budget_ledger
    _config["gpu_snapshot"] = gpu_snapshot
    # P9.6/ADR-0041: the deployment-level live-authorization tripwire —
    # an EXTERNAL endpoint's per-call gateway inherits it (identical opt-in
    # posture to the shared boot-time gateway; the §21.5 per-version gate
    # in the step is the precise gate).
    _config["live_capability_ok"] = live_capability_ok


def _require(key: str) -> Any:
    try:
        return _config[key]
    except KeyError as exc:  # pragma: no cover - misconfiguration
        raise RuntimeError(f"runtime not configured: missing {key!r}") from exc


# Motion 03-F6 / ADR-0015 option (c): the code-version checkpoint decorator for
# the activation's durable steps. Applied UNDER @step() on each step; a
# no-op unless AGORA_FEATURE_F6_CODE_RECONCILE is open (see checkpoint_step).
_f6 = f6_instrumented(
    get_settings=lambda: _require("settings"),
    get_session_factory=lambda: _require("session_factory"),
)


def _batch_validator(batch_json: str) -> bool:
    """A valid model output is a structurally valid action batch (§8.3)."""
    try:
        raw = json.loads(batch_json)
    except (TypeError, ValueError):
        return False
    batch, _err = parse_batch(raw)
    return batch is not None


def _forum_batch_validator(
    batch_json: str,
    *,
    sdx: bool = False,
    prefix_salvage: bool = False,
    schema_salvage: bool = False,
    truncate_salvage: bool = False,
) -> bool:
    """ADR-SDX-005: the FORUM twin of :func:`_batch_validator` — a valid
    model output is a structurally valid ``ForumActionBatch`` (wire v2) — or,
    when the SDX flag is on, the v3 batch that adds the stance family (spec
    §10.3 lockstep: the validator parses the SAME grammar the model was
    taught).

    ADR-SDX-026 (attempt-7 lockstep finding): the malformed string is passed
    STRAIGHT to :func:`parse_forum_batch`, which owns JSON decode + the
    ADR-SDX-024 trailing-closer salvage + the Pydantic final arbiter. The
    old outer ``json.loads`` gate returned ``False`` before the salvage was
    ever reachable — so in the live retry loop a complete batch + stray
    closer never got rescued and instead paid a full repair round-trip
    (attempt-7 evidence: 5/5 solo invalids were attempt-1→attempt-2 repair
    recoveries of shapes ``parse_forum_batch`` rescues directly). The RESEARCH
    validator keeps its pre-salvage ``json.loads`` gate (the research
    contract's deliberate conservatism, ADR-SDX-024): it is not changed here.
    """
    batch, _err = parse_forum_batch(
        batch_json,
        sdx=sdx,
        prefix_salvage=prefix_salvage,
        schema_salvage=schema_salvage,
        truncate_salvage=truncate_salvage,
    )
    return batch is not None


@dataclass
class ContextStepOut:
    bundle_id: str
    content_hash: str
    token_estimate: int | None
    messages: list[dict[str, str]]
    settings: dict[str, Any]
    profile_model: str
    #: T7.1/§21.5: the frozen profile version id — the run-model step checks
    #: the live capability gate for EXACTLY this version (a report can land
    #: between context build and dispatch, so the gate is re-evaluated at
    #: dispatch time, in the run-model step's own session).
    profile_version_id: str
    #: P9.6/ADR-0041: the frozen profile version's endpoint — dispatch
    #: targets a run member at its EXTERNAL endpoint (a differently-served
    #: trust-domain runtime) instead of the boot-time default when it
    #: differs. The reuse path already returned before any dispatch.
    profile_endpoint: str


@dataclass
class ModelStepOut:
    request_id: str
    batch_json: str
    reused: bool
    #: True when the epoch guard detected a stale activation (T-EPOCH-1):
    #: no inference was dispatched and the workflow must route the
    #: activation through the restricted §7.6 finalization.
    rejected_epoch: bool = False
    #: True when the token reservation was denied (T-BUD-1/§11.5): no
    #: inference is dispatched and the activation finalizes cleanly — the
    #: phase-exit driver then moves the exhausted research to SYNTHESIS.
    rejected_budget: bool = False
    #: True when the profile's live capability gate is closed (T7.1/§21.5:
    #: "If none pass, block live runs"): the frozen profile version has no
    #: passing capability report — NO inference is dispatched; the
    #: activation stops with the machine reason and stays visible.
    rejected_capability: bool = False
    #: P9.6/ADR-0041: True when dispatch was refused because the frozen
    #: profile version's endpoint is outside the trust domain (defense in
    #: depth at dispatch; profile create/PATCH rejects the same condition
    #: before it is stored). NO inference is dispatched; the activation
    #: stops with the machine reason and stays visible.
    rejected_endpoint: bool = False
    #: ADR-0078 / spec §30: True when the frozen profile version REQUIRES a
    #: sampling control to be behaviorally verified and no recorded
    #: verification exists (a declared requirement is never a silent pass).
    #: NO inference is dispatched; the activation stops with the machine
    #: reason and stays visible (operator records the verification evidence).
    rejected_sampling: bool = False


@dataclass
class DecisionStepOut:
    decision_number: int
    yield_reason: str | None
    tool_request: dict[str, Any] | None
    accepted: int
    rejected: int
    idempotency_conflict: bool = False
    #: ADR-0066 D2c: the forum family's typed internal reads (``forum_read``),
    #: in batch order — the forum twin of ``tool_request``. ``run_activation``
    #: executes each against the DB and persists a ToolCall row so the next
    #: decision's ``tool_results`` carries the result. None for research.
    forum_reads: list[dict[str, Any]] | None = None
    #: True when an accepted submit_synthesis was committed — the decision
    #: loop stops after it (re-submitting on later decisions only persists
    #: duplicate artifacts; observed in the §23 probe8 run).
    synthesis_submitted: bool = False


async def _load_activation(session: AsyncSession, activation_id: str) -> Activation:
    activation = (
        await session.execute(select(Activation).where(Activation.id == activation_id))
    ).scalar_one()
    return activation


def _root_span_attrs(activation: Activation) -> dict[str, Any]:
    """§19.1: the activation root span carries the run/room/agent IDs —
    contextvars do not cross DBOS step/process boundaries, so the durable
    workflow boundary is per-activation and the run is attached by ID."""
    return otel.id_attrs(
        room_id=activation.room_id,
        run_id=activation.run_id,
        activation_id=activation.id,
        agent_id=activation.agent_id,
    )


async def _room_id(activation_id: str) -> str:
    session_factory = _require("session_factory")
    async with session_factory() as session:
        return (await _load_activation(session, activation_id)).room_id


async def _load_role(session: AsyncSession, activation: Activation) -> tuple[Role, Run]:
    if activation.run_id is None:
        raise DomainError(ErrorCode.model_error, f"activation {activation.id} has no run")
    run = (await session.execute(select(Run).where(Run.id == activation.run_id))).scalar_one()
    member = (
        await session.execute(
            select(RunMember).where(
                RunMember.run_id == activation.run_id, RunMember.agent_id == activation.agent_id
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise DomainError(ErrorCode.model_error, f"agent {activation.agent_id} has no run membership")
    return Role(member.frozen_role.value), run


@step()
@_f6
async def start_activation_step(activation_id: str) -> dict[str, Any]:
    """queued -> running + ``activation.started`` (idempotent effect key)."""
    session_factory = _require("session_factory")
    svc: MutationService = _require("mutation_service")
    async with session_factory() as session:
        activation = await _load_activation(session, activation_id)
        room_id = activation.room_id
        if activation.state == ActivationState.running:
            # Replayed step on a run that already transitioned: no re-emit.
            return {"state": "running", "room_id": room_id, "room_seq": 0}
    result = await svc.start_activation(room_id=room_id, activation_id=activation_id)
    return {"state": "running", "room_id": room_id, "room_seq": result.room_seq}


@step()
@_f6
async def build_context_step(activation_id: str, decision_number: int, repair_number: int) -> ContextStepOut:
    """Load visibility-filtered inputs, render + persist the exact bundle
    (§10.2/INV-12). Re-entrant: upsert keyed by (activation, decision,
    repair); the lifecycle event is idempotent via its effect key."""
    session_factory = _require("session_factory")
    svc: MutationService = _require("mutation_service")
    settings: AgoraSettings = _require("settings")
    d_attrs = otel.id_attrs(decision_number=decision_number, repair_number=repair_number)

    async with session_factory() as session:
        activation = await _load_activation(session, activation_id)
        if activation.state not in (ActivationState.queued, ActivationState.running):
            raise DomainError(
                ErrorCode.model_error,
                f"activation {activation_id} is not dispatchable (state={activation.state})",
            )
        room_id = activation.room_id
        role, _run = await _load_role(session, activation)
        # ADR-0066 D3 (site 1): a forum session dispatches the FORUM grammar
        # (the 13-discriminator ForumActionBatch) — NOT the research action
        # schema, which would teach the model a grammar it must not emit. The
        # family is the run kind (the same single source the capability gate
        # uses). load_context_inputs is family-aware and derives the forum
        # ContextInputs (permitted actions from stored flags, forum role line,
        # forum structure in the run frame) WITHOUT calling Phase(run.phase).
        action_schema = (
            forum_action_schema_text(sdx=bool(settings.AGORA_FEATURE_SOCIAL_DYNAMICS))
            if _run.kind == RunKind.FORUM_SESSION.value
            else action_schema_text()
        )
        with otel.span("agora.context.build", {**_root_span_attrs(activation), **d_attrs}):
            inputs, profile = await load_context_inputs(
                session,
                room_id=room_id,
                run_id=activation.run_id,  # type: ignore[arg-type]
                activation_id=activation_id,
                agent_id=activation.agent_id,
                role=role,
                platform_instructions=PLATFORM_INSTRUCTIONS,
                action_schema=action_schema,
                # SDX S5 (T5.3): own-standing summary gate (counts only) —
                # the separate AGORA_SDX_OWN_STANDING operator flag.
                own_standing_enabled=bool(settings.AGORA_SDX_OWN_STANDING),
                # SDX S5 (T5.6): capped standing tiebreak on the dashboard
                # ranking — AGORA_SDX_STANDING_RANKING (off by default; G5
                # decides from the eval report).
                standing_ranking_enabled=bool(settings.AGORA_SDX_STANDING_RANKING),
            )

    bundle = build_context_bundle(
        inputs,
        tested_context_capacity=profile.input_limit,
        max_output_tokens=profile.output_limit,
        safety_margin_tokens=SAFETY_MARGIN_TOKENS,
    )

    async with session_factory() as session:
        existing = (
            await session.execute(
                select(ContextBundle).where(
                    ContextBundle.activation_id == activation_id,
                    ContextBundle.decision_number == decision_number,
                    ContextBundle.repair_number == repair_number,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            bundle_row = ContextBundle(
                id=new_id(),
                activation_id=activation_id,
                decision_number=decision_number,
                repair_number=repair_number,
                messages={"messages": list(bundle.messages)},
                request_settings=model_settings_for(profile),
                manifest=dict(bundle.manifest),
                content_hash=bundle.content_hash,
                renderer_version=bundle.renderer_version,
                token_count=bundle.token_count,
                token_estimate=bundle.token_count,
            )
            session.add(bundle_row)
            await session.commit()
            bundle_id = bundle_row.id
        else:
            bundle_id = existing.id
    await svc.record_context_built(
        room_id=room_id,
        activation_id=activation_id,
        decision_number=decision_number,
        content_hash=bundle.content_hash,
        token_estimate=bundle.token_count,
    )
    return ContextStepOut(
        bundle_id=bundle_id,
        content_hash=bundle.content_hash,
        token_estimate=bundle.token_count,
        messages=list(bundle.messages),
        settings=model_settings_for(profile),
        profile_model=profile.model_id,
        profile_version_id=profile.id,
        profile_endpoint=profile.endpoint,
    )


def _model_settings_with_mode(base: dict[str, Any], selected_mode: str | None) -> dict[str, Any]:
    """§21.5 single source: the model request settings for a dispatch path.

    Starts from the profile's §6.2 sampling settings and, when the §21.5
    capability suite selected a constrained output mode for THIS profile
    version, adds exactly the ``response_format`` envelope the suite VALIDATED
    — the same ``mode_response_format`` mapping the probe built its request
    with, so probe and production cannot drift. ``None`` (no usable report —
    gated anyway) or ``prompted`` → unchanged (today's unconstrained
    behavior). Forward-only: a mode only ever reaches a request if the live
    probe passed it against this server.
    """
    settings = dict(base)
    envelope = mode_response_format(selected_mode) if selected_mode is not None else None
    if envelope is not None:
        settings["response_format"] = envelope
    return settings


async def _profile_capability_ok(
    session: AsyncSession, profile_version_id: str, *, family: str = "research"
) -> bool:
    """§21.5: True iff the profile version has a USABLE capability report
    (the latest fingerprinted result for exactly this version AND family).

    SOC-11 11d: the family (research | forum) is part of the gate key — a
    forum dispatch needs a forum report (``ForumActionBatch`` grammar) and a
    research dispatch a research report; the two families' grammars are
    distinct wire schemas, so a research report does NOT authorize forum
    dispatch. No report for the family → ``False`` → fail-closed (the
    activation stops ``capability_blocked`` before any inference)."""
    from agora.db.models import CapabilityReport

    settings: AgoraSettings = _require("settings")
    if settings.model_is_fake:
        # Hermetic mode: the fake gateway is always admitted (it is not a
        # live dispatch); the §21.5 gate applies to LIVE inference only.
        return True
    row = (
        (
            await session.execute(
                select(CapabilityReport)
                .where(
                    CapabilityReport.profile_version_id == profile_version_id,
                    CapabilityReport.family == family,
                )
                .order_by(CapabilityReport.tested_at.desc(), CapabilityReport.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    return row is not None and row.usable


async def _profile_selected_mode(
    session: AsyncSession, profile_version_id: str, *, family: str = "research"
) -> str | None:
    """ADR-0044 / §21.5: the structured-output mode the capability report
    SELECTED for this profile version (``json_schema`` | ``json_object`` |
    ``prompted``), or ``None`` when there is no usable report. Production
    dispatch applies the SAME mode the probe validated — a divergence is the
    §21.5 fidelity defect class. Only LIVE dispatch reads this; hermetic (fake)
    mode is unconstrained by definition and sends no ``response_format``.

    SOC-11 11d: family-aware — reads the latest usable report for the SAME
    family (a forum dispatch must not inherit a research family's mode).
    """
    from agora.db.models import CapabilityReport

    row = (
        (
            await session.execute(
                select(CapabilityReport)
                .where(
                    CapabilityReport.profile_version_id == profile_version_id,
                    CapabilityReport.family == family,
                )
                .order_by(CapabilityReport.tested_at.desc(), CapabilityReport.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if row is None or not row.usable:
        return None
    return row.selected_mode


def _family_for_run(run: Run) -> str:
    """SOC-11 11d: the capability family of a run — ``forum_session`` runs
    dispatch the ``ForumActionBatch`` grammar (family ``forum``); every other
    kind (all research, including pre-SOC rows) is the research family."""
    return "forum" if run.kind == RunKind.FORUM_SESSION.value else "research"


async def _profile_sampling_gate(
    session: AsyncSession,
    profile_version_id: str,
    settings: dict[str, Any],
) -> Any:
    """ADR-0078 / spec §30: the fail-closed sampling-control gate.

    Loads the frozen profile version's ``required_verified_controls`` and runs
    the pure ``resolve_dispatch`` classifier against the REQUESTED settings.
    A profile with an empty/NULL requirement (every existing profile) passes
    — the gate is a no-op for them (CFG-004). A profile that REQUIRES a
    control to be behaviorally verified is blocked unless a recorded
    verification exists; the default verified set is EMPTY, so a declared
    requirement is never a silent pass (spec §30, CFG-005). Returns the
    ``DispatchDecision`` (its ``allowed``/``machine_reason`` drive dispatch).

    ADR-0079: the verified-set is now computed from stored
    ``model_control_verifications`` records (not a static in-memory set). A
    record only counts if it is verdict ``verified`` AND was measured on a
    lane/model matching this version's dispatch target (lane/model transfer
    rule, ``sampling.verified_controls_from_records``). No records -> empty
    set -> a required control still blocks (ADR-0078 CFG-005 preserved).
    """
    from agora.db.models import ModelControlVerification, ModelProfileVersion
    from agora.llm import sampling as _sampling
    from agora.llm.sampling import DispatchDecision, resolve_dispatch

    row = (
        (
            await session.execute(
                select(ModelProfileVersion).where(ModelProfileVersion.id == profile_version_id)
            )
        )
        .scalars()
        .first()
    )
    required: list[str] = []
    if row is not None and row.required_verified_controls:
        required = list(row.required_verified_controls)
    if not required or row is None:
        return DispatchDecision(allowed=True, blocking=(), status={})
    # ADR-0079: build the verified-set from stored records, honoring the
    # lane/model transfer rule (a record measured elsewhere never transfers).
    records = (
        (
            await session.execute(
                select(ModelControlVerification).where(
                    ModelControlVerification.profile_version_id == profile_version_id
                )
            )
        )
        .scalars()
        .all()
    )
    record_dicts = [
        {
            "verdict": r.verdict,
            "profile_version_id": r.profile_version_id,
            "control": r.control,
            "lane": r.lane,
            "model": r.model,
        }
        for r in records
    ]
    verified = _sampling.verified_controls_from_records(
        record_dicts,
        profile_version_id=profile_version_id,
        target_endpoint=row.endpoint,
        target_model=row.model_id,
    )
    return resolve_dispatch(settings, required, verified=verified)


def dispatch_target(
    profile_endpoint: str,
    settings: AgoraSettings,
    *,
    live_capability_ok: bool = False,
) -> tuple[LiveGateway | None, str, bool]:
    """P9.6/ADR-0041: resolve the dispatch target for one activation (PURE).

    Returns ``(gateway, dispatch_endpoint, untrusted)``:

    * **Default** — the profile endpoint equals ``AGORA_MODEL_BASE_URL``
      (rtrimmed ``/``): ``gateway`` is None (the caller keeps its shared
      boot-time gateway) and the recorded endpoint is the default.
    * **External** — a different trust-domain endpoint: a fresh per-call
      ``LiveGateway`` for exactly that endpoint, the shared trust-domain
      API key, and the same per-call timeout as the deployment. Its
      capability gate inherits ``live_capability_ok`` (the deployment
      tripwire — external dispatch is live dispatch, same opt-in posture
      as the shared gateway; the §21.5 per-version gate in the step is the
      precise gate and has already run).
    * **Untrusted** — the endpoint fails ``endpoint_in_trust_domain`` at
      dispatch (defense in depth; profile create/PATCH reject it too):
      ``untrusted`` is True and the caller must NOT dispatch.

    Fake mode is resolved by the caller (the fake gateway is always used —
    fake mode makes no HTTP calls by definition, so its "endpoint" is the
    default).
    """
    default = settings.AGORA_MODEL_BASE_URL.rstrip("/")
    if profile_endpoint.rstrip("/") == default:
        return None, default, False
    if not endpoint_in_trust_domain(settings, profile_endpoint):
        # §10.6 "never cloud fallback" / SEC-4: refuse before any client
        # is constructed — a mis-edited or pre-gate profile row cannot
        # egress.
        return None, default, True
    return (
        LiveGateway(
            profile_endpoint,
            settings.AGORA_MODEL_API_KEY,
            capability_ok=lambda: live_capability_ok,
            timeout_s=float(settings.AGORA_MODEL_TIMEOUT_S),
        ),
        profile_endpoint.rstrip("/"),
        False,
    )


@step()
@_f6
async def run_model_step(
    activation_id: str, decision_number: int, repair_number: int, context: ContextStepOut
) -> ModelStepOut:
    """One bounded gateway attempt for (decision, repair). §9.3: a completed
    parsed decision persisted in the application DB is REUSED after replay;
    §9.5: a recovered request receives a new physical request ID.

    Epoch guard (T-EPOCH-1): BEFORE any inference is dispatched (and before
    a reused decision is trusted), the activation's frozen epoch is checked
    against the room's current ``control_epoch``. A pause that bumped the
    epoch between context build and commit is fenced here — no research
    write can follow (spec §9.1 lifecycle: "pause between inference and
    commit")."""
    session_factory = _require("session_factory")
    settings: AgoraSettings = _require("settings")
    gateway = _require("gateway")
    ledger: BudgetLedger | None = _config.get("budget_ledger")
    # P9.6/ADR-0041: the endpoint the request is physically dispatched to —
    # recorded on the ModelResponse for provenance. Defaults to the boot-time
    # endpoint; an EXTERNAL profile endpoint replaces the shared gateway.
    dispatch_endpoint = settings.AGORA_MODEL_BASE_URL.rstrip("/")
    # ADR-0046 / §21.5: the structured-output mode the capability report
    # SELECTED for this profile version — applied to the request settings
    # below (prompted/None = today's unconstrained behavior; json_object =
    # the validated response_format envelope). Read inside the session block
    # after the capability gate passes; defaulted here so the request build
    # (outside the block) always has a value.
    selected_mode: str | None = None
    # ADR-0066 D3 (site 3): the batch grammar family for this activation —
    # the reuse/capability paths return before the run is loaded (line ~573),
    # so a default is set here and the load refines it; the validator +
    # repair feedback (built below, outside the session block) branch on it.
    family = "research"

    async with session_factory() as session:
        activation = await _load_activation(session, activation_id)
        room = (
            await session.execute(select(Room).where(Room.id == activation.room_id).with_for_update())
        ).scalar_one()
        if activation.epoch != room.control_epoch:
            return ModelStepOut(request_id="", batch_json="", reused=False, rejected_epoch=True)
        existing = (
            await session.execute(
                select(ModelResponse).where(
                    ModelResponse.activation_id == activation_id,
                    ModelResponse.decision_number == decision_number,
                    ModelResponse.repair_number == repair_number,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return ModelStepOut(request_id=existing.logical_key, batch_json=existing.batch_json, reused=True)
        # SOC-11 11d: the capability gate is FAMILY-SCOPED — the family is
        # the activation's run kind (forum_session → the ForumActionBatch
        # grammar; everything else research). Load the run once here (the
        # ledger block below reuses it) and gate on the family: a research
        # report does NOT authorize a forum dispatch (fail-closed).
        run = (await session.execute(select(Run).where(Run.id == activation.run_id))).scalar_one()
        family = _family_for_run(run)
        if not await _profile_capability_ok(session, context.profile_version_id, family=family):
            # T7.1/§21.5: the live capability gate is closed for this
            # profile version AND family — NO inference is dispatched (the
            # reuse path above already returned for decided requests;
            # replaying an already-decided request is not a live dispatch).
            return ModelStepOut(request_id="", batch_json="", reused=False, rejected_capability=True)
        # ADR-0046 / §21.5: the mode the probe SELECTED for this version AND
        # family — applied to the request settings so production dispatches
        # the SAME way it was probed (json_object → response_format;
        # prompted/None → unconstrained, today's behavior). Read in this
        # session after the gate passed (a report landing between gate-check
        # and this read is still the latest-usable for the frozen version).
        selected_mode = await _profile_selected_mode(session, context.profile_version_id, family=family)
        # ADR-0078 / spec §30: the fail-closed sampling-control gate — a
        # profile version that REQUIRES a control to be behaviorally verified
        # (``required_verified_controls``) blocks dispatch when that
        # verification is absent. Every existing profile has an empty/NULL
        # requirement, so this is a no-op for them (CFG-004).
        sampling_gate = await _profile_sampling_gate(session, context.profile_version_id, context.settings)
        if not sampling_gate.allowed:
            # NO inference: the required control has no recorded verification.
            # Clean, VISIBLE stop (machine reason recorded by the loop) so the
            # operator knows to record the verification evidence (spec §30).
            return ModelStepOut(request_id="", batch_json="", reused=False, rejected_sampling=True)
        # P9.6/ADR-0041: defense in depth at dispatch — the frozen profile
        # endpoint is re-validated against the trust domain (profile
        # create/PATCH reject it too; a pre-gate or mis-edited row cannot
        # egress). Fake mode is hermetic: no HTTP is made, so the endpoint
        # is irrelevant and the shared fake gateway is always used.
        if not settings.model_is_fake:
            target, dispatch_endpoint, untrusted = dispatch_target(
                context.profile_endpoint,
                settings,
                live_capability_ok=bool(_config.get("live_capability_ok", False)),
            )
            if untrusted:
                return ModelStepOut(request_id="", batch_json="", reused=False, rejected_endpoint=True)
            if target is not None:
                # EXTERNAL endpoint: this activation dispatches to a
                # freshly-constructed per-call LiveGateway for that
                # endpoint (shared trust-domain key + per-call timeout).
                gateway = target
        if ledger is not None:
            # §11.5: reserve input + bounded output tokens BEFORE inference
            # (locked/current accounting, room locked above). A replay sees
            # the existing reservation row and re-reservation is a no-op.
            # The run was loaded above for the family gate (SOC-11 11d).
            if research_exhausted(run) is not None:
                # §11.6: a hard cap (research tokens / active wall / research
                # deadline) forbids ANOTHER request — no inference, no new
                # reservation. The activation finalizes cleanly and the
                # phase-exit driver moves the exhausted research to SYNTHESIS
                # (T-BUD-3). In-flight prior requests are not forgiven — they
                # settle on completion (pause does not stop them, §11.6).
                return ModelStepOut(request_id="", batch_json="", reused=False, rejected_budget=True)
            input_estimate = int(context.token_estimate or 0)
            output_limit = int(context.settings.get("max_tokens") or 0)
            reservation_key = model_reservation_key(activation_id, decision_number, repair_number)
            # SOC-9 (ADR-0061 D3): the cutover. A forum_session run accounts
            # through the hierarchical ScopeLedger (the §9.1 four social
            # scopes, non-additive); a research_protocol run keeps the flat
            # BudgetLedger byte-for-byte (the research §11.5/§11.6 machinery
            # above — research_exhausted — is research-only and unchanged).
            lease = social_scope_lease(
                run, room_id=room.id, agent_id=activation.agent_id, now=datetime.now(UTC)
            )
            if lease is not None:
                scope_decision = await ScopeLedger().reserve(
                    session,
                    room=room,
                    run=run,
                    reservation_key=reservation_key,
                    quantities={SCOPE_TOKENS: float(input_estimate + output_limit)},
                    scope_refs=list(lease.scope_refs),
                    ceilings=lease.ceilings,
                )
                await session.commit()
                if not scope_decision.reserved:
                    # §9.1: a scope ceiling forbids this request — no inference,
                    # the activation finalizes cleanly (same ModelStepOut shape
                    # as the research cap path).
                    return ModelStepOut(request_id="", batch_json="", reused=False, rejected_budget=True)
            else:
                decision = await ledger.reserve(
                    session,
                    room=room,
                    run=run,
                    reservation_key=reservation_key,
                    quantities={TOKEN_DIM: float(input_estimate + output_limit)},
                )
                await session.commit()
                if not decision.reserved:
                    # §11.6: the cap forbids this request — no inference, the
                    # activation finalizes cleanly and the phase-exit driver
                    # moves the exhausted research to SYNTHESIS (T-BUD-3).
                    return ModelStepOut(request_id="", batch_json="", reused=False, rejected_budget=True)

    logical_key = logical_key_for(activation_id, decision_number, repair_number)
    d_attrs = otel.id_attrs(
        decision_number=decision_number,
        repair_number=repair_number,
        request_id=logical_key,
    )
    # ADR-0066 D3 (site 3): the structural validator + the invalid-output
    # repair diagnosis must speak the activation's FAMILY grammar. A forum
    # session emits the ForumActionBatch wire v2 — validating it against the
    # research ``parse_batch`` (or diagnosing it with the research schema)
    # would reject every valid forum batch. Research stays byte-identical
    # (family="research" → the original validators).
    is_forum = family == "forum"
    # SDX §10.3 lockstep: the validator parses the SAME wire the model was
    # taught — v3 (stance family) only when the flag is on.
    validator = (
        (
            lambda b: _forum_batch_validator(
                b,
                sdx=bool(settings.AGORA_FEATURE_SOCIAL_DYNAMICS),
                prefix_salvage=bool(settings.AGORA_FORUM_PREFIX_SALVAGE),
                schema_salvage=bool(settings.AGORA_FORUM_SCHEMA_SALVAGE),
                truncate_salvage=bool(settings.AGORA_FORUM_TRUNCATE_SALVAGE),
            )
        )
        if is_forum
        else _batch_validator
    )
    repair_feedback = (
        (lambda b: format_batch_error(b, forum=True, sdx=bool(settings.AGORA_FEATURE_SOCIAL_DYNAMICS)))
        if is_forum
        else format_batch_error
    )
    runner = AttemptRunner(
        gateway,
        validator,
        make_db_recorder(
            session_factory,
            profile_version_id=None,
            context_bundle_id=context.bundle_id,
        ),
        gpu_snapshot=_config.get("gpu_snapshot"),
        # T8.2 live-run defect fix: on invalid output, feed the EXACT structural
        # error (JSON parse offset / per-field schema rejection) back to the
        # model instead of re-sending the identical request. The live 27B run
        # closed partial because submit_synthesis's malformed JSON repair was
        # blind — the model repeated the same error until the budget ran out.
        repair_feedback=repair_feedback,
    )
    req = ModelRequest(
        logical_key=logical_key,
        profile_model=context.profile_model,
        messages=list(context.messages),
        # ADR-0046 / §21.5: apply the probe-SELECTED output mode to the
        # request settings (json_object → response_format envelope;
        # prompted/None → unchanged). LiveGateway forwards settings verbatim
        # into the payload (and preserves them across repair attempts).
        settings=_model_settings_with_mode(context.settings, selected_mode),
        timeout_s=float(settings.AGORA_MODEL_TIMEOUT_S),
    )
    gate = _config.get("gate")
    with otel.span(
        "agora.model",
        {**_root_span_attrs(activation), **d_attrs},
    ) as model_span:
        if isinstance(gate, InferenceGate):
            # §11.3: the physical dispatch holds an inference slot for its
            # duration. The §9.3 reuse path above already returned without a
            # dispatch, so replay never re-acquires for a decided request.
            # No explicit timeout_s: inherits the operator-configured
            # AGORA_GATE_ACQUIRE_TIMEOUT_S default (T8.2 defect fix).
            async with gate.slot():
                result: GatewayResult = await runner.run(req)
        else:
            result = await runner.run(req)
        model_span.set_attributes(
            {"agora.model.outcome": result.outcome.value} | otel.usage_attrs(result.usage)
        )
    batch_raw = result.content or ""
    try:
        batch_obj = json.loads(batch_raw)
        batch_json = json.dumps(batch_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    except (TypeError, ValueError):
        batch_json = batch_raw

    async with session_factory() as session:
        room2 = (
            await session.execute(select(Room).where(Room.id == activation.room_id).with_for_update())
        ).scalar_one()
        session.add(
            ModelResponse(
                id=new_id(),
                activation_id=activation_id,
                decision_number=decision_number,
                repair_number=repair_number,
                logical_key=logical_key,
                content=batch_raw,
                batch_json=batch_json,
                content_hash=context.content_hash,
                endpoint=dispatch_endpoint,
            )
        )
        if ledger is not None:
            # §11.5: settle with actual provider usage; missing/interrupted
            # usage charges the reserved amount, flagged uncertain. Replays
            # are no-ops (the row is already settled).
            run2 = (await session.execute(select(Run).where(Run.id == activation.run_id))).scalar_one()
            interrupted = result.outcome is not ModelOutcome.ok
            reservation_key = model_reservation_key(activation_id, decision_number, repair_number)
            # SOC-9 (ADR-0061 D3): settle through the SAME ledger the reserve
            # used — a forum_session run charged the ScopeLedger (the reserve
            # above routed on run.kind), so settle the scope row; a
            # research_protocol run keeps the flat BudgetLedger. The settle
            # is a no-op when its reservation row does not exist (the attempt
            # was denied / never dispatched), so the kind match is safe.
            if (
                social_scope_lease(
                    run2, room_id=room2.id, agent_id=activation.agent_id, now=datetime.now(UTC)
                )
                is not None
            ):
                await ScopeLedger().settle(
                    session,
                    room=room2,
                    run=run2,
                    reservation_key=reservation_key,
                    usage=None if interrupted else result.usage,
                    uncertain=interrupted,
                )
            else:
                await ledger.settle(
                    session,
                    room=room2,
                    run=run2,
                    reservation_key=reservation_key,
                    usage=None if interrupted else result.usage,
                    uncertain=interrupted,
                )
        await session.commit()
    return ModelStepOut(request_id=logical_key, batch_json=batch_json, reused=False)


@step()
@_f6
async def commit_batch_step(
    activation_id: str, decision_number: int, batch_json: str, fault_point: str | None = None
) -> DecisionStepOut:
    """Commit the parsed batch through the controller. Re-entrant: effect
    keys dedup identical re-commits (T1.3); a changed action for the same
    key is ``idempotency_conflict`` — reported, not a crash."""
    session_factory = _require("session_factory")
    settings: AgoraSettings = _require("settings")
    svc: MutationService = _require("mutation_service")
    with otel.span(
        "agora.commit",
        otel.id_attrs(decision_number=decision_number),
    ) as commit_span:
        try:
            async with session_factory() as session:
                activation = await _load_activation(session, activation_id)
                commit_span.set_attributes(_root_span_attrs(activation))
                role, run = await _load_role(session, activation)
                if run.kind == RunKind.FORUM_SESSION.value:
                    # ADR-0066 D1/D2: the FORUM twin controller — parse_forum_batch
                    # + the pure forum policy (ForumRole + stored flags) + the 13
                    # forum appliers. ``run.phase`` is a ForumPhase (NOT a research
                    # Phase), so the research ActionController cannot be used.
                    # Class-b appliers delegate to the SAME durable services the
                    # SOC-10 REST surface uses (no parallel write path).
                    member = (
                        await session.execute(
                            select(RunMember).where(
                                RunMember.run_id == activation.run_id,
                                RunMember.agent_id == activation.agent_id,
                            )
                        )
                    ).scalar_one()
                    forum_role, permissions = participation_identity(member.forum_participation)
                    # SDX §10.2 / ADR-SDX-001: the FROZEN session snapshot is
                    # the role source (never live rows) — an assignment that
                    # lands mid-session applies at the next boundary. The
                    # stance service is the class-b durable delegate (the same
                    # one the operator REST surface uses).
                    _sdx_snap = (run.forum_policy_snapshot or {}).get("sdx") or {}
                    sdx_roles = _sdx_snap.get("roles") or {}
                    sdx_enabled = bool(settings.AGORA_FEATURE_SOCIAL_DYNAMICS)
                    controller: ActionController = ForumActionController(
                        room_id=activation.room_id,
                        run_id=activation.run_id,  # type: ignore[arg-type]
                        activation_id=activation_id,
                        agent_id=activation.agent_id,
                        role=role,
                        phase=run.phase,
                        decision_number=decision_number,
                        mutation_service=svc,
                        session_factory=session_factory,
                        kind=RunKind.FORUM_SESSION,
                        forum_role=forum_role,
                        permissions=permissions,
                        proposal_ballot_service=ProposalBallotService(session_factory, settings),
                        research_publication_service=ResearchPublicationService(session_factory, settings),
                        sdx_enabled=sdx_enabled,
                        sdx_roles=sdx_roles,
                        # ADR-SDX-038: prefix-object salvage (feature-flagged) —
                        # lockstep with the validator lambda above.
                        prefix_salvage=bool(settings.AGORA_FORUM_PREFIX_SALVAGE),
                        # ADR-SDX-039: skip-invalid class-(c) salvage (sibling
                        # flag) — lockstep with the validator lambda above.
                        schema_salvage=bool(settings.AGORA_FORUM_SCHEMA_SALVAGE),
                        # Attempt-15 candidate (ADR-SDX-039): truncation
                        # salvage for the over-cap floor (third sibling) —
                        # lockstep with the validator lambda above.
                        truncate_salvage=bool(settings.AGORA_FORUM_TRUNCATE_SALVAGE),
                        stance_service=StanceService(session_factory=session_factory, settings=settings),
                        # SDX §11.1 (ADR-SDX-008): the moderation service
                        # (class-b delegate for the 7 moderation actions).
                        moderation_service=ModerationService(
                            session_factory=session_factory, settings=settings
                        ),
                    )
                else:
                    controller = ActionController(
                        room_id=activation.room_id,
                        run_id=activation.run_id,  # type: ignore[arg-type]
                        activation_id=activation_id,
                        agent_id=activation.agent_id,
                        role=role,
                        phase=run.phase,
                        decision_number=decision_number,
                        mutation_service=svc,
                        session_factory=session_factory,
                    )
                # ADR-0052: pass the RAW string (no pre-json.loads) so a
                # structurally corrupted batch reaches the salvage path in
                # parse_batch instead of crashing the step here.
                exec_ = await controller.execute_batch(batch_json, fault_point=fault_point)
        except DomainError as exc:
            if exc.code is ErrorCode.idempotency_conflict:
                commit_span.set_status(trace.StatusCode.ERROR, "idempotency_conflict")
                return DecisionStepOut(
                    decision_number=decision_number,
                    yield_reason=None,
                    tool_request=None,
                    accepted=0,
                    rejected=0,
                    idempotency_conflict=True,
                )
            raise
        accepted = sum(1 for o in exec_.outcomes if o.state == "accepted")
        rejected = len(exec_.outcomes) - accepted
        commit_span.set_attributes({"agora.commit.accepted": accepted, "agora.commit.rejected": rejected})
    tool_request: dict[str, Any] | None = None
    if exec_.tool_request is not None:
        assert isinstance(exec_.tool_request, ToolRequest)
        tool_request = exec_.tool_request.model_dump(mode="json")
    forum_reads: list[dict[str, Any]] | None = None
    if exec_.forum_reads:
        # ADR-0066 D2c: model_dump each typed read for the DBOS step boundary
        # (the workflow re-validates with TypeAdapter[ForumRead]).
        forum_reads = [a.model_dump(mode="json") for a in exec_.forum_reads]
    return DecisionStepOut(
        decision_number=decision_number,
        yield_reason=exec_.yield_reason,
        tool_request=tool_request,
        accepted=accepted,
        rejected=rejected,
        idempotency_conflict=False,
        forum_reads=forum_reads,
        synthesis_submitted=any(
            o.action_type == "submit_synthesis" and o.state == "accepted"
            for o in exec_.outcomes
        ),
    )


@step()
@_f6
async def execute_forum_read_step(
    activation_id: str,
    decision_number: int,
    read_index: int,
    read_payload: dict[str, Any],
) -> ToolStepOut:
    """ADR-0066 D2c: execute the forum family's typed internal read (the
    forum twin of the research ``execute_tool_step`` seam) and persist the
    result on a ToolCall row — the NEXT decision's ``tool_results`` section
    then carries it (same seam, same re-entrancy: a durable non-denied row
    for the logical key wins over re-execution).

    Differences from the research tool path (SOC 6.1/6.2): the read is
    INTERNAL (no external transport, no inference gate, no §11.5 budget unit)
    and it counts against the SEPARATE per-activation forum read cap
    (SOC-5, default 3 — the research max_tool_calls cap is untouched).
    The room-scoped read cursor (SOC 5.3) is advanced on a successful read
    so the wake scheduler's attention window moves with the agent.
    """
    session_factory = _require("session_factory")
    settings: AgoraSettings = _require("settings")
    # The logical key is decision-scoped (like the research tool) plus the
    # read index so a batch carrying several reads (each "last") persists one
    # durable row per read — recovery replays the step, never the read.
    logical_key = f"{tool_call_logical_key(activation_id, decision_number)}:r{read_index}"

    async with session_factory() as session:
        existing = (
            await session.execute(select(ToolCall).where(ToolCall.logical_key == logical_key))
        ).scalar_one_or_none()
        if existing is not None and existing.outcome is not ToolOutcome.denied:
            # §9.3-style reuse: the outcome is durable — a crashed step
            # re-runs the body, never the read.
            return ToolStepOut(
                decision_number,
                existing.outcome is ToolOutcome.ok,
                existing.outcome.value,
                existing.denial_reason or "",
            )
        # Per-activation forum read cap (SOC 5): count this activation's
        # prior forum_read rows (a cap hit is a DURABLE denied row so the
        # replay does not re-attempt the read; the model sees the reason).
        prior = (
            await session.execute(
                select(func.count())
                .select_from(ToolCall)
                .where(
                    ToolCall.activation_id == activation_id,
                    ToolCall.tool_name == "forum_read",
                    ToolCall.outcome != ToolOutcome.denied,
                )
            )
        ).scalar_one()
        now = datetime.now(UTC)
        if prior >= FORUM_READS_PER_ACTIVATION:
            session.add(
                ToolCall(
                    logical_key=logical_key,
                    attempt=1,
                    activation_id=activation_id,
                    decision_number=decision_number,
                    tool_name="forum_read",
                    args=dict(read_payload or {}),
                    outcome=ToolOutcome.denied,
                    denial_reason="read_cap_exceeded",
                    result=None,
                    refs=None,
                    started_at=now,
                    ended_at=now,
                )
            )
            await session.commit()
            return ToolStepOut(decision_number, False, "denied", "read_cap_exceeded")

        read = TypeAdapter(ForumRead).validate_python(read_payload)
        activation = await _load_activation(session, activation_id)
        room_id = activation.room_id
        agent_id = activation.agent_id
        result, machine_reason = await _run_forum_read(
            session,
            room_id=room_id,
            read=read,
            settings=settings,
            session_factory=session_factory,
        )
        ok = machine_reason is None
        if ok:
            # SOC 5.3: advance the room-scoped read cursor to the room's
            # current max event seq (the wake scheduler's attention window).
            room_seq = (
                await session.execute(select(func.max(Event.room_seq)).where(Event.room_id == room_id))
            ).scalar_one()
            cursor = (
                await session.execute(
                    select(AgentReadCursor).where(
                        AgentReadCursor.room_id == room_id,
                        AgentReadCursor.agent_id == agent_id,
                    )
                )
            ).scalar_one_or_none()
            if cursor is None:
                session.add(
                    AgentReadCursor(
                        id=new_id(),
                        room_id=room_id,
                        agent_id=agent_id,
                        thread_id=None,
                        last_inspected_seq=int(room_seq or 0),
                    )
                )
            else:
                cursor.last_inspected_seq = max(cursor.last_inspected_seq, int(room_seq or 0))
        session.add(
            ToolCall(
                logical_key=logical_key,
                attempt=1,
                activation_id=activation_id,
                decision_number=decision_number,
                tool_name="forum_read",
                args=dict(read_payload or {}),
                outcome=ToolOutcome.ok if ok else ToolOutcome.failed,
                result=result,
                refs=None,
                denial_reason=None if ok else (machine_reason or "failed"),
                started_at=now,
                ended_at=now,
            )
        )
        await session.commit()
    return ToolStepOut(decision_number, ok, "ok" if ok else "failed", "" if ok else (machine_reason or ""))


async def _run_forum_read(
    session: AsyncSession,
    *,
    room_id: str,
    read: ForumRead,
    settings: AgoraSettings,
    session_factory: Any,
) -> tuple[dict[str, Any], str | None]:
    """ADR-0066 D2c: execute one typed forum read against the DB and return
    ``(result_dict, machine_reason)`` — ``machine_reason is None`` on success.

    Class-b reads (proposal/ballot/publication) delegate to the SAME durable
    services the SOC-10 REST surface uses (their ``DomainError`` return is
    mapped to a machine reason, not a crash). Class-c reads (topics/thread/
    search) are direct room-scoped queries mirroring the API layer (the posts
    ``tsv`` is NULL — no trigger — so search is a room-scoped ``ILIKE`` on
    body, the same fallback the API uses for forum search)."""
    kind = read.read
    if isinstance(read, ListTopicsRead):
        counts = dict(
            (
                await session.execute(
                    select(Post.thread_id, func.count(Post.id))
                    .where(Post.room_id == room_id, Post.thread_id.is_not(None))
                    .group_by(Post.thread_id)
                )
            ).all()
        )
        threads = (
            (
                await session.execute(
                    select(Thread).where(Thread.room_id == room_id).order_by(Thread.created_at)
                )
            )
            .scalars()
            .all()
        )
        rows = threads[: read.limit]
        return (
            {
                "read": kind,
                "room_id": room_id,
                "threads": [
                    {
                        "id": t.id,
                        "title": t.title,
                        "intent": t.intent,
                        "post_count": counts.get(t.id, 0),
                    }
                    for t in rows
                ],
                "total_threads": len(threads),
                "has_more": len(threads) > read.limit,
            },
            None,
        )
    if isinstance(read, ReadThreadRead):
        thread = (await session.execute(select(Thread).where(Thread.id == read.thread))).scalar_one_or_none()
        if thread is None or thread.room_id != room_id:
            # Uniform not_found (no existence leak) — matches the reference
            # checks the controller already ran (defense in depth).
            return {}, "thread_not_found"
        q = select(Post).where(Post.thread_id == read.thread).order_by(Post.created_at, Post.id)
        if read.cursor:
            anchor = (await session.execute(select(Post).where(Post.id == read.cursor))).scalars().first()
            if anchor is not None:
                q = q.where(
                    (Post.created_at > anchor.created_at)
                    | ((Post.created_at == anchor.created_at) & (Post.id > anchor.id))
                )
        posts = (await session.execute(q.limit(read.limit + 1))).scalars().all()
        has_more = len(posts) > read.limit
        posts = posts[: read.limit]
        return (
            {
                "read": kind,
                "thread_id": read.thread,
                "room_id": room_id,
                "posts": [_forum_post_row(p) for p in posts],
                "next_cursor": posts[-1].id if posts else None,
                "has_more": has_more,
            },
            None,
        )
    if isinstance(read, SearchForumRead):
        like = f"%{read.query}%"
        posts = (
            (
                await session.execute(
                    select(Post)
                    .where(Post.room_id == room_id, or_(Post.body.ilike(like)))
                    .order_by(Post.created_at.desc())
                    .limit(read.limit)
                )
            )
            .scalars()
            .all()
        )
        return (
            {
                "read": kind,
                "room_id": room_id,
                "query": read.query,
                "posts": [_forum_post_row(p) for p in posts],
            },
            None,
        )
    # Class-b: delegate to the durable services (uniform returned-Error
    # surface → machine reason).
    if isinstance(read, ReadProposalRead):
        svc = ProposalBallotService(session_factory, settings)
        res = await svc.get_proposal(proposal_id=read.proposal)
        if isinstance(res, DomainError):
            return {}, res.code.value
        return {"read": kind, **res}, None
    if isinstance(read, ReadBallotRead):
        ballot_svc = ProposalBallotService(session_factory, settings)
        ballot_res = await ballot_svc.get_ballot_state(ballot_id=read.ballot)
        if isinstance(ballot_res, DomainError):
            return {}, ballot_res.code.value
        return {"read": kind, **asdict(ballot_res)}, None
    # read_publication
    pub_svc = ResearchPublicationService(session_factory, settings)
    pub_res: dict[str, Any] | None = await pub_svc.get_publication(publication_id=read.publication)
    if pub_res is None:
        return {}, "publication_not_found"
    return {"read": kind, **pub_res}, None


def _forum_post_row(p: Post) -> dict[str, Any]:
    """The forum post's model-facing row (mirrors the API ``_post_out``)."""
    created = p.created_at
    return {
        "id": p.id,
        "thread_id": p.thread_id,
        "author": p.author,
        "kind": p.kind.value if hasattr(p.kind, "value") else str(p.kind),
        "body": p.body,
        "reply_target": p.reply_target,
        "intent": p.intent,
        "tags": list(p.tags or []),
        "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created),
    }


@step()
@_f6
async def finalize_rejected_epoch_step(activation_id: str, decision_number: int) -> dict[str, Any]:
    """§7.6 restricted finalization for a stale-epoch activation (T-EPOCH-2):
    state transition + accounting event ONLY — no publication of the
    in-flight decision, no research effects."""
    svc: MutationService = _require("mutation_service")
    result = await svc.finalize_rejected_activation(
        room_id=await _room_id(activation_id),
        activation_id=activation_id,
        error=f"epoch_mismatch at decision {decision_number}",
    )
    return {"state": ActivationState.rejected_epoch.value, "room_seq": result.room_seq}


@step()
@_f6
async def finalize_activation_step(
    activation_id: str, state: str, error: str | None, decision_counter: int
) -> dict[str, Any]:
    """running -> terminal + terminal event (idempotent effect key)."""
    session_factory = _require("session_factory")
    svc: MutationService = _require("mutation_service")
    async with session_factory() as session:
        activation = await _load_activation(session, activation_id)
        room_id = activation.room_id
    result = await svc.finalize_activation(
        room_id=room_id,
        activation_id=activation_id,
        state=ActivationState(state),
        error=error,
        decision_counter=decision_counter,
    )
    return {"state": state, "room_seq": result.room_seq}


@DBOS.workflow()
async def run_activation(activation_id: str) -> dict[str, Any]:
    """The durable activation workflow (spec §9.1). Bounded decision loop —
    never busy-loops over database state; each phase is a durable step."""
    settings: AgoraSettings = _require("settings")
    max_decisions = int(settings.AGORA_MAX_DECISIONS)
    # §19.1: the activation root span. Opened AFTER the workflow body starts
    # (it is not itself a durable step — spans are an optional projection,
    # never recovery state), so a crash/replay just re-opens a fresh root
    # span; the durable effects are deduped independently.
    session_factory = _require("session_factory")
    async with session_factory() as _sp:
        _activation = await _load_activation(_sp, activation_id)
    await start_activation_step(activation_id)

    with otel.span("agora.activation", _root_span_attrs(_activation)) as _root:
        final: dict[str, Any] = {"activation_id": activation_id, "decisions": []}
        rejected = False
        budget_denied = False
        capability_blocked = False
        endpoint_rejected = False
        sampling_blocked = False
        for decision in range(1, max_decisions + 1):
            ctx = await build_context_step(activation_id, decision, 0)
            model = await run_model_step(activation_id, decision, 0, ctx)
            if model.rejected_epoch:
                # T-EPOCH-1/2: a pause bumped the epoch between context build and
                # commit. NO inference dispatched, NO batch committed — route
                # through the restricted §7.6 finalizer (no publication).
                rejected = True
                break
            if model.rejected_budget:
                # T-BUD-1/§11.6: the token reservation was denied — NO inference,
                # NO batch. The activation stops cleanly (a budget stop is not an
                # epoch fence); the phase-exit driver then moves the exhausted
                # research to SYNTHESIS with its reserved allowance.
                budget_denied = True
                break
            if model.rejected_capability:
                # T7.1/§21.5: the profile's capability gate is closed — NO
                # inference. The activation stops with the machine reason (the
                # run stays visible; the operator re-runs the capability suite
                # after fixing the endpoint/model).
                capability_blocked = True
                break
            if model.rejected_endpoint:
                # P9.6/ADR-0041: the frozen profile endpoint is outside the
                # trust domain — NO inference. The activation stops with the
                # machine reason (visible; the operator fixes the profile).
                endpoint_rejected = True
                break
            if model.rejected_sampling:
                # ADR-0078/spec §30: a required sampling control has no
                # recorded verification — NO inference. Clean, VISIBLE stop;
                # the operator records the verification evidence (spec §30).
                sampling_blocked = True
                break
            out = await commit_batch_step(activation_id, decision, model.batch_json, "domain_committed")
            final["decisions"].append(
                {
                    "decision": decision,
                    "reused": model.reused,
                    "accepted": out.accepted,
                    "rejected": out.rejected,
                    "conflict": out.idempotency_conflict,
                    "yield": out.yield_reason,
                    "tool": out.tool_request is not None,
                }
            )
            if out.idempotency_conflict:
                break
            if out.synthesis_submitted:
                # Synthesis is terminal for this activation: a re-submit on
                # a later decision only duplicates the artifact.
                break
            if out.tool_request is not None:
                # §9.1: "if authorized tool request: execute and persist result;
                # continue" — the durable execution seam runs, the result lands
                # in the ToolCall row, and the NEXT decision's context carries
                # it (the loop is bounded by MAX_DECISIONS, never a busy-loop).
                tr = out.tool_request
                # tr is a plain dict here: commit_batch_step model_dumps the
                # ToolRequest for the DBOS step boundary.
                with otel.span(
                    "agora.tool",
                    otel.id_attrs(decision_number=decision),
                ) as tool_span:
                    tool_out = await execute_tool_step(
                        activation_id, decision, tr["tool"], dict(tr.get("args") or {})
                    )
                    tool_span.set_attributes(
                        {"agora.tool.name": tr["tool"], "agora.tool.outcome": tool_out.outcome}
                    )
                final["decisions"][-1]["tool_outcome"] = tool_out.outcome
                final["decisions"][-1]["tool_code"] = tool_out.code
                if out.yield_reason is not None:
                    # A batch cannot carry both (the validator forbids it) —
                    # honor the yield if one somehow rides along.
                    break
                continue
            if out.forum_reads is not None:
                # ADR-0066 D2c: the forum twin of the tool_request seam —
                # execute each typed forum read (internal: no gate, no §11.5
                # unit; capped per-activation SOC-5), persist each on a
                # ToolCall row, and the NEXT decision's tool_results carries
                # the result. The loop stays bounded by MAX_DECISIONS.
                read_outcomes: list[str] = []
                for r_index, r in enumerate(out.forum_reads):
                    with otel.span(
                        "agora.forum_read",
                        otel.id_attrs(decision_number=decision),
                    ) as read_span:
                        read_out = await execute_forum_read_step(
                            activation_id, decision, r_index, dict(r.get("read") or {})
                        )
                        read_span.set_attributes({"agora.forum_read.outcome": read_out.outcome})
                    read_outcomes.append(read_out.outcome)
                final["decisions"][-1]["forum_read_outcomes"] = read_outcomes
                if out.yield_reason is not None:
                    # A batch cannot carry both a read and a yield (the
                    # validator forbids it) — honor the yield if one rides along.
                    break
                continue
            if out.yield_reason is not None:
                break

        if rejected:
            result = await finalize_rejected_epoch_step(activation_id, len(final["decisions"]) + 1)
        elif budget_denied:
            # T-BUD-3: a hard budget stop is a clean completion, not an error —
            # record the machine reason on the run for the partial-artifact path.
            result = await finalize_activation_step(
                activation_id, ActivationState.completed.value, "budget_exhausted", len(final["decisions"])
            )
        elif capability_blocked:
            # T7.1/§21.5: capability-blocked is a clean, VISIBLE stop — the
            # reason stays on the run so the operator can see WHY no inference
            # happened and re-run the capability suite after a fix.
            result = await finalize_activation_step(
                activation_id,
                ActivationState.completed.value,
                "capability_blocked",
                len(final["decisions"]),
            )
        elif endpoint_rejected:
            # P9.6/ADR-0041: endpoint outside the trust domain — clean,
            # VISIBLE stop; the operator fixes the profile's endpoint.
            result = await finalize_activation_step(
                activation_id,
                ActivationState.completed.value,
                "endpoint_rejected",
                len(final["decisions"]),
            )
        elif sampling_blocked:
            # ADR-0078/spec §30: a required sampling control has no recorded
            # behavioral verification — clean, VISIBLE stop. The operator
            # records the verification evidence (or drops the requirement);
            # the run stays visible with the machine reason so the WHY is
            # auditable (never a silent pass, spec §30).
            result = await finalize_activation_step(
                activation_id,
                ActivationState.completed.value,
                "sampling_control_unverified",
                len(final["decisions"]),
            )
        else:
            result = await finalize_activation_step(
                activation_id, ActivationState.completed.value, None, len(final["decisions"])
            )
        final["room_seq"] = result["room_seq"]
        final["state"] = result["state"]
        return final
