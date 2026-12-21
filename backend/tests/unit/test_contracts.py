"""T1.2 acceptance (spec §7.4/§7.5/§8): contracts, envelopes, error codes.

- Every §7.5 event type has a typed payload model; payloads reject unknown
  fields and missing required fields (extra-forbid + required).
- Envelope serialization round-trips to the §7.4 JSON shape.
- Actions: discriminated `type`, unknown-field rejection, §8.3 batch
  constraints, §8.2 field limits, verdict/target validity.
- Error codes: machine-readable, stable, no ID leakage for unauthorized IDs.
- UUIDv7 validity and time-ordering scope.
"""

from __future__ import annotations

import datetime
import enum
import re
import typing
import uuid

import pytest
from pydantic import ValidationError

from agora.core import actions as act
from agora.core import errors as err
from agora.core import events as ev
from agora.core.ids import is_uuid7, new_id, timestamp_ms

# --- §7.5 catalog completeness ---------------------------------------------------


def test_catalog_has_all_required_event_types() -> None:
    required = {
        "room.created",
        "run.started",
        "run.phase_changed",
        "run.paused",
        "run.resumed",
        "run.step_requested",
        "run.step_finished",
        "run.completed",
        "run.failed",
        "run.awaiting_operator",
        "budget.reserved",
        "budget.settled",
        "budget.warning",
        "budget.exhausted",
        "activation.queued",
        "activation.started",
        "activation.context_built",
        "activation.completed",
        "activation.failed",
        "activation.cancelled",
        "activation.rejected_epoch",
        "model.requested",
        "model.responded",
        "model.output_invalid",
        "model.interrupted",
        "action.accepted",
        "action.rejected",
        "tool.requested",
        "tool.denied",
        "tool.completed",
        "tool.failed",
        "thread.created",
        "post.created",
        "post.published",
        "source.fetched",
        "source.access_granted",
        "passages.indexed",
        "claim.proposed",
        "claim.revised",
        "claim.withdrawn",
        "claim.status_changed",
        "evidence.linked",
        "evidence.verified",
        "objection.raised",
        "objection.resolution_requested",
        "objection.resolved",
        "assessment.recorded",
        "note.written",
        "operator.message",
        "operator.evidence_injected",
        "operator.agent_reassigned",
        "operator.model_changed",
        "synthesis.completed",
        "synthesis.partial_created",
        "system.thermal_hold",
        "system.thermal_resumed",
        "system.scheduling_held",
        "system.scheduling_released",
    }
    assert ev.required_event_types() >= required, (
        f"missing event types: {required - ev.required_event_types()}"
    )


@pytest.mark.parametrize("event_type", sorted(ev.EVENT_PAYLOAD_MODELS))
def test_every_payload_model_rejects_unknown_fields(event_type: str) -> None:
    model = ev.EVENT_PAYLOAD_MODELS[event_type]
    # Construct a minimally valid payload via the model, then reject an extra.
    valid = _minimal_payload(model)
    data = valid.model_dump()
    data["not_a_real_field"] = "x"
    with pytest.raises(ValidationError):
        model.model_validate(data)


def _minimal_payload(model: type) -> ev.BaseModel:
    """Build a valid instance for any payload model by filling required fields
    with plausible values of the right type (inspecting pydantic metadata,
    since field.annotation strips Annotated constraints)."""
    spec = model.model_fields
    data: dict[str, object] = {}
    for name, field in spec.items():
        if field.is_required():
            data[name] = _fill(field)
    return model.model_validate(data)


