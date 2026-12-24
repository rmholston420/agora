"""Unit tests for the §23 evaluation pure core (topics, baselines, metrics, export).

Pure by design (§24: no live inference, no DB) — every snapshot is synthetic.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import pytest

from agora.eval import baselines, export, metrics, topics
from agora.eval import run as run_module
from agora.eval.metrics import ModelCallRow, RunSnapshot, ToolCallRow, compute_metrics

# ---------------------------------------------------------------------------
# topics
# ---------------------------------------------------------------------------


def test_stance_diversity_is_normalized_entropy() -> None:
    assert metrics._stance_diversity(None) is None
    assert metrics._stance_diversity(()) is None
    assert metrics._stance_diversity((4,)) == 0.0  # unanimity: no diversity
    assert metrics._stance_diversity((1, 1)) == pytest.approx(1.0)  # uniform
    assert metrics._stance_diversity((10, 10)) == pytest.approx(1.0)  # scale-invariant
    assert metrics._stance_diversity((2, 1, 1)) == pytest.approx(1.5 / math.log2(3))
    assert metrics._stance_diversity((3, 1)) < metrics._stance_diversity((2, 2))
    # legacy coverage ratio kept under its own name
    m = compute_metrics(_snap(forum_stance_count=4, forum_stance_positions=3))
    assert m["forum_stance_position_coverage"] == pytest.approx(3 / 4)
    assert m["forum_stance_position_diversity"] is None  # no distribution collected
    assert m["metric_version"] == metrics.METRIC_VERSION


def test_token_totals_flag_incompleteness() -> None:
    m = compute_metrics(
        _snap(
            model_calls=[
                ModelCallRow("ok", 1, prompt_tokens=100, completion_tokens=50),
                ModelCallRow("ok", 1, prompt_tokens=None, completion_tokens=20),
            ]
        )
    )
    assert m["tokens_in"] == 100
    assert m["tokens_out"] == 70
    assert m["tokens_unknown_calls"] == 1
    assert m["tokens_complete"] is False


def _valid_doc() -> dict:
    return {
        "version": 3,
        "budget": {"max_tokens": 100000},
        "topics": [
            {
                "id": "t1",
                "mode": "research",
                "frame": {
                    "objective": "o",
                    "scope": "s",
                    "deliverable": "d",
                    "constraints": "c",
                },
            },
        ],
    }


def _write(tmp_path: Path, doc: dict) -> Path:
    import yaml

    p = tmp_path / "topics.yaml"
    p.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return p


def test_load_topics_happy(tmp_path: Path) -> None:
    doc = _valid_doc()
    f = topics.load_topics(_write(tmp_path, doc))
    assert f.version == 3
    assert len(f.topics) == 1
    t = f.topics[0]
    assert t.mode == "research"
    assert t.budget == {"max_tokens": 100000.0}  # topic-level empty → file default
    assert t.frame.objective == "o"


def test_load_topics_requires_version(tmp_path: Path) -> None:
    doc = _valid_doc()
    del doc["version"]
    with pytest.raises(topics.TopicError, match="version"):
        topics.load_topics(_write(tmp_path, doc))


def test_load_topics_requires_budget_somewhere(tmp_path: Path) -> None:
    doc = _valid_doc()
    del doc["budget"]
    with pytest.raises(topics.TopicError, match="budget"):
        topics.load_topics(_write(tmp_path, doc))


def test_load_topics_rejects_bad_mode(tmp_path: Path) -> None:
    doc = _valid_doc()
    doc["topics"][0]["mode"] = "chat"
    with pytest.raises(topics.TopicError, match="mode"):
        topics.load_topics(_write(tmp_path, doc))


def test_load_topics_frame_must_have_all_four_keys(tmp_path: Path) -> None:
    doc = _valid_doc()
    del doc["topics"][0]["frame"]["constraints"]
    with pytest.raises(topics.TopicError, match="constraints"):
        topics.load_topics(_write(tmp_path, doc))


def test_load_topics_duplicate_id_rejected(tmp_path: Path) -> None:
    doc = _valid_doc()
    doc["topics"].append(dict(doc["topics"][0]))
    with pytest.raises(topics.TopicError, match="duplicate"):
        topics.load_topics(_write(tmp_path, doc))


def test_load_topics_missing_file(tmp_path: Path) -> None:
    with pytest.raises(topics.TopicError, match="not found"):
        topics.load_topics(tmp_path / "nope.yaml")


def test_topic_by_id_unknown(tmp_path: Path) -> None:
    f = topics.load_topics(_write(tmp_path, _valid_doc()))
    with pytest.raises(topics.TopicError, match="unknown topic"):
        topics.topic_by_id(f, "nope")


# ---------------------------------------------------------------------------
# baselines
# ---------------------------------------------------------------------------


def test_research_arms_are_three() -> None:
    arms = baselines.arms_for("research")
    assert [a.key for a in arms] == ["solo", "panel_no_discussion", "full"]


def test_debate_arm_is_single_full() -> None:
    arms = baselines.arms_for("debate")
    assert [a.key for a in arms] == ["full"]
    assert arms[0].members.count("investigator") == 2


def test_research_arm_shapes() -> None:
    arms = dict((a.key, a) for a in baselines.arms_for("research"))
    # solo: exactly one investigator, no discussion
    assert arms["solo"].investigator_count == 1
    assert arms["solo"].phase_caps == {"cross_exam": 0, "followup": 0}
    # panel_no_discussion: two investigators, no discussion
    assert arms["panel_no_discussion"].investigator_count == 2
    assert arms["panel_no_discussion"].phase_caps == {"cross_exam": 0, "followup": 0}
    # full: two investigators + discussion rounds
    assert arms["full"].investigator_count == 2
    assert arms["full"].phase_caps == {"cross_exam": 2, "followup": 2}
    # every research arm keeps exactly one auditor + one synthesizer (§14.2)
    for a in arms.values():
        assert a.members.count("auditor") == 1
        assert a.members.count("synthesizer") == 1


def test_arms_for_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError):
        baselines.arms_for("chat")


def test_arm_by_key() -> None:
    arms = baselines.arms_for("research")
    assert baselines.arm_by_key(arms, "solo").investigator_count == 1
    with pytest.raises(KeyError):
        baselines.arm_by_key(arms, "nope")


# ---------------------------------------------------------------------------
# metrics — pure, fixture-based, zero-denominator safe
# ---------------------------------------------------------------------------


def _snap(**kw: object) -> RunSnapshot:
    base: dict[str, object] = {
        "run_id": "r1",
        "room_id": "room1",
        "topic_id": "t1",
        "arm": "full",
        "mode": "research",
        "state": "completed",
        "stop_reason": None,
        "kind": "research_protocol",
        "profile_version_id": "pv1",
    }
    base.update(kw)
    return RunSnapshot(**base)  # type: ignore[arg-type]  # synthetic fixture values


def test_metrics_empty_snapshot_all_rates_none() -> None:
    m = compute_metrics(_snap())
    # zero denominators → None, never fabricated
    assert m["quote_exact_rate"] is None
    assert m["quote_verified_rate"] is None
    assert m["invalid_output_rate"] is None
    assert m["tool_failure_rate"] is None
    assert m["finding_unsupported_rate"] is None
    assert m["tokens_per_supported_finding"] is None
    assert m["assess_supported_rate"] is None
    assert m["model_calls_total"] == 0
    assert m["citations_total"] == 0
    assert m["state"] == "completed"


def test_metrics_quote_verification_rates() -> None:
    s = _snap(citation_modes=("exact_match", "exact_match", "normalized_match", "not_found"))
    m = compute_metrics(s)
    assert m["citations_total"] == 4
    assert m["citations_exact"] == 2
    assert m["citations_normalized"] == 1
    assert m["citations_not_found"] == 1
    assert m["quote_exact_rate"] == 0.5
    assert m["quote_normalized_rate"] == 0.25
    assert m["quote_verified_rate"] == 0.75


def test_metrics_invalid_output_and_repairs() -> None:
    # 3 logical decisions; decision 2 needed 2 repairs (attempts 1,2,3) → 5 calls
    calls = (
        ModelCallRow("ok", 1, 100, 10),
        ModelCallRow("invalid_output", 1, 100, 10),
        ModelCallRow("invalid_output", 2, 100, 10),
        ModelCallRow("ok", 3, 100, 10),
        ModelCallRow("ok", 1, 100, 10),
    )
    m = compute_metrics(_snap(model_calls=calls))
    assert m["model_calls_total"] == 5
    assert m["logical_decisions"] == 3
    assert m["repairs"] == 2
    assert m["model_calls_invalid_output"] == 2
    assert m["invalid_output_rate"] == pytest.approx(2 / 5)
    assert m["tokens_in"] == 500
    assert m["tokens_out"] == 50


def test_metrics_tool_failure_rate() -> None:
    calls = (
        ToolCallRow("web_search", "ok"),
        ToolCallRow("fetch_url", "failed", "fetch_failed"),
        ToolCallRow("fetch_url", "ok"),
    )
    m = compute_metrics(_snap(tool_calls=calls))
    assert m["tool_calls_total"] == 3
    assert m["tool_calls_failed"] == 1
    assert m["tool_failure_rate"] == pytest.approx(1 / 3)


def test_metrics_findings_and_disagreement() -> None:
    s = _snap(
        supported_findings=4,
        contested_findings=2,
        supported_with_refs=3,
    )
    m = compute_metrics(s)
    assert m["findings_total"] == 6
    assert m["findings_unsupported"] == 1  # 4 supported − 3 with refs
    assert m["finding_unsupported_rate"] == pytest.approx(1 / 4)
    assert m["disagreement_contested_preserved"] == 2
    assert m["disagreement_preservation_rate"] == pytest.approx(2 / 6)


def test_metrics_tokens_per_finding_zero_denom() -> None:
    # tokens available but zero supported findings → None (zero-denom handling)
    calls = (ModelCallRow("ok", 1, 100, 10),)
    m = compute_metrics(_snap(model_calls=calls, supported_findings=0, supported_with_refs=0))
    assert m["tokens_per_supported_finding"] is None


def test_metrics_tokens_per_finding() -> None:
    calls = (ModelCallRow("ok", 1, 100, 10),)
    m = compute_metrics(_snap(model_calls=calls, supported_findings=2, supported_with_refs=2))
    assert m["tokens_per_supported_finding"] == pytest.approx(110 / 2)


def test_metrics_gpu_and_time() -> None:
    s = _snap(
        wall_s=100.0,
        paused_s=20.0,
        gpu_samples=10,
        gpu_covered=8,
        gpu_max_temp=86.0,
        gpu_max_vram=28000,
        gpu_max_power=400,
        gpu_thermal_holds=0,
    )
    m = compute_metrics(s)
    assert m["active_s"] == pytest.approx(80.0)
    assert m["gpu_sample_coverage"] == pytest.approx(0.8)
    assert m["gpu_max_temp_c"] == 86.0
    assert m["gpu_thermal_holds"] == 0


def test_metrics_unknown_usage() -> None:
    calls = (ModelCallRow("ok", 1), ModelCallRow("ok", 1, 10, 5))
    s = _snap(model_calls=calls, unknown_usage_calls=1)
    m = compute_metrics(s)
    assert m["unknown_usage_calls"] == 1
    assert m["unknown_usage_rate"] == pytest.approx(0.5)


def test_metrics_assess_support_rate() -> None:
    s = _snap(assess_claim_total=5, assess_supported=3, assess_partially_supported=1, assess_not_supported=1)
    m = compute_metrics(s)
    assert m["assessments_claims_total"] == 5
    assert m["assess_supported_rate"] == pytest.approx(3 / 5)


def test_metrics_state_stop_reason_passthrough() -> None:
    m = compute_metrics(_snap(state="failed", stop_reason="budget_exhausted"))
    assert m["state"] == "failed"
    assert m["stop_reason"] == "budget_exhausted"


# ---------------------------------------------------------------------------
# export — CSV + Markdown, unsuccessful runs NOT omitted, variability
# ---------------------------------------------------------------------------


def _row_for(snap: RunSnapshot, *, topic_version: int, repeated: bool, repeat_index: int) -> dict:
    return export.run_row(snap, topic_version=topic_version, repeated=repeated, repeat_index=repeat_index)


def test_run_row_includes_fingerprint_and_usage() -> None:
    s = _snap(
        server_fingerprint="fp-123",
        profile_model_id="qwen3.8-27b",
        suite_version="t7.1/4",
        budget={"max": 100000},
        spent={"max_tokens": 4321},
    )
    row = _row_for(s, topic_version=3, repeated=False, repeat_index=0)
    assert row["server_fingerprint"] == "fp-123"
    assert row["profile_model_id"] == "qwen3.8-27b"
    assert row["suite_version"] == "t7.1/4"
    assert row["budget_max_tokens"] == 100000
    assert row["spent_max_tokens"] == 4321
    assert row["topic_version"] == 3


def test_csv_roundtrip_unsuccessful_included(tmp_path: Path) -> None:
    ok = _snap(state="completed")
    failed = _snap(
        run_id="r2",
        state="failed",
        stop_reason="budget_exhausted",
        model_calls=(ModelCallRow("invalid_output", 1, 10, 5),),
    )
    rows = [
        _row_for(ok, topic_version=3, repeated=True, repeat_index=0),
        _row_for(failed, topic_version=3, repeated=True, repeat_index=1),
    ]
    p = export.write_csv(rows, tmp_path / "out.csv")
    with p.open(encoding="utf-8") as f:
        data = list(csv.DictReader(f))
    # BOTH runs present (unsuccessful not omitted, §23.3)
    assert len(data) == 2
    assert data[0]["state"] == "completed"
    assert data[1]["state"] == "failed"
    assert data[1]["stop_reason"] == "budget_exhausted"
    # metric columns present
    assert "quote_verified_rate" in data[0]
    assert "invalid_output_rate" in data[0]


def test_markdown_has_caveats_and_fingerprints(tmp_path: Path) -> None:
    s = _snap(server_fingerprint="fp-1", profile_model_id="qwen3.8-27b", suite_version="t7.1/4")
    rows = [_row_for(s, topic_version=2, repeated=False, repeat_index=0)]
    p = export.write_markdown(
        tmp_path / "r.md",
        topic_version=2,
        code_revision="abc1234",
        rows=rows,
    )
    text = p.read_text(encoding="utf-8")
    assert "abc1234" in text
    assert "fp-1" in text
    assert "qwen3.8-27b" in text
    # §23.3 caveats present
    assert "objective truth" in text
    assert "not prove deterministic" in text.replace("**", "")


def test_markdown_repeated_reports_variability(tmp_path: Path) -> None:
    a = _snap(run_id="r1", state="completed", model_calls=(ModelCallRow("ok", 1, 100, 10),))
    b = _snap(run_id="r2", state="completed", model_calls=(ModelCallRow("ok", 1, 200, 20),))
    rows = [
        _row_for(a, topic_version=3, repeated=True, repeat_index=0),
        _row_for(b, topic_version=3, repeated=True, repeat_index=1),
    ]
    p = export.write_markdown(tmp_path / "v.md", topic_version=3, code_revision="rev", rows=rows)
    text = p.read_text(encoding="utf-8")
    assert "repeat 0" in text or "repeat_index" in text or "per-repeat" in text
    assert "mean" in text.lower()
    assert "spread" in text.lower()


def test_markdown_nonclean_outcome_listed(tmp_path: Path) -> None:
    failed = _snap(run_id="r2", state="failed", stop_reason="budget_exhausted")
    rows = [_row_for(failed, topic_version=3, repeated=False, repeat_index=0)]
    p = export.write_markdown(tmp_path / "f.md", topic_version=3, code_revision="rev", rows=rows)
    text = p.read_text(encoding="utf-8")
    assert "Non-clean outcomes" in text
    assert "budget_exhausted" in text


def test_write_reports_creates_both(tmp_path: Path) -> None:
    s = _snap()
    rows = [_row_for(s, topic_version=1, repeated=False, repeat_index=0)]
    csv_p, md_p = export.write_reports(tmp_path, topic_version=1, code_revision="rev", rows=rows)
    assert csv_p.is_file() and md_p.is_file()
    assert csv_p.suffix == ".csv" and md_p.suffix == ".md"


def test_metric_key_sets_disjoint_and_cover() -> None:
    # a key must not be in two buckets (would double-render)
    overlap = (
        (metrics.INT_KEYS & metrics.FLOAT_KEYS)
        | (metrics.INT_KEYS & metrics.RATE_KEYS)
        | (metrics.FLOAT_KEYS & metrics.RATE_KEYS)
    )
    assert overlap == frozenset()
    # every computed metric is either a key-set member, a metadata col, or a known passthrough
    m = compute_metrics(_snap())
    known_meta = {"state", "stop_reason"}
    accounted = metrics.INT_KEYS | metrics.FLOAT_KEYS | metrics.RATE_KEYS | known_meta
    assert accounted <= set(m.keys())


# ---------------------------------------------------------------------------
# run._eval_engine — collection must target the DB the runs live in
# ---------------------------------------------------------------------------


def test_eval_engine_explicit_url_wins_over_env(monkeypatch) -> None:
    """An operator-named DB (e.g. a packaged stack's internal-only PG) must
    be used verbatim — never shadowed by the host's AGORA_DATABASE_URL, which
    is the bug behind the §23.1 collect crash (`run not found`: harness read
    the dev DB while runs lived in the packaged DB)."""
    monkeypatch.setenv("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")
    eng = run_module._eval_engine("postgresql+asyncpg://agora:secret@postgres:5432/agora")
    # the EXACT operator URL (incl. password) must win — not the host's env
    assert (eng.url.host, eng.url.port, eng.url.database) == ("postgres", 5432, "agora")
    assert eng.url.password == "secret"
    assert eng.pool.__class__.__name__ == "NullPool"


def test_eval_engine_fallback_uses_settings(monkeypatch) -> None:
    """No explicit URL: fall back to the host settings' AGORA_DATABASE_URL
    (env > .env > default), NullPool as make_engine does."""
    monkeypatch.setenv("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")
    eng = run_module._eval_engine(None)
    assert (eng.url.host, eng.url.port, eng.url.database) == ("127.0.0.1", 5435, "agora")
    assert eng.url.password == "agora"
    assert eng.pool.__class__.__name__ == "NullPool"


def test_code_revision_prefers_pinned_env(monkeypatch) -> None:
    """§23.3: AGORA_EVAL_CODE_REVISION pins the tree the worker image actually
    carried, overriding host HEAD (v6 hit this: collect saw a mid-round docs
    commit while the image ran an older code tree)."""
    monkeypatch.setenv("AGORA_EVAL_CODE_REVISION", "45dea27")
    assert run_module._code_revision() == "45dea27"


def test_code_revision_ignores_blank_env(monkeypatch) -> None:
    """A blank pin is treated as unset (falls through to the HEAD probe,
    which returns a non-empty short SHA or 'unknown' — never '')."""
    monkeypatch.setenv("AGORA_EVAL_CODE_REVISION", "   ")
    assert run_module._code_revision().strip() != ""


# --- §19.2 GPU-coverage note (ADR-0049 degrade contract) --------------------
# ADR-0049: when NVML is unavailable the worker records no gpu_samples; the
# report MUST state that explicitly (never read as "monitoring passed").


def test_gpu_coverage_note_zero_samples_is_explicit_not_observed():
    snap = _snap(gpu_samples=0, gpu_covered=0)
    note = export.gpu_coverage_note([snap])
    assert "NOT OBSERVED" in note
    assert "must not be read as monitoring passing" in note
    assert "§19.2" in note


def test_gpu_coverage_note_uses_per_run_coverage_when_observed():
    a = _snap(run_id="aaaaaaaa-0000-0000-0000-000000000001", gpu_samples=10, gpu_covered=8)
    b = _snap(run_id="bbbbbbbb-0000-0000-0000-000000000002", gpu_samples=5, gpu_covered=5)
    note = export.gpu_coverage_note([a, b])
    assert "NOT OBSERVED" not in note
    assert "aaaaaaaa 8/10 (80%)" in note
    assert "bbbbbbbb 5/5 (100%)" in note


def test_gpu_coverage_note_mixed_marks_missing_runs():
    a = _snap(run_id="aaaaaaaa-0000-0000-0000-000000000001", gpu_samples=4, gpu_covered=4)
    b = _snap(run_id="bbbbbbbb-0000-0000-0000-000000000002", gpu_samples=0, gpu_covered=0)
    note = export.gpu_coverage_note([a, b])
    assert "1 run(s) NOT OBSERVED (zero samples)" in note
    assert "aaaaaaaa 4/4 (100%)" in note


def test_gpu_coverage_note_empty_snapshots_states_no_runs():
    note = export.gpu_coverage_note([])
    assert "NOT OBSERVED" in note and "no runs" in note
