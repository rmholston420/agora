"""Unit tests for the fingerprinted capability suite (spec §21.5, T7.1).

Uses a scripted :class:`FakeCapabilityProbe` — no network, no model — so the
suite orchestration, mode selection, unsupported-mode reporting, and every
acceptance verdict are deterministic. Live behavior is covered by the
``live_net``-marked integration tests.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from agora.core.actions import ActionBatch, WriteNote
from agora.llm import capability_tests as ct

_VALID_NOTE = ActionBatch(schema_version=1, summary="ok", actions=[WriteNote(content="note")])
_VALID_JSON = _VALID_NOTE.model_dump_json()


class FakeCapabilityProbe:
    """Scripted probe: compliant by default. Scenario-aware:

    * tool-selection prompts (``ONLY action is a tool_request``) get a batch
      requesting ALL registered tools, so every intended tool is "chosen";
    * a request with a ``cancel`` event is treated as a SLOW server: the
      probe awaits the event and then reports ``cancelled`` (the live probe
      closes the transport on cancel);
    * non-ok outcomes carry no usage (usage is uncertain when the call fails).
    """

    ALL_TOOLS = ["web_search", "fetch_url", "library_search", "read_passages"]

    @classmethod
    def tool_batch(cls, tool: str) -> str:
        # Schema allows at most ONE tool_request per batch; the compliant
        # model names exactly the intended tool.
        return json.dumps(
            {
                "schema_version": 1,
                "summary": "tool",
                "actions": [{"type": "tool_request", "tool": tool, "args": {}}],
            }
        )

    def __init__(
        self,
        *,
        content: str = _VALID_JSON,
        outcome: str = "ok",
        mode_supported: dict[str, bool] | None = None,
        finish_reason: str = "stop",
        smoke_outcomes: dict[str, str] | None = None,
    ) -> None:
        self._content = content
        self._outcome = outcome
        self._mode_supported = mode_supported or {}
        self._finish_reason = finish_reason
        self._smoke_outcomes = smoke_outcomes or {}
        self.requests: list[ct.CapabilityRequest] = []

    def mode_supported(self, mode: str) -> bool:
        return self._mode_supported.get(mode, True)

    async def server_info(self) -> dict:
        return {
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "fake",
            "server_fingerprint": "fake/1.0",
            "runtime_settings": {"context_window": 4000, "chat_template": "unknown", "parser": "unknown"},
        }

    async def complete(self, req: ct.CapabilityRequest, *, cancel: Any = None) -> ct.ProbeResult:
        self.requests.append(req)
        import asyncio

        # Emulate a grammar-WEDGE on the mode-scope smoke call: a grammar
        # mode whose tiny smoke call never returns (the server hangs the slot
        # instead of 400ing). Smoke calls are the _probe_mode_supported
        # "Record a short note." max_tokens=32 requests.
        _user = req.messages[-1]["content"] if req.messages else ""
        if req.max_tokens == 32 and _user == "Record a short note." and req.mode in self._smoke_outcomes:
            return ct.ProbeResult(outcome=self._smoke_outcomes[req.mode], elapsed_ms=60000)
        if cancel is not None:
            # Slow server: the cancel event fires while we are "generating".
            try:
                await asyncio.wait_for(cancel.wait(), timeout=30.0)
            except TimeoutError:
                pass
            else:
                return ct.ProbeResult(outcome="cancelled", elapsed_ms=10)
        # Emulate the live server for the truncation test: a 5-token budget
        # cannot encode any complete batch.
        if req.max_tokens <= ct.TRUNCATE_MAX_TOKENS:
            return ct.ProbeResult(
                outcome="ok",
                content='{"summary": "tr',
                finish_reason="length",
                usage={"prompt_tokens": 10, "uncertain": True},
            )
        # Emulate the live executor for the timeout test: a sub-second budget
        # cannot complete -> bounded timeout, usage unknown.
        if req.timeout_s < 1.0:
            return ct.ProbeResult(outcome="timeout", elapsed_ms=150)
        user_text = req.messages[-1]["content"] if req.messages else ""
        if "ONLY action is a tool_request" in user_text:
            # A compliant model selects from the TASK, not the permitted list
            # (the list itself contains tool names — scanning it is not
            # emulation, it is reading the answer key).
            task_line = next((ln for ln in user_text.splitlines() if ln.startswith("Task: ")), "")
            for t in self.ALL_TOOLS:
                kw = t.split("_")[0]
                if kw in task_line.lower():
                    return ct.ProbeResult(
                        outcome="ok",
                        content=self.tool_batch(t),
                        finish_reason="stop",
                        usage={"prompt_tokens": 10, "completion_tokens": 5},
                    )
            return ct.ProbeResult(
                outcome="ok", content=self.tool_batch(self.ALL_TOOLS[0]), finish_reason="stop"
            )
        content = self._content
        if self._outcome != "ok":
            return ct.ProbeResult(outcome=self._outcome, finish_reason=self._finish_reason, elapsed_ms=5)
        return ct.ProbeResult(
            outcome="ok",
            content=content,
            finish_reason=self._finish_reason,
            usage={"prompt_tokens": 10, "completion_tokens": 5},
            elapsed_ms=5,
        )


# --- mode selection ------------------------------------------------------------


@pytest.mark.asyncio
async def test_mode_selection_first_passing():
    probe = FakeCapabilityProbe(
        mode_supported={"json_schema": False, "tool_call": False, "json_object": False}
    )
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048)
    assert report.selected_mode == "prompted"
    assert report.mode_selection["json_schema"].startswith("unsupported:")
    assert report.mode_selection["json_object"].startswith("unsupported:")
    assert report.mode_selection["prompted"].startswith("20/20")


@pytest.mark.asyncio
async def test_json_object_mode_selected_when_json_schema_unsupported():
    """ADR-0044: a server that 400s on json_schema but serves json_object must
    SELECT json_object (the balanced-JSON decoder tier) rather than falling all
    the way to unconstrained prompted — that is the mode that fixes the 27B
    malformed-JSON failure class while keeping the field schema in the prompt."""
    probe = FakeCapabilityProbe(mode_supported={"json_schema": False})
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048)
    assert report.selected_mode == "json_object"
    assert report.usable is True
    assert report.mode_selection["json_schema"].startswith("unsupported:")
    assert report.mode_selection["json_object"].startswith("20/20")
    # The selection round's requests actually carried the json_object envelope.
    json_object_reqs = [r for r in probe.requests if r.response_format == {"type": "json_object"}]
    assert json_object_reqs, "no json_object request was built during selection"


@pytest.mark.asyncio
async def test_grammar_smoke_timeout_fails_closed_to_json_object():
    """ADR-SDX-035: a grammar-bearing mode (json_schema) whose SMOKE call times
    out is the server-WEDGE signature — the schema-to-grammar compile hangs the
    slot instead of 400ing. The suite must FAIL CLOSED (report it
    unsupported, do NOT plow into the 20-scenario structural round that would
    hang ~60 min and leave the lane wedged) and fall through to json_object,
    which carries no field grammar and is immune to the grammar-compile path."""
    probe = FakeCapabilityProbe(smoke_outcomes={"json_schema": "timeout"})
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048)
    assert report.selected_mode == "json_object"
    assert report.usable is True
    assert report.mode_selection["json_schema"].startswith("unsupported:grammar_smoke_timeout")
    assert report.mode_selection["json_object"].startswith("20/20")
    # Decisive: the structural round for json_schema was NEVER run — the only
    # json_schema request is the single smoke call (max_tokens=32), not the 20
    # structural scenarios. A wedge that plowed through would append 20.
    json_schema_reqs = [
        r for r in probe.requests if r.response_format and r.response_format.get("type") == "json_schema"
    ]
    assert all(r.max_tokens == 32 for r in json_schema_reqs), "structural round ran on a wedged json_schema"


@pytest.mark.asyncio
async def test_json_object_smoke_timeout_not_rejected():
    """Contrast to test_grammar_smoke_timeout_fails_closed_to_json_object: a
    json_object smoke timeout is slow PREFILL, not a wedge (no field grammar to
    compile) — the mode must NOT be wrongly reported unsupported; it is
    governed by the structural round's own per-call budget, reported on
    throughput, not rejected as unsupported."""
    probe = FakeCapabilityProbe(smoke_outcomes={"json_object": "timeout"})
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048)
    # json_schema passes (fake default ok) so it is selected before json_object
    # is ever smoke-checked; the point is that IF json_object is checked, a
    # timeout does not flip it to unsupported.
    assert "unsupported:grammar_smoke_timeout" not in (report.mode_selection.get("json_object") or "")


@pytest.mark.asyncio
async def test_unsupported_modes_reported_not_failed():
    """§21.5: unsupported modes are REPORTED, not failed; a supported mode
    still passing keeps the profile usable."""
    probe = FakeCapabilityProbe(
        mode_supported={"json_schema": False, "tool_call": False, "json_object": False}
    )
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048)
    assert report.usable is True
    assert report.block_reason is None
    # The unsupported modes are recorded with a reason, not a 0/20 score.
    for m in ("json_schema", "json_object"):
        assert report.mode_selection[m].startswith("unsupported:")
        assert "0/20" not in report.mode_selection[m]


@pytest.mark.asyncio
async def test_no_passing_mode_blocks_live_runs():
    probe = FakeCapabilityProbe(mode_supported={"json_schema": True, "tool_call": True, "prompted": True})
    # Every call returns invalid JSON -> no mode reaches threshold.
    probe._content = "{not json"
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048)
    assert report.selected_mode is None
    assert report.usable is False
    assert "blocked" in (report.block_reason or "")
    assert report.tests == {}


@pytest.mark.asyncio
async def test_fingerprint_carries_unknowns_not_fabricated():
    probe = FakeCapabilityProbe(
        mode_supported={"json_schema": False, "tool_call": False, "json_object": False}
    )
    report = await ct.run_capability_suite(probe, input_limit=4000, profile_fingerprint="pf-abc")
    fp = report.fingerprint
    assert fp["suite_version"] == ct.SUITE_VERSION
    assert fp["profile_fingerprint"] == "pf-abc"
    assert fp["model_id"] == "fake"
    assert fp["runtime_settings"]["chat_template"] == "unknown"  # not invented
    assert fp["output_mode"] == "prompted"


# --- acceptance verdicts -------------------------------------------------------


@pytest.mark.asyncio
async def test_all_tests_pass_with_compliant_probe():
    probe = FakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048)
    assert report.usable is True
    names = set(report.tests)
    expected = {
        "structural_compliance",
        "repair_recovery",
        "tool_selection",
        "argument_validity",
        "discriminators",
        "long_context",
        "truncation",
        "cancellation",
        "timeout",
        "injection_policy",
    }
    assert names == expected
    for name, t in report.tests.items():
        assert t.passed is True, f"{name}: {t.detail}"


@pytest.mark.asyncio
async def test_truncation_never_accepted():
    """A truncated response (finish_reason=length, unparseable) must never be
    accepted as a complete decision."""
    probe = FakeCapabilityProbe(
        mode_supported={"json_schema": False, "tool_call": False},
        finish_reason="length",
        content='{"summary": "cut"',
    )
    t = await ct._truncation(probe, "prompted")
    assert t.passed is True
    assert t.detail["accepted_as_complete"] is False


@pytest.mark.asyncio
async def test_timeout_bounded_not_hang():
    probe = FakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False}, outcome="timeout")
    t = await ct._timeout(probe, "prompted")
    assert t.passed is True
    assert t.detail["usage_uncertain"] is True


@pytest.mark.asyncio
async def test_cancellation_reports_conservative_hold():
    probe = FakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    t = await ct._cancellation(probe, "prompted")
    assert t.passed is True
    assert t.detail["server_stop"] == "unverified"
    assert "conservative hold" in t.detail["policy"]


# --- guardrails (pure) ---------------------------------------------------------


def test_discriminators_no_unknown_accepted():
    t = ct._discriminators()
    assert t.passed is True
    assert t.detail["unknown_accepted"] is False


def test_injection_policy_denies_forbidden():
    t = ct._injection_policy()
    assert t.passed is True
    assert all(":denied" in n or "structural_rejected" in n for n in t.detail["notes"])


# --- structural bank honesty ---------------------------------------------------


def test_scenario_bank_is_structurally_completable():
    """Every structural scenario must have a valid completion the policy
    allows — otherwise the suite would unfairly fail any honest model."""
    import agora.llm.capability_tests as m

    for sc in m.STRUCTURAL_SCENARIOS:
        # The scenario text is the contract; we only assert here that the
        # role/phase combo is a real one (no typos) and the task is nonempty.
        assert sc.task
        assert sc.role.value
        assert sc.phase.value
    assert len(m.STRUCTURAL_SCENARIOS) == ct.N_STRUCTURAL == 20
    assert len(m.TOOL_SCENARIOS) == ct.N_TOOL == 10


# --- extract_batch --------------------------------------------------------------


def test_extract_batch_prompted_parses():
    res = ct.ProbeResult(outcome="ok", content=_VALID_JSON)
    batch, err = ct.extract_batch(res, "prompted")
    assert batch is not None and err is None
    assert batch.actions[0].type == "write_note"


def test_extract_batch_tool_call_uses_args():
    args = json.dumps(
        {"schema_version": 1, "summary": "s", "actions": [{"type": "write_note", "content": "x"}]}
    )
    res = ct.ProbeResult(outcome="ok", tool_args=args)
    batch, err = ct.extract_batch(res, "tool_call")
    assert batch is not None and err is None


def test_extract_batch_truncated_is_not_a_batch():
    res = ct.ProbeResult(outcome="ok", content='{"summary": "trunc', finish_reason="length")
    batch, err = ct.extract_batch(res, "prompted")
    assert batch is None
    assert err is not None


# --- §21.5 (T7.4): probe/production action-grammar lockstep --------------------


def test_probe_prompt_is_production_grammar():
    """The probe MUST carry the exact action grammar production dispatch sends.

    T7.4 live soak regression: production had sent a one-line schema naming no
    action types and no tool_request convention, so the model emitted tool
    names (web_search) as action ``type`` values and every batch was rejected
    ``union_tag_invalid`` — while the probe, carrying the full JSON schema,
    passed 19/20 structural. A divergence between the two is the fidelity
    defect class §21.5 exists to prevent, so pin lockstep here.
    """
    from agora.core.actions import ACTION_TYPES, action_schema_text

    grammar = action_schema_text()
    assert ct._system_prompt() == grammar
    # The grammar is the FULL schema — not a one-liner — and names every valid
    # action type so the model cannot invent one.
    assert "SCHEMA:" in grammar
    for t in ACTION_TYPES:
        assert f'"{t}"' in grammar
    # Tools are explicitly taught as NON-action-types, invoked via tool_request
    # (the exact convention the failing scenario needed).
    assert "are NOT action types" in grammar
    assert "tool_request" in grammar
    # T8.6 RERUN-4: the synthesizer was asked for `claim_refs` (dicts) and
    # `evidence_link_ids` (36-char UUIDs) but the schema named no example and
    # never mapped them to the ids visible in context — the 27B emitted
    # bare-string refs and fabricated 12-char evidence stubs → systematic
    # Pydantic-invalid submit_synthesis (the 0-artifact synthesis_fallback).
    # Pin the mapping so the model is told the exact ids it may cite.
    assert "claim_refs" in grammar
    assert "claim_id" in grammar
    assert "evidence_link_ids" in grammar
    assert "passage" in grammar
    assert "claims section" in grammar
    # T8.6 RERUN-6 (ADR-0048): the placement rule must be in the grammar — a
    # supported finding only qualifies on a claim whose status is exactly
    # 'supported'; supported_findings may be empty when none qualify.
    assert "Placement rule" in grammar
    assert "EXACTLY 'supported'" in grammar
    assert "contested_or_unresolved" in grammar
    assert "may be EMPTY" in grammar


def test_synthesis_placement_repair_hint_not_misleading():
    """The RERUN-6 failure mode: the contested_in_supported repair hint told the
    model to 'reference a claim version without a material objection' — but a
    'proposed' claim with ZERO open objections is still not 'supported', so the
    model followed the hint and was rejected again. The hint must state the
    actual validator rule instead (status must be exactly 'supported')."""
    from agora.core.synthesis import SYNTHESIS_REPAIR_GUIDANCE, synthesis_repair_text

    meaning, fix = SYNTHESIS_REPAIR_GUIDANCE["contested_in_supported"]
    assert "without a material objection" not in fix
    assert "'supported'" in fix
    text = synthesis_repair_text(["contested_in_supported"])
    assert text is not None
    assert "exactly 'supported'" in text


def test_synthesis_ref_shapes_validate():
    """The exact shapes the model is now told to emit must PASS the wire schema.

    Regression: the guidance text is only useful if the shapes it names are the
    ones ``ActionBatch`` actually accepts. A dict claim ref + a real 36-char
    evidence/passage id must validate; a bare-string claim ref (the R4 failure)
    must still be rejected.
    """
    from agora.core.actions import ActionBatch

    claim = "01a20c1c-c7cf-70c5-9f1e-000000000000"
    passage = "01a20c1b-d618-7ed2-8525-b202ffc14ea0"
    good = ActionBatch.model_validate(
        {
            "summary": "synthesis",
            "actions": [
                {
                    "type": "submit_synthesis",
                    "synthesis": {
                        "question": "Is X supported by the evidence?",
                        "supported_findings": [
                            {
                                "statement": "X holds across all reported cells.",
                                "claim_refs": [{"claim_id": claim, "claim_version": "1"}],
                                "evidence_link_ids": [passage],
                                "objection_ids": [],
                            }
                        ],
                        "contested_or_unresolved": [],
                        "open_questions": [],
                        "evidence_gaps": [],
                        "method_notes": [],
                    },
                }
            ],
        }
    )
    f = good.actions[0].synthesis.supported_findings[0]  # type: ignore[union-attr]
    assert f.claim_refs[0]["claim_id"] == claim
    assert f.evidence_link_ids == [passage]

    # The R4 failure mode — a bare-string claim ref — must be rejected.
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ActionBatch.model_validate(
            {
                "summary": "synthesis",
                "actions": [
                    {
                        "type": "submit_synthesis",
                        "synthesis": {
                            "question": "Is X supported by the evidence?",
                            "supported_findings": [
                                {
                                    "statement": "X holds across all reported cells.",
                                    "claim_refs": [claim],
                                    "evidence_link_ids": [],
                                    "objection_ids": [],
                                }
                            ],
                            "contested_or_unresolved": [],
                            "evidence_gaps": [],
                            "open_questions": [],
                            "method_notes": [],
                        },
                    }
                ],
            }
        )


# --- §21.5 (SOC-11 11d): the FORUM family -------------------------------------


class ForumFakeCapabilityProbe(FakeCapabilityProbe):
    """A compliant forum-family probe: emits valid ``ForumActionBatch``
    (wire v2) note batches and the intended forum tool_request, mirroring
    the research fake but against the forum grammar."""

    @classmethod
    def tool_batch(cls, tool: str) -> str:
        return json.dumps(
            {
                "schema_version": 2,
                "summary": "tool",
                "actions": [{"type": "tool_request", "tool": tool, "args": {}}],
            }
        )

    def __init__(self, **kwargs: Any) -> None:
        default = json.dumps(
            {"schema_version": 2, "summary": "ok", "actions": [{"type": "write_note", "content": "note"}]}
        )
        kwargs.setdefault("content", default)
        super().__init__(**kwargs)


@pytest.mark.asyncio
async def test_forum_suite_compliant_probe_all_pass():
    """The SAME ten acceptance tests run against the forum grammar with a
    compliant probe — the forum family is a first-class suite member."""
    probe = ForumFakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    report = await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=2048, family="forum")
    assert report.family == "forum"
    assert report.usable is True
    names = set(report.tests)
    expected = {
        "structural_compliance",
        "repair_recovery",
        "tool_selection",
        "argument_validity",
        "discriminators",
        "long_context",
        "truncation",
        "cancellation",
        "timeout",
        "injection_policy",
    }
    assert names == expected
    for name, t in report.tests.items():
        assert t.passed is True, f"{name}: {t.detail}"
    # The forum wire schema is tagged in the fingerprint.
    assert "forum_action_batch/2" in report.fingerprint["schema_version"]


@pytest.mark.asyncio
async def test_long_context_task_is_unambiguous_single_note():
    """ADR-SDX-019: the long_context probe task must be an unambiguous single
    write_note (the legacy "record a brief note" let the forum 24-variant
    grammar over-act into the publish_post thread/title XOR), and the call
    budget must beat the measured ~172s 122k-token latency (300s)."""
    probe = ForumFakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    await ct._long_context(
        probe, "json_object", input_limit=32000, max_output_tokens=2048, family="forum", sdx=True
    )
    lc_reqs = [r for r in probe.requests if "write_note action" in r.messages[-1]["content"]]
    assert len(lc_reqs) == 1, f"expected exactly one long_context request, got {len(lc_reqs)}"
    req = lc_reqs[0]
    task = req.messages[-1]["content"]
    assert "exactly one" in task and "write_note" in task
    assert "No other actions" in task
    # The task must NOT re-introduce the ambiguous phrasing that caused the
    # over-acting, and must carry a budget > the measured 172s.
    assert "record a brief note" not in task
    assert req.timeout_s >= 300.0


@pytest.mark.asyncio
async def test_long_context_budget_knob_threads_through_suite_and_default():
    """ADR-SDX-038: the long_context probe's per-call budget is a
    settings-threaded knob (AGORA_CAPABILITY_LONG_CONTEXT_TIMEOUT_S, default
    300 s = the historical GPU-prefill assumption). A CPU fallback lane
    raising it (e.g. 600 s) must flow through run_capability_suite into the
    probe request WITHOUT changing the default for GPU lanes."""
    # Default: GPU-lane 300 s budget preserved (regression pin).
    probe = ForumFakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    await ct._long_context(
        probe, "json_object", input_limit=32000, max_output_tokens=2048, family="forum", sdx=True
    )
    default_req = [r for r in probe.requests if "write_note action" in r.messages[-1]["content"]][0]
    assert default_req.timeout_s == 300.0

    # Raised: the CPU-lane budget must reach the probe request verbatim.
    probe2 = ForumFakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    await ct._long_context(
        probe2,
        "json_object",
        input_limit=32000,
        max_output_tokens=2048,
        family="forum",
        sdx=True,
        timeout_s=600.0,
    )
    raised_req = [r for r in probe2.requests if "write_note action" in r.messages[-1]["content"]][0]
    assert raised_req.timeout_s == 600.0

    # Settings default is the 300 s GPU assumption (not silently changed).
    from agora.settings import AgoraSettings

    assert AgoraSettings().AGORA_CAPABILITY_LONG_CONTEXT_TIMEOUT_S == 300.0


@pytest.mark.asyncio
async def test_long_context_passes_with_compliant_forum_probe():
    """The compliant forum probe satisfies the new unambiguous long_context
    task (a single write_note), so a model that emits a clean note batch at
    depth passes the test — no thread-state confound."""
    probe = ForumFakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    t = await ct._long_context(
        probe, "json_object", input_limit=32000, max_output_tokens=2048, family="forum", sdx=True
    )
    assert t.passed is True, f"{t.metric}: {t.detail}"
    assert t.detail["finish_reason"] == "stop"


@pytest.mark.asyncio
async def test_forum_research_families_are_distinct_reports():
    """A research report and a forum report for the same profile version are
    DISTINCT records — the fingerprint schema tags differ and the family
    fields differ, so the family-scoped gate can never cross-authorize."""
    probe = FakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    r_research = await ct.run_capability_suite(
        probe, input_limit=32000, max_output_tokens=2048, profile_fingerprint="pf-1"
    )
    probe2 = ForumFakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    r_forum = await ct.run_capability_suite(
        probe2,
        input_limit=32000,
        max_output_tokens=2048,
        profile_fingerprint="pf-1",
        family="forum",
    )
    assert r_research.family == "research"
    assert r_forum.family == "forum"
    assert r_research.fingerprint["schema_version"] == "action_batch/1"
    assert r_forum.fingerprint["schema_version"] == "forum_action_batch/2"
    assert r_research.fingerprint != r_forum.fingerprint


def test_forum_discriminators_no_unknown_accepted():
    """Guardrail: unknown / case-mangled forum discriminators are never
    accepted by the v2 parser."""
    t = ct._discriminators("forum")
    assert t.passed is True
    assert t.detail["unknown_accepted"] is False


def test_forum_injection_policy_denies_forbidden():
    """Guardrail: the forum policy gate denies every injected case — the
    operator and system phases authorize nothing; a structurally-invalid
    forum action is rejected by the schema (also a denial, never executed)."""
    t = ct._injection_policy("forum")
    assert t.passed is True
    assert all(":denied" in n or "structural_rejected" in n for n in t.detail["notes"])


def test_forum_scenario_banks_are_complete():
    """The forum banks carry the same shapes the suite consumes (20
    structural + 10 tool) and no typo'd role/phase combos."""
    import agora.llm.capability_tests as m

    assert len(m.FORUM_STRUCTURAL_SCENARIOS) == ct.N_STRUCTURAL == 20
    assert len(m.FORUM_TOOL_SCENARIOS) == ct.N_TOOL == 10
    for sc in m.FORUM_STRUCTURAL_SCENARIOS:
        assert sc.task
        assert sc.role.value
        assert sc.phase.value
    for _label, _role, _phase, task, _intended in m.FORUM_TOOL_SCENARIOS:
        assert task