def _fill(field) -> object:
    ann = field.annotation
    origin = typing.get_origin(ann)
    args = typing.get_args(ann)
    # metadata (from Annotated) is the source of constraint truth
    meta = getattr(field, "metadata", None)
    meta = meta or ()
    patterns = [str(m.pattern) for m in meta if hasattr(m, "pattern") and m.pattern]
    if any("7[0-9a-f]" in pat for pat in patterns):
        return new_id()
    for pat in patterns:
        # ^(a|b|c)$ style: pick the first literal alternative
        if pat.startswith("^(") and pat.endswith(")$"):
            return pat[2:-2].split("|")[0]
        if (
            pat.startswith("^")
            and pat.endswith("$")
            and "0-9a-f" not in pat
            and re.fullmatch(r"\^[A-Za-z0-9_-]+\$", pat)
        ):
            return pat[1:-1]
    if ann is bool:
        return True
    if ann is int:
        ge = [m.ge for m in meta if hasattr(m, "ge") and m.ge is not None]
        return max(ge) if ge else 1
    if ann is float:
        return 1.0
    if ann is datetime.datetime:
        return datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.UTC)
    if ann is str:
        lens = [m.min_length for m in meta if getattr(m, "min_length", None)]
        return "x" * max(12, max(lens) if lens else 0)
    if origin is typing.Annotated or (origin is None and isinstance(ann, tuple)):
        base = args[0]
        return _fill_str(base)
    if origin is dict:
        return {"k": 1.0}
    if origin is list:
        item = args[0] if args else str
        return [_fill_str(item)]
    if isinstance(ann, type) and issubclass(ann, ev.BaseModel):
        return _fill_fields(ann)
    if isinstance(ann, type) and issubclass(ann, enum.Enum):
        return next(iter(ann)).value
    return "x" * 12


def _fill_str(ann: object) -> object:
    if isinstance(ann, type) and issubclass(ann, enum.Enum):
        return next(iter(ann)).value
    return "x" * 12


def _fill_fields(model: type) -> ev.BaseModel:
    data: dict[str, object] = {}
    for name, field in model.model_fields.items():
        if field.is_required():
            data[name] = _fill(field)
    return model.model_validate(data)


# --- §7.4 envelope -----------------------------------------------------------------


def test_envelope_matches_spec_shape() -> None:
    now = datetime.datetime.now(datetime.UTC)
    env = ev.EventEnvelope(
        id=new_id(),
        room_id=new_id(),
        room_seq=1,
        run_id=None,
        activation_id=None,
        actor_type=ev.ActorType.system,
        actor_id="protocol-coordinator",
        event_type="room.created",
        schema_version=1,
        causation_id=None,
        correlation_id=None,
        payload={"title": "T", "mode": "research"},
        created_at=now,
    )
    data = env.model_dump(mode="json")
    assert set(data) == {
        "id",
        "room_id",
        "room_seq",
        "run_id",
        "activation_id",
        "actor_type",
        "actor_id",
        "event_type",
        "schema_version",
        "causation_id",
        "correlation_id",
        "payload",
        "created_at",
    }
    assert data["room_seq"] == 1
    assert data["schema_version"] == 1


def test_envelope_rejects_unknown_and_bad_uuid7() -> None:
    with pytest.raises(ValidationError):
        ev.EventEnvelope(
            id="00000000-0000-4000-8000-000000000000",  # version 4, not 7
            room_id=new_id(),
            room_seq=1,
            actor_type=ev.ActorType.system,
            actor_id="x",
            event_type="room.created",
            payload={},
            created_at=datetime.datetime.now(datetime.UTC),
        )


def test_validate_event_type_payload() -> None:
    good = ev.validate_event_type_payload("run.completed", {"run_id": new_id(), "stop_reason": "done"})
    assert isinstance(good, ev.RunCompletedPayload)
    assert good.run_id
    with pytest.raises(ValidationError):
        ev.validate_event_type_payload("run.completed", {"run_id": new_id()})  # missing stop_reason
    with pytest.raises(ValueError, match="unknown event type"):
        ev.validate_event_type_payload("nope.created", {})


# --- §8 actions ---------------------------------------------------------------------


def test_action_discriminated_and_forbids_unknown() -> None:
    ok = act.ActionBatch.model_validate(
        {"summary": "s", "actions": [{"type": "write_note", "content": "hello world"}]}
    )
    assert ok.actions[0].type == "write_note"
    with pytest.raises(ValidationError):
        act.ActionBatch.model_validate(
            {"summary": "s", "actions": [{"type": "write_note", "content": "x", "actor_id": "leak"}]}
        )


def test_action_no_actor_identity_fields_anywhere() -> None:
    for model in act._ActionUnion.__args__:
        fields = model.model_fields
        assert not (set(fields) & {"actor_id", "agent_id", "operator_id", "actor"}), (
            f"{model.__name__} contains actor identity fields"
        )


