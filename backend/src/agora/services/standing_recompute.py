"""SDX §5 / ADR-SDX-011: the deterministic standing (contribution record)
pass.

Mirrors the S3 dynamics pass (`services/dynamics_recompute.py`):

* Called by the worker tick-loop (after each forum-session closure +
  nightly) AND by the T-SDX-45 projection-rebuild script.
* Pure function of the ledger over the sliding window — NO model calls
  (spec §5.3). The axis formulas live in the pure core
  (`core/standing.py`); this module only derives the ledger inputs and
  writes the immutable `sdx_standing_snapshots` rows.
* Idempotent: the same committed state yields the same ``inputs_digest``
  and the snapshot unique constraint ``(room, agent, formula_version,
  inputs_digest)`` suppresses duplicate rows (T-SDX-11: recompute twice →
  identical rows, no duplicates).
* One advisory-locked read transaction computes every candidate room; a
  room that wrote ≥ 1 NEW row then emits exactly ONE
  ``sdx.standing.snapshot`` room event through the mutation service with a
  digest-scoped effect key, so a re-run on unchanged state replays the
  receipt and emits nothing.

Axis sources (spec §5.2 → ledger tables):

* evidence_yield — posts (kind != operator_note) ∩ evidence_links →
  claims.run_id != room run (child run) → claim_versions.computed_status =
  'supported'.
* critique_yield — posts kind ∈ {objection, critique intent} followed by a
  proposal_revision / claim version revision citing the post.
* question_yield — posts kind = question with a non-author reply
  (intent discussion/critique/hypothesis) OR promoted into a proposal.
* calibration — sdx_stances on proposal_version targets whose proposal was
  launched and whose child-run claim resolved; Brier vs the operator-set
  binary mapping (sdx_calibration_mappings).
* peer_usefulness — useful post_reactions received (lineage-discounted).
* reliability — activations ended without rejected/invalid action outcomes
  or moderation sanctions.
* restraint — fraction of activations that yielded (no post authored).
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import String, and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.standing import (
    FORMULA_VERSION,
    StandingParams,
    compose_standing,
    peer_usefulness,
)
from agora.db.models import (
    ActionOutcome,
    Activation,
    Agent,
    Claim,
    ClaimVersion,
    EvidenceLink,
    Post,
    PostCitation,
    PostReaction,
    Proposal,
    ProposalVersion,
    ResearchLaunch,
    Room,
    RoomMember,
    SdxCalibrationMapping,
    SdxModerationCase,
    SdxStance,
    SdxStandingSnapshot,
    SystemState,
)
from agora.services.mutations import SYSTEM_STATE_ID, MutationRequest, MutationService
from agora.settings import AgoraSettings

log = logging.getLogger("agora.standing")

#: Pass-level advisory key (distinct from DYNAMICS_ADVISORY_KEY and the
#: scheduler key — two passes can run in the same tick window).
STANDING_ADVISORY_KEY = 0xA7D3
#: The system actor id for standing snapshot events.
STANDING_ACTOR = "standing-recompute"

#: Post kinds that count as "substantive" for the evidence_yield
#: denominator (spec §5.2: "the agent's substantive posts").
SUBSTANTIVE_KINDS = ("finding", "question", "objection", "comment", "evidence_request")
#: Post kinds that are critiques (numerator of critique_yield).
CRITIQUE_KINDS = ("objection",)
CRITIQUE_INTENTS = ("critique",)
#: Non-author reply intents that answer a question.
QUESTION_ANSWER_INTENTS = ("discussion", "critique", "hypothesis")


@dataclass
class StandingReport:
    """One standing pass (assertable in tests)."""

    disabled: bool = False
    held: bool = False
    rooms: int = 0
    snapshots_written: int = 0
    snapshot_events: int = 0


@dataclass
class _RoomInputs:
    """One room's ledger inputs over the window (per-agent slices)."""

    substantive_posts: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    cited_posts: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    critiques: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    critiques_led: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    questions: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    questions_effective: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    calibration_pairs: dict[str, list[tuple[float, int]]] = field(default_factory=lambda: defaultdict(list))
    useful_reactions: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: defaultdict(list))
    reactions_per_pair: dict[tuple[str, str], int] = field(default_factory=dict)
    activations: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    clean_activations: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    yielded_activations: dict[str, int] = field(default_factory=lambda: defaultdict(int))