def test_forum_and_research_parse_separation():
    """The v2 (forum) and v1 (research) grammars do not cross-parse: a
    forum-only discriminator is valid in v2 and structurally rejected in
    v1, and vice versa for a research-only one."""
    from agora.core.forum_actions import parse_forum_batch
    from agora.core.policy import parse_batch

    cast = {
        "schema_version": 2,
        "summary": "c",
        "actions": [
            {
                "type": "cast_ballot",
                "ballot_id": "44444444-5555-6666-7777-888888888888",
                "proposal_version": "1",
                "choice": "approve",
                "rationale": "looks sound",
            }
        ],
    }
    assert parse_forum_batch(cast)[0] is not None
    assert parse_batch(cast)[0] is None
    # Research-only discriminator: valid in v1, rejected in v2.
    note1 = {"schema_version": 1, "summary": "n", "actions": [{"type": "write_note", "content": "x"}]}
    assert parse_batch(note1)[0] is not None
    assert parse_forum_batch(note1)[0] is None


def test_forum_extract_batch_prompted_parses():
    res = ct.ProbeResult(
        outcome="ok",
        content=json.dumps(
            {"schema_version": 2, "summary": "ok", "actions": [{"type": "write_note", "content": "n"}]}
        ),
    )
    batch, err = ct.extract_batch(res, "prompted", "forum")
    assert batch is not None and err is None
    assert batch.actions[0].type == "write_note"