def test_batch_tool_must_be_last() -> None:
    with pytest.raises(ValidationError, match="tool_request must be last"):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    {"type": "tool_request", "tool": "web_search", "args": {}},
                    {"type": "write_note", "content": "after tool"},
                ]
            }
        )
    ok = act.ActionBatch.model_validate(
        {
            "actions": [
                {"type": "write_note", "content": "before tool"},
                {"type": "tool_request", "tool": "web_search", "args": {}},
            ]
        }
    )
    assert ok.actions[-1].type == "tool_request"


def test_batch_yield_alone_or_last_and_no_tool_coexist() -> None:
    with pytest.raises(ValidationError, match="cannot coexist"):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    {"type": "yield", "reason": "done"},
                    {"type": "tool_request", "tool": "t", "args": {}},
                ]
            }
        )
    with pytest.raises(ValidationError, match="yield must be alone or last"):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    {"type": "yield", "reason": "mid"},
                    {"type": "write_note", "content": "after yield"},
                ]
            }
        )


def test_batch_synthesis_sole_action() -> None:
    syn = {
        "type": "submit_synthesis",
        "synthesis": {
            "question": "What is Y?" * 2,
            "supported_findings": [],
            "contested_or_unresolved": [],
            "open_questions": [],
            "evidence_gaps": [],
            "method_notes": [],
        },
    }
    with pytest.raises(ValidationError, match="sole action"):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    syn,
                    {"type": "write_note", "content": "extra"},
                ]
            }
        )
    ok = act.ActionBatch.model_validate({"actions": [syn]})
    assert ok.actions[0].type == "submit_synthesis"


def test_publish_post_thread_xor_and_limits() -> None:
    base = {
        "type": "publish_post",
        "kind": "finding",
        "body": "b" * 20,
        "citations": [{"passage_id": "a" * 36, "relation": "supports"}],
    }
    ok = act.ActionBatch.model_validate({"actions": [{**base, "thread_id": new_id()}]})
    first = ok.actions[0]
    assert isinstance(first, act.PublishPost)
    assert first.thread_id is not None
    # title-only is valid (new-thread case per spec §8.2)
    ok2 = act.ActionBatch.model_validate({"actions": [{**base, "new_thread_title": "T"}]})
    first2 = ok2.actions[0]
    assert isinstance(first2, act.PublishPost)
    assert first2.thread_id is None
    # both present or both absent violates exactly-one
    with pytest.raises(ValidationError, match="thread_id or new_thread_title"):
        act.ActionBatch.model_validate(
            {"actions": [{**base, "thread_id": new_id(), "new_thread_title": "T"}]}
        )
    with pytest.raises(ValidationError, match="thread_id or new_thread_title"):
        act.ActionBatch.model_validate({"actions": [base]})
    with pytest.raises(ValidationError):
        act.ActionBatch.model_validate(
            {"actions": [{**base, "kind": "operator_note", "thread_id": new_id()}]}
        )
    # Unknown action type must be rejected by the discriminator, not fall
    # through to another action model.
    with pytest.raises(ValidationError, match="type"):
        act.ActionBatch.model_validate({"actions": [{"type": "delete_everything"}]})


def test_finding_requires_citation() -> None:
    """Evidence-backed findings (2026-12-21): a kind='finding' post with no
    citations is rejected; other kinds stay citation-free."""
    with pytest.raises(ValidationError):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    {"type": "publish_post", "kind": "finding", "body": "b" * 20, "new_thread_title": "T"}
                ]
            }
        )
    ok = act.ActionBatch.model_validate(
        {
            "actions": [
                {
                    "type": "publish_post",
                    "kind": "finding",
                    "body": "b" * 20,
                    "new_thread_title": "T",
                    "citations": [{"passage_id": "a" * 36, "relation": "supports"}],
                }
            ]
        }
    )
    assert isinstance(ok.actions[0], act.PublishPost)
    ok_comment = act.ActionBatch.model_validate(
        {"actions": [{"type": "publish_post", "kind": "comment", "body": "b" * 20, "new_thread_title": "T"}]}
    )
    assert isinstance(ok_comment.actions[0], act.PublishPost)


