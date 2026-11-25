"""Integration tests for the §23 collector (T8.1).

Live TestClient-less DB reads against the compose Postgres on 127.0.0.1:5435.
NO live inference (§24): the test seeds a complete, self-consistent run directly
into the ledger (agents, room, run, activations, model_calls, tool_calls,
posts+citations, claims+assessments, synthesis artifact, gpu samples), then
asserts :func:`agora.eval.collect.collect_run` reads back a faithful
:class:`RunSnapshot` and that :func:`agora.eval.metrics.compute_metrics` over it
matches the seeded ground truth.

This is the authoritative-reads guarantee: every metric traces to a real row.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from agora.db.models import (
    Activation,
    Agent,
    Assessment,
    CapabilityReport,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Confidence,
    EvidenceLink,
    EvidenceRelation,
    GpuSample,
    ModelCall,
    ModelOutcome,
    ModelProfile,
    ModelProfileVersion,
    OutputMode,
    Passage,
    Post,
    PostCitation,
    PostKind,
    ProtocolRole,
    Room,
    RoomMode,
    Run,
    RunMember,
    RunState,
    Source,
    SourceVersion,
    SynthesisArtifact,
    ToolCall,
    ToolOutcome,
    Visibility,
)
from agora.db.session import make_engine, make_session_factory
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


async def _seed_run(session_factory, *, failed: bool = False) -> dict[str, str]:
    """Seed one complete, self-consistent run. Returns the key ids."""
    run_id = uid()
    room_id = uid()
    tag = rid()
    started = datetime.now(UTC) - timedelta(hours=1)
    ended = started + timedelta(minutes=42)

    profile = ModelProfile(id=uid(), name=f"eval-{tag}")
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
    cap = CapabilityReport(
        profile_version_id=profile_version.id,
        server_fingerprint="srv-" + tag,
        runtime_fingerprint="rt-" + tag,
        suite_version="t7.1/4",
        test_results={"passed": 10, "total": 10},
        usable=True,
        selected_mode="prompted",
    )

    # agents + membership
    inv = Agent(id=uid(), handle=f"inv-{tag}", display_name="inv", default_role=ProtocolRole.investigator)
    aud = Agent(id=uid(), handle=f"aud-{tag}", display_name="aud", default_role=ProtocolRole.auditor)
    syn = Agent(id=uid(), handle=f"syn-{tag}", display_name="syn", default_role=ProtocolRole.synthesizer)

    room = Room(id=room_id, title=f"eval-{tag}", mode=RoomMode.research)
    run = Run(
        id=run_id,
        room_id=room_id,
        state=RunState.failed if failed else RunState.completed,
        phase="synthesis",
        phase_generation=5,
        round=1,
        config_snapshot={"mode": "research", "members": 3},
        budget={"max": 100000},
        spent={"max_tokens": 4321},
        uncertain={},
        paused_seconds_total=10.0,
        wall_elapsed_seconds=100.0,
        started_at=started,
        ended_at=ended,
        stop_reason="budget_exhausted" if failed else None,
    )
    members = [
        RunMember(
            id=uid(),
            run_id=run_id,
            agent_id=inv.id,
            frozen_role=ProtocolRole.investigator,
            profile_version_id=profile_version.id,
        ),
        RunMember(
            id=uid(),
            run_id=run_id,
            agent_id=aud.id,
            frozen_role=ProtocolRole.auditor,
            profile_version_id=profile_version.id,
        ),
        RunMember(
            id=uid(),
            run_id=run_id,
            agent_id=syn.id,
            frozen_role=ProtocolRole.synthesizer,
            profile_version_id=profile_version.id,
        ),
    ]

    # activations (one per agent) — model/tool calls link through these
    act_inv = Activation(
        id=uid(),
        run_id=run_id,
        room_id=room_id,
        agent_id=inv.id,
        epoch=1,
        phase_generation=1,
        state="completed",
    )
    act_aud = Activation(
        id=uid(),
        run_id=run_id,
        room_id=room_id,
        agent_id=aud.id,
        epoch=1,
        phase_generation=1,
        state="completed",
    )

    # model calls: 2 logical decisions; decision 1 ok (attempt 1), decision 2
    # invalid→repaired→ok (attempts 1,2) => 3 physical calls, 1 invalid, 1 repair
    def _mc(logical: str, attempt: int, outcome: ModelOutcome, usage: dict | None) -> ModelCall:
        return ModelCall(
            id=uid(),
            logical_key=f"act:{act_inv.id}:{logical}",
            attempt=attempt,
            request_id="req-" + uid(),
            profile_version_id=profile_version.id,
            outcome=outcome,
            usage=usage,
            started_at=started,
            ended_at=ended,
        )

    model_calls = [
        _mc("d1", 1, ModelOutcome.ok, {"prompt_tokens": 1000, "completion_tokens": 50}),
        _mc("d2", 1, ModelOutcome.invalid_output, {"prompt_tokens": 1000, "completion_tokens": 50}),
        _mc("d2", 2, ModelOutcome.ok, {"prompt_tokens": 1000, "completion_tokens": 50}),
    ]

    # tool calls: 2 ok + 1 failed
    tool_calls = [
        ToolCall(
            id=uid(),
            logical_key="act:" + act_inv.id + ":t1",
            attempt=1,
            activation_id=act_inv.id,
            decision_number=1,
            tool_name="web_search",
            outcome=ToolOutcome.ok,
        ),
        ToolCall(
            id=uid(),
            logical_key="act:" + act_inv.id + ":t2",
            attempt=1,
            activation_id=act_inv.id,
            decision_number=2,
            tool_name="fetch_url",
            outcome=ToolOutcome.failed,
            denial_reason="fetch_failed",
        ),
        ToolCall(
            id=uid(),
            logical_key="act:" + act_inv.id + ":t3",
            attempt=1,
            activation_id=act_inv.id,
            decision_number=2,
            tool_name="fetch_url",
            outcome=ToolOutcome.ok,
        ),
    ]

    # sources → versions → passages (2 distinct domains; URLs are per-run unique
    # because sources.canonical_url carries a unique index)
    src_a = Source(id=uid(), canonical_url=f"https://a-{tag}.example/x", domain=f"a-{tag}.example")
    src_b = Source(id=uid(), canonical_url=f"https://b-{tag}.example/y", domain=f"b-{tag}.example")
    sv_a = SourceVersion(
        id=uid(),
        source_id=src_a.id,
        fetch_status="ok",
        normalized_hash="h" + tag,
        extracted_text="text a",
        original_length=10,
        normalized_length=10,
    )
    sv_b = SourceVersion(
        id=uid(),
        source_id=src_b.id,
        fetch_status="ok",
        normalized_hash="h2" + tag,
        extracted_text="text b",
        original_length=10,
        normalized_length=10,
    )
    pg_a = Passage(
        id=uid(), source_version_id=sv_a.id, ordinal=1, char_start=0, char_end=10, text="text a", tsv="'text'"
    )
    pg_b = Passage(
        id=uid(), source_version_id=sv_b.id, ordinal=1, char_start=0, char_end=10, text="text b", tsv="'text'"
    )

    # post + citations: 4 citations (2 exact, 1 normalized, 1 not_found)
    post = Post(
        id=uid(),
        room_id=room_id,
        run_id=run_id,
        author="inv",
        kind=PostKind.finding,
        body="finding",
        visibility=Visibility.room,
    )
    citations = [
        PostCitation(
            id=uid(), post_id=post.id, passage_id=pg_a.id, quote="q1", verification_mode="exact_match"
        ),
        PostCitation(
            id=uid(), post_id=post.id, passage_id=pg_a.id, quote="q2", verification_mode="exact_match"
        ),
        PostCitation(
            id=uid(), post_id=post.id, passage_id=pg_b.id, quote="q3", verification_mode="normalized_match"
        ),
        PostCitation(
            id=uid(), post_id=post.id, passage_id=pg_b.id, quote="q4", verification_mode="not_found"
        ),
    ]

    # claims + auditor assessments (3 supported, 1 not_supported)
    claims = [
        Claim(id=uid(), room_id=room_id, run_id=run_id, author="inv", current_version="v1", withdrawn=False)
        for _ in range(4)
    ]
    assessments = []
    for i, verdict in enumerate(["supported", "supported", "supported", "not_supported"]):
        assessments.append(
            Assessment(id=uid(), target_type="claim", target_id=claims[i].id, reviewer="aud", verdict=verdict)
        )

    # §23 multi-surface citations (ADR-0054): multi-member runs cite via
    # claims -> evidence_links, not posts. Seed a current-version claim with
    # 2 evidence links (1 exact, 1 not_found) on the same passages, plus one
    # link on a WITHDRAWN claim (must be excluded) and one on a STALE claim
    # version (must be excluded).
    cv1 = ClaimVersion(
        id=uid(),
        claim_id=claims[0].id,
        version="v1",
        statement="claim one",
        confidence=Confidence.medium,
        computed_status=ClaimStatus.supported,
    )
    withdrawn = Claim(
        id=uid(), room_id=room_id, run_id=run_id, author="inv", current_version="v1", withdrawn=True
    )
    cv_w = ClaimVersion(
        id=uid(),
        claim_id=withdrawn.id,
        version="v1",
        statement="withdrawn claim",
        confidence=Confidence.medium,
        computed_status=ClaimStatus.proposed,
    )
    # stale-version claim: current_version=v2, the link sits on v1
    stale = Claim(
        id=uid(), room_id=room_id, run_id=run_id, author="inv", current_version="v2", withdrawn=False
    )
    cv_s1 = ClaimVersion(
        id=uid(),
        claim_id=stale.id,
        version="v1",
        statement="stale claim (v1)",
        confidence=Confidence.medium,
        computed_status=ClaimStatus.proposed,
    )
    evidence_links = [
        EvidenceLink(
            id=uid(),
            claim_id=claims[0].id,
            claim_version="v1",
            passage_id=pg_a.id,
            relation=EvidenceRelation.supports,
            quote="e1",
            added_by="inv",
            verification={"mode": "exact_match", "verified": True, "version": 1},
        ),
        EvidenceLink(
            id=uid(),
            claim_id=claims[0].id,
            claim_version="v1",
            passage_id=pg_b.id,
            relation=EvidenceRelation.context,
            quote="e2",
            added_by="inv",
            verification={"mode": "not_found", "verified": False, "version": 1},
        ),
        EvidenceLink(
            id=uid(),
            claim_id=withdrawn.id,
            claim_version="v1",
            passage_id=pg_a.id,
            relation=EvidenceRelation.supports,
            quote="e3-withdrawn",
            added_by="inv",
            verification={"mode": "exact_match", "verified": True, "version": 1},
        ),
        EvidenceLink(
            id=uid(),
            claim_id=stale.id,
            claim_version="v1",
            passage_id=pg_a.id,
            relation=EvidenceRelation.supports,
            quote="e4-stale-version",
            added_by="inv",
            verification={"mode": "exact_match", "verified": True, "version": 1},
        ),
    ]

    # synthesis artifact: 3 supported (2 with refs) + 1 contested
    artifact = SynthesisArtifact(
        id=uid(),
        run_id=run_id,
        payload={
            "question": "q",
            "supported_findings": [
                {
                    "statement": "finding one backed by refs",
                    "claim_refs": [{"claim_id": claims[0].id}],
                    "objection_ids": [],
                    "evidence_link_ids": [],
                },
                {
                    "statement": "finding two backed by refs",
                    "claim_refs": [],
                    "objection_ids": [],
                    "evidence_link_ids": ["el-1"],
                },
                {
                    "statement": "finding three with no refs",
                    "claim_refs": [],
                    "objection_ids": [],
                    "evidence_link_ids": [],
                },
            ],
            "contested_or_unresolved": [{"statement": "contested finding kept"}],
            "open_questions": [],
            "evidence_gaps": [],
            "method_notes": [],
        },
        rendered_markdown="# synthesis",
        validation_version=1,
        state="complete",
        referenced_seq=100,
    )

    # gpu samples in the run window: 5 samples, 4 with a start (coverage 0.8)
    gpu_samples = [
        GpuSample(
            id=uid(),
            timestamp=started + timedelta(minutes=m),
            device_key="0",
            temperature=80.0 + m,
            utilization=90.0,
            used_memory=20000 + m,
            total_memory=32000,
            power=350.0 + m,
        )
        for m in range(5)
    ]
    # one sample with no readings to exercise the coverage denominator — the
    # sampler records available=False when the device drops (all metrics NULL)
    gpu_samples[-1] = GpuSample(
        id=uid(), timestamp=started + timedelta(minutes=6), device_key="0", available=False
    )

    # Add in FK-dependency order (flush between groups) so child rows never
    # precede their parent within one commit.
    async with session_factory() as session:
        session.add_all([profile, inv, aud, syn, room])
        await session.flush()
        session.add(profile_version)
        await session.flush()
        # run is referenced by its children via a Python-side UUID (not an ORM
        # relationship), so UoW has no FK edge to order it — flush it alone first.
        session.add_all([cap, run])
        await session.flush()
        session.add_all([*members, act_inv, act_aud])
        await session.flush()
        session.add_all([*model_calls, *tool_calls, src_a, src_b])
        await session.flush()
        session.add_all([sv_a, sv_b])
        await session.flush()
        session.add_all([pg_a, pg_b, post, *claims, withdrawn, stale])
        await session.flush()
        session.add_all([cv1, cv_w, cv_s1, *evidence_links])
        session.add_all([*citations, *assessments, artifact, *gpu_samples])
        await session.commit()

    return {
        "run_id": run_id,
        "room_id": room_id,
        "profile_version_id": profile_version.id,
        "tag": tag,
    }


async def test_collect_run_reads_authoritative_state(session_factory) -> None:
    ids = await _seed_run(session_factory)
    snap = await collect_run(session_factory, ids["run_id"], topic_id="t1", arm="full", code_revision="rev")
    # run identity
    assert snap.run_id == ids["run_id"]
    assert snap.room_id == ids["room_id"]
    assert snap.state == "completed"
    assert snap.mode == "research"  # from config_snapshot
    assert snap.wall_s == 100.0
    assert snap.paused_s == 10.0
    assert snap.active_s == pytest.approx(90.0)
    assert snap.budget == {"max": 100000}
    assert snap.spent == {"max_tokens": 4321}

    # fingerprints
    assert snap.profile_version_id == ids["profile_version_id"]
    assert snap.profile_model_id == "qwen3.8-27b-code"
    assert snap.server_fingerprint == "srv-" + ids["tag"]
    assert snap.suite_version == "t7.1/4"
    assert snap.selected_mode == "prompted"

    # model calls (3 physical, 1 invalid, 2 decisions → 1 repair)
    assert len(snap.model_calls) == 3
    m = compute_metrics(snap)
    assert m["model_calls_total"] == 3
    assert m["model_calls_invalid_output"] == 1
    assert m["logical_decisions"] == 2
    assert m["repairs"] == 1
    assert m["invalid_output_rate"] == pytest.approx(1 / 3)
    assert m["tokens_in"] == 3000
    assert m["tokens_out"] == 150

    # tool calls (3 total, 1 failed)
    assert m["tool_calls_total"] == 3
    assert m["tool_calls_failed"] == 1
    assert m["tool_failure_rate"] == pytest.approx(1 / 3)

    # citations — BOTH surfaces (ADR-0054): 4 post + 2 claim evidence links
    # (withdrawn + stale-version links excluded) = 6 (3 exact, 1 normalized,
    # 2 not_found)
    assert m["citations_total"] == 6
    assert m["citations_exact"] == 3
    assert m["citations_normalized"] == 1
    assert m["citations_not_found"] == 2
    assert m["quote_exact_rate"] == pytest.approx(0.5)
    assert m["quote_normalized_rate"] == pytest.approx(1 / 6)
    assert m["quote_verified_rate"] == pytest.approx(0.66666, abs=1e-4)

    # findings (3 supported, 2 with refs → 1 unsupported; 1 contested)
    assert m["findings_total"] == 4
    assert m["findings_supported"] == 3
    assert m["findings_supported_with_refs"] == 2
    assert m["findings_unsupported"] == 1
    assert m["finding_unsupported_rate"] == pytest.approx(1 / 3)
    assert m["disagreement_contested_preserved"] == 1
    assert m["disagreement_preservation_rate"] == pytest.approx(1 / 4)

    # domains (2) + shared-origin: source a carries 2 post citations + 1
    # evidence link (ADR-0054 both surfaces) = 3
    assert m["domains_unique"] == 2
    assert m["shared_origin_max_citations"] == 3

    # tokens per supported finding = (3000+150)/2
    assert m["tokens_per_supported_finding"] == pytest.approx(3150 / 2)

    # assessor support (3 supported of 4)
    assert m["assessments_claims_total"] == 4
    assert m["assess_supported_rate"] == pytest.approx(3 / 4)

    # GPU: gpu_samples is machine-global (§19.2 has no run scope) — assert the
    # collector reads back exactly what the DB holds in the run's window, using
    # the same window the collector derives (runs.started_at .. ended_at).
    async with session_factory() as verify:
        gwin = (
            await verify.execute(
                text(
                    "SELECT count(*), count(*) FILTER (WHERE gs.available), "
                    "max(gs.temperature), max(gs.used_memory), max(gs.power) "
                    "FROM gpu_samples gs JOIN runs r ON r.id=:r "
                    "WHERE gs.timestamp>=r.started_at AND gs.timestamp<=COALESCE(r.ended_at, r.started_at)"
                ),
                {"r": ids["run_id"]},
            )
        ).fetchone()
    g_count, g_avail, g_temp, g_mem, g_pow = gwin
    assert g_count >= 5  # seeded samples present in the window
    assert m["gpu_samples"] == g_count
    assert m["gpu_sample_coverage"] == pytest.approx(g_avail / g_count)
    assert m["gpu_max_temp_c"] == pytest.approx(g_temp)
    assert m["gpu_max_vram"] == pytest.approx(g_mem)
    assert m["gpu_max_power_w"] == pytest.approx(g_pow)
    assert m["gpu_thermal_holds"] >= 0

    # unknown usage (0)
    assert m["unknown_usage_calls"] == 0
    assert m["unknown_usage_rate"] == pytest.approx(0.0)


async def test_collect_run_failed_run_state(session_factory) -> None:
    ids = await _seed_run(session_factory, failed=True)
    snap = await collect_run(session_factory, ids["run_id"], topic_id="t1", arm="solo")
    assert snap.state == "failed"
    assert snap.stop_reason == "budget_exhausted"


async def test_collect_run_wall_fallback_when_unrecorded(session_factory) -> None:
    """ADR-0049: a run that closed via the natural-completion path (before the
    §11.6 root fix) persists ``wall_elapsed_seconds = 0``. The collector must
    derive wall from the authoritative timestamps instead of reporting the
    fabricated 0 — for a closed run ``ended_at - started_at`` is exact, minus
    the recorded paused total."""
    ids = await _seed_run(session_factory)
    run_id = ids["run_id"]
    async with session_factory() as s:
        # simulate the production defect: the column was never written
        await s.execute(text("UPDATE runs SET wall_elapsed_seconds=0.0 WHERE id=:r"), {"r": run_id})
        await s.commit()
    snap = await collect_run(session_factory, run_id, topic_id="t1", arm="full")
    # wall is TOTAL clock time (ended_at - started_at = 42 minutes); active is
    # wall minus the 10.0s paused total (the collector's tested contract).
    assert snap.wall_s == pytest.approx(42 * 60, abs=1.0)
    assert snap.paused_s == pytest.approx(10.0)
    assert snap.active_s == pytest.approx(42 * 60 - 10.0, abs=1.0)
    # and when the column IS recorded, the recorded value wins (no double-derive)
    async with session_factory() as s:
        await s.execute(text("UPDATE runs SET wall_elapsed_seconds=77.0 WHERE id=:r"), {"r": run_id})
        await s.commit()
    snap2 = await collect_run(session_factory, run_id, topic_id="t1", arm="full")
    assert snap2.wall_s == pytest.approx(77.0)


async def test_collect_run_unknown_raises(session_factory) -> None:
    with pytest.raises(ValueError, match="run not found"):
        await collect_run(session_factory, uid(), topic_id="t1", arm="full")