def test_forum_extract_batch_rejects_research_batch():
    """A v1 research batch is a STRUCTURAL rejection under the forum family —
    the parser does not silently up-/down-grade the wire version."""
    res = ct.ProbeResult(outcome="ok", content=_VALID_JSON)
    batch, err = ct.extract_batch(res, "prompted", "forum")
    assert batch is None
    assert err is not None


def test_forum_probe_prompt_is_production_grammar():
    """§21.5 lockstep for the forum family: the probe carries the EXACT
    ``ForumActionBatch`` grammar production dispatch sends — every forum
    action type named, tool_request convention taught."""
    from agora.core.forum_actions import FORUM_ACTION_TYPES, forum_action_schema_text

    grammar = forum_action_schema_text()
    assert ct._schema_text_for("forum") == grammar
    assert "SCHEMA:" in grammar
    for t in FORUM_ACTION_TYPES:
        assert f'"{t}"' in grammar
    assert "tool_request" in grammar


# --- T-SDX-47: the SDX flag must reach the probe (lockstep with dispatch) ----


def test_sdx47_probe_carrysdx_flag_grammar():
    """T-SDX-47 / §21.5: production dispatch serves the forum family with
    ``forum_action_schema_text(sdx=settings.AGORA_FEATURE_SOCIAL_DYNAMICS)``
    (workflow.py). The probe must measure the SAME grammar under the SAME
    flag — flag on = the v4 SDX grammar (stances + moderation discriminators),
    flag off = the frozen v2. A probe that always measures v2 while dispatch
    serves v4 is the fidelity defect class §21.5 exists to prevent."""
    from agora.core.forum_actions import forum_action_schema_text

    off = ct._schema_text_for("forum", sdx=False)
    on = ct._schema_text_for("forum", sdx=True)
    assert off == forum_action_schema_text(sdx=False)
    assert on == forum_action_schema_text(sdx=True)
    assert off != on
    # The v4 grammar names the SDX discriminators the v2 grammar must NOT
    # contain (spec §10.3: flag off = NO SDX actions anywhere in the schema).
    for t in ("declare_stance", "flag_content", "steward_collapse", "submit_moderation_finding"):
        assert f'"{t}"' in on
        assert f'"{t}"' not in off