def test_assess_verdict_target_validity() -> None:
    cid = new_id()
    ok = act.ActionBatch.model_validate(
        {
            "actions": [
                {
                    "type": "assess",
                    "target_type": "claim",
                    "target_id": cid,
                    "verdict": "partially_supported",
                    "rationale": "r" * 12,
                },
            ]
        }
    )
    assert ok.actions[0].verdict == "partially_supported"
    with pytest.raises(ValidationError, match="invalid for target_type"):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    {
                        "type": "assess",
                        "target_type": "claim",
                        "target_id": cid,
                        "verdict": "upheld",
                        "rationale": "r" * 12,
                    },
                ]
            }
        )
    with pytest.raises(ValidationError, match="invalid for target_type"):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    {
                        "type": "assess",
                        "target_type": "objection",
                        "target_id": cid,
                        "verdict": "supported",
                        "rationale": "r" * 12,
                    },
                ]
            }
        )


def test_batch_limits() -> None:
    with pytest.raises(ValidationError, match="summary"):
        act.ActionBatch.model_validate(
            {
                "summary": "x" * 601,
                "actions": [
                    {"type": "write_note", "content": "x"},
                ],
            }
        )
    with pytest.raises(ValidationError, match="actions"):
        act.ActionBatch.model_validate(
            {
                "actions": [
                    {"type": "write_note", "content": "a"},
                    {"type": "write_note", "content": "b"},
                    {"type": "write_note", "content": "c"},
                    {"type": "write_note", "content": "d"},
                    {"type": "write_note", "content": "e"},
                ]
            }
        )


# --- §7.1/§8.4 error codes -----------------------------------------------------------


def test_error_codes_are_wire_stable_strings() -> None:
    assert err.ErrorCode.idempotency_conflict.value == "idempotency_conflict"
    assert err.ErrorCode.version_conflict.value == "version_conflict"
    e = err.version_conflict("claim", "v1", "v2")
    body = e.body()
    d = body.to_dict()
    assert d["code"] == "version_conflict"
    assert d["details"] == {"expected": "v1", "actual": "v2"}


def test_not_found_does_not_leak_ids() -> None:
    e = err.not_found("claim")
    assert "claim-123" not in e.message
    assert e.body().to_dict()["code"] == "not_found"


def test_idempotency_conflict_code() -> None:
    e = err.idempotency_conflict("act:abc:start")
    assert e.code is err.ErrorCode.idempotency_conflict


# --- UUIDv7 ordering scope ------------------------------------------------------------


def test_uuid7_validity_and_ordering() -> None:
    a = uuid.UUID(new_id())
    b = uuid.UUID(new_id())
    assert is_uuid7(a) and is_uuid7(b)
    assert timestamp_ms(b) >= timestamp_ms(a)
    # Ordering scope: time-ordered within this host clock; NOT a guarantee of
    # cross-host or event ordering (documented, spec §6.1).
    assert str(a).count("-") == 4


def test_uuid7_not_event_ordering() -> None:
    # UUID ordering must not be relied on for event order: two UUIDs created
    # in the same millisecond can be unordered relative to each other.
    ids = [new_id() for _ in range(50)]
    parsed = [uuid.UUID(i) for i in ids]
    assert all(is_uuid7(u) for u in parsed)
    # Within one clock they are time-ordered, but the contract that matters is
    # room_seq, not UUID ordering (spec §6.1). This test just documents the set.
    assert len(set(ids)) == 50


# --- §12.1 tool-args contract + failure feedback (T8.1 Finding 1) -------------


def test_action_schema_teaches_tool_arg_shapes() -> None:
    """The model is TOLD the exact arg shapes (it used to be told only tool
    names, so it hallucinated max_chars / >10 ids — 5 of the §23.1 panel
    arm's 13 tool failures)."""
    text = act.action_schema_text()
    assert "Tool argument shapes" in text
    # every registered tool is named with its shape
    for name in ("web_search", "fetch_url", "library_search", "read_passages"):
        assert name in text
    # the two specific hallucinations from the benchmark are now ruled out
    assert "no other keys are accepted" in text
    assert "never more than 10 per call" in text


def test_tool_args_contract_single_source_matches_bounds() -> None:
    """The teaching text must track the actual Pydantic bounds (no drift)."""
    from agora.core import tools as tools_mod

    text = tools_mod.tool_args_contract_text()
    assert f"{tools_mod.WEB_SEARCH_QUERY_MAX}" in text
    assert f"{tools_mod.READ_PASSAGES_MAX}" in text
    assert f"{tools_mod.FETCH_URL_MAX}" in text
    # and it is what production + the probe carry (probe delegates)
    assert text in act.action_schema_text()


