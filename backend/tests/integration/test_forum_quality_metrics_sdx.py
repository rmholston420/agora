"""Move 2 — forum quality metrics surfaced into the §23.3 eval report.

A ``forum_session`` run produces posts / stances / interaction edges, NOT the
citations / synthesis findings the §23.2 research metrics measure — so a forum
round's §23.3 report was BLANK (every research metric zero by design). This
test pins the fix: the collector surfaces the SDX forum structure + the S3
room-scoped dynamics snapshots, and ``compute_metrics`` derives the three
named quality signals:

- ``forum_stance_position_diversity`` = normalized Shannon entropy of the
  per-position stance distribution (0 = unanimous, 1 = uniform)
- ``forum_disagreement_rate``         = oppose / stances
- ``forum_interaction_density``       = interaction edges / posts

...plus the S3 dynamics scalars (attention_hhi, modularity, ...). All degrade
to ``None`` on zero denominators / for a research run (never fabricated), and
the new columns appear on the per-run CSV.

Live DB reads against the hermetic scratch DB (NO live inference, §24).
"""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from agora.db.models import (
    Agent,
    ModelProfile,
    ModelProfileVersion,
    OutputMode,
    Post,
    PostKind,
    ProtocolRole,
    Room,
    RoomMode,
    Run,
    RunMember,
    RunState,
    SdxDynamicsMetric,
    SdxInteractionEdge,
    SdxStance,
    Visibility,
)
from agora.db.session import make_engine, make_session_factory
from agora.eval import export
from agora.eval.collect import collect_run
from agora.eval.metrics import compute_metrics
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


def rid() -> str:
    return uuid.uuid4().hex[:10]


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


async def _seed_agent(session, tag: str, handle: str) -> str:
    agent = Agent(
        id=uid(), handle=f"{handle}-{tag}", display_name=handle, default_role=ProtocolRole.investigator
    )
    session.add(agent)
    await session.flush()
    return agent.id


async def _seed_forum_run(
    session_factory,
    *,
    kind: str,
    posts: int = 0,
    stances: tuple[str, ...] = (),
    edges: int = 0,
    dyn: dict | None = None,
) -> dict[str, str]:
    """Seed a self-consistent run of the given kind with optional forum content.

    ``stances`` is the list of position labels (support/oppose/uncertain/...).
    ``dyn`` is {metric_key: {"value": number}} written as room-scoped S3
    dynamics snapshots.
    """
    run_id = uid()
    room_id = uid()
    tag = rid()
    started = datetime.now(UTC) - timedelta(hours=1)
    ended = started + timedelta(minutes=30)

    profile = ModelProfile(id=uid(), name=f"fqq-{tag}")
    profile_version = ModelProfileVersion(
        id=uid(),
        profile_id=profile.id,
        version="v1",
        endpoint="http://127.0.0.1:8090/v1",
        model_id="qwen3.8-27b-code",
        input_limit=192000,
        output_limit=8000,
        output_mode=OutputMode.completion,
        fingerprint="fp-" + tag,
    )
    room_mode = RoomMode.open_forum if kind == "forum_session" else "research"
    room = Room(id=room_id, title=f"fqq-{tag}", mode=room_mode)

    async with session_factory() as session:
        # two agents — interaction edges require src <> dst (no self-edges)
        agent_a = await _seed_agent(session, tag, "a")
        agent_b = await _seed_agent(session, tag, "b")

        run = Run(
            id=run_id,
            room_id=room_id,
            state=RunState.completed,
            phase="done",
            phase_generation=2,
            round=1,
            kind=kind,
            config_snapshot={"mode": room_mode, "members": 2, "topic": "forum quality"},
            budget={"max": 100000},
            spent={"max_tokens": 100},
            paused_seconds_total=0.0,
            wall_elapsed_seconds=60.0,
            started_at=started,
            ended_at=ended,
            stop_reason=None,
        )
        session.add(profile)
        await session.flush()
        session.add(profile_version)
        await session.flush()
        session.add(room)
        await session.flush()
        session.add(run)
        await session.flush()
        session.add(
            RunMember(
                id=uid(),
                run_id=run_id,
                agent_id=agent_a,
                frozen_role=ProtocolRole.investigator,
                profile_version_id=profile_version.id,
            )
        )
        # posts (free-string author)
        for i in range(posts):
            session.add(
                Post(
                    id=uid(),
                    room_id=room_id,
                    run_id=run_id,
                    author=f"agent-{i % 2}",
                    kind=PostKind.finding,
                    body=f"post {i}",
                    visibility=Visibility.room,
                )
            )
        # stances — distinct target_id each to satisfy the unique constraint
        for j, pos in enumerate(stances):
            session.add(
                SdxStance(
                    id=uid(),
                    room_id=room_id,
                    agent_id=agent_a if j % 2 == 0 else agent_b,
                    target_kind="post",
                    target_id=f"t{j}",
                    role_context="organic",
                    position=pos,
                    confidence=0.9,
                    rationale=f"stance {pos}",
                    visibility="visible",
                )
            )
        # interaction edges (A -> B), distinct edge_type each
        for k in range(edges):
            session.add(
                SdxInteractionEdge(
                    room_id=room_id,
                    src_agent_id=agent_a,
                    dst_agent_id=agent_b,
                    edge_type=f"reply{k}",
                    weight=1.0,
                )
            )
        # S3 dynamics snapshots (room-scoped, scalar value shape)
        for key, val in (dyn or {}).items():
            session.add(
                SdxDynamicsMetric(
                    id=uid(),
                    room_id=room_id,
                    scope_kind="room",
                    scope_id="",
                    metric_key=key,
                    value=val,
                    inputs_digest="d" + tag,
                    formula_version="sdx_v1",
                )
            )
        await session.commit()

    return {"run_id": run_id, "room_id": room_id, "profile_version_id": profile_version.id}