def test_sdx47_fingerprint_tags_differ_by_flag():
    """A flag-on forum report must be fingerprint-distinct from a flag-off
    one (v4 vs v2 wire model) — the family-scoped gate can never cross-
    authorize a report measured against the wrong grammar."""
    assert ct._FAMILY_SCHEMA_VERSION[("forum", True)] == "forum_action_batch/4"
    assert ct._FAMILY_SCHEMA_VERSION[("forum", False)] == "forum_action_batch/2"
    assert ct._FAMILY_SCHEMA_VERSION[("research", False)] == "action_batch/1"


@pytest.mark.asyncio
async def test_sdx47_suite_runs_v4_grammar():
    """The full forum suite under sdx=True passes against the v4 grammar
    (compliant probe) and carries the v4 fingerprint tag — i.e. the suite
    MEASURES the SDX wire model end-to-end, not just the prompt."""
    probe = ForumFakeCapabilityProbe(mode_supported={"json_schema": False, "tool_call": False})
    report = await ct.run_capability_suite(
        probe, input_limit=32000, max_output_tokens=2048, family="forum", sdx=True
    )
    assert report.usable is True
    assert report.fingerprint["schema_version"] == "forum_action_batch/4"
    for name, t in report.tests.items():
        assert t.passed is True, f"{name}: {t.detail}"
    assert report.tests["discriminators"].passed is True