def _digest(*parts: Any) -> str:
    raw = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def _as_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _standing_params(settings: AgoraSettings) -> StandingParams:
    return StandingParams(
        min_samples=settings.AGORA_SDX_MIN_SAMPLES,
        window_days=settings.AGORA_SDX_STANDING_WINDOW_DAYS,
        lambda_react=settings.AGORA_SDX_LAMBDA_REACT,
        reciprocity_threshold=settings.AGORA_SDX_RECIPROCITY_THRESHOLD,
        rank_weight=settings.AGORA_SDX_STANDING_RANK_WEIGHT,
        max_standing_shift=settings.AGORA_SDX_MAX_STANDING_SHIFT,
    )


# ---------------------------------------------------------------------------
# Query layer: per-room axis inputs over the window
# ---------------------------------------------------------------------------


async def _window_posts(session: AsyncSession, room_id: str, window_start: datetime) -> list[Post]:
    return list(
        (
            await session.execute(
                select(Post).where(
                    Post.room_id == room_id,
                    Post.created_at >= window_start,
                    Post.moderation_state == "visible",
                )
            )
        )
        .scalars()
        .all()
    )


async def _evidence_cited_post_ids(session: AsyncSession, room_id: str) -> set[str]:
    """Forum post ids whose evidence-link passages are cited by a CHILD-run
    claim version that reached `supported` (spec §5.2 evidence_yield):
    posts → post_citations → evidence_links → claims (a DIFFERENT room, i.e.
    a launched child run) → current claim version `supported`.
    """
    links = (
        await session.execute(
            select(EvidenceLink.passage_id, Claim.room_id)
            .join(Claim, Claim.id == EvidenceLink.claim_id)
            .join(
                ClaimVersion,
                and_(
                    ClaimVersion.claim_id == Claim.id,
                    ClaimVersion.version == Claim.current_version,
                ),
            )
            .where(
                ClaimVersion.computed_status == "supported",
                Claim.room_id != room_id,
            )
        )
    ).all()
    supported_child_passages = {str(p) for p, _croom in links}
    if not supported_child_passages:
        return set()
    rows = (
        (
            await session.execute(
                select(PostCitation.post_id).where(PostCitation.passage_id.in_(supported_child_passages))
            )
        )
        .scalars()
        .all()
    )
    return {str(p) for p in rows}


