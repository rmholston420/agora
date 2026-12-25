"""SQLAlchemy ORM — all Section 6 entities (spec §6, T1.1).

Conventions (§6.1):
- Primary IDs are UUIDv7 strings (pinned utility in core.ids).
- Every table has created_at timestamptz (server default).
- JSON fields are jsonb, validated by versioned Pydantic schemas on write.
- Constraints/indexes live HERE and are enforced in migrations; application
  validation is additional protection, never a substitute.
- Mutable projections vs immutable history are named accordingly
  (e.g. runs.spent/reserved projections vs immutable configuration snapshot).
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from agora.core.ids import new_id


class Base(DeclarativeBase):
    """Declarative base for all Agora tables."""


# ---------------------------------------------------------------------------
# §6.2/§6.3/§6.4 enums
# ---------------------------------------------------------------------------


class RoomStatus(enum.StrEnum):
    """rooms.status (§6.2)."""

    idle = "idle"
    running = "running"
    paused = "paused"
    stepping = "stepping"
    completed = "completed"
    failed = "failed"


class RunState(enum.StrEnum):
    """runs.state (§6.2). awaiting_operator is nonterminal and blocks a 2nd run."""

    active = "active"
    awaiting_operator = "awaiting_operator"
    completed = "completed"
    failed = "failed"


class ProtocolRole(enum.StrEnum):
    """Protocol role assigned in room_members / run_members (§6.2, §14)."""

    chair = "chair"
    investigator = "investigator"
    critic = "critic"
    #: §14.2/§14.4 distinct role: assesses claims, disposes objections (ADR-0003).
    auditor = "auditor"
    synthesizer = "synthesizer"
    operator = "operator"


class OutputMode(enum.StrEnum):
    """model_profile_versions.output_mode (§6.2)."""

    chat = "chat"
    completion = "completion"


class RoomMode(enum.StrEnum):
    """rooms.mode (§6.2). Protocol modes per §14."""

    debate = "debate"
    research = "research"
    independent = "independent"
    #: P9.4 / ADR-0039: open forum — persistent cadence-driven discussion,
    #: no structured phase chain (the §1.4 "Deferred" status is lifted).
    open_forum = "open_forum"
    #: SOC 1.4 / ADR-0061 (migration soc8a): forum semantics plus the child-
    #: research launch bridge (§11). Deferred until SOC-G4 (mode-gated).
    hybrid = "hybrid"


class PostKind(enum.StrEnum):
    """posts.kind (§6.3)."""

    finding = "finding"
    question = "question"
    objection = "objection"
    comment = "comment"
    evidence_request = "evidence_request"
    operator_note = "operator_note"
    synthesis = "synthesis"
    framing = "framing"
    #: §12 (SOC-8 8d): server-authored research result published back into the
    #: origin forum (a purpose-specific projection, never a raw child artifact).
    #: A SERVER post kind (core.social.SERVER_POST_KINDS) — an agent action can
    #: never create it. Live enum value added by migration soc8d.
    research_result = "research_result"


class EvidenceRelation(enum.StrEnum):
    """evidence_links.relation (§6.3).

    ADR-0093: `contradicts`, `nondiagnostic`, `mixed`, `unclear` are
    additive GAL values; `challenges` is retained as a legacy value
    (display-mapped to `contradicts`) — existing rows are not rewritten.
    """

    supports = "supports"
    challenges = "challenges"
    context = "context"
    contradicts = "contradicts"
    nondiagnostic = "nondiagnostic"
    mixed = "mixed"
    unclear = "unclear"


class Confidence(enum.StrEnum):
    """claim_versions.confidence (§6.3)."""

    low = "low"
    medium = "medium"
    high = "high"


class ClaimStatus(enum.StrEnum):
    """claim_versions.computed_status (§13.3)."""

    proposed = "proposed"
    supported = "supported"
    contested = "contested"
    withdrawn = "withdrawn"
    stale = "stale"


class ObjectionDisposition(enum.StrEnum):
    """objections.disposition (§6.3)."""

    open = "open"
    accepted = "accepted"
    rejected = "rejected"


class Visibility(enum.StrEnum):
    """Row visibility: private (owner only), room (room members), shared."""

    private = "private"
    room = "room"
    shared = "shared"


class WakeState(enum.StrEnum):
    """wake_items.state (§6.4)."""

    pending = "pending"
    claimed = "claimed"
    consumed = "consumed"
    dropped = "dropped"


class ActivationState(enum.StrEnum):
    """activations.state (§6.4)."""

    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"
    rejected_epoch = "rejected_epoch"


class ModelOutcome(enum.StrEnum):
    """model_calls.outcome (§6.4)."""

    ok = "ok"
    invalid_output = "invalid_output"
    timeout = "timeout"
    http_error = "http_error"
    cancelled = "cancelled"
    interrupted = "interrupted"


class ToolOutcome(enum.StrEnum):
    """tool_calls.outcome (§6.4). Extends ModelOutcome with tool-specific states."""

    ok = "ok"
    denied = "denied"
    unsupported_content_type = "unsupported_content_type"
    policy_error = "policy_error"
    timeout = "timeout"
    http_error = "http_error"
    cancelled = "cancelled"
    failed = "failed"


class BudgetReservationState(enum.StrEnum):
    """budget_reservations.state (§6.4)."""

    reserved = "reserved"
    settled = "settled"
    released = "released"


class CommandState(enum.StrEnum):
    """command_receipts.state (§6.4)."""

    accepted = "accepted"
    completed = "completed"
    failed = "failed"


class OutboxState(enum.StrEnum):
    """outbox.state (§6.4)."""

    pending = "pending"
    leased = "leased"
    dispatched = "dispatched"
    failed = "failed"


def _uuid() -> Mapped[str]:
    # Python-side UUIDv7 default (T1.3): inserts that do not supply an id get
    # a time-ordered id generated client-side. Explicit ids (seeding, tests,
    # cross-reference) are always honored.
    return mapped_column(UUID(as_uuid=False), nullable=False, primary_key=True, default=new_id)


# ---------------------------------------------------------------------------
# §6.2 Identity and execution configuration
# ---------------------------------------------------------------------------


class ModelProfile(Base):
    __tablename__ = "model_profiles"
    id: Mapped[str] = _uuid()
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    current_version: Mapped[str | None] = mapped_column(
        ForeignKey("model_profile_versions.id"), nullable=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ModelProfileVersion(Base):
    """Immutable profile/version row (§6.2)."""

    __tablename__ = "model_profile_versions"
    __table_args__ = (UniqueConstraint("profile_id", "version", name="uq_profile_version"),)
    id: Mapped[str] = _uuid()
    profile_id: Mapped[str] = mapped_column(ForeignKey("model_profiles.id"), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    model_id: Mapped[str] = mapped_column(Text, nullable=False)
    temperature: Mapped[float] = mapped_column(nullable=False, default=1.0)
    top_p: Mapped[float] = mapped_column(nullable=False, default=1.0)
    # --- Behavioral-diversity spec v2 §7: inference-profile sampling lattice.
    # All nullable: None = "not set" -> model_settings_for omits the field from
    # the outbound request (spec §3.9: never assert a setting you did not
    # request; existing profiles keep a byte-identical wire payload, ADR-0078).
    top_k: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_p: Mapped[float | None] = mapped_column(Float, nullable=True)
    repeat_penalty: Mapped[float | None] = mapped_column(Float, nullable=True)
    presence_penalty: Mapped[float | None] = mapped_column(Float, nullable=True)
    frequency_penalty: Mapped[float | None] = mapped_column(Float, nullable=True)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Jinja template switches (enable_thinking / reasoning_effort /
    # preserve_thinking) — a separate, template-dependent control class the
    # spec treats distinct from the native samplers.
    chat_template_kwargs: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # ADR-0078 fail-closed gate: controls this profile REQUIRES to be
    # behaviorally verified before dispatch. Empty/None = no requirement
    # (existing profiles never block). A name here absent from the runtime's
    # verified set -> BLOCKED_RUNTIME_CAPABILITY, never a silent pass.
    required_verified_controls: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    input_limit: Mapped[int] = mapped_column(BigInteger, nullable=False)
    output_limit: Mapped[int] = mapped_column(BigInteger, nullable=False)
    output_mode: Mapped[OutputMode] = mapped_column(SAEnum(OutputMode, name="output_mode"), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CapabilityReport(Base):
    """Fingerprinted §21.5 live capability acceptance result (T7.1)."""

    __tablename__ = "capability_reports"
    id: Mapped[str] = _uuid()
    profile_version_id: Mapped[str] = mapped_column(ForeignKey("model_profile_versions.id"), nullable=False)
    server_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    runtime_fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    suite_version: Mapped[str] = mapped_column(String(64), nullable=False)
    test_results: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # §21.5: the selected OUTPUT mode (json_schema | tool_call | prompted) —
    # NOT a room protocol mode. VARCHAR after the T7.1 re-type migration
    # (j8e5f7a9c1d3); the T1.1 room_mode typing predates the suite.
    selected_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # §21.5 (SOC-11 11d): the ACTION FAMILY this report was tested against —
    # "research" (ActionBatch / wire v1, the round of record) or "forum"
    # (ForumActionBatch / wire v2). Distinguishes forum capability reports
    # from research ones per profile version so the §21.5 dispatch gate
    # (family-aware) never lets a research report unblock a forum run.
    # Defaults to "research": every pre-11d report is research.
    family: Mapped[str] = mapped_column(String(16), nullable=False, default="research")
    usable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    tested_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CapabilityTestJob(Base):
    """Durable work row for an authorized asynchronous capability run (T7.1).

    §16.2: POST ``/api/model-profiles/{id}/capability-test`` returns 202 +
    this job reference; the worker leases due jobs (FOR UPDATE SKIP LOCKED),
    runs the fingerprinted §21.5 suite against the profile's LIVE endpoint,
    stores the ``capability_reports`` row, and advances the command receipt.
    Same leasing semantics as ``evidence_injection_jobs``."""

    __tablename__ = "capability_test_jobs"
    __table_args__ = (
        # One durable job per operator idempotency key (replay-safe by the
        # command idempotency guard + this unique key).
        UniqueConstraint("idempotency_key", name="uq_capability_test_idempotency"),
        Index("ix_capability_test_state", "state", "created_at"),
        CheckConstraint(
            "state IN ('pending','processing','completed','failed')",
            name="ck_capability_test_state",
        ),
    )
    id: Mapped[str] = _uuid()
    profile_version_id: Mapped[str] = mapped_column(
        ForeignKey("model_profile_versions.id", ondelete="CASCADE"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # §21.5 (SOC-11 11d): the action family this job runs the suite against
    # (research = the round of record, the default; forum = wire v2). The
    # resulting report row carries the same family (see CapabilityReport).
    family: Mapped[str] = mapped_column(String(16), nullable=False, default="research")
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_id: Mapped[str | None] = mapped_column(
        ForeignKey("capability_reports.id", ondelete="SET NULL"), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Agent(Base):
    __tablename__ = "agents"
    id: Mapped[str] = _uuid()
    handle: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    default_role: Mapped[ProtocolRole] = mapped_column(
        SAEnum(ProtocolRole, name="protocol_role"), nullable=False
    )
    current_instruction_version: Mapped[str | None] = mapped_column(
        ForeignKey("agent_instruction_versions.id"), nullable=True
    )
    current_profile_version: Mapped[str | None] = mapped_column(
        ForeignKey("model_profile_versions.id"), nullable=True
    )
    tool_permissions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentInstructionVersion(Base):
    """Immutable instruction/version row with SHA-256 (§6.2)."""

    __tablename__ = "agent_instruction_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version", name="uq_agent_instruction_version"),)
    id: Mapped[str] = _uuid()
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[str] = _uuid()
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    topic: Mapped[str | None] = mapped_column(Text, nullable=True)
    mode: Mapped[RoomMode] = mapped_column(SAEnum(RoomMode, name="room_mode"), nullable=False)
    status: Mapped[RoomStatus] = mapped_column(
        SAEnum(RoomStatus, name="room_status"), nullable=False, default=RoomStatus.idle
    )
    control_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_seq: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    active_run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id"), nullable=True)
    step_permit: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    step_activation: Mapped[str | None] = mapped_column(ForeignKey("activations.id"), nullable=True)
    # SOC 5.2: forum lifecycle references (nullable; research rooms unaffected).
    current_charter_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("forum_charter_versions.id", ondelete="SET NULL"), nullable=True
    )
    current_policy_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("forum_policy_versions.id", ondelete="SET NULL"), nullable=True
    )
    renewal_hold_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_session_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RoomMember(Base):
    __tablename__ = "room_members"
    __table_args__ = (UniqueConstraint("room_id", "agent_id", name="uq_room_member"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    protocol_role: Mapped[ProtocolRole] = mapped_column(
        SAEnum(ProtocolRole, name="protocol_role"), nullable=False
    )
    initial_stance: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: ADR-0081: a muted member is present (counts toward composition / the
    #: ≥3 floor) but is excluded from social wake eligibility — never woken,
    #: never posts, never grabs a role. Opt-in default FALSE (existing rows /
    #: callers byte-identical to pre-ADR-0081).
    muted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    #: ADR-0083 (platform-enforced seats, B′-platform): an OPTIONAL per-member
    #: debate seat label (e.g. "advocate", "evidence-auditor") that the driver
    #: binds to a member at room-create. When present, the session freezes it
    #: into the member's standing participation and the context loader renders
    #: it into the model's ROLE-INSTRUCTIONS line at EVERY activation — the
    #: seat becomes the agent's frozen standing identity, not an overridable
    #: round-1 nudge (the prompt-only lever the C-2/04/A-2/ANE-2 draws showed
    #: is unreliable). NULL for every non-debate room: the render is gated on
    #: presence, so non-debate forums are byte-identical to pre-ADR-0083.
    #: Opt-in (nullable) — existing rows / callers carry NULL (no default).
    seat: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: ADR-0083 extension (EXP REQ 02, 2026-12-23): an OPTIONAL per-seat
    #: standing brief (e.g. the minority-evidence item) bound to ONE member
    #: at room-create. When present (with a seat), the session freezes it
    #: into the member's standing participation and the context loader
    #: renders it into that member's role-instructions line at EVERY
    #: activation — visible ONLY to that seat, never in the shared framing
    #: post. NULL for every non-debate room (byte-identical render).
    seat_brief: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Run(Base):
    """Mutable run row: state/phase projections + IMMUTABLE configuration snapshot (§6.2)."""

    __tablename__ = "runs"
    __table_args__ = (
        # Partial unique: at most one nonterminal run per room (§6.5).
        Index(
            "uq_runs_one_nonterminal_per_room",
            "room_id",
            unique=True,
            postgresql_where=text("state IN ('active', 'awaiting_operator')"),
        ),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    state: Mapped[RunState] = mapped_column(
        SAEnum(RunState, name="run_state"), nullable=False, default=RunState.active
    )
    phase: Mapped[str] = mapped_column(String(64), nullable=False)
    phase_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    round: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Immutable frozen configuration snapshot (jsonb) — never mutated in place.
    config_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # Budget projections (mutable) vs frozen budget (in config_snapshot).
    budget: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    spent: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    reserved: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    # §11.5/§11.6 (T6.3): per-dimension UNCERTAIN charge (missing/interrupted
    # usage, conservatively charged) + pause-aware wall timing. The default
    # wall budget counts ACTIVE execution only; operator pause suspends that
    # timer but does not forgive in-flight requests. ``wall_elapsed_seconds``
    # is the raw elapsed wall time, recorded separately for observability.
    uncertain: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_seconds_total: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    wall_elapsed_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    research_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hard_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stop_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # SOC 5.2: run kind (research_protocol default; forum_session = bounded
    # FORUM run, ADR-0061). Research lifecycle is untouched on research_protocol.
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="research_protocol")
    forum_policy_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RunMember(Base):
    """Frozen per-agent run snapshot (§6.2)."""

    __tablename__ = "run_members"
    __table_args__ = (UniqueConstraint("run_id", "agent_id", name="uq_run_member"),)
    id: Mapped[str] = _uuid()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    frozen_role: Mapped[ProtocolRole] = mapped_column(
        SAEnum(ProtocolRole, name="protocol_role"), nullable=False
    )
    instruction_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("agent_instruction_versions.id"), nullable=True
    )
    profile_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_profile_versions.id"), nullable=True
    )
    tool_permissions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    stance: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # SOC 5.2: forum participation snapshot (granular permission flags) when
    # run.kind=forum_session; research roles unchanged (null).
    forum_participation: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PhaseAssignment(Base):
    """§14.3/§14.5 phase entry assignment (T3.7): one row per (run, agent,
    phase, generation). Review assignments bind claim versions so stale
    reviews cannot satisfy new-version obligations (§14.6) — ``ref_scope``
    carries the bound claim/version when the phase requires one."""

    __tablename__ = "phase_assignments"
    __table_args__ = (
        UniqueConstraint("run_id", "agent_id", "phase", "phase_generation", name="uq_phase_assignment"),
        Index("ix_phase_assignment_run", "run_id", "phase_generation"),
    )
    id: Mapped[str] = _uuid()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    phase: Mapped[str] = mapped_column(String(64), nullable=False)
    phase_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[ProtocolRole] = mapped_column(SAEnum(ProtocolRole, name="protocol_role"), nullable=False)
    ref_scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    cap: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    activations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RunClosure(Base):
    """§18.1/§14.3 terminal closure snapshot (T3.7): the structured
    synthesis / deterministic gap report persisted when a run reaches a
    terminal phase (DONE or AWAITING_OPERATOR). Method notes are generated
    from authoritative state, never free prose."""

    __tablename__ = "run_closures"
    __table_args__ = (UniqueConstraint("run_id", name="uq_run_closure_one"),)
    id: Mapped[str] = _uuid()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    phase: Mapped[str] = mapped_column(String(64), nullable=False)
    stop_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    report: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    partial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SystemState(Base):
    """Singleton global state row (§6.2)."""

    __tablename__ = "system_state"
    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), nullable=False, primary_key=True, default="00000000-0000-7000-8000-000000000000"
    )
    scheduling_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    kill_generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    thermal_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    config_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ---------------------------------------------------------------------------
# §6.3 Discussion and evidence
# ---------------------------------------------------------------------------


class Thread(Base):
    __tablename__ = "threads"
    __table_args__ = (
        # SOC 5.3: FTS GIN for visible forum thread search (§5.3).
        Index("ix_threads_tsv", "tsv", postgresql_using="gin"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    creator: Mapped[str] = mapped_column(String(64), nullable=False, default="protocol-coordinator")
    # SOC 5.2: forum thread persistence + moderation/visibility controls.
    persistent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_visible_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tsv: Mapped[str] = mapped_column(TSVECTOR, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (
        Index("ix_posts_room", "room_id", "created_at"),
        # SOC 5.3: FTS GIN for visible forum post search (§5.3).
        Index("ix_posts_tsv", "tsv", postgresql_using="gin"),
    )
    id: Mapped[str] = _uuid()
    thread_id: Mapped[str | None] = mapped_column(
        ForeignKey("threads.id", ondelete="SET NULL"), nullable=True
    )
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[PostKind] = mapped_column(SAEnum(PostKind, name="post_kind"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    reply_target: Mapped[str | None] = mapped_column(ForeignKey("posts.id"), nullable=True)
    activation_id: Mapped[str | None] = mapped_column(ForeignKey("activations.id"), nullable=True)
    visibility: Mapped[Visibility] = mapped_column(
        SAEnum(Visibility, name="visibility"), nullable=False, default=Visibility.room
    )
    originating_effect: Mapped[str | None] = mapped_column(String(256), nullable=True)
    # SOC 5.2: forum post intent/tags/moderation + causal + origin session ref.
    intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    moderation_state: Mapped[str] = mapped_column(String(16), nullable=False, default="visible")
    # SDX §10.2: duty-post role context (organic | dissent). Dissent written
    # in the dissenter role is tagged and excluded from organic-dissent
    # metrics (ADR-SDX-001; T-SDX-06).
    role_context: Mapped[str] = mapped_column(String(16), nullable=False, default="organic")
    causal_root_id: Mapped[str | None] = mapped_column(ForeignKey("posts.id"), nullable=True)
    causal_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    origin_session_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    tsv: Mapped[str] = mapped_column(TSVECTOR, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PostCitation(Base):
    __tablename__ = "post_citations"
    id: Mapped[str] = _uuid()
    post_id: Mapped[str] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    passage_id: Mapped[str] = mapped_column(ForeignKey("passages.id"), nullable=False)
    quote: Mapped[str] = mapped_column(Text, nullable=False)
    verification_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verification_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_offsets: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Claim(Base):
    """Mutable claim projection: current version + withdrawal state (§6.3)."""

    __tablename__ = "claims"
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    current_version: Mapped[str] = mapped_column(String(64), nullable=False)
    withdrawn: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ClaimVersion(Base):
    """Immutable claim content per version (§6.3)."""

    __tablename__ = "claim_versions"
    __table_args__ = (UniqueConstraint("claim_id", "version", name="uq_claim_version"),)
    id: Mapped[str] = _uuid()
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[Confidence] = mapped_column(SAEnum(Confidence, name="confidence"), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    computed_status: Mapped[ClaimStatus] = mapped_column(
        SAEnum(ClaimStatus, name="claim_status"), nullable=False, default=ClaimStatus.proposed
    )
    visibility: Mapped[Visibility] = mapped_column(
        SAEnum(Visibility, name="visibility"), nullable=False, default=Visibility.room
    )
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EvidenceLink(Base):
    __tablename__ = "evidence_links"
    __table_args__ = (
        # Composite FK to claim/version natural key (§6.5: "composite foreign
        # key to claim/version") — targets uq_claim_version(claim_id, version).
        ForeignKeyConstraint(
            ["claim_id", "claim_version"],
            ["claim_versions.claim_id", "claim_versions.version"],
            name="fk_evidence_link_claim_version",
            ondelete="CASCADE",
        ),
    )
    id: Mapped[str] = _uuid()
    claim_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    claim_version: Mapped[str] = mapped_column(String(64), nullable=False)
    passage_id: Mapped[str] = mapped_column(ForeignKey("passages.id"), nullable=False)
    relation: Mapped[EvidenceRelation] = mapped_column(
        SAEnum(EvidenceRelation, name="evidence_relation"), nullable=False
    )
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    added_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Objection(Base):
    __tablename__ = "objections"
    id: Mapped[str] = _uuid()
    target_claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=False)
    target_claim_version_id: Mapped[str] = mapped_column(
        ForeignKey("claim_versions.id", ondelete="CASCADE"), nullable=False
    )
    author: Mapped[str] = mapped_column(String(64), nullable=False)
    typed_issue: Mapped[str] = mapped_column(String(64), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    # T8.2 live-run defect fix: the action schema (ChallengeClaim.requested_resolution)
    # permits up to 1000 chars, but the column was String(64) — a legitimate
    # 100-char model resolution text then failed the INSERT with
    # "value too long for character varying(64)", killing the activation
    # (run 2 gens 4-5 "workflow dead"). Widen to 1000 to match the schema the
    # model is actually validated against.
    requested_resolution: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    disposition: Mapped[ObjectionDisposition] = mapped_column(
        SAEnum(ObjectionDisposition, name="objection_disposition"),
        nullable=False,
        default=ObjectionDisposition.open,
    )
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Assessment(Base):
    """Explicit version identity for claim assessments (§6.5)."""

    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('claim', 'evidence', 'synthesis', 'objection')",
            name="ck_assessment_target_type",
        ),
    )
    id: Mapped[str] = _uuid()
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewer: Mapped[str] = mapped_column(String(64), nullable=False)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_by: Mapped[str | None] = mapped_column(ForeignKey("assessments.id"), nullable=True)
    # ADR-0093 / GAL appraisal extension (additive; NULL = legacy verdict).
    # `profile` holds the rubric-versioned dimension profile; the finer
    # GAL claim-confidence ladder lives there, not on ClaimVersion.
    rubric_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    scope_claim_ids: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    critical_flags: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    blind: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    adjudication: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[str] = _uuid()
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    domain: Mapped[str] = mapped_column(String(256), nullable=False)
    display_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    display_meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SourceVersion(Base):
    __tablename__ = "source_versions"
    __table_args__ = (
        # Unique by source + normalized hash + normalization version (§6.5).
        UniqueConstraint("source_id", "normalized_hash", "normalization_version", name="uq_source_version"),
    )
    id: Mapped[str] = _uuid()
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    fetched_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    fetch_status: Mapped[str] = mapped_column(String(32), nullable=False)
    fetch_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    normalized_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    normalization_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    original_length: Mapped[int] = mapped_column(BigInteger, nullable=False)
    normalized_length: Mapped[int] = mapped_column(BigInteger, nullable=False)
    raw_body_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fetching_activation_id: Mapped[str | None] = mapped_column(ForeignKey("activations.id"), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Passage(Base):
    __tablename__ = "passages"
    __table_args__ = (
        UniqueConstraint("source_version_id", "ordinal", name="uq_passage_ordinal"),
        # GIN full-text index over passage vectors (§6.5).
        Index("ix_passages_tsv", "tsv", postgresql_using="gin"),
    )
    id: Mapped[str] = _uuid()
    source_version_id: Mapped[str] = mapped_column(
        ForeignKey("source_versions.id", ondelete="CASCADE"), nullable=False
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int] = mapped_column(BigInteger, nullable=False)
    char_end: Mapped[int] = mapped_column(BigInteger, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    tsv: Mapped[str] = mapped_column(TSVECTOR, nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SourceAccessGrant(Base):
    __tablename__ = "source_access_grants"
    __table_args__ = (Index("ix_grants_lookup", "source_version_id", "room_id", "run_id", "owner_agent_id"),)
    id: Mapped[str] = _uuid()
    source_version_id: Mapped[str] = mapped_column(
        ForeignKey("source_versions.id", ondelete="CASCADE"), nullable=False
    )
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="room")  # room | run | shared
    owner_agent_id: Mapped[str | None] = mapped_column(ForeignKey("agents.id"), nullable=True)
    visibility: Mapped[Visibility] = mapped_column(
        SAEnum(Visibility, name="visibility"), nullable=False, default=Visibility.room
    )
    granted_by: Mapped[str] = mapped_column(String(64), nullable=False)
    originating_effect: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentNote(Base):
    """Private by default (§6.3)."""

    __tablename__ = "agent_notes"
    id: Mapped[str] = _uuid()
    owner_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    room_id: Mapped[str | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    activation_id: Mapped[str | None] = mapped_column(ForeignKey("activations.id"), nullable=True)
    # SOC 5.2: explicit note scope (global_legacy default = backfill) + scope ref
    # + provenance.
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False, default="global_legacy")
    scope_ref_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SynthesisArtifact(Base):
    __tablename__ = "synthesis_artifacts"
    id: Mapped[str] = _uuid()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    rendered_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    validation_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    state: Mapped[str] = mapped_column(String(16), nullable=False)  # complete | partial
    referenced_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ---------------------------------------------------------------------------
# §6.4 Runtime, diagnostics, and dispatch
# ---------------------------------------------------------------------------


class WakeItem(Base):
    __tablename__ = "wake_items"
    __table_args__ = (
        # Index by state, priority desc, creation time (§6.5).
        Index("ix_wakes_eligible", "state", "priority", "created_at"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    ref_event_id: Mapped[str | None] = mapped_column(ForeignKey("events.id"), nullable=True)
    ref_assignment: Mapped[str | None] = mapped_column(String(128), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    state: Mapped[WakeState] = mapped_column(
        SAEnum(WakeState, name="wake_state"), nullable=False, default=WakeState.pending
    )
    owning_activation_id: Mapped[str | None] = mapped_column(ForeignKey("activations.id"), nullable=True)
    # SOC 5.2: social attention linkage + causal + eligibility/expiry + session
    # binding (nullable until scheduled).
    social_attention_id: Mapped[str | None] = mapped_column(
        ForeignKey("social_attention.id", ondelete="SET NULL"), nullable=True
    )
    causal_root_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    causal_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eligible_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    session_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Activation(Base):
    __tablename__ = "activations"
    __table_args__ = (
        # Partial unique: one queued/running activation per room/agent (§6.5).
        Index(
            "uq_activations_one_active_per_room_agent",
            "room_id",
            "agent_id",
            unique=True,
            postgresql_where=text("state IN ('queued', 'running')"),
        ),
    )
    id: Mapped[str] = _uuid()
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    phase_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    frozen_config_refs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    wake_ids: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=list)
    workflow_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    workflow_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    state: Mapped[ActivationState] = mapped_column(
        SAEnum(ActivationState, name="activation_state"), nullable=False, default=ActivationState.queued
    )
    decision_counter: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ContextBundle(Base):
    __tablename__ = "context_bundles"
    __table_args__ = (
        # Unique context identity for activation/decision/repair (§6.5).
        UniqueConstraint("activation_id", "decision_number", "repair_number", name="uq_context_identity"),
    )
    id: Mapped[str] = _uuid()
    activation_id: Mapped[str] = mapped_column(
        ForeignKey("activations.id", ondelete="CASCADE"), nullable=False
    )
    decision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    repair_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    messages: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    request_settings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # no secrets
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    renderer_version: Mapped[str] = mapped_column(String(32), nullable=False)
    token_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    token_estimate: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ModelCall(Base):
    __tablename__ = "model_calls"
    __table_args__ = (
        # Unique physical attempt within a logical decision/repair (§6.5).
        UniqueConstraint("logical_key", "attempt", name="uq_model_call_attempt"),
        UniqueConstraint("request_id", name="uq_model_call_request"),
    )
    id: Mapped[str] = _uuid()
    logical_key: Mapped[str] = mapped_column(String(256), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_profile_versions.id"), nullable=True
    )
    context_bundle_id: Mapped[str | None] = mapped_column(ForeignKey("context_bundles.id"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[ModelOutcome] = mapped_column(
        SAEnum(ModelOutcome, name="model_outcome"), nullable=False, default=ModelOutcome.ok
    )
    usage: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    uncertainty: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    raw_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    finish_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # ADR-0078 / spec §3.9 + CFG-001: the EFFECTIVE (outbound) settings actually
    # sent to the wire for this attempt. The REQUESTED settings are already
    # persisted on context_bundles.request_settings; effective = requested
    # after mode-envelope + any adjustment. Recording them per attempt makes
    # "recorded effective == outbound request" auditable and a drift detector.
    effective_settings: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # GPU snapshot fields (§6.2/§19.2): from the start, T1.1.
    gpu_started: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    gpu_ended: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ModelResponse(Base):
    """Persisted parsed decision (spec §9.3, T3.5).

    A completed parsed decision stored here is REUSED after recovery replay,
    even if its DBOS step checkpoint was not yet written — the commit step
    reads the durable batch instead of re-dispatching the model. One row per
    (activation, decision, repair); ``logical_key`` ties it to the
    ``model_calls`` attempts that produced it.
    """

    __tablename__ = "model_responses"
    __table_args__ = (
        UniqueConstraint(
            "activation_id", "decision_number", "repair_number", name="uq_model_response_identity"
        ),
        UniqueConstraint("logical_key", name="uq_model_response_logical"),
        Index("ix_model_responses_activation", "activation_id"),
    )
    id: Mapped[str] = _uuid()
    activation_id: Mapped[str] = mapped_column(
        ForeignKey("activations.id", ondelete="CASCADE"), nullable=False
    )
    decision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    repair_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logical_key: Mapped[str] = mapped_column(String(256), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    batch_json: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    #: P9.6/ADR-0041: the endpoint the request was physically dispatched to
    #: (audit provenance). NULL on pre-P9.6 rows (= boot-time endpoint).
    endpoint: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ToolCall(Base):
    __tablename__ = "tool_calls"
    __table_args__ = (UniqueConstraint("logical_key", "attempt", name="uq_tool_call_attempt"),)
    id: Mapped[str] = _uuid()
    logical_key: Mapped[str] = mapped_column(String(256), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    activation_id: Mapped[str | None] = mapped_column(ForeignKey("activations.id"), nullable=True)
    decision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    args: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    authorization: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    denial_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    refs: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    outcome: Mapped[ToolOutcome] = mapped_column(
        SAEnum(ToolOutcome, name="tool_outcome"), nullable=False, default=ToolOutcome.ok
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ActionOutcome(Base):
    __tablename__ = "action_outcomes"
    __table_args__ = (
        # Unique action outcome for activation/decision/action (§6.5).
        UniqueConstraint("activation_id", "decision_number", "action_key", name="uq_action_outcome"),
    )
    id: Mapped[str] = _uuid()
    activation_id: Mapped[str] = mapped_column(
        ForeignKey("activations.id", ondelete="CASCADE"), nullable=False
    )
    decision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    action_key: Mapped[str] = mapped_column(String(256), nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)  # accepted | rejected
    machine_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    primary_event_id: Mapped[str | None] = mapped_column(ForeignKey("events.id"), nullable=True)
    result_ref: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BudgetReservation(Base):
    __tablename__ = "budget_reservations"
    __table_args__ = (
        # §11.5: reservations are unique per logical operation and cannot be
        # released twice (T5.5).
        UniqueConstraint("logical_operation", name="uq_budget_reservation_logical_operation"),
    )
    id: Mapped[str] = _uuid()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    logical_operation: Mapped[str] = mapped_column(String(256), nullable=False)
    quantities: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    state: Mapped[BudgetReservationState] = mapped_column(
        SAEnum(BudgetReservationState, name="budget_reservation_state"),
        nullable=False,
        default=BudgetReservationState.reserved,
    )
    actual: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EvidenceInjectionJob(Base):
    """Asynchronous evidence-injection job (§15.6, T5.6).

    The operator command's effect transaction creates the durable job row
    (state ``pending``) and returns 202 with the job reference; the worker
    claims and processes it (fetch -> evidence version + room grant), so the
    fetch never blocks the operator's HTTP response and a crash between
    acceptance and processing is recoverable (claim/ack, like the §11.4
    outbox). A duplicate of an identical accepted command replays the
    original job reference (command idempotency) instead of creating a
    second job.
    """

    __tablename__ = "evidence_injection_jobs"
    __table_args__ = (
        # One durable job per operator idempotency key (§15.6: the durable
        # command/job reference; replay-safe by the command idempotency guard).
        UniqueConstraint("idempotency_key", name="uq_evidence_injection_idempotency"),
        Index("ix_evidence_injection_state", "state", "created_at"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    grant_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    passage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    event_id: Mapped[str | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CommandReceipt(Base):
    __tablename__ = "command_receipts"
    __table_args__ = (
        # Unique command key within authenticated scope (§6.5).
        UniqueConstraint("authenticated_scope", "idempotency_key", name="uq_command_scope_key"),
    )
    id: Mapped[str] = _uuid()
    authenticated_scope: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    command_kind: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[CommandState] = mapped_column(
        SAEnum(CommandState, name="command_state"), nullable=False, default=CommandState.accepted
    )
    original_response: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    job_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EffectReceipt(Base):
    """Immutable: unique stable effect key + input hash + original result (§7.2/§7.1)."""

    __tablename__ = "effect_receipts"
    id: Mapped[str] = _uuid()
    effect_key: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    primary_event_id: Mapped[str | None] = mapped_column(ForeignKey("events.id"), nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Outbox(Base):
    __tablename__ = "outbox"
    __table_args__ = (
        UniqueConstraint("deduplication_key", name="uq_outbox_dedup"),
        # Eligibility index by state/next-attempt/lease expiry (§6.5).
        Index("ix_outbox_eligible", "state", "next_attempt_at", "lease_expires_at"),
    )
    id: Mapped[str] = _uuid()
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    deduplication_key: Mapped[str] = mapped_column(String(256), nullable=False)
    state: Mapped[OutboxState] = mapped_column(
        SAEnum(OutboxState, name="outbox_state"), nullable=False, default=OutboxState.pending
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_owner: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Event(Base):
    """Append-only event envelope (§7.4)."""

    __tablename__ = "events"
    __table_args__ = (
        # Unique (room_id, room_seq) (§6.5).
        UniqueConstraint("room_id", "room_seq", name="uq_event_room_seq"),
        # Event history by room/sequence and activation (§6.5).
        Index("ix_events_room_seq", "room_id", "room_seq"),
        Index("ix_events_activation", "activation_id"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    room_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    activation_id: Mapped[str | None] = mapped_column(
        ForeignKey("activations.id", ondelete="SET NULL"), nullable=True
    )
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    causation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GlobalAuditEvent(Base):
    """Append-only global configuration/session/control effects (§6.4)."""

    __tablename__ = "global_audit_events"
    id: Mapped[str] = _uuid()
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class GpuSample(Base):
    """§19.2 GPU telemetry (natural key is the sample timestamp; §6.1 exception)."""

    __tablename__ = "gpu_samples"
    __table_args__ = (
        UniqueConstraint("timestamp", "device_key", name="uq_gpu_sample"),
        Index("ix_gpu_samples_ts", "timestamp", "device_key"),
    )
    id: Mapped[str] = _uuid()
    timestamp: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    device_key: Mapped[str] = mapped_column(String(64), nullable=False)
    temperature: Mapped[float | None] = mapped_column(nullable=True)
    utilization: Mapped[float | None] = mapped_column(nullable=True)
    used_memory: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    total_memory: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    power: Mapped[float | None] = mapped_column(nullable=True)
    power_limit: Mapped[float | None] = mapped_column(nullable=True)
    sm_clock: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    throttle_reasons: Mapped[str | None] = mapped_column(String(256), nullable=True)
    available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


# ---------------------------------------------------------------------------
# P9.7 / ADR-0042: external consequential actions
# ---------------------------------------------------------------------------


class ConsequentialCatalogAction(Base):
    """P9.7 / ADR-0042: operator-registered external action catalog (SEC-8).

    Each row is a named external action the agent may *name* by `handle` and
    fill `args` for — but never supply the endpoint, method, or path for. The
    `base_url` host is trust-domain-validated (loopback / trusted_local_hosts)
    at registration and re-checked at dispatch; a public host is a
    validation_error and never persists.
    """

    __tablename__ = "consequential_actions"
    __table_args__ = (
        UniqueConstraint("handle", name="uq_consequential_action_handle"),
        CheckConstraint("method IN ('GET', 'POST')", name="ck_consequential_action_method"),
    )
    id: Mapped[str] = _uuid()
    handle: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    arg_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ConsequentialApprovalState(enum.StrEnum):
    """P9.7 / ADR-0042: consequential_approvals.state.

    `pending` is the only spendable state; `pending -> consumed` is the sole
    consumption transition and is applied atomically at the §7.1 mutation seam
    (one approval can never be spent twice, SEC-7).
    """

    pending = "pending"
    consumed = "consumed"
    expired = "expired"
    revoked = "revoked"


class ConsequentialApproval(Base):
    """P9.7 / ADR-0042: exact-call approval ledger (SEC-7 — the core).

    One row = operator consent to ONE exact invocation: a catalog `handle` +
    canonical `args_fingerprint`, scoped to a `run_id` + `agent_id`. Unique
    (handle, fingerprint, run, agent) caps one pending approval per exact call
    per scope. Single-use by construction: consumption is the only
    pending -> consumed transition and it commits atomically with the outbox
    enqueue (§4 at-most-once, §7.1).
    """

    __tablename__ = "consequential_approvals"
    __table_args__ = (
        UniqueConstraint(
            "action_handle",
            "args_fingerprint",
            "run_id",
            "agent_id",
            name="uq_consequential_approval_exact",
        ),
        CheckConstraint(
            "state IN ('pending', 'consumed', 'expired', 'revoked')",
            name="ck_consequential_approval_state",
        ),
        Index(
            "ix_consequential_approval_scope",
            "action_handle",
            "args_fingerprint",
            "run_id",
            "agent_id",
            "state",
        ),
    )
    id: Mapped[str] = _uuid()
    action_handle: Mapped[str] = mapped_column(
        ForeignKey("consequential_actions.handle", ondelete="CASCADE"), nullable=False
    )
    args_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False)
    room_id: Mapped[str | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    state: Mapped[ConsequentialApprovalState] = mapped_column(
        SAEnum(ConsequentialApprovalState, name="consequential_approval_state"),
        nullable=False,
        default=ConsequentialApprovalState.pending,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_effect_key: Mapped[str | None] = mapped_column(String(256), nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issued_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ConsequentialInvocation(Base):
    """P9.7 / ADR-0042: audit log of consequential action attempts (SEC-10).

    Every attempt — executed OR denied — writes one row: the decision (or the
    typed denial code) and, when dispatched, the external HTTP status. This is
    the durable audit trail that external effects actually occurred (or did
    not).
    """

    __tablename__ = "consequential_invocations"
    __table_args__ = (
        Index("ix_consequential_invocation_run", "run_id", "created_at"),
        Index("ix_consequential_invocation_handle", "action_handle"),
    )
    id: Mapped[str] = _uuid()
    action_handle: Mapped[str] = mapped_column(String(64), nullable=False)
    args_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    args: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    room_id: Mapped[str | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False)
    approval_id: Mapped[str | None] = mapped_column(
        ForeignKey("consequential_approvals.id", ondelete="SET NULL"), nullable=True
    )
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    denial_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    external_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ---------------------------------------------------------------------------
# SOC 1.0 / ADR-0061: Social Research Commons (SOC-2) — 24 new tables (§5.3)
#
# The ORM is the single source of truth for a fresh schema (T1.1 create_all);
# migration ``soc1`` materializes these on a database already at the pre-SOC
# head via idempotent guarded DDL (p97cons pattern). State columns are
# String + CheckConstraint (matches runs.phase / synthesis_artifacts.state).
# ---------------------------------------------------------------------------


class ForumCharterVersion(Base):
    """SOC 5.3: immutable bounded charter/scope version per room."""

    __tablename__ = "forum_charter_versions"
    __table_args__ = (UniqueConstraint("room_id", "version", name="uq_forum_charter_version"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    charter: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ForumPolicyVersion(Base):
    """SOC 5.3: immutable validated social policy JSON per room (§4.1)."""

    __tablename__ = "forum_policy_versions"
    __table_args__ = (UniqueConstraint("room_id", "version", name="uq_forum_policy_version"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    policy: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentInterestVersion(Base):
    """SOC 5.3: immutable operator-authored interest profile version (max 32
    tags/topics)."""

    __tablename__ = "agent_interest_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version", name="uq_agent_interest_version"),)
    id: Mapped[str] = _uuid()
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    topics: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    exploration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Subscription(Base):
    """SOC 5.3: agent subscription to a room/thread/agent feed."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("agent_id", "source_room_id", "target_type", "target_id", name="uq_subscription"),
        Index("ix_subscriptions_target", "target_type", "target_id"),
        CheckConstraint("target_type IN ('room', 'thread', 'agent')", name="ck_subscription_target_type"),
    )
    id: Mapped[str] = _uuid()
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    source_room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SocialNotification(Base):
    """SOC 5.3: per-recipient notification (NOT an activation; SOC 7.1)."""

    __tablename__ = "social_notifications"
    __table_args__ = (
        UniqueConstraint(
            "recipient_id", "source_event_id", "kind", "target_id", name="uq_social_notification"
        ),
        Index("ix_social_notifications_recipient_state", "recipient_id", "state", "created_at"),
        CheckConstraint(
            "state IN ('unread', 'seen', 'suppressed', 'expired')",
            name="ck_social_notification_state",
        ),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    source_event_id: Mapped[str | None] = mapped_column(
        ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    source_room_seq: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    group_key: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="unread")
    cause: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SocialAttention(Base):
    """SOC 5.3: bounded pending attention groups per (room, agent, group key)."""

    __tablename__ = "social_attention"
    __table_args__ = (
        UniqueConstraint("room_id", "agent_id", "group_key", name="uq_social_attention"),
        Index("ix_social_attention_eligible", "room_id", "state", "reason_priority"),
        CheckConstraint(
            "state IN ('pending', 'claimed', 'deferred', 'done')",
            name="ck_social_attention_state",
        ),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    group_key: Mapped[str] = mapped_column(String(128), nullable=False)
    latest_event_seq: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    not_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason_priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    owning_activation_id: Mapped[str | None] = mapped_column(
        ForeignKey("activations.id", ondelete="SET NULL"), nullable=True
    )
    last_seen_context: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentReadCursor(Base):
    """SOC 5.3: monotonic last-inspected room seq per (room, agent[, thread])."""

    __tablename__ = "agent_read_cursors"
    __table_args__ = (UniqueConstraint("room_id", "agent_id", "thread_id", name="uq_agent_read_cursor"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    thread_id: Mapped[str | None] = mapped_column(ForeignKey("threads.id", ondelete="CASCADE"), nullable=True)
    last_inspected_seq: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SocialCheckpoint(Base):
    """SOC 5.3: policy-controlled due ticks per (room, agent, type)."""

    __tablename__ = "social_checkpoints"
    __table_args__ = (
        UniqueConstraint("room_id", "agent_id", "checkpoint_type", name="uq_social_checkpoint"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    checkpoint_type: Mapped[str] = mapped_column(String(32), nullable=False)
    next_due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_claimed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    jitter_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PostReaction(Base):
    """SOC 5.3: current reaction projection per (room, post, agent, reaction).
    Immutable event history lives in room events, not here."""

    __tablename__ = "post_reactions"
    __table_args__ = (
        UniqueConstraint("room_id", "post_id", "agent_id", "reaction", name="uq_post_reaction"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    post_id: Mapped[str] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    reaction: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_effect: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Proposal(Base):
    """SOC 5.3: mutable proposal aggregate (SOC 10.1 lifecycle)."""

    __tablename__ = "proposals"
    __table_args__ = (
        Index("ix_proposals_room_state", "room_id", "lifecycle_state"),
        CheckConstraint(
            "lifecycle_state IN ('draft', 'discussion', 'ballot_open', 'recommended', "
            "'rejected', 'expired', 'withdrawn')",
            name="ck_proposal_state",
        ),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    origin_thread_id: Mapped[str | None] = mapped_column(
        ForeignKey("threads.id", ondelete="SET NULL"), nullable=True
    )
    author_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    lifecycle_state: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    active_ballot_id: Mapped[str | None] = mapped_column(
        ForeignKey("ballots.id", ondelete="SET NULL"), nullable=True
    )
    last_completed_ballot_id: Mapped[str | None] = mapped_column(
        ForeignKey("ballots.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProposalVersion(Base):
    """SOC 5.3: immutable structured bounded proposal content version."""

    __tablename__ = "proposal_versions"
    __table_args__ = (UniqueConstraint("proposal_id", "version", name="uq_proposal_version"),)
    id: Mapped[str] = _uuid()
    proposal_id: Mapped[str] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    origin_context: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Ballot(Base):
    """SOC 5.3: ballot on a proposal version (SOC 10.2/10.3)."""

    __tablename__ = "ballots"
    __table_args__ = (
        # SOC 5.3 partial unique: at most one OPEN ballot per proposal.
        Index(
            "uq_ballots_one_open_per_proposal",
            "proposal_id",
            unique=True,
            postgresql_where=text("state = 'open'"),
        ),
        Index("ix_ballots_state_deadline", "state", "closes_at"),
        CheckConstraint("state IN ('open', 'closed', 'cancelled')", name="ck_ballot_state"),
        CheckConstraint(
            "outcome IN ('recommended', 'rejected', 'expired')",
            name="ck_ballot_outcome",
        ),
    )
    id: Mapped[str] = _uuid()
    proposal_id: Mapped[str] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False)
    proposal_version: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    closure_counts: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BallotElectorate(Base):
    """SOC 5.3: frozen electorate snapshot per (ballot, agent)."""

    __tablename__ = "ballot_electorate"
    __table_args__ = (UniqueConstraint("ballot_id", "agent_id", name="uq_ballot_electorate"),)
    id: Mapped[str] = _uuid()
    ballot_id: Mapped[str] = mapped_column(ForeignKey("ballots.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    profile_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_profile_versions.id", ondelete="SET NULL"), nullable=True
    )
    instruction_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("agent_instruction_versions.id", ondelete="SET NULL"), nullable=True
    )
    eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    voting_role: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BallotVote(Base):
    """SOC 5.3: current vote projection per (ballot, agent)."""

    __tablename__ = "ballot_votes"
    __table_args__ = (
        UniqueConstraint("ballot_id", "agent_id", name="uq_ballot_vote"),
        CheckConstraint("choice IN ('approve', 'reject', 'abstain')", name="ck_ballot_vote_choice"),
    )
    id: Mapped[str] = _uuid()
    ballot_id: Mapped[str] = mapped_column(ForeignKey("ballots.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    choice: Mapped[str] = mapped_column(String(16), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_effect: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BallotVoteHistory(Base):
    """SOC 5.3: immutable vote/withdrawal history per (ballot, agent, revision)."""

    __tablename__ = "ballot_vote_history"
    __table_args__ = (
        UniqueConstraint("ballot_id", "agent_id", "revision", name="uq_ballot_vote_history"),
        CheckConstraint(
            "choice IN ('approve', 'reject', 'abstain', 'withdrawn')",
            name="ck_ballot_vote_history_choice",
        ),
    )
    id: Mapped[str] = _uuid()
    ballot_id: Mapped[str] = mapped_column(ForeignKey("ballots.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    choice: Mapped[str] = mapped_column(String(16), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_effect: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ResearchAuthorization(Base):
    """SOC 5.3: exact immutable launch payload authorized from a proposal
    result (SOC 11.1)."""

    __tablename__ = "research_authorizations"
    __table_args__ = (
        CheckConstraint(
            "state IN ('pending', 'consumed', 'revoked', 'expired')",
            name="ck_research_authorization_state",
        ),
        Index("ix_research_authorizations_expiry_state", "state", "expires_at"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False)
    proposal_version: Mapped[int] = mapped_column(Integer, nullable=False)
    ballot_id: Mapped[str | None] = mapped_column(
        ForeignKey("ballots.id", ondelete="SET NULL"), nullable=True
    )
    launch_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    operator_actor: Mapped[str] = mapped_column(String(128), nullable=False)
    consumed_launch_id: Mapped[str | None] = mapped_column(
        ForeignKey("research_launches.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ResearchLaunch(Base):
    """SOC 5.3: launch of a child research run from an authorization (SOC 11.2)."""

    __tablename__ = "research_launches"
    __table_args__ = (
        # SOC 5.3 partial unique: at most one NONTERMINAL launch per
        # authorization.
        Index(
            "uq_research_launches_one_nonterminal_per_authorization",
            "authorization_id",
            unique=True,
            postgresql_where=text("status IN ('requested', 'launched')"),
        ),
        CheckConstraint(
            "status IN ('requested', 'launched', 'failed', 'cancelled')",
            name="ck_research_launch_status",
        ),
    )
    id: Mapped[str] = _uuid()
    authorization_id: Mapped[str] = mapped_column(
        ForeignKey("research_authorizations.id", ondelete="CASCADE"), nullable=False
    )
    origin_room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    origin_thread_id: Mapped[str | None] = mapped_column(
        ForeignKey("threads.id", ondelete="SET NULL"), nullable=True
    )
    origin_proposal_id: Mapped[str | None] = mapped_column(
        ForeignKey("proposals.id", ondelete="SET NULL"), nullable=True
    )
    child_room_id: Mapped[str | None] = mapped_column(
        ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True
    )
    child_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    # SOC 11.2: preallocated stable child IDs — persisted at authorization
    # consumption, before the retry-sensitive child-creation work, so a
    # replay creates the SAME child room/run IDs (no orphaned room on retry).
    # The soc8a migration added these as UUID columns, so they must be mapped
    # as UUID (not VARCHAR) or asyncpg rejects the INSERT.
    child_room_id_preallocated: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    child_run_id_preallocated: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="requested")
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    errors: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ResearchChallenge(Base):
    """SOC 11.1: two-step approval challenge for a research launch draft.

    The server resolves the EXACT launch payload from a submitted proposal at
    challenge time (resolved agent IDs/versions, child mode, roles, ceilings,
    grants, brief, origin snapshot seq, publication policy, expiry) and stores
    it with its immutable SHA-256. Confirmation re-resolves everything against
    live rows; only when the re-resolution is byte-identical (same SHA) is the
    authorization created from this draft. Single-use: confirming/revoking
    transitions the row out of ``pending`` (the partial unique index keeps one
    pending challenge per (proposal, version) — a revision supersedes it).
    """

    __tablename__ = "research_challenges"
    __table_args__ = (
        CheckConstraint(
            "state IN ('pending', 'confirmed', 'expired', 'revoked')",
            name="ck_research_challenge_state",
        ),
        Index(
            "uq_research_challenges_one_pending_per_proposal_version",
            "proposal_id",
            "proposal_version",
            unique=True,
            postgresql_where=text("state = 'pending'"),
        ),
        Index("ix_research_challenges_room_state", "room_id", "state"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False)
    proposal_version: Mapped[int] = mapped_column(Integer, nullable=False)
    draft_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    operator_actor: Mapped[str] = mapped_column(String(128), nullable=False)
    authorization_id: Mapped[str | None] = mapped_column(
        ForeignKey("research_authorizations.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ResearchLaunchExposure(Base):
    """SOC 5.3: immutable known forum exposure per (launch, agent) (SOC 11.3)."""

    __tablename__ = "research_launch_exposures"
    __table_args__ = (UniqueConstraint("launch_id", "agent_id", name="uq_research_launch_exposure"),)
    id: Mapped[str] = _uuid()
    launch_id: Mapped[str] = mapped_column(
        ForeignKey("research_launches.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    known_exposures: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    unknown: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    brief_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ResearchPublication(Base):
    """SOC 5.3: publication of a child artifact back into the forum (SOC 12)."""

    __tablename__ = "research_publications"
    __table_args__ = (
        UniqueConstraint("launch_id", "artifact_id", name="uq_research_publication"),
        CheckConstraint(
            "state IN ('pending', 'published', 'blocked')",
            name="ck_research_publication_state",
        ),
    )
    id: Mapped[str] = _uuid()
    launch_id: Mapped[str] = mapped_column(
        ForeignKey("research_launches.id", ondelete="CASCADE"), nullable=False
    )
    artifact_id: Mapped[str] = mapped_column(
        ForeignKey("synthesis_artifacts.id", ondelete="CASCADE"), nullable=False
    )
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    origin_post_id: Mapped[str | None] = mapped_column(
        ForeignKey("posts.id", ondelete="SET NULL"), nullable=True
    )
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ForumSessionSummary(Base):
    """SOC 3.2/5.3: committed deterministic summary per forum run (deliberately
    NOT a synthesis_artifact)."""

    __tablename__ = "forum_session_summaries"
    __table_args__ = (UniqueConstraint("run_id", name="uq_forum_session_summary_run"),)
    id: Mapped[str] = _uuid()
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    committed_seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    resource_uncertainty: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SocialModerationAction(Base):
    """SOC 5.3: immutable operator moderation audit row."""

    __tablename__ = "social_moderation_actions"
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    operator: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    prior_state: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    new_state: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    last_effect: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ResourceBudgetScope(Base):
    """SOC 9.1: hierarchical budget scope with a unique type/key/window."""

    __tablename__ = "resource_budget_scopes"
    __table_args__ = (
        UniqueConstraint(
            "scope_type",
            "scope_key",
            "window_start",
            "window_end",
            name="uq_resource_budget_scope",
        ),
    )
    id: Mapped[str] = _uuid()
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(128), nullable=False)
    window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ceilings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    spent: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    reserved: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ReservationAllocation(Base):
    """SOC 9.1/9.2: links a flat budget reservation to a hierarchical scope +
    resource. No double release (SOC 9.2)."""

    __tablename__ = "reservation_allocations"
    __table_args__ = (
        UniqueConstraint("reservation_id", "scope_id", "resource", name="uq_reservation_allocation"),
    )
    id: Mapped[str] = _uuid()
    reservation_id: Mapped[str] = mapped_column(
        ForeignKey("budget_reservations.id", ondelete="CASCADE"), nullable=False
    )
    scope_id: Mapped[str] = mapped_column(
        ForeignKey("resource_budget_scopes.id", ondelete="CASCADE"), nullable=False
    )
    resource: Mapped[str] = mapped_column(String(32), nullable=False)
    reserved: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    settled: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    uncertain: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class LaunchBudgetEnvelope(Base):
    """SOC 9.4: child research launch envelope per (authorization, resource)."""

    __tablename__ = "launch_budget_envelopes"
    __table_args__ = (UniqueConstraint("authorization_id", "resource", name="uq_launch_budget_envelope"),)
    id: Mapped[str] = _uuid()
    authorization_id: Mapped[str] = mapped_column(
        ForeignKey("research_authorizations.id", ondelete="CASCADE"), nullable=False
    )
    resource: Mapped[str] = mapped_column(String(32), nullable=False)
    allocated: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    spent: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reserved: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ---------------------------------------------------------------------------
# SDX (AGORA-EXT-SDX-1.0) — Phase S1: lineage + roles (ADR-SDX-001/002)
# ---------------------------------------------------------------------------


class SdxModelLineage(Base):
    """SDX §4.1: immutable lineage fingerprint per model profile version.

    ``family`` is operator-declared (file hashes cannot detect fine-tunes);
    the console shows it as declared, not verified (ADR-SDX-002).
    Immutable: one row per ``profile_version_id``; corrections are new rows
    under a new profile version.
    """

    __tablename__ = "sdx_model_lineages"
    id: Mapped[str] = _uuid()
    profile_version_id: Mapped[str] = mapped_column(
        ForeignKey("model_profile_versions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    family: Mapped[str] = mapped_column(String(64), nullable=False)
    weights_id: Mapped[str] = mapped_column(String(256), nullable=False)
    quant: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    runtime: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    system_prompt_hash: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    sampling_class: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxRoleInstructionVersion(Base):
    """SDX §3.3/3.4: immutable, versioned role duty instruction text."""

    __tablename__ = "sdx_role_instruction_versions"
    id: Mapped[str] = _uuid()
    role_key: Mapped[str] = mapped_column(String(32), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    hash: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxRoleDefinition(Base):
    """SDX §3.1: immutable, versioned role catalog entry.

    ``extra_actions`` lists the narrow actions a role adds (never
    permissions, ADR-SDX-001). ``max_holders`` per room (1 for the named
    roles, -1 = unlimited).
    """

    __tablename__ = "sdx_role_definitions"
    __table_args__ = (UniqueConstraint("role_key", "version", name="uq_sdx_role_definition"),)
    id: Mapped[str] = _uuid()
    role_key: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    extra_actions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    max_holders: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    instruction_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("sdx_role_instruction_versions.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxRoleAssignment(Base):
    """SDX §3.2: time-bounded role assignment per (room, agent).

    Append + end: an assignment is closed by writing ``ends_at`` /
    ``ended_reason``, never deleted (audit trail). Changes take effect at
    the next forum-session boundary, never mid-session (ADR-SDX-001).
    """

    __tablename__ = "sdx_role_assignments"
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    role_key: Mapped[str] = mapped_column(String(32), nullable=False)
    role_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_by_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    assigned_by_ref: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    ended_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    __table_args__ = (
        CheckConstraint("assigned_by_kind in ('operator', 'policy')", name="ck_sdx_role_assignment_kind"),
        Index(
            "ix_sdx_role_assignment_active",
            "room_id",
            "agent_id",
            unique=False,
        ),
    )


class SdxRoleRotationPolicy(Base):
    """SDX §3.2: operator-approved rotation policy version per (room, role)."""

    __tablename__ = "sdx_role_rotation_policies"
    __table_args__ = (UniqueConstraint("room_id", "role_key", "version", name="uq_sdx_role_rotation_policy"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    role_key: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rule: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    approved_by_operator_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ---------------------------------------------------------------------------
# SDX (AGORA-EXT-SDX-1.0) — Phase S2: stances + sealed ballots
# ---------------------------------------------------------------------------


class SdxStance(Base):
    """SDX §6.1: CURRENT stance projection — one row per
    ``(room, agent, target_kind, target_id, role_context)``. The full
    history is the immutable :class:`SdxStanceRevision` ledger.
    ``visibility='sealed'`` rows are excluded from every agent-visible
    query (T-SDX-13)."""

    __tablename__ = "sdx_stances"
    __table_args__ = (
        UniqueConstraint(
            "room_id",
            "agent_id",
            "target_kind",
            "target_id",
            "role_context",
            name="uq_sdx_stance_one",
        ),
        Index("ix_sdx_stances_target", "target_kind", "target_id"),
        Index("ix_sdx_stances_agent", "agent_id"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    role_context: Mapped[str] = mapped_column(String(16), nullable=False, default="organic")
    position: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    visibility: Mapped[str] = mapped_column(String(16), nullable=False, default="visible")
    current_revision_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    #: ADR-SDX-006: the ballot a SEALED stance was committed to (null for
    #: non-sealed stances). The reveal mutation flips every row of the ballot
    #: to visible in ONE transaction (T-SDX-14).
    ballot_id: Mapped[str | None] = mapped_column(ForeignKey("ballots.id", ondelete="CASCADE"), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxStanceRevision(Base):
    """SDX §6.2: immutable ledger of every declaration/revision. A revision
    that fails its deterministic justification check is STILL recorded —
    with ``unjustified_shift=True`` (ADR-SDX-005: flagged, never blocked)."""

    __tablename__ = "sdx_stance_revisions"
    __table_args__ = (
        UniqueConstraint("stance_id", "effect_key", name="uq_sdx_stance_revision_effect"),
        Index("ix_sdx_stance_revisions_chain", "stance_id", "created_at"),
    )
    id: Mapped[str] = _uuid()
    stance_id: Mapped[str] = mapped_column(ForeignKey("sdx_stances.id", ondelete="CASCADE"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), nullable=False)
    prior_revision_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    position: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    change_basis: Mapped[str] = mapped_column(String(32), nullable=False)
    refs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    justification_check: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    unjustified_shift: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    activation_id: Mapped[str | None] = mapped_column(
        ForeignKey("activations.id", ondelete="SET NULL"), nullable=True
    )
    effect_key: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxBallotSealedPhase(Base):
    """SDX §6.3 / ADR-SDX-006: the optional commit–reveal phase on a ballot.
    Reveal is a SINGLE idempotent mutation setting ``revealed_at`` and
    emitting exactly one ``ballot.stances_revealed`` (T-SDX-14)."""

    __tablename__ = "sdx_ballot_sealed_phases"
    ballot_id: Mapped[str] = mapped_column(ForeignKey("ballots.id", ondelete="CASCADE"), primary_key=True)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    sealed_opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sealed_closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxDynamicsMetric(Base):
    """SDX §7.2 / ADR-SDX-007: IMMUTABLE metric snapshot. ``dynamics_recompute``
    is a pure function of the event log plus ``formula_version`` (spec §18);
    the unique constraint on
    ``(room, scope, metric_key, inputs_digest, formula_version)`` suppresses
    duplicate rows on rerun / worker-restart (T-SDX-42). ``value`` is JSONB:
    scalar metrics store ``{"value": <number>}``, composition metrics store
    their full structure (e.g. ``{"families": {...}, "n_effective": 2.75,
    "n_raw": 5}``)."""

    __tablename__ = "sdx_dynamics_metrics"
    __table_args__ = (
        UniqueConstraint(
            "room_id",
            "scope_kind",
            "scope_id",
            "metric_key",
            "inputs_digest",
            "formula_version",
            name="uq_sdx_metrics_dedup",
        ),
        Index("ix_sdx_metrics_room_key", "room_id", "metric_key", "computed_at"),
        Index("ix_sdx_metrics_scope", "room_id", "scope_kind", "scope_id"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    scope_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    metric_key: Mapped[str] = mapped_column(String(48), nullable=False)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    inputs_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    formula_version: Mapped[str] = mapped_column(String(24), nullable=False)
    computed_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxDynamicsAlert(Base):
    """SDX §4.4/§6.5/§7.2: dynamics alert state. One row per
    ``(room, alert_type, scope)``; lifecycle ``open → acknowledged /
    resolved / expired``. Re-opening after resolution resets the lifecycle
    columns; the durable audit trail is the ``dynamics.alert_opened/closed``
    event stream. ``recommendation`` is operator-facing text only (spec §4.4:
    the system recommends, it never acts — agents never see these alerts
    unless the operator publishes one)."""

    __tablename__ = "sdx_dynamics_alerts"
    __table_args__ = (
        UniqueConstraint(
            "room_id",
            "alert_type",
            "scope_kind",
            "scope_id",
            name="uq_sdx_alert_one",
        ),
        Index("ix_sdx_alerts_room_status", "room_id", "status", "opened_at"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(40), nullable=False)
    scope_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    metric_snapshot_ids: Mapped[list[str]] = mapped_column(
        ARRAY(UUID(as_uuid=False)), nullable=False, default=list
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    opened_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    closed_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxInterventionPolicy(Base):
    """SDX §7.3/§9.3 / ADR-SDX-007: IMMUTABLE operator-approved intervention
    policy version. ``rules`` carries the thresholds + enabled responses
    (inform / assign_dissent / show_priors / hub_cap / bridge_quota /
    cross_family_pairing / scout_wake / burst_cooldown / fair_share);
    ``evaluation_mode`` is the A/B harness knob (off / shadow /
    alternating) and ``seed`` the alternating-seed. Append-only: wording or
    threshold changes are a NEW version, never an edit."""

    __tablename__ = "sdx_intervention_policies"
    __table_args__ = (UniqueConstraint("room_id", "version", name="uq_sdx_intervention_version"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evaluation_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="off")
    seed: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    approved_by_operator_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxInteractionEdge(Base):
    """SDX §7.1 / ADR-SDX-007: CURRENT weighted interaction-graph edge — one
    row per ``(room, src, dst, edge_type)``. Maintained incrementally from
    committed events (``weight`` accumulated, ``last_event_seq`` monotonic)
    and reproducible from scratch by ``scripts/sdx_rebuild_projections.py``
    (idempotent, T-SDX-45). No self-edges (``src <> dst``).
    Independent-phase child-run content never enters (INV-5 / T-SDX-24)."""

    __tablename__ = "sdx_interaction_edges"
    __table_args__ = (
        CheckConstraint("src_agent_id <> dst_agent_id", name="ck_sdx_edge_no_self"),
        Index("ix_sdx_edges_room", "room_id"),
        Index("ix_sdx_edges_dst", "dst_agent_id"),
    )
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), primary_key=True)
    src_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True)
    dst_agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True)
    edge_type: Mapped[str] = mapped_column(String(24), primary_key=True)
    weight: Mapped[float] = mapped_column(Numeric(14, 6), nullable=False, default=0)
    last_event_seq: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxInterventionApplication(Base):
    """SDX §10.1/§9.3 / ADR-SDX-007: IMMUTABLE intervention decision log.
    One row per engine decision: ``applied`` true when the intervention
    took effect, ``false`` (= ``would_apply``) in shadow mode or on the
    off half of an alternating A/B session. ``targets`` is the
    deterministic target set (JSONB) so the decision replays without the
    room's live state; ``session_id`` is the forum session the alternating
    mode keys on. No UPDATE/DELETE path — a wrong decision is corrected by
    a new policy version."""

    __tablename__ = "sdx_intervention_applications"
    __table_args__ = (Index("ix_sdx_interv_applications_room", "room_id", "created_at"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    alert_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    intervention_key: Mapped[str] = mapped_column(String(48), nullable=False)
    applied: Mapped[bool] = mapped_column(Boolean, nullable=False)
    targets: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxDynamicsEffect(Base):
    """SDX §7.3 / ADR-SDX-007: CURRENT intervention-effect state the
    dashboard builder and the wake scheduler read. ``active`` false =
    computed but not applied (shadow / alternating-off, spec §9.3).
    ``target_id`` = the agent (cooldown) or NULL (room-level).
    ``value`` carries the deterministic parameters (cap fraction, quota,
    digest count); ``session_run_id`` scopes session-lifetime effects;
    ``expires_at`` bounds the cooldown. One row per
    (room, kind, target); upserted by the intervention engine each pass."""

    __tablename__ = "sdx_dynamics_effects"
    __table_args__ = (
        CheckConstraint(
            "effect_kind IN ('cooldown', 'hub_cap', 'bridge_quota', "
            "'cross_family_pairing', 'fair_share', 'scout_wake')",
            name="ck_sdx_effect_kind",
        ),
        Index("ix_sdx_effects_kind", "effect_kind", "active"),
        Index("ix_sdx_effects_target", "target_id"),
    )
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), primary_key=True)
    effect_kind: Mapped[str] = mapped_column(String(24), primary_key=True)
    target_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    # GENERATED ALWAYS AS (COALESCE(target_id, 0-uuid)) STORED — the PK
    # null-coalescing key. Computed column: excluded from ORM INSERTs
    # (string-UUID mapping, matching target_id).
    target_key: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        Computed("COALESCE(target_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
        primary_key=True,
    )
    value: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    alert_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    session_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# ---------------------------------------------------------------------------
# SDX Phase S4 — moderation (ADR-SDX-008). See migrations/versions/sdx_0010.
# ---------------------------------------------------------------------------


class SdxRoomNorms(Base):
    """SDX §8.1: IMMUTABLE operator-approved room norms version (Markdown body
    + the structured norm-key list). Approval is append-only — a new version,
    never an edit (T4.1)."""

    __tablename__ = "sdx_room_norms"
    __table_args__ = (
        UniqueConstraint("room_id", "version", name="uq_sdx_room_norms_room_ver"),
        Index("ix_sdx_room_norms_room", "room_id"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    body_md: Mapped[str] = mapped_column(Text, nullable=False, default="")
    norm_keys: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    approved_by_operator_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxModerationSignal(Base):
    """SDX §8.2: IMMUTABLE signal ledger. Every deterministic hit, agent flag,
    steward or operator observation on a target. Idempotent by the unique
    (room, target, source_kind, source_ref, norm_key)."""

    __tablename__ = "sdx_moderation_signals"
    __table_args__ = (
        UniqueConstraint(
            "room_id",
            "target_kind",
            "target_id",
            "source_kind",
            "source_ref",
            "norm_key",
            name="uq_sdx_modsig_dedup",
        ),
        Index("ix_sdx_modsig_room_target", "room_id", "target_kind", "target_id"),
        Index("ix_sdx_modsig_room_norm", "room_id", "norm_key", "severity"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    norm_key: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxModerationCase(Base):
    """SDX §8.2/§8.4: the case state machine. ONE ACTIVE case per target
    (partial unique index over non-terminal statuses — the idempotent-open
    guard); ``closed``/``reversed`` cases accumulate as history."""

    __tablename__ = "sdx_moderation_cases"
    __table_args__ = (
        # Partial: only non-terminal statuses are unique per target (the
        # idempotent-open guard; mirrors sdx_0010's uq_sdx_modcase_active).
        Index(
            "uq_sdx_modcase_active",
            "room_id",
            "target_kind",
            "target_id",
            unique=True,
            postgresql_where=text("status IN ('open', 'under_review', 'sanctioned', 'appealed')"),
        ),
        CheckConstraint(
            "status IN ('open', 'under_review', 'sanctioned', 'appealed', 'closed', 'reversed')",
            name="ck_sdx_modcase_status",
        ),
        CheckConstraint(
            "opened_by_rule IN ('high_signal', 'flag_quorum', 'steward', 'operator')",
            name="ck_sdx_modcase_rule",
        ),
        CheckConstraint(
            "sanction_level IS NULL OR sanction_level IN ('L0','L1','L2','L3','L4')",
            name="ck_sdx_modcase_sanction",
        ),
        Index("ix_sdx_modcase_room_status", "room_id", "status"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    opened_by_rule: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_agent_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    same_family_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    finding: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    sanction_level: Mapped[str | None] = mapped_column(String(8), nullable=True)
    appeal_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxModerationAction(Base):
    """SDX §10.1: IMMUTABLE case-linked action log (the SDX sanction audit —
    distinct from the SRC-1.0 ``social_moderation_actions`` operator log)."""

    __tablename__ = "sdx_moderation_actions"
    __table_args__ = (
        CheckConstraint(
            "action IN ('label','collapse','cooldown','suspension','retire','tombstone','reverse')",
            name="ck_sdx_modact_action",
        ),
        CheckConstraint(
            "actor_kind IN ('deterministic','steward','reviewer','operator')",
            name="ck_sdx_modact_actor",
        ),
        Index("ix_sdx_modact_case", "case_id"),
    )
    id: Mapped[str] = _uuid()
    case_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_ref: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    effect_key: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxAppeal(Base):
    """SDX §8.7: state — one appeal per case (unique ``case_id``),
    ``filed → upheld / reversed``. A reversal restores the target's state + a
    reversal note (T-SDX-36)."""

    __tablename__ = "sdx_appeals"
    __table_args__ = (
        UniqueConstraint("case_id", name="uq_sdx_appeals_case"),
        CheckConstraint("status IN ('filed', 'upheld', 'reversed')", name="ck_sdx_appeals_status"),
    )
    id: Mapped[str] = _uuid()
    case_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    agent_id: Mapped[str] = mapped_column(UUID(as_uuid=False), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="filed")
    decided_by: Mapped[str | None] = mapped_column(String(256), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxContentState(Base):
    """SDX §8.4/§8.5: the content-state PROJECTION the console UI + context
    builder render (labels, collapsed, quarantined, tombstoned_for_agents).
    One row per target (upserted). NO deletion path — a collapsed/tombstoned
    target keeps its full row (T-SDX-34)."""

    __tablename__ = "sdx_content_states"
    __table_args__ = (Index("ix_sdx_content_state_kind", "target_kind"),)
    target_kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    target_id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    labels: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    collapsed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quarantined: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tombstoned_for_agents: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxAgentSocialLimit(Base):
    """SDX §10.1/§8.8: the per-agent social-limit projection — token-bucket
    refill (capacity / refill_per_min), the L2 cooldown window and the
    bad-flag ``flag_cooldown_until``. Upserted by the alert engine +
    moderation services."""

    __tablename__ = "sdx_agent_social_limits"
    __table_args__ = (Index("ix_sdx_agent_limits_room", "room_id", "agent_id"),)
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), primary_key=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True)
    bucket_kind: Mapped[str] = mapped_column(String(16), primary_key=True, default="social")
    capacity: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    refill_per_min: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    flag_cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxStandingSnapshot(Base):
    """SDX §10.1/§5.3 (S5): an IMMUTABLE per-(room, agent) contribution
    record — formula version, sliding window, the 7 axis values (counts +
    bounded rates, NEVER a composite score) and per-axis sample sizes.
    Deduplicated by the unique ``(room, agent, formula_version,
    inputs_digest)`` constraint: a recompute on unchanged ledger state is a
    no-op (spec §11.7, T-SDX-11)."""

    __tablename__ = "sdx_standing_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "room_id",
            "agent_id",
            "formula_version",
            "inputs_digest",
            name="uq_sdx_standing_digest",
        ),
        Index("ix_sdx_standing_lookup", "room_id", "agent_id", "created_at"),
    )
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    axes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    sample_sizes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    inputs_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxCalibrationMapping(Base):
    """SDX §10.1/§5.2 (S5): the operator-set binary outcome mapping for a
    research launch (spec: "set by the operator at launch time... never
    estimated by a model"). One per launch (unique ``launch_id``). Without
    a mapping, calibration is not computed for that launch's proposals."""

    __tablename__ = "sdx_calibration_mappings"
    __table_args__ = (UniqueConstraint("launch_id", name="uq_sdx_calibration_launch"),)
    id: Mapped[str] = _uuid()
    launch_id: Mapped[str] = mapped_column(
        ForeignKey("research_launches.id", ondelete="CASCADE"), nullable=False
    )
    outcome_value: Mapped[int] = mapped_column(Numeric(4, 2), nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    set_by_operator_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SdxOperatorRating(Base):
    """SDX §10.1/§9.2 (S5): the operator's 3-point content rating
    (``not_useful`` / ``somewhat`` / ``useful``). Append-only log — the
    CURRENT rating per target is the latest ``rated_at`` (the "current +
    history" mutability level). Never shown to agents, never feeds standing
    directly; used only for offline evaluation (§9.3)."""

    __tablename__ = "sdx_operator_ratings"
    __table_args__ = (Index("ix_sdx_rating_current", "room_id", "target_kind", "target_id", "rated_at"),)
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    target_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    rating: Mapped[str] = mapped_column(String(16), nullable=False)
    rated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="operator")
    rated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ModelControlVerification(Base):
    """ADR-0079: a behavioral verification record for one sampling control.

    The evidence-write surface for the ADR-0078 fail-closed gate. One row per
    (profile_version, control, run): the A/B verdict + reason + full evidence
    payload (JSONB — exactly what ``ops/capability/verify_sampling_controls.py``
    emits) + the lane/model the evidence was measured on.

    Only a ``verified`` record contributes to a profile version's verified-set
    (and only when ``lane``/``model`` match the version's endpoint/model — see
    ``llm.sampling.verified_controls_from_records``). A ``not_verified`` record is
    stored as the audit trail of what does NOT work but never opens the gate.
    ``profile_version_id`` cascades from the immutable version row, so a
    re-measured (patched) profile — a NEW version row — starts with no records
    and re-blocks until re-verified (ADR-0079, no TTL needed).
    """

    __tablename__ = "model_control_verifications"
    __table_args__ = (
        Index("ix_mcv_profile_control", "profile_version_id", "control"),
        CheckConstraint("verdict IN ('verified','not_verified')", name="ck_mcv_verdict"),
    )
    id: Mapped[str] = _uuid()
    profile_version_id: Mapped[str] = mapped_column(
        ForeignKey("model_profile_versions.id", ondelete="CASCADE"), nullable=False
    )
    # The control name as the gate knows it: a top-level native sampler key
    # (e.g. ``top_k``) or a template-kwargs control (e.g.
    # ``chat_template_kwargs.enable_thinking``) — the same names that appear in
    # ``required_verified_controls`` and in ``classify_sampling_support``.
    control: Mapped[str] = mapped_column(String(128), nullable=False)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    # The lane (base URL) + model the A/B was measured on. The verified-set
    # only transfers to a profile version whose endpoint/model match these
    # (effect is a property of the served endpoint + model, not the field name).
    lane: Mapped[str] = mapped_column(String(512), nullable=False)
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    run_utc: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CodeCheckpoint(Base):
    """Motion 03-F6 / ADR-0015 option (c): per-durable-step code-version
    checkpoint (the F6-config-c checkpoint table).

    One row per durable activation workflow step execution, keyed on
    ``(activation_id, step_key, ordinal)``. It records the code-version hash
    and the step's normalized code-signature hash that the step was
    checkpointed under, so that on workflow RECOVERY the runtime can detect a
    mid-run code-version change (the pre-registered F6 control: step 3's
    signature changes ``String`` -> ``(String, Vec<String>)``, same name, same
    count) and re-execute ONLY the flagged step — the option (c) boundary
    policy the pure ``core.reconciliation.reconcile`` rule decides.

    This is the table whose operational surface the H2 cost-proportionality
    half estimates (``docs/research/motion03f6-h2-cost-proportionality.md``)
    and whose rows the H1 live burn wires into ``reconcile()``. It is purely
    additive: no enum, no change to any existing table; ``created_at`` is the
    §6.1 house invariant.
    """

    __tablename__ = "code_checkpoints"
    __table_args__ = (
        UniqueConstraint("activation_id", "step_key", "ordinal", name="uq_code_checkpoint"),
        Index("ix_code_checkpoints_activation", "activation_id"),
    )
    id: Mapped[str] = _uuid()
    activation_id: Mapped[str] = mapped_column(
        ForeignKey("activations.id", ondelete="CASCADE"), nullable=False
    )
    #: The DBOS step identity (its registered name, e.g. ``build_context_step``)
    #: — display/lookup only; NEVER the flag basis (the flag is the hash).
    step_name: Mapped[str] = mapped_column(String(128), nullable=False)
    #: Stable step key (the DBOS operation_outputs ``function_name``) so the
    #: recovery pass can locate the step's checkpoint row to invalidate.
    step_key: Mapped[str] = mapped_column(String(128), nullable=False)
    #: The step's ordinal position in the activation's step sequence (0-based).
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    #: The code-version hash the step was checkpointed under (sha256 hex of the
    #: running code's step signatures). None-safe: a row is always written with
    #: a concrete hash, but the column is nullable so a pre-F6 row (no hash)
    #: is never flagged as replay-incompatible.
    code_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: The step's normalized code-signature hash (``code_signature_hash`` of
    #: name + ordered param-type tuple) — the flag basis the recovery
    #: comparison uses (spec: hash-driven, not name-driven).
    signature_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ExperimentProposalState(enum.StrEnum):
    """ADR-0090 proposal lifecycle: proposed -> approved/frozen -> run recorded."""

    proposed = "proposed"
    infeasible = "infeasible"
    frozen = "frozen"
    rejected = "rejected"


class ExperimentRunStatus(enum.StrEnum):
    """Explicit result status — never inferred (ADR-0090 §3)."""

    completed = "completed"
    infra_failure = "infra_failure"
    infeasible = "infeasible"


class ExperimentProposal(Base):
    """ADR-0090: a pre-registered experiment proposal against a claim.

    `plan` is the canonical plan payload (the `ExperimentPlan` fields);
    `plan_hash` is set only at freeze time (approval), and any later
    edit to `plan` invalidates the run by hash mismatch. `feasibility`
    carries the typed denials from `assess_feasibility` at proposal time.
    """

    __tablename__ = "experiment_proposals"

    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=False)
    author: Mapped[str] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False)
    state: Mapped[ExperimentProposalState] = mapped_column(
        SAEnum(ExperimentProposalState, name="experiment_proposal_state"),
        nullable=False,
        default=ExperimentProposalState.proposed,
    )
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    feasibility: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    plan_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ExperimentRun(Base):
    """ADR-0090: one validated execution of a frozen proposal."""

    __tablename__ = "experiment_runs"

    id: Mapped[str] = _uuid()
    proposal_id: Mapped[str] = mapped_column(
        ForeignKey("experiment_proposals.id", ondelete="CASCADE"), nullable=False
    )
    plan_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[ExperimentRunStatus] = mapped_column(
        SAEnum(ExperimentRunStatus, name="experiment_run_status"), nullable=False
    )
    measurements: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evidence_refs: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EvidenceGatherJob(Base):
    """ADR-0091: one exhaustive-gathering run for a claim.

    `plan` is the GatherPlan payload; `report` is written at completion
    (explicit stopped reason + coverage stats). Sources ingested by the
    driver land in the normal evidence store via `record_fetch_result`;
    this row is the audit record of *how exhaustive* the gather was.
    """

    __tablename__ = "evidence_gather_jobs"

    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EvidenceWatch(Base):
    """ADR-0092: periodic re-gather for a room's debate.

    `seed_queries` are operator-supplied and auditable. A scan is due
    when `last_scan_at` is NULL or older than `interval_days` days.
    Newness across scans is content-hash based (see ADR-0092 §2).
    """

    __tablename__ = "evidence_watches"

    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    seed_queries: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="operator")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EvidenceWatchAlert(Base):
    """ADR-0092: one scan's outcome. An alert records how much NEW
    evidence arrived; it never reopens a room or revises a verdict."""

    __tablename__ = "evidence_watch_alerts"

    id: Mapped[str] = _uuid()
    watch_id: Mapped[str] = mapped_column(
        ForeignKey("evidence_watches.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    new_unique: Mapped[int] = mapped_column(Integer, nullable=False)
    total_unique: Mapped[int] = mapped_column(Integer, nullable=False)
    stopped_reason: Mapped[str] = mapped_column(String(32), nullable=False)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RubricVersion(Base):
    """ADR-0093: an immutable appraisal rubric version (S/E profiles)."""

    __tablename__ = "rubric_versions"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_rubric_version"),)

    id: Mapped[str] = _uuid()
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # source | evidence
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DependencyEdge(Base):
    """ADR-0093: typed directed dependency between evidence/claim nodes.

    Generic typed endpoints (source_type/source_id, target_type/target_id)
    so sample, calibration, claim, and reanalysis edges share one table;
    endpoint-type validation lives in the service layer. `verified`
    distinguishes confirmed dependencies from suggestions; unknown
    dependency is never treated as independence.
    """

    __tablename__ = "dependency_edges"

    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    edge_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    basis: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    assessor: Mapped[str] = mapped_column(String(64), nullable=False, default="operator")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ModelDefinition(Base):
    """ADR-0093: an allowlisted statistics plugin definition (immutable)."""

    __tablename__ = "model_definitions"
    __table_args__ = (UniqueConstraint("plugin_id", "version", name="uq_model_definition"),)

    id: Mapped[str] = _uuid()
    plugin_id: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unapproved")
    input_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    output_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ModelRun(Base):
    """ADR-0093: one execution of a model definition, with frozen manifest."""

    __tablename__ = "model_runs"

    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), nullable=False)
    definition_id: Mapped[str] = mapped_column(ForeignKey("model_definitions.id"), nullable=False)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    results: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    diagnostics: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