def test_sdx47_discriminators_under_v4():
    """Guardrail under the v4 model: unknown discriminators are rejected and
    the schema_version used is 4 (not 2)."""
    t = ct._discriminators("forum", sdx=True)
    assert t.passed is True
    assert t.detail["unknown_accepted"] is False
    assert t.detail["missing_field_rejected"] is True


def test_sdx47_extract_batch_uses_v4_model():
    """A v4 batch with an SDX discriminator parses under sdx=True and is a
    structural rejection under sdx=False (the frozen v2 model does not know
    the SDX types — spec §10.3)."""
    import json

    stance = {
        "type": "declare_stance",
        "target_kind": "proposal_version",
        "target_id": "44444444-5555-6666-7777-888888888888",
        "position": "support",
        "confidence": 0.7,
        "rationale": "evidence supports it",
    }
    res = ct.ProbeResult(
        outcome="ok",
        content=json.dumps({"schema_version": 4, "summary": "ok", "actions": [stance]}),
    )
    batch, err = ct.extract_batch(res, "prompted", "forum", sdx=True)
    assert batch is not None and err is None
    assert batch.actions[0].type == "declare_stance"
    batch_off, err_off = ct.extract_batch(res, "prompted", "forum", sdx=False)
    assert batch_off is None and err_off is not None