async def test_forum_run_surfaces_quality_metrics(session_factory) -> None:
    # 3 posts (2 authors), 4 stances across 3 positions (1 oppose), 1 edge,
    # 2 room-scoped dynamics scalars.
    ids = await _seed_forum_run(
        session_factory,
        kind="forum_session",
        posts=3,
        stances=("support", "support", "oppose", "uncertain"),
        edges=1,
        dyn={
            "attention_hhi": {"value": 0.42},
            "modularity": {"value": 0.0},
            "cross_cluster_exposure": {"value": 0.11},
        },
    )
    snap = await collect_run(
        session_factory, ids["run_id"], topic_id="t1", arm="forumq", code_revision="rev-fqq"
    )

    # snapshot carries the forum structure + latest dynamics scalars
    assert snap.forum_post_count == 3
    assert snap.forum_author_count == 2
    assert snap.forum_stance_count == 4
    assert snap.forum_stance_positions == 3
    assert snap.forum_stance_oppose == 1
    assert snap.forum_stance_distribution == (2, 1, 1)
    assert snap.forum_interaction_edges == 1
    assert snap.forum_dynamics["attention_hhi"] == pytest.approx(0.42)
    assert snap.forum_dynamics["modularity"] == pytest.approx(0.0)

    m = compute_metrics(snap)
    # normalized Shannon entropy of (2,1,1) = 1.5 / log2(3) ≈ 0.9464
    # (the old distinct/stances ratio read 0.75 and fell as unanimity grew)
    assert m["forum_stance_position_diversity"] == pytest.approx(1.5 / math.log2(3))
    assert m["forum_stance_position_coverage"] == pytest.approx(3 / 4)
    assert m["forum_disagreement_rate"] == pytest.approx(1 / 4)  # 0.25
    assert m["forum_interaction_density"] == pytest.approx(1 / 3)
    # S3 dynamics scalars carried through
    assert m["forum_attention_hhi"] == pytest.approx(0.42)
    assert m["forum_modularity"] == pytest.approx(0.0)
    assert m["forum_cross_cluster_exposure"] == pytest.approx(0.11)
    # a dynamics key NOT present -> None (not fabricated)
    assert m["forum_lineage_homophily"] is None
    assert m["kind"] == "forum_session"


async def test_forum_run_empty_forum_degrades_to_none(session_factory) -> None:
    # a forum run with posts but NO stances/edges -> counts 0, rates None
    ids = await _seed_forum_run(session_factory, kind="forum_session", posts=2, stances=(), edges=0)
    snap = await collect_run(session_factory, ids["run_id"], topic_id="t1", arm="empty", code_revision="rev")
    assert snap.forum_post_count == 2
    assert snap.forum_stance_count == 0
    assert snap.forum_interaction_edges == 0
    m = compute_metrics(snap)
    assert m["forum_stance_position_diversity"] is None  # 0 denominators -> not observed
    assert m["forum_disagreement_rate"] is None
    assert m["forum_interaction_density"] == pytest.approx(0.0)  # 0 edges / 2 posts = 0.0 (valid)


async def test_research_run_forums_are_not_observed(session_factory) -> None:
    # a research_protocol run: forum_* is None (not observed for this kind),
    # NOT a misleading 0.
    ids = await _seed_forum_run(session_factory, kind="research_protocol")
    snap = await collect_run(
        session_factory, ids["run_id"], topic_id="t1", arm="research", code_revision="rev"
    )
    assert snap.kind == "research_protocol"
    assert snap.forum_post_count is None
    assert snap.forum_stance_count is None
    assert snap.forum_interaction_edges is None
    m = compute_metrics(snap)
    assert m["forum_stance_position_diversity"] is None
    assert m["forum_disagreement_rate"] is None
    assert m["forum_interaction_density"] is None
    assert m["forum_attention_hhi"] is None


async def test_forum_quality_columns_in_csv(session_factory, tmp_path) -> None:
    ids = await _seed_forum_run(
        session_factory,
        kind="forum_session",
        posts=3,
        stances=("support", "oppose"),
        edges=1,
        dyn={"attention_hhi": {"value": 0.5}},
    )
    snap = await collect_run(session_factory, ids["run_id"], topic_id="t1", arm="fqq", code_revision="rev")
    row = export.run_row(snap, topic_version=1, repeated=False, repeat_index=0)
    # the new columns are present on the row + in the CSV header
    for col in (
        "forum_post_count",
        "forum_stance_count",
        "forum_stance_position_diversity",
        "forum_disagreement_rate",
        "forum_interaction_density",
        "forum_attention_hhi",
    ):
        assert col in export.METRIC_COLS, f"{col} missing from METRIC_COLS"
    assert row["forum_post_count"] == 3
    # uniform (1,1) distribution -> normalized entropy 1.0
    assert row["forum_stance_position_diversity"] == pytest.approx(1.0)
    csv_p = export.write_csv([row], tmp_path / "fqq.csv")
    import csv as _csv

    with csv_p.open(encoding="utf-8") as f:
        data = list(_csv.DictReader(f))
    assert data[0]["kind"] == "forum_session"
    assert data[0]["forum_post_count"] == "3"
    assert data[0]["forum_attention_hhi"] == "0.5"