def test_tool_failure_feedback_is_actionable_and_fixed_code() -> None:
    """A failed call persists server guidance that tells the model HOW to
    recover, with the §8.4 machine_reason preserved (no model-arg echo)."""
    from agora.core import tools as tools_mod

    fb = tools_mod.tool_failure_feedback("fetch_url", "invalid_arguments")
    assert fb["machine_reason"] == "invalid_arguments"
    assert "guidance" in fb and fb["guidance"]
    # the guidance names the exact expected shape
    assert tools_mod.tool_args_expected("fetch_url") in fb["guidance"]
    # every known failure code yields guidance; unknown codes degrade safely
    for code in (
        "unsupported_content_type",
        "http_error",
        "budget_exhausted",
        "unknown_tool",
        "some_future_code",
    ):
        assert tools_mod.tool_failure_feedback("fetch_url", code)["guidance"]


# --- ADR-0052: action-batch salvage (27B JSON corruption) ---------------------


def test_salvage_recovers_smoke_run_tail_bracket_fumble() -> None:
    import json

    from agora.core.actions import salvage_action_batch

    # A valid submit_synthesis batch whose tail run of closers is
    # "]}}]}" (method_notes list, synthesis, action, actions list, outer).
    good = (
        '{"summary":"s","actions":[{"type":"submit_synthesis",'
        '"synthesis":{"question":"q1234567890","method_notes":["n"]}}]}'
    )
    json.loads(good)  # sanity: the good doc parses
    # The documented smoke-run fumble (2026-11-24): content complete, but the
    # final closer run is transposed + mistyped + one SHORT — the model
    # emitted "}]}}" (4 closers) where "]}}]}" (5) belongs.
    assert good[-5:] == "]}}]}"
    fumbled = good[:-5] + "}]}}"
    try:
        json.loads(fumbled)
        raise AssertionError("fumbled document should not parse")
    except json.JSONDecodeError:
        pass
    batch = salvage_action_batch(fumbled)
    assert batch is not None
    assert batch.actions[0].type == "submit_synthesis"
    assert batch.summary == "s"
    assert batch.actions[0].synthesis.method_notes == ["n"]


def test_salvage_recovers_transposed_tail_same_count() -> None:
    import json

    from agora.core.actions import salvage_action_batch

    good = (
        '{"summary":"s","actions":[{"type":"submit_synthesis",'
        '"synthesis":{"question":"q1234567890","method_notes":["n"]}}]}'
    )
    # same CLOSE COUNT (5), but the run is shuffled (a `}` moved to the
    # front): "}]}}]" emitted instead of "]}]}}" — pure order fumble.
    fumbled = good[:-5] + "}]}]}"
    try:
        json.loads(fumbled)
        raise AssertionError("fumbled document should not parse")
    except json.JSONDecodeError:
        pass
    batch = salvage_action_batch(fumbled)
    assert batch is not None
    assert batch.actions[0].type == "submit_synthesis"


def test_salvage_never_touches_a_valid_batch() -> None:
    import json

    from agora.core.actions import ActionBatch, salvage_action_batch

    good = '{"summary":"s","actions":[{"type":"yield"}]}'
    # already parses -> no salvage needed (the normal path handles it)
    assert salvage_action_batch(good) is None
    ActionBatch.model_validate(json.loads(good))


def test_salvage_refuses_unterminated_string_truncation() -> None:
    from agora.core.actions import salvage_action_batch

    truncated = '{"summary":"s","actions":[{"type":"submit_synthesis","synth'
    # ends inside a string (no closing quote) -> true truncation, unrepairable
    assert salvage_action_batch(truncated) is None


def test_salvage_refuses_mid_document_extra_close() -> None:
    from agora.core.actions import salvage_action_batch

    # an EXTRA closer with nothing open: a real mid-document break, not a
    # tail fumble — must not be "fixed" by guessing.
    broken = '{"summary":"s","actions":[{"type":"yield"}]}]}'
    assert salvage_action_batch(broken) is None


def test_salvage_never_fabricates_content() -> None:
    from agora.core.actions import salvage_action_batch

    # parses as JSON but fails the schema (required "summary" missing): a
    # content violation. Salvage must NOT invent the field -> returns None so
    # the repair loop gets the normal Pydantic feedback.
    content = '{"actions":[{"type":"yield"}]}'
    assert salvage_action_batch(content) is None