async def _derive_room_inputs(
    session: AsyncSession,
    *,
    room_id: str,
    window_start: datetime,
    now: datetime,
) -> tuple[_RoomInputs, dict[str, str]]:
    """Derive every axis input for one room over the window."""
    inp = _RoomInputs()
    posts = await _window_posts(session, room_id, window_start)

    # -- evidence_yield ----------------------------------------------------
    cited_supported = await _evidence_cited_post_ids(session, room_id)
    for p in posts:
        author = str(p.author)
        kind = str(p.kind)
        if kind in SUBSTANTIVE_KINDS:
            inp.substantive_posts[author] += 1
            if str(p.id) in cited_supported:
                inp.cited_posts[author].add(str(p.id))

    # -- critique_yield ----------------------------------------------------
    # critique = objection posts (or intent=critique) that were FOLLOWED BY a
    # revision of the targeted proposal version or claim version. We
    # approximate "followed by a revision citing the critique" via a later
    # revision in the same thread within the window (deterministic, ledger
    # only — no model). The target is post.reply_target's thread.
    critique_posts = [p for p in posts if str(p.kind) in CRITIQUE_KINDS or str(p.intent) in CRITIQUE_INTENTS]
    thread_of = {str(p.id): str(p.thread_id) for p in posts if p.thread_id is not None}
    # later revisions in the same thread: proposal_versions / claim_versions
    # with created_at after the critique post and inside the window.
    for cp in critique_posts:
        author = str(cp.author)
        inp.critiques[author] += 1
        tid = thread_of.get(str(cp.id))
        if tid is None:
            continue
        created = _as_dt(cp.created_at)
        if created is None:
            continue
        # a later claim version in a claim in this room's thread? claim
        # versions don't carry thread; use proposal revisions (same room,
        # later, and the proposal's origin thread == tid) as the revision
        # signal.
        rev = (
            await session.execute(
                select(func.count())
                .select_from(ProposalVersion)
                .join(Proposal, Proposal.id == ProposalVersion.proposal_id)
                .where(
                    Proposal.room_id == room_id,
                    Proposal.origin_thread_id == tid,
                    ProposalVersion.created_at > created,
                )
            )
        ).scalar_one()
        if rev > 0:
            inp.critiques_led[author] += 1

    # -- question_yield ----------------------------------------------------
    for p in posts:
        if str(p.kind) != "question":
            continue
        author = str(p.author)
        inp.questions[author] += 1
        tid = thread_of.get(str(p.id))
        if tid is None:
            continue
        created = _as_dt(p.created_at)
        if created is None:
            continue
        # non-author reply with intent discussion/critique/hypothesis
        answered = (
            await session.execute(
                select(func.count())
                .select_from(Post)
                .where(
                    Post.room_id == room_id,
                    Post.thread_id == tid,
                    Post.author != p.author,
                    Post.created_at > created,
                    or_(Post.kind == "comment", Post.intent.in_(QUESTION_ANSWER_INTENTS)),
                )
            )
        ).scalar_one()
        promoted = (
            await session.execute(
                select(func.count())
                .select_from(Proposal)
                .where(
                    Proposal.room_id == room_id,
                    Proposal.origin_thread_id == tid,
                    Proposal.created_at > created,
                )
            )
        ).scalar_one()
        if answered > 0 or promoted > 0:
            inp.questions_effective[author] += 1

    # -- calibration -------------------------------------------------------
    # stances on proposal_version targets, where the proposal was launched
    # (a research_launch exists for it) and the operator set a binary
    # outcome mapping for that launch; Brier vs the mapping (spec §5.2:
    # "If it is missing, calibration is not computed for that proposal. It
    # is never estimated by a model.").
    stances = (
        await session.execute(
            select(SdxStance, ProposalVersion)
            .join(
                ProposalVersion,
                func.cast(ProposalVersion.id, String) == SdxStance.target_id,
            )
            .where(
                SdxStance.room_id == room_id,
                SdxStance.target_kind == "proposal_version",
                SdxStance.visibility == "visible",
            )
        )
    ).all()
    for st, pv in stances:
        agent = str(st.agent_id)
        confidence = float(st.confidence)
        mapping = (
            (
                await session.execute(
                    select(SdxCalibrationMapping.outcome_value)
                    .join(
                        ResearchLaunch,
                        ResearchLaunch.id == SdxCalibrationMapping.launch_id,
                    )
                    .where(ResearchLaunch.origin_proposal_id == pv.proposal_id)
                )
            )
            .scalars()
            .first()
        )
        if mapping is None:
            continue  # no operator mapping for this launch: not computed
        outcome = int(round(float(mapping)))
        inp.calibration_pairs[agent].append((confidence, outcome))

    # -- peer_usefulness ---------------------------------------------------
    reactions = (
        await session.execute(
            select(PostReaction, Post)
            .join(Post, Post.id == PostReaction.post_id)
            .where(
                PostReaction.room_id == room_id,
                PostReaction.reaction == "useful",
                PostReaction.enabled.is_(True),
                Post.created_at >= window_start,
            )
        )
    ).all()
    for rx, post in reactions:
        agent = str(post.author)
        reactant = str(rx.agent_id)
        inp.useful_reactions[agent].append({"agent_id": reactant, "post_id": str(post.id)})
        pair = (reactant, agent)
        inp.reactions_per_pair[pair] = inp.reactions_per_pair.get(pair, 0) + 1

    # -- reliability + restraint ------------------------------------------
    acts = (
        (
            await session.execute(
                select(Activation).where(
                    Activation.room_id == room_id,
                    or_(
                        Activation.started_at >= window_start,
                        and_(Activation.started_at.is_(None), Activation.created_at >= window_start),
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    act_ids = [str(a.id) for a in acts]
    # one join: rejected action outcomes per activation in the window
    rejected_by_act: dict[str, int] = {}
    if act_ids:
        rows = (
            await session.execute(
                select(ActionOutcome.activation_id, func.count())
                .where(
                    ActionOutcome.activation_id.in_(act_ids),
                    ActionOutcome.state == "rejected",
                )
                .group_by(ActionOutcome.activation_id)
            )
        ).all()
        for aid, n in rows:
            rejected_by_act[str(aid)] = int(n)
    # agents sanctioned in-window: a moderation case (opened in the window)
    # whose target is a post they authored. The case carries the target
    # (target_kind/target_id); the sanction action is linked by case_id.
    sanctioned_agents: set[str] = set()
    san = (
        await session.execute(
            select(SdxModerationCase.target_kind, SdxModerationCase.target_id).where(
                SdxModerationCase.room_id == room_id,
                SdxModerationCase.created_at >= window_start,
                SdxModerationCase.target_kind == "post",
            )
        )
    ).all()
    if san:
        target_ids = [str(t) for _kind, t in san]
        authors = (
            (
                await session.execute(
                    select(Post.author).where(Post.id.in_(target_ids), Post.room_id == room_id)
                )
            )
            .scalars()
            .all()
        )
        sanctioned_agents = {str(a) for a in authors}
    for a in acts:
        agent = str(a.agent_id)
        inp.activations[agent] += 1
        authored = (
            await session.execute(
                select(func.count())
                .select_from(Post)
                .where(Post.activation_id == a.id, Post.room_id == room_id)
            )
        ).scalar_one()
        if authored == 0:
            inp.yielded_activations[agent] += 1
        if rejected_by_act.get(str(a.id), 0) == 0 and agent not in sanctioned_agents:
            inp.clean_activations[agent] += 1

    # lineage families (same helper as the S3 dynamics pass)
    family_of = await _member_lineage_families(session, room_id)
    return inp, family_of


async def _member_lineage_families(session: AsyncSession, room_id: str) -> dict[str, str]:
    """agent_id -> lineage family for the room's members (mirrors S3)."""
    from agora.db.models import SdxModelLineage

    member_ids = [
        str(aid)
        for aid in (
            (await session.execute(select(RoomMember.agent_id).where(RoomMember.room_id == room_id)))
            .scalars()
            .all()
        )
    ]
    if not member_ids:
        return {}
    agent_rows = (await session.execute(select(Agent).where(Agent.id.in_(member_ids)))).scalars().all()
    pvids = [a.current_profile_version for a in agent_rows if a.current_profile_version is not None]
    if not pvids:
        return {aid: "?" for aid in member_ids}
    lin_rows = (
        (await session.execute(select(SdxModelLineage).where(SdxModelLineage.profile_version_id.in_(pvids))))
        .scalars()
        .all()
    )
    fam_by_pvid = {str(lg.profile_version_id): lg.family for lg in lin_rows}
    out: dict[str, str] = {}
    for a in agent_rows:
        pvid = a.current_profile_version
        out[str(a.id)] = fam_by_pvid.get(str(pvid), "?") if pvid is not None else "?"
    return out


# ---------------------------------------------------------------------------
# The pass
# ---------------------------------------------------------------------------


class StandingRecompute:
    """§5.3: the deterministic standing pass (no model calls).

    Idempotent: the same committed state yields the same ``inputs_digest``
    and the snapshot unique constraint suppresses duplicate rows
    (T-SDX-11). Called by the worker tick-loop (after each forum-session
    closure + nightly) and the T-SDX-45 rebuild script.
    """

    def __init__(self, settings: AgoraSettings, session_factory: Any) -> None:
        self._settings = settings
        self._session_factory = session_factory

    async def recompute_room(
        self,
        session: AsyncSession,
        *,
        room_id: str,
        now: datetime | None = None,
    ) -> tuple[int, str]:
        """One room: compute axes for every agent, write immutable
        snapshots. Returns ``(snapshots_written, inputs_digest)``."""
        now = now or datetime.now(UTC)
        params = _standing_params(self._settings)
        window_start = now - timedelta(days=params.window_days)
        inputs, family_of = await _derive_room_inputs(
            session, room_id=room_id, window_start=window_start, now=now
        )

        # Agents to write: union of every axis's author/agent.
        agents: set[str] = set()
        for mapping in (
            inputs.substantive_posts,
            inputs.critiques,
            inputs.questions,
            inputs.calibration_pairs,
            inputs.useful_reactions,
            inputs.activations,
        ):
            agents.update(mapping.keys())
        # §5: standing is a per-member record. Restrict the candidate
        # population to the room's REAL members (``family_of`` is keyed by
        # exactly the member agent-ids) — the snapshot's ``agent_id`` is an
        # FK to ``agents.id``, and raw ledger author values are untrusted
        # (test residue can carry a non-UUID ``Post.author``). Non-members
        # have no standing by design; in every room whose post authors are
        # all members this is a no-op.
        agents &= set(family_of.keys())

        # digest over the whole-room ledger inputs (stable across reruns —
        # the window shifts with the wall clock but the DERIVED inputs are
        # what define the snapshot; a rerun on unchanged state must produce
        # the identical digest, T-SDX-11/T-SDX-42).
        inputs_digest = _digest(
            room_id,
            sorted(inputs.substantive_posts.items()),
            {k: sorted(v) for k, v in inputs.cited_posts.items()},
            sorted(inputs.critiques.items()),
            sorted(inputs.critiques_led.items()),
            sorted(inputs.questions.items()),
            sorted(inputs.questions_effective.items()),
            {k: sorted(v) for k, v in inputs.calibration_pairs.items()},
            sorted(inputs.reactions_per_pair.items()),
            sorted(inputs.activations.items()),
            sorted(inputs.clean_activations.items()),
            sorted(inputs.yielded_activations.items()),
        )

        written = 0
        for agent in sorted(agents):
            fam = family_of.get(agent, "?")
            result = compose_standing(
                evidence=(
                    len(inputs.cited_posts.get(agent, ())),
                    inputs.substantive_posts.get(agent, 0),
                    (
                        len(inputs.cited_posts.get(agent, ())) / inputs.substantive_posts.get(agent, 0)
                        if inputs.substantive_posts.get(agent, 0) > 0
                        else None
                    ),
                ),
                critique=(
                    inputs.critiques_led.get(agent, 0),
                    inputs.critiques.get(agent, 0),
                    (
                        inputs.critiques_led.get(agent, 0) / inputs.critiques.get(agent, 0)
                        if inputs.critiques.get(agent, 0) > 0
                        else None
                    ),
                ),
                question=(
                    inputs.questions_effective.get(agent, 0),
                    inputs.questions.get(agent, 0),
                    (
                        inputs.questions_effective.get(agent, 0) / inputs.questions.get(agent, 0)
                        if inputs.questions.get(agent, 0) > 0
                        else None
                    ),
                ),
                calibration_pairs=inputs.calibration_pairs.get(agent, []),
                usefulness=_peer_usefulness(
                    reactions=inputs.useful_reactions.get(agent, []),
                    per_pair=inputs.reactions_per_pair,
                    author_family=fam,
                    families=family_of,
                    params=params,
                ),
                reliability=(
                    inputs.clean_activations.get(agent, 0),
                    inputs.activations.get(agent, 0),
                    (
                        inputs.clean_activations.get(agent, 0) / inputs.activations.get(agent, 0)
                        if inputs.activations.get(agent, 0) > 0
                        else None
                    ),
                ),
                restraint=(
                    inputs.yielded_activations.get(agent, 0),
                    inputs.activations.get(agent, 0),
                    (
                        inputs.yielded_activations.get(agent, 0) / inputs.activations.get(agent, 0)
                        if inputs.activations.get(agent, 0) > 0
                        else None
                    ),
                ),
                params=params,
            )
            row_digest = _digest(inputs_digest, agent)
            existing = (
                await session.execute(
                    select(SdxStandingSnapshot.id).where(
                        SdxStandingSnapshot.room_id == room_id,
                        SdxStandingSnapshot.agent_id == agent,
                        SdxStandingSnapshot.formula_version == FORMULA_VERSION,
                        SdxStandingSnapshot.inputs_digest == row_digest,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                continue
            session.add(
                SdxStandingSnapshot(
                    room_id=room_id,
                    agent_id=agent,
                    formula_version=FORMULA_VERSION,
                    window_start=window_start,
                    window_end=now,
                    axes=result.to_axes_json(),
                    sample_sizes=result.sample_sizes,
                    inputs_digest=row_digest,
                )
            )
            written += 1
        await session.flush()
        return written, inputs_digest

    async def run_pass(
        self, *, now: datetime | None = None, room_ids: set[str] | None = None
    ) -> StandingReport:
        """§5.3: one standing pass — after each forum-session closure +
        nightly. One advisory-locked read transaction computes + writes
        every candidate room's snapshots (committed once); each room that
        wrote >= 1 NEW row emits exactly ONE ``sdx.standing.snapshot`` room
        event (digest-scoped effect key → idempotent replay)."""
        now = now or datetime.now(UTC)
        report = StandingReport()
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            report.disabled = True
            return report
        candidates: list[str] = []
        async with self._session_factory() as session:
            try:
                await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": STANDING_ADVISORY_KEY})
                system = (
                    await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
                ).scalar_one()
                if system.scheduling_hold or system.thermal_hold:
                    report.held = True
                    await session.commit()
                    return report
                rows = (
                    await session.execute(
                        select(
                            Room.id,
                            Room.mode,
                            Room.archived_at,
                            Room.renewal_hold_reason,
                        )
                    )
                ).all()
                for room_id, mode, archived_at, hold_reason in rows:
                    if room_ids is not None and str(room_id) not in room_ids:
                        continue
                    if str(mode) not in ("open_forum", "hybrid"):
                        continue
                    if archived_at is not None or hold_reason is not None:
                        continue
                    candidates.append(str(room_id))
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

        mutations = MutationService(self._session_factory)
        for room_id in candidates:
            async with self._session_factory() as csession:
                try:
                    written, digest = await self.recompute_room(csession, room_id=room_id, now=now)
                    await csession.commit()
                except BaseException:
                    await csession.rollback()
                    # Deterministic pass: one room's bad ledger state must
                    # not kill the worker (which owns ALL live dispatch).
                    # Skip + log; the pass is per-tick, so the room retries
                    # next tick (and any fixed residue is picked up).
                    log.error(
                        "standing pass: room %s failed; skipping (worker continues)",
                        room_id,
                        exc_info=True,
                    )
                    continue
            report.rooms += 1
            report.snapshots_written += written
            if written == 0:
                continue
            result = await mutations.execute(
                MutationRequest(
                    room_id=room_id,
                    effect_key=f"sdx:standing:snapshot:{digest[:32]}:{room_id}",
                    input={
                        "room_id": room_id,
                        "inputs_digest": digest,
                        "formula_version": FORMULA_VERSION,
                    },
                    actor_type="system",
                    actor_id=STANDING_ACTOR,
                    event_type="sdx.standing.snapshot",
                    payload={
                        "room_id": room_id,
                        "snapshots_written": written,
                        "formula_version": FORMULA_VERSION,
                        "inputs_digest": digest,
                    },
                )
            )
            if result is not None and not getattr(result, "replayed", False):
                report.snapshot_events += 1
        return report


def _peer_usefulness(
    *,
    reactions: list[dict[str, Any]],
    per_pair: dict[tuple[str, str], int],
    author_family: str,
    families: dict[str, str],
    params: StandingParams,
) -> tuple[float, int]:
    """Thin adapter to the pure core axis (single call-site for the axis)."""
    return peer_usefulness(
        reactions=reactions,
        reactions_per_pair=per_pair,
        author_family=author_family,
        families=families,
        params=params,
    )
