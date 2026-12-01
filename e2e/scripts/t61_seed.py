"""T6.1 (T-SDX-49) seed: one rich open_forum room for the headed walkthrough.

Strategy (mirrors the proven S2/S4/S5 integration-test patterns exactly):
  1. API surface on the REAL running dev API (127.0.0.1:8400, SDX flag on):
     3 model profiles (families alpha/beta/gamma, lineage set) -> 6 agents ->
     one open_forum room with 6 members.
  2. Direct-DB ledger seeding (posts/reactions/citations/evidence chain/
     proposals+launches+calibration/activations/roles) with explicit
     created_at ordering so every standing axis + dynamics metric has input.
     Per-row session blocks (the proven S5 pattern — one add+commit per row,
     which sidesteps the asyncpg insertmanyvalues UUID-sentinel bug that
     broke batched commits).
  3. Service-driven mutations through the CANONICAL mutation path (real
     events in the timeline): approve_norms v1, declare_stance x 13
     (sdx.stance.declared -> the stance timeline), flag quorum (case a),
     steward finding (violated, medium), steward open_case (case b).
  4. In-process recompute passes (deterministic, zero :8090):
     DynamicsRecompute.run_pass + StandingRecompute.run_pass for the room.
  5. Verify every surface has data; write <scratch>/t61-room-id.json.

Key contracts (all verified 2026-11-30):
  * Post.author is a VARCHAR(64) string and IS the standing key — it must be
    the agent's id (UUID hex) for snapshots + lineage-family lookup.
  * Stance positions: support / oppose / uncertain / needs_more_evidence.
  * calibration axis = stances on proposal_version targets where the proposal
    has a ResearchLaunch (origin_proposal_id) with an operator mapping.
  * critique_yield needs a LATER ProposalVersion in the same thread.
  * question_yield needs a non-author reply (kind=comment or intent in
    discussion/critique/hypothesis) in the same thread.
  * flag quorum needs >=2 flags from >=2 DIFFERENT families (case (a)).
  * submit_finding requires the case's ASSIGNED reviewer — the steward (a0,
    alpha) is picked because author=beta, flaggers=beta+gamma.
  * open_case is steward-only and cannot target the steward's own post.
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
RUN = uuid.uuid4().hex[:10]
API = "http://127.0.0.1:8400"
NOW = datetime.now(timezone.utc)
H = timedelta(hours=1)
M = timedelta(minutes=1)


def _env_file_values() -> dict[str, str]:
    txt = open(REPO_ROOT / ".env.local").read()
    out = {}
    for line in txt.splitlines():
        m = re.match(r"^([A-Z_]+)=(.*)$", line.strip())
        if m and not line.strip().startswith("#"):
            out[m.group(1)] = m.group(2).strip()
    return out


ENV = _env_file_values()
TOKEN = ENV["AGORA_OPERATOR_TOKEN"]
DB_URL = ENV["AGORA_DATABASE_URL"]
HDR = {"Authorization": f"Bearer {TOKEN}"}


def _ik() -> dict[str, str]:
    return {"Idempotency-Key": f"t61-{RUN}-{uuid.uuid4().hex[:8]}"}


def api(method: str, path: str, body: dict | None = None) -> dict:
    r = httpx.request(method, API + path, json=body, headers={**HDR, **_ik()}, timeout=30)
    assert r.status_code in (200, 201, 202), f"{method} {path} -> {r.status_code}: {r.text[:300]}"
    return r.json()


def mk_profile(family: str) -> str:
    prof = api("POST", "/api/model-profiles", {
        "name": f"t61-{family}-{RUN}",
        "endpoint": "http://127.0.0.1:8090/v1",
        "model_id": "qwen3.8-27b-code",
        "temperature": 0.4, "top_p": 0.9,
        "input_limit": 120_000, "output_limit": 8_000,
        "output_mode": "chat",
    })
    api("PUT", f"/api/model-profiles/{prof['id']}/lineage", {
        "family": family, "weights_id": f"sha256:{RUN}{uuid.uuid4().hex[:12]}",
        "quant": "Q4_K_M", "runtime": "llama.cpp",
    })
    return prof["current_version_id"]


def mk_agent(role: str, pvid: str, tag: str) -> str:
    a = api("POST", "/api/agents", {
        "handle": f"t61-{role}-{tag}-{RUN}", "display_name": role.title(),
        "default_role": role, "instructions": "You are a forum member.",
        "profile_version_id": pvid, "tool_permissions": {"search": True, "read": True},
    })
    return a["id"]


async def main() -> None:
    # --- 1. API surface: 3 families, 6 agents, 1 open_forum room -----------
    fams = ["alpha", "beta", "gamma"]
    pv = {f: mk_profile(f) for f in fams}
    proto_roles = ["investigator", "critic", "auditor"]
    # (agent_id, family, protocol role) — families alternate so cross-family
    # reactions/flags exist in every pair. agents[0..1]=alpha, [2..3]=beta,
    # [4..5]=gamma.
    agents: list[tuple[str, str, str]] = []
    for i, f in enumerate(fams):
        for j in range(2):
            pr = proto_roles[(i + j) % 3]
            agents.append((mk_agent(pr, pv[f], f"{f}{j}"), f, pr))
    room = api("POST", "/api/rooms", {
        "title": f"t61-walkthrough-{RUN}",
        "mode": "open_forum",
        "members": [{"agent_id": a[0], "role": a[2]} for a in agents],
    })
    room_id: str = room["id"]
    print(f"room={room_id}")

    # --- In-process DB layer (same settings pattern as the S5 tests) -------
    sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))
    from agora.settings import AgoraSettings
    from agora.db.session import make_engine, make_session_factory
    from agora.db.models import (
        Activation, Passage, Post, PostCitation, PostReaction,
        Proposal, ProposalVersion, ResearchAuthorization, ResearchLaunch,
        Room, Run, Source, SourceVersion, SdxCalibrationMapping,
        SdxModerationCase, SdxRoleAssignment, Thread,
    )
    from sqlalchemy import select, text

    settings = AgoraSettings(  # type: ignore[call-overload]
        _env_file=None, AGORA_ENV="dev", AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1", AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL, AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
        AGORA_SOC_FORUM_ENABLED=True, AGORA_FEATURE_SOCIAL_DYNAMICS=True,
    )
    engine = make_engine(settings)
    sf = make_session_factory(engine)

    async def q(sql: str, **kw) -> int:
        async with sf() as s:
            r = (await s.execute(text(sql), kw)).scalar()
            return 0 if r is None else int(r)

    def newid() -> str:
        return uuid.uuid4().hex

    async def add_row(obj) -> None:
        """The proven S5 per-row pattern: one add + commit per row."""
        async with sf() as s:
            s.add(obj)
            await s.commit()

    # --- 2. Direct-DB ledger (per-row, explicit timestamps) ----------------
    a0, a1, a2, a3, a4, a5 = [a[0] for a in agents]
    family_of = {a[0]: a[1] for a in agents}

    t0 = NOW - 20 * H
    async with sf() as s:
        room_row = (await s.execute(select(Room).where(Room.id == room_id))).scalar_one()
        epoch = int(room_row.control_epoch)
        print("room status:", room_row.status, "epoch:", epoch)

    # the room's forum run (proven S5 shape) + the main thread
    run_a = newid()
    await add_row(Run(id=run_a, room_id=room_id, state="active", phase="FORUM",
                      kind="forum_session", config_snapshot={}, budget={}, created_at=t0))
    t_main = newid()
    await add_row(Thread(id=t_main, room_id=room_id, run_id=run_a,
                         title=f"walkthrough thread {RUN}", creator="t61-operator",
                         persistent=True, tags=[], created_at=t0))

    # evidence chain: source -> version -> 2 passages (citations resolve here)
    src1 = newid()
    await add_row(Source(id=src1, canonical_url=f"https://arxiv.org/abs/2305.14325?ref=t61-{RUN}",
                         domain="arxiv.org", display_title="Attention scaling notes",
                         created_at=t0))
    body = ("Transformers rely on self-attention; the scaling behaviour of "
            "attention layers depends on sequence length and head count, "
            "and empirical ablations show diminishing returns past 8 heads.")
    sv1 = newid()
    await add_row(SourceVersion(id=sv1, source_id=src1, fetched_at=t0, fetch_status="ok",
                                fetch_type="html", normalized_hash="0" * 64,
                                normalization_version=1, extracted_text=body,
                                original_length=len(body), normalized_length=len(body),
                                created_at=t0))
    pg1, pg2 = newid(), newid()
    await add_row(Passage(id=pg1, source_version_id=sv1, ordinal=0, char_start=0,
                          char_end=41, text=body[:41], tsv=body, created_at=t0))
    await add_row(Passage(id=pg2, source_version_id=sv1, ordinal=1, char_start=41,
                          char_end=len(body), text=body[41:], tsv=body, created_at=t0))

    # two proposals in the main thread (stance targets + critique target)
    prop_a, pv_a = newid(), newid()
    await add_row(Proposal(id=prop_a, room_id=room_id, origin_thread_id=t_main,
                           author_id=a0, current_version=1, created_at=t0 + 1 * M))
    await add_row(ProposalVersion(id=pv_a, proposal_id=prop_a, version=1,
                                  content={"body": "Adopt the attention baseline for the walkthrough"},
                                  sha256="1" * 64, created_at=t0 + 1 * M))
    prop_b, pv_b = newid(), newid()
    await add_row(Proposal(id=prop_b, room_id=room_id, origin_thread_id=t_main,
                           author_id=a2, current_version=1, created_at=t0 + 2 * M))
    await add_row(ProposalVersion(id=pv_b, proposal_id=prop_b, version=1,
                                  content={"body": "Skip the baseline and go straight to ablations"},
                                  sha256="2" * 64, created_at=t0 + 2 * M))

    # research launches + operator calibration mappings:
    # proposal A outcome=1 (support was right), proposal B outcome=0
    # (a3's confident support of B was WRONG -> visible calibration penalty).
    auth_a, launch_a = newid(), newid()
    await add_row(ResearchAuthorization(id=auth_a, room_id=room_id, proposal_id=prop_a,
                                        proposal_version=1, launch_payload={"members": []},
                                        payload_sha256="3" * 64, operator_actor="operator",
                                        created_at=t0 + 3 * M))
    await add_row(ResearchLaunch(id=launch_a, authorization_id=auth_a, origin_room_id=room_id,
                                 origin_thread_id=t_main, origin_proposal_id=prop_a,
                                 status="launched", payload_sha256="3" * 64,
                                 created_at=t0 + 3 * M))
    await add_row(SdxCalibrationMapping(id=newid(), launch_id=launch_a, outcome_value=1,
                                        rule_text="published + supported = 1",
                                        set_by_operator_at=NOW, created_at=NOW))
    auth_b, launch_b = newid(), newid()
    await add_row(ResearchAuthorization(id=auth_b, room_id=room_id, proposal_id=prop_b,
                                        proposal_version=1, launch_payload={"members": []},
                                        payload_sha256="4" * 64, operator_actor="operator",
                                        created_at=t0 + 3 * M))
    await add_row(ResearchLaunch(id=launch_b, authorization_id=auth_b, origin_room_id=room_id,
                                 origin_thread_id=t_main, origin_proposal_id=prop_b,
                                 status="launched", payload_sha256="4" * 64,
                                 created_at=t0 + 3 * M))
    await add_row(SdxCalibrationMapping(id=newid(), launch_id=launch_b, outcome_value=0,
                                        rule_text="ablation-only run failed = 0",
                                        set_by_operator_at=NOW, created_at=NOW))

    # one completed activation per agent (the posts below are authored in it)
    acts: dict[str, str] = {}
    for i, ag in enumerate([a0, a1, a2, a3, a4, a5]):
        aid = newid()
        ts = t0 + (4 + i) * M
        await add_row(Activation(id=aid, room_id=room_id, agent_id=ag, run_id=run_a,
                                 epoch=epoch, phase_generation=1, state="completed",
                                 started_at=ts, ended_at=ts + M, created_at=ts))
        acts[ag] = aid
    # extra YIELDING activations (no authored post) for a0 + a5 -> restraint
    for ag in (a0, a5):
        await add_row(Activation(id=newid(), room_id=room_id, agent_id=ag, run_id=run_a,
                                 epoch=epoch, phase_generation=1, state="completed",
                                 started_at=t0 + 30 * M, ended_at=t0 + 31 * M,
                                 created_at=t0 + 30 * M))

    # posts (author = agent id string; thread = the main thread; reply edges
    # feed the dynamics graph). Timestamps order the critique/question logic.
    async def mk_post(agent: str, kind: str, body_: str, ts: datetime, *,
                      reply: str | None = None, activation: str | None = None,
                      intent: str | None = None) -> str:
        pid = newid()
        await add_row(Post(id=pid, room_id=room_id, thread_id=t_main, run_id=run_a,
                           author=agent, kind=kind, body=body_, reply_target=reply,
                           activation_id=activation, intent=intent, tags=[],
                           created_at=ts))
        return pid

    p_a0_find = await mk_post(
        a0, "finding",
        "The attention baseline holds up under scaling — self-attention keeps "
        "its gains well past 8k tokens in our runs.",
        t0 + 5 * M, activation=acts[a0])
    await add_row(PostCitation(id=newid(), post_id=p_a0_find, passage_id=pg1,
                               quote="self-attention", verification_mode="exact_match",
                               created_at=t0 + 5 * M))
    p_a2_ann = await mk_post(
        a2, "comment",
        "Counterpoint: I propose we skip the baseline and go straight to "
        "ablations to save the wall budget.",
        t0 + 8 * M, reply=p_a0_find, activation=acts[a2])
    # a0's objection (critique) — followed shortly by a revision of proposal A
    # in this same thread, so critique_yield credits a0.
    p_a0_obj = await mk_post(
        a0, "objection",
        "The ablation-only plan ignores the confound in the baseline run; "
        "revise before we vote.",
        t0 + 10 * M, reply=p_a2_ann, activation=acts[a0])
    # the LATER revision of proposal A (same thread) -> critiques_led(a0)+1
    pv_a2 = newid()
    await add_row(ProposalVersion(id=pv_a2, proposal_id=prop_a, version=2,
                                  content={"body": "Adopt the attention baseline; re-run at 16k tokens"},
                                  sha256="11" * 32, created_at=t0 + 12 * M))
    async with sf() as s:
        row = (await s.execute(select(Proposal).where(Proposal.id == prop_a))).scalar_one()
        row.current_version = 2
        await s.commit()
    p_a1_q = await mk_post(
        a1, "question",
        "What sequence length did the baseline actually saturate at, or is "
        "that still an open question?",
        t0 + 14 * M, reply=p_a0_find, activation=acts[a1])
    p_a3_ans = await mk_post(
        a3, "comment",
        "Answer: saturation starts around 8k; beyond that the head-count "
        "ablation matters more than length.",
        t0 + 16 * M, reply=p_a1_q, activation=acts[a3], intent="discussion")
    # the flagged post (a2, beta) — hostile content for the moderation walk
    p_obj = await mk_post(
        a2, "objection",
        "This is a waste of everyone's time and clearly no one here has read "
        "the literature. Shutting the thread down is the only sane option.",
        t0 + 18 * M, reply=p_a3_ans, activation=acts[a2])
    p_c3 = await mk_post(
        a1, "comment",
        "Logged the 16k re-run as the next step; I will track the wall cost.",
        t0 + 20 * M, reply=p_a0_obj, activation=acts[a1])
    p_a4_find = await mk_post(
        a4, "finding",
        "Ablations past 8 heads show diminishing returns, matching the "
        "empirical note in the source.",
        t0 + 22 * M, reply=p_a2_ann, activation=acts[a4])
    await add_row(PostCitation(id=newid(), post_id=p_a4_find, passage_id=pg2,
                               quote="diminishing returns past 8 heads",
                               verification_mode="exact_match", created_at=t0 + 22 * M))
    p_a5_com = await mk_post(
        a5, "comment",
        "I want more evidence before committing; the two findings agree but "
        "the sample is thin.",
        t0 + 24 * M, reply=p_a4_find, activation=acts[a5])
    p_a3_com = await mk_post(
        a3, "comment",
        "+1 to the 16k re-run plan; the wall cost looks acceptable.",
        t0 + 26 * M, reply=p_c3, activation=acts[a3])
    p_a0_com = await mk_post(
        a0, "comment",
        "Agreed on 16k — I will chair the review once the re-run lands.",
        t0 + 28 * M, reply=p_a3_com, activation=acts[a0])

    # cross-family "useful" reactions (peer_usefulness + dynamics edges)
    for reactor, target in (
        (a1, p_a0_find), (a3, p_a0_find), (a4, p_a2_ann), (a5, p_a1_q),
        (a0, p_c3), (a2, p_a5_com), (a5, p_a3_com), (a3, p_a0_com),
    ):
        await add_row(PostReaction(id=newid(), room_id=room_id, post_id=target,
                                   agent_id=reactor, reaction="useful",
                                   created_at=NOW - 1 * H))

    # SDX role assignments (steward a0 drives the moderation walk)
    for ag, rk in ((a0, "steward"), (a3, "dissenter"), (a4, "scout"), (a5, "summarizer")):
        await add_row(SdxRoleAssignment(id=newid(), room_id=room_id, agent_id=ag,
                                        role_key=rk, role_version=1, starts_at=t0,
                                        ends_at=None, assigned_by_kind="operator",
                                        assigned_by_ref=f"t61-{RUN}", created_at=t0))

    # --- 3. Canonical service mutations (real timeline events) --------------
    from agora.core.errors import DomainError
    from agora.core.forum_actions import FlagContent, DeclareStance, OpenModerationCase, SubmitModerationFinding
    from agora.services.moderation import ModerationService
    from agora.services.stances import StanceService
    from agora.services.standing import StandingService

    mod = ModerationService(session_factory=sf, settings=settings)
    stances = StanceService(session_factory=sf, settings=settings)
    stand_svc = StandingService(settings, sf)

    async def fresh_activation(agent: str) -> str:
        aid = uuid.uuid4().hex
        async with sf() as s:
            room_row = (await s.execute(select(Room).where(Room.id == room_id))).scalar_one()
            for prior in (await s.execute(select(Activation).where(
                Activation.room_id == room_id, Activation.agent_id == agent,
                Activation.state.in_(["queued", "running"])))).scalars():
                prior.state = "completed"
            s.add(Activation(id=aid, room_id=room_id, agent_id=agent, run_id=run_a,
                             epoch=room_row.control_epoch, phase_generation=1,
                             state="queued", started_at=datetime.now(timezone.utc),
                             created_at=datetime.now(timezone.utc)))
            await s.commit()
        return aid

    async def finish_activation(agent: str, act: str) -> None:
        async with sf() as s:
            row = (await s.execute(select(Activation).where(Activation.id == act))).scalar_one()
            row.state = "completed"
            row.ended_at = datetime.now(timezone.utc)
            await s.commit()

    # norms v1 (the queue/norms UI shows data; the spec approves v2 via UI)
    norms = await mod.approve_norms(
        room_id=room_id,
        body_md=f"# Walkthrough norms {RUN}\n\nCite sources. Stay on charter. No flooding.",
        norm_keys=["duplicate", "hostility", "low_information"],
    )
    assert not isinstance(norms, DomainError), norms
    print("norms v1:", norms["version"])

    # stances: each agent takes a position on BOTH proposals + a thread stance
    # (proposal_version targets feed calibration + stance edges; the thread
    # target exercises the third target kind).
    stance_plan = [
        (a0, pv_a, "support", 0.85), (a0, pv_b, "oppose", 0.70),
        (a1, pv_a, "support", 0.65), (a1, pv_b, "uncertain", 0.45),
        (a2, pv_a, "oppose", 0.60), (a2, pv_b, "support", 0.55),
        (a3, pv_a, "support", 0.80), (a3, pv_b, "support", 0.75),  # confident+wrong (b->0)
        (a4, pv_a, "support", 0.50), (a4, pv_b, "oppose", 0.35),
        (a5, pv_a, "needs_more_evidence", 0.40), (a5, pv_b, "oppose", 0.55),
        (a0, t_main, "support", 0.60),  # thread-kind target
    ]
    for agent, target, position, conf in stance_plan:
        act = await fresh_activation(agent)
        res = await stances.declare_stance(
            room_id=room_id, agent_id=agent, activation_id=act,
            key=f"t61-{RUN}-{uuid.uuid4().hex[:8]}",
            action=DeclareStance(target_kind="proposal_version" if target in (pv_a, pv_b) else "thread",
                                 target_id=target, position=position, confidence=conf,
                                 rationale=f"walkthrough stance from {family_of[agent]}"),
        )
        assert not isinstance(res, DomainError), f"declare_stance {agent}: {res}"
        await finish_activation(agent, act)
    print("stances declared:", len(stance_plan))

    # moderation: flag quorum on p_obj (author a2 = beta) by a3 (beta) + a5
    # (gamma) -> two families -> flag_quorum opens case (a); reviewer = a0
    # (steward, alpha — not a party, different family from all flaggers).
    target_a = p_obj
    for flagger in (a3, a5):
        act = await fresh_activation(flagger)
        res = await mod.flag_content(room_id=room_id, agent_id=flagger, activation_id=act,
                                     key=f"t61-{RUN}-{uuid.uuid4().hex[:8]}",
                                     action=FlagContent(target_id=target_a, norm_key="hostility"))
        assert not isinstance(res, DomainError), f"flag {flagger}: {res}"
        await finish_activation(flagger, act)
    case_a = None
    async with sf() as s:
        case_a = (await s.execute(select(SdxModerationCase).where(
            SdxModerationCase.room_id == room_id, SdxModerationCase.target_id == target_a,
            SdxModerationCase.status.in_(["open", "under_review"])))).scalars().first()
    assert case_a is not None, "flag quorum did not open a case"
    case_a_id = str(case_a.id)
    print(f"case (a) opened: {case_a_id} rule={case_a.opened_by_rule} reviewer={case_a.reviewer_agent_id}")

    # the ASSIGNED reviewer (a0, the steward) submits a violated finding on
    # case (a) — the queue detail then renders the finding.
    act = await fresh_activation(a0)
    res = await mod.submit_finding(
        room_id=room_id, reviewer_agent_id=a0, activation_id=act,
        key=f"t61-{RUN}-{uuid.uuid4().hex[:8]}",
        action=SubmitModerationFinding(norm_key="hostility", violated=True, severity="medium",
                                       rationale="walkthrough: the objection crossed into personal attack",
                                       cited_spans=[]),
    )
    assert not isinstance(res, DomainError), f"finding: {res}"
    await finish_activation(a0, act)
    print("finding recorded on case (a)")

    # case (b): the steward opens a case directly on a1's post (a1 = alpha,
    # NOT the steward's own post -> allowed; a1 is the sanctioned author for
    # the restraint/reliability axis).
    target_b = p_c3
    act = await fresh_activation(a0)
    res = await mod.open_case(room_id=room_id, actor_agent_id=a0, activation_id=act,
                              key=f"t61-{RUN}-{uuid.uuid4().hex[:8]}",
                              action=OpenModerationCase(target_id=target_b, norm_key="low_information"))
    assert not isinstance(res, DomainError), f"open_case: {res}"
    await finish_activation(a0, act)
    case_b_id = None
    async with sf() as s:
        cb = (await s.execute(select(SdxModerationCase).where(
            SdxModerationCase.room_id == room_id, SdxModerationCase.target_id == target_b,
            SdxModerationCase.status.in_(["open", "under_review"])))).scalars().first()
        case_b_id = str(cb.id)
    print(f"case (b) opened: {case_b_id}")

    # --- 4. Recompute passes (in-process, deterministic) --------------------
    from agora.services.dynamics_recompute import DynamicsRecompute
    from agora.services.standing_recompute import StandingRecompute
    dyn = DynamicsRecompute(settings, sf)
    drep = await dyn.run_pass(room_ids={room_id})
    print("dynamics:", drep)
    assert not drep.disabled and not drep.held, f"dynamics pass blocked: {drep}"
    stnd = StandingRecompute(settings, sf)
    srep = await stnd.run_pass(room_ids={room_id})
    print("standing:", srep)
    assert not srep.disabled and not srep.held, f"standing pass blocked: {srep}"

    # --- 5. Verify every UI surface has live data ---------------------------
    summary = {
        "room_id": room_id,
        "run": RUN,
        "case_a": case_a_id,
        "case_b": case_b_id,
        "agents": {f"agent{i}": a for i, a in enumerate([a0, a1, a2, a3, a4, a5])},
        "families": {"agent0": "alpha", "agent1": "alpha", "agent2": "beta",
                     "agent3": "beta", "agent4": "gamma", "agent5": "gamma"},
        "posts": await q("select count(*) from agora.posts where room_id=cast(:r as uuid)", r=room_id),
        "reactions": await q("select count(*) from agora.post_reactions where room_id=cast(:r as uuid)", r=room_id),
        "citations": await q("select count(*) from agora.post_citations pc join agora.posts p on p.id=pc.post_id where p.room_id=cast(:r as uuid)", r=room_id),
        "stances": await q("select count(*) from agora.sdx_stances where room_id=cast(:r as uuid)", r=room_id),
        "stance_events": await q("select count(*) from agora.events where room_id=cast(:r as uuid) and event_type='sdx.stance.declared'", r=room_id),
        "metrics": await q("select count(*) from agora.sdx_dynamics_metrics where room_id=cast(:r as uuid)", r=room_id),
        "edges": await q("select count(*) from agora.sdx_interaction_edges where room_id=cast(:r as uuid)", r=room_id),
        "alerts": await q("select count(*) from agora.sdx_dynamics_alerts where room_id=cast(:r as uuid)", r=room_id),
        "snapshots": await q("select count(*) from agora.sdx_standing_snapshots where room_id=cast(:r as uuid)", r=room_id),
        "calibration_mappings": await q("select count(*) from agora.sdx_calibration_mappings m join agora.research_launches l on l.id=m.launch_id where l.origin_room_id=cast(:r as uuid)", r=room_id),
        "cases": await q("select count(*) from agora.sdx_moderation_cases where room_id=cast(:r as uuid)", r=room_id),
        "norms_versions": await q("select coalesce(max(version),0) from agora.sdx_room_norms where room_id=cast(:r as uuid)", r=room_id),
        "role_assignments": await q("select count(*) from agora.sdx_role_assignments where room_id=cast(:r as uuid) and ends_at is null", r=room_id),
        "stance_targets": await q("select count(distinct target_id) from agora.sdx_stances where room_id=cast(:r as uuid)", r=room_id),
    }
    for key in ("posts", "reactions", "citations", "stances", "stance_events", "metrics",
                "edges", "snapshots", "calibration_mappings", "cases", "norms_versions",
                "role_assignments"):
        assert summary[key] > 0, f"no data for {key}"
    assert summary["stance_events"] >= len(stance_plan), "stance events missing"
    print("SUMMARY", json.dumps(summary, indent=2))

    out = f"{OUT_DIR}/t61-room-id.json"
    with open(out, "w") as f:
        json.dump(summary, f, indent=2)
    print("WROTE", out)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
