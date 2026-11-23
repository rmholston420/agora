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
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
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


class EvidenceRelation(enum.StrEnum):
    """evidence_links.relation (§6.3)."""

    supports = "supports"
    challenges = "challenges"
    context = "context"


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
    id: Mapped[str] = _uuid()
    room_id: Mapped[str] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    creator: Mapped[str] = mapped_column(String(64), nullable=False, default="protocol-coordinator")
    created_at: Mapped[str] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (Index("ix_posts_room", "room_id", "created_at"),)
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