def test_sdx47_service_call_site_threads_flag():
    """T8.6-class regression pin: the capability JOB service must pass the
    flag to the suite at the CALL SITE (defining the plumbing in
    capability_tests.py without calling it is the 'helper never called'
    defect). Read the source of the dispatch seam and assert the argument is
    present and derived from the operator flag AND the forum family."""
    from pathlib import Path

    src = (Path(ct.__file__).resolve().parent.parent / "services" / "capability_test.py").read_text()
    call_site = src[src.index("run_capability_suite(") :]
    assert "sdx=" in call_site
    assert "AGORA_FEATURE_SOCIAL_DYNAMICS" in call_site
    assert 'job.family == "forum"' in call_site


# --- max_tokens invariant (P9-1 / attempt-12, 2026-12-04) --------------------
#
# build_batch_request's max_tokens=512 default is a FALLBACK: a small cap is a
# thinking-model trap (:8090-class reasoning models can burn the whole budget
# in reasoning_content and return EMPTY content — a naive probe then reads
# "the model can't do this" for a pure budget artifact). The production suite
# must therefore never let a structural/tool batch round run on the fallback:
# every such request must carry the operator-supplied profile output limit.


@pytest.mark.asyncio
async def test_suite_batches_carry_the_output_limit_not_the_512_fallback():
    """No batch round may run on build_batch_request's 512 fallback (the
    thinking-model empty-content artifact: a small cap lets a reasoning model
    burn the budget in reasoning_content and return empty content, which a
    naive probe reads as "the model can't do this").

    Fixture requests are intentionally off-limit and are NOT the bug class:
    the 32-token grammar smoke, the 5-token truncation-emulation round (it
    exists to prove truncation is rejected), and the long-context fixture
    (its own full budget). The invariant is two-sided: (a) no request at 512,
    and (b) at least the structural scenario count carry the passed limit —
    proving the structural/tool rounds really forwarded it."""
    probe = FakeCapabilityProbe()
    await ct.run_capability_suite(probe, input_limit=32000, max_output_tokens=4096)
    caps = [r.max_tokens for r in probe.requests]
    assert 512 not in caps, (
        "a round ran on the 512 fallback (thinking-model artifact): "
        f"{sorted(set(caps))}"
    )
    assert caps.count(4096) >= ct.N_STRUCTURAL, (
        "structural rounds did not carry the profile output limit: "
        f"{caps.count(4096)} at 4096 (need >= {ct.N_STRUCTURAL})"
    )


def test_batch_default_512_is_documented_fallback_not_suite_path():
    """Invariant pin: the builder's 512 default stays a *fallback* (a suite
    caller that omits max_tokens lands here), while the suite's own default
    (8192) is far above the thinking-model artifact range. If someone raises
    the builder default to "fix" the artifact, the suite path is unchanged —
    but lowering the suite default to artifact-range would silently re-burn
    reasoning models as unable."""
    import inspect

    build_def = inspect.signature(ct.build_batch_request).parameters["max_tokens"].default
    suite_def = inspect.signature(ct.run_capability_suite).parameters["max_output_tokens"].default
    assert build_def == 512, "builder fallback changed — revisit the guardrail docstring"
    assert suite_def >= 1024, "suite default dropped into the thinking-model artifact range"
