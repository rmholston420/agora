"""SOC-11 (11e) — §23 metrics extension for forum.

The §23 collector/metrics/export pipeline (``eval/collect.py`` /
``eval/metrics.py`` / ``eval/export.py``) is kind-AGNOSTIC — it reads the
shared ledger (``runs`` + model/tool calls + posts/claims + GPU) with no
``run.kind`` filter, so a bounded ``forum_session`` run flows through the same
authoritative-reads path as a ``research_protocol`` run. 11e verifies that a
fake (0 model-call) ``forum_session`` run produces a **complete, reproducible**
§23 record:

* ``kind`` surfaces on the snapshot, the metric row, and the CSV column — so a
  forum record is distinguishable from a research record (SOC 3.1);
* the ``runs.uncertain`` projection (§11.5 ``BudgetLedger.recompute``) is
  reported as the §23.2 "unknown/estimated usage" metric (previously read at
  ``collect.py`` but discarded);
* the §23.3 reproducibility envelope (workflow version + alembic migration
  head + nonsecret runtime config + code revision) is written into the export,
  so the record names the exact tree/workflow/schema/config it was produced
  under (a CSV that does not is unreadable once the schema or workflow moves).

Live TestClient-less DB reads against the compose Postgres on 127.0.0.1:5435.
NO live inference (§24).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from agora.db.models import (
    Activation,
    Agent,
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
from agora.eval import export
from agora.eval import run as run_module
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


async def _seed_forum_run(session_factory) -> dict[str, str]:
    """Seed one complete, self-consistent FORUM_SESSION run (kind=forum_session,
    room mode=open_forum) with a NON-ZERO ``runs.uncertain`` projection, so the
    §23.2 uncertainty metric has a real value to trace to a row."""
    run_id = uid()
    room_id = uid()
    tag = rid()
    started = datetime.now(UTC) - timedelta(hours=1)
    ended = started + timedelta(minutes=30)

    profile = ModelProfile(id=uid(), name=f"eval11e-{tag}")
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

    inv = Agent(id=uid(), handle=f"mem-{tag}", display_name="member", default_role=ProtocolRole.investigator)
    room = Room(id=room_id, title=f"eval11e-{tag}", mode=RoomMode.open_forum)
    run = Run(
        id=run_id,
        room_id=room_id,
        state=RunState.completed,
        phase="done",
        phase_generation=2,
        round=1,
        kind="forum_session",
        config_snapshot={"mode": "open_forum", "members": 1, "topic": "11e forum metrics"},
        budget={"max": 100000},
        spent={"max_tokens": 4200},
        # NON-ZERO uncertainty: one dimension (max_tokens) was settled without
        # reliable usage -> the §23.2 "unknown/estimated usage" metric.
        uncertain={"max_tokens": 137.0, "max_activations": 1.0},
        paused_seconds_total=5.0,
        wall_elapsed_seconds=90.0,
        started_at=started,
        ended_at=ended,
        stop_reason=None,
    )
    member = RunMember(
        id=uid(),
        run_id=run_id,
        agent_id=inv.id,
        frozen_role=ProtocolRole.investigator,
        profile_version_id=profile_version.id,
    )
    act = Activation(
        id=uid(),
        run_id=run_id,
        room_id=room_id,
        agent_id=inv.id,
        epoch=1,
        phase_generation=1,
        state="completed",
    )

    # model calls: 2 physical (1 ok decision + 1 invalid->repaired ok) = 2 decisions
    def _mc(logical: str, attempt: int, outcome: ModelOutcome, usage: dict | None) -> ModelCall:
        return ModelCall(
            id=uid(),
            logical_key=f"act:{act.id}:{logical}",
            attempt=attempt,
            request_id="req-" + uid(),
            profile_version_id=profile_version.id,
            outcome=outcome,
            usage=usage,
            started_at=started,
            ended_at=ended,
        )

    model_calls = [
        _mc("d1", 1, ModelOutcome.ok, {"prompt_tokens": 900, "completion_tokens": 40}),
        _mc("d1", 2, ModelOutcome.ok, {"prompt_tokens": 900, "completion_tokens": 40}),
    ]

    # one ok tool call
    tool_call = ToolCall(
        id=uid(),
        logical_key="act:" + act.id + ":t1",
        attempt=1,
        activation_id=act.id,
        decision_number=1,
        tool_name="web_search",
        outcome=ToolOutcome.ok,
    )

    # one source + passage + a post with an exact citation
    src = Source(id=uid(), canonical_url=f"https://f-{tag}.example/x", domain=f"f-{tag}.example")
    sv = SourceVersion(
        id=uid(),
        source_id=src.id,
        fetch_status="ok",
        normalized_hash="h" + tag,
        extracted_text="text",
        original_length=4,
        normalized_length=4,
    )
    pg = Passage(
        id=uid(), source_version_id=sv.id, ordinal=1, char_start=0, char_end=4, text="text", tsv="'text'"
    )
    post = Post(
        id=uid(),
        room_id=room_id,
        run_id=run_id,
        author="member",
        kind=PostKind.finding,
        body="finding",
        visibility=Visibility.room,
    )
    cit = PostCitation(
        id=uid(), post_id=post.id, passage_id=pg.id, quote="q1", verification_mode="exact_match"
    )

    # synthesis artifact: 1 supported (with refs) + 1 contested
    artifact = SynthesisArtifact(
        id=uid(),
        run_id=run_id,
        payload={
            "question": "q",
            "supported_findings": [
                {"statement": "backed", "claim_refs": [], "objection_ids": [], "evidence_link_ids": ["el-1"]},
            ],
            "contested_or_unresolved": [{"statement": "contested kept"}],
            "open_questions": [],
            "evidence_gaps": [],
            "method_notes": [],
        },
        rendered_markdown="# synthesis",
        validation_version=1,
        state="complete",
        referenced_seq=10,
    )

    async with session_factory() as session:
        session.add_all([profile, inv, room])
        await session.flush()
        session.add(profile_version)
        await session.flush()
        session.add_all([run])
        await session.flush()
        session.add_all([member, act, *model_calls, tool_call, src])
        await session.flush()
        session.add(sv)
        await session.flush()
        session.add_all([pg, post, cit, artifact])
        await session.commit()

    return {"run_id": run_id, "room_id": room_id, "profile_version_id": profile_version.id, "tag": tag}


async def test_forum_run_collect_surfaces_kind_and_uncertain(session_factory) -> None:
    ids = await _seed_forum_run(session_factory)
    snap = await collect_run(
        session_factory, ids["run_id"], topic_id="t1", arm="forum", code_revision="rev-11e"
    )
    # the forum record is distinguishable from a research record (SOC 3.1)
    assert snap.kind == "forum_session"
    # the previously-discarded runs.uncertain projection is now surfaced
    assert snap.uncertain == {"max_tokens": 137.0, "max_activations": 1.0}
    # run identity / fingerprints still faithful
    assert snap.run_id == ids["run_id"]
    assert snap.state == "completed"
    assert snap.mode == "open_forum"
    assert snap.profile_model_id == "qwen3.8-27b-code"

    m = compute_metrics(snap)
    # §23.2 "unknown/estimated usage" reads the uncertainty projection
    assert m["uncertain_dimensions"] == 2  # max_tokens + max_activations
    assert m["uncertain_max_tokens"] == pytest.approx(137.0)
    # model calls / tool / citations all flow for a forum run too
    assert m["model_calls_total"] == 2
    assert m["model_calls_invalid_output"] == 0
    assert m["logical_decisions"] == 1
    assert m["repairs"] == 1
    assert m["tool_calls_total"] == 1
    assert m["tool_calls_failed"] == 0
    assert m["citations_total"] == 1
    assert m["citations_exact"] == 1
    assert m["findings_total"] == 2
    assert m["kind"] == "forum_session"
    # time split
    assert m["wall_s"] == 90.0
    assert m["paused_s"] == 5.0
    assert m["active_s"] == pytest.approx(85.0)


async def test_forum_run_export_row_and_csv_carry_kind(session_factory) -> None:
    ids = await _seed_forum_run(session_factory)
    snap = await collect_run(session_factory, ids["run_id"], topic_id="t1", arm="forum", code_revision="rev")
    row = export.run_row(snap, topic_version=1, repeated=False, repeat_index=0)
    # the kind column is present in the per-run row + the CSV
    assert row["kind"] == "forum_session"
    assert "kind" in export.METRIC_COLS or "kind" in export._META_COLS
    csv_p = export.write_csv([row], "/tmp/eval11e/" + ids["tag"] + ".csv")
    import csv as _csv

    with csv_p.open(encoding="utf-8") as f:
        data = list(_csv.DictReader(f))
    assert len(data) == 1
    assert data[0]["kind"] == "forum_session"
    # uncertainty metric columns landed in the CSV too (raw value, not the
    # Markdown _fmt 3-decimal form — the CSV writes the row's raw float)
    assert data[0]["uncertain_dimensions"] == "2"
    assert data[0]["uncertain_max_tokens"] == "137.0"


async def test_reproducibility_envelope_in_report(session_factory, engine, tmp_path) -> None:
    ids = await _seed_forum_run(session_factory)
    snap = await collect_run(session_factory, ids["run_id"], topic_id="t1", arm="forum", code_revision="rev")
    row = export.run_row(snap, topic_version=1, repeated=False, repeat_index=0)

    # §23.3 envelope: workflow version + the REAL dev-DB alembic head + the
    # nonsecret runtime config the runs were produced under.
    settings = load_settings()
    repro = run_module._repro_envelope(settings)
    repro["migration_head"] = await run_module._migration_head(engine)
    assert repro["workflow_version"] == run_module._workflow_version()
    assert repro["workflow_version"] != ""
    # dev DB is at the SDX migration head (schema `agora`); ADR-0078 advanced
    # the head from sdx_0011 (standing snapshots + calibration mappings +
    # operator ratings) to sdx_0012 (sampling lattice + effective-settings).
    assert repro["migration_head"] == "sdx_0012"
    # nonsecret config present, and NO secret material leaked
    assert repro["model_fake"] in ("True", "False")
    assert repro["search_provider"] in ("fake", "searxng", "tavily")
    assert repro["global_inference_slots"] in ("1", "2", "4")
    blob = repr(repro)
    for secret in ("EMPTY", "password", "agora@"):  # no API keys / DB creds
        assert secret not in blob

    # the report renders the envelope
    md_p = export.write_markdown(
        tmp_path / "r.md", topic_version=1, code_revision="rev", rows=[row], repro=repro
    )
    text = md_p.read_text(encoding="utf-8")
    assert "Workflow version" in text
    assert repro["workflow_version"] in text
    assert "sdx_0012" in text  # migration head rendered
    assert "Model mode (fake)" in text
    assert repro["search_provider"] in text
    # the forum kind is in the report (via the row) and the caveats survive
    assert "forum_session" in text or "forum" in text.lower()
    assert "objective truth" in text
