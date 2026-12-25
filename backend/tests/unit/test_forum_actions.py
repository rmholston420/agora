"""SOC-4 (ADR-0061 §8) unit gate: the forum action union (schema v2).

Covers:
  * all 13 forum action types parse (JSON string + dict paths) via
    ``parse_forum_batch``;
  * ``forum_read``'s discriminated union: each of the 6 read names parses
    with its exact args shape; a read name with another read's fields
    fails (typed args, not free-form);
  * salvage (the shared engine, FORUM model as arbiter): an unescaped-quote
    fumble is repaired ONCE and accepted only when fully schema-valid; the
    repair never fabricates content (truncated/unbalanced input -> None);
  * batch constraints: 1-4 actions, at most one tool_request (last),
    forum_read last, yield alone-or-last, yield XOR tool_request;
  * the research union (schema v1) is REGRESSION-UNCHANGED: its
    ACTION_TYPES are unchanged and a research batch still parses (the
    salvage refactor is model-parameterized and left the research path
    behaviorally identical).
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from agora.core import forum_actions as fa
from agora.core import social as soc
from agora.core.actions import ACTION_TYPES as RESEARCH_ACTION_TYPES
from agora.core.actions import ActionBatch, salvage_batch
from agora.core.policy import parse_batch

UUID = "0190f2d8-7b3c-7e2a-9f4d-2b8c6a1d3e5f"


def _valid_proposal_payload() -> dict:
    """A schema-valid ProposalPayload (SOC 6.1 limits)."""
    return {
        "title": "Investigate the claim's source reliability",
        "question": "Is the primary source for the lead claim independently corroborated?",
        "motivation": "Two investigators disagree on whether the source is primary or derivative.",
        "expected_value": "A grounded answer on source provenance, with cited passages.",
        "scope": "Bounded research session; read-only; no external actions.",
        "suggested_method": "Independent investigator reads + cross-exam critic.",
        "known_objections": [],
        "evidence_refs": [],
        "requested_mode": "research",
        "suggested_agent_handles": [],
        "requested_resources": {},
        "requested_outcome": "A published, cited determination on source provenance.",
    }


def _batch(*actions: dict) -> dict:
    return {"schema_version": 2, "summary": "s", "actions": list(actions)}


def _dump0(batch: fa.ForumActionBatch) -> dict:
    """The first action as a plain dict — sidesteps union-attribute narrowing
    (Pyright cannot select a member of a 13-branch union by runtime value)."""
    return batch.actions[0].model_dump()


# --- the 13 types ---------------------------------------------------------------


@pytest.mark.parametrize(
    "action",
    [
        {  # 1. publish_post (new thread, forum shapes)
            "type": "publish_post",
            "new_thread_title": "A new thread",
            "kind": "comment",
            "body": "A forum post with a bounded body.",
            "intent": "hypothesis",
            "tags": ["t1", "t2"],
            "mentions": ["@alpha"],
            "citations": [],
        },
        {  # 2. set_reaction
            "type": "set_reaction",
            "post_id": UUID,
            "reaction": "needs_investigation",
            "enabled": True,
        },
        {  # 3. set_subscription
            "type": "set_subscription",
            "target_type": "thread",
            "target_id": UUID,
            "enabled": True,
        },
        {  # 4. create_proposal
            "type": "create_proposal",
            "origin_thread_id": UUID,
            "proposal": _valid_proposal_payload(),
        },
        {  # 5. revise_proposal
            "type": "revise_proposal",
            "proposal_id": UUID,
            "expected_current_version": "v1",
            "proposal": _valid_proposal_payload(),
            "rationale": "A complete replacement payload with a rationale.",
        },
        {  # 6. submit_proposal
            "type": "submit_proposal",
            "proposal_id": UUID,
            "expected_current_version": "v1",
        },
        {  # 7. withdraw_proposal
            "type": "withdraw_proposal",
            "proposal_id": UUID,
            "expected_current_version": "v2",
            "rationale": "The scope has been taken by another proposal.",
        },
        {  # 8. cast_ballot
            "type": "cast_ballot",
            "ballot_id": UUID,
            "proposal_version": "v1",
            "choice": "approve",
            "rationale": "The evidence supports the proposal as scoped.",
            "expected_vote_revision": 0,
        },
        {  # 9. withdraw_ballot
            "type": "withdraw_ballot",
            "ballot_id": UUID,
            "expected_vote_revision": 1,
            "rationale": "My rationale has changed after new evidence.",
        },
        {  # 10. forum_read
            "type": "forum_read",
            "read": {"read": "list_topics", "limit": 10},
        },
        {  # 11. tool_request
            "type": "tool_request",
            "tool": "web_search",
            "args": {"query": "q"},
        },
        {  # 12. write_note
            "type": "write_note",
            "content": "A bounded note body for the room.",
            "scope": "room",
        },
        {  # 13. yield
            "type": "yield",
            "reason": "turn complete",
            "assignment_completed": True,
        },
    ],
    ids=[
        "publish_post",
        "set_reaction",
        "set_subscription",
        "create_proposal",
        "revise_proposal",
        "submit_proposal",
        "withdraw_proposal",
        "cast_ballot",
        "withdraw_ballot",
        "forum_read",
        "tool_request",
        "write_note",
        "yield",
    ],
)
def test_forum_batch_parses_all_thirteen_types(action: dict) -> None:
    batch, err = fa.parse_forum_batch(_batch(action))
    assert err is None, f"{action['type']}: {err}"
    assert batch is not None
    assert _dump0(batch)["type"] == action["type"]


def test_forum_batch_parses_dict_and_json_string_paths() -> None:
    react = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True}
    # dict path
    batch, err = fa.parse_forum_batch(_batch(react))
    assert err is None and batch is not None
    assert _dump0(batch)["reaction"] == "useful"
    # JSON string path
    batch2, err2 = fa.parse_forum_batch(json.dumps(_batch(react)))
    assert err2 is None and batch2 is not None
    assert _dump0(batch2)["reaction"] == "useful"


def test_forum_union_member_count_and_order() -> None:
    assert len(fa.FORUM_ACTION_TYPES) == 13
    # The 4 shared families are reused by reference from the research schema.
    for t in soc.SHARED_WITH_RESEARCH:
        assert t in fa.FORUM_ACTION_TYPES
    # Every forum discriminator is exactly the §6.1 policy set.
    assert set(fa.FORUM_ACTION_TYPES) == soc.FORUM_ACTIONS
    # The research union grew by one with ADR-0090 (propose_experiment).
    assert len(RESEARCH_ACTION_TYPES) == 14
    # The forum-only families do not leak into the research union.
    assert "set_reaction" not in RESEARCH_ACTION_TYPES
    assert "cast_ballot" not in RESEARCH_ACTION_TYPES
    assert "forum_read" not in RESEARCH_ACTION_TYPES


# --- forum_read: the discriminated read union ------------------------------------


@pytest.mark.parametrize(
    "read",
    [
        {"read": "list_topics", "cursor": None, "limit": 5},
        {"read": "read_thread", "thread": UUID, "limit": 20},
        {"read": "search_forum", "query": "a bounded search query", "limit": 3},
        {"read": "read_proposal", "proposal": UUID, "version": "v3"},
        {"read": "read_ballot", "ballot": UUID},
        {"read": "read_publication", "publication": UUID},
    ],
    ids=["list_topics", "read_thread", "search_forum", "read_proposal", "read_ballot", "read_publication"],
)
def test_forum_read_parses_each_read_shape(read: dict) -> None:
    batch, err = fa.parse_forum_batch(_batch({"type": "forum_read", "read": read}))
    assert err is None and batch is not None
    assert _dump0(batch)["read"]["read"] == read["read"]


def test_forum_read_rejects_cross_read_args() -> None:
    # ``list_topics`` args shape has no ``thread`` — a read_thread field on
    # a list_topics read is a typed-args violation (extra=forbid on the
    # per-read wrapper).
    batch, err = fa.parse_forum_batch(
        _batch({"type": "forum_read", "read": {"read": "list_topics", "thread": UUID}})
    )
    assert batch is None and err == "structural_rejection"


def test_forum_read_rejects_unknown_read_name() -> None:
    batch, err = fa.parse_forum_batch(
        _batch({"type": "forum_read", "read": {"read": "drop_tables", "limit": 1}})
    )
    assert batch is None and err == "structural_rejection"


def test_forum_read_limit_is_bounded() -> None:
    batch, err = fa.parse_forum_batch(
        _batch({"type": "forum_read", "read": {"read": "list_topics", "limit": 21}})
    )
    assert batch is None and err == "structural_rejection"


# --- forum-specific shapes -------------------------------------------------------


def test_publish_post_thread_xor_and_agent_only_kinds() -> None:
    base = {"type": "publish_post", "kind": "comment", "body": "A forum post body."}
    # both thread_id and new_thread_title -> violation
    bad = dict(base, thread_id=UUID, new_thread_title="T")
    assert fa.parse_forum_batch(_batch(bad))[0] is None
    # neither -> violation
    assert fa.parse_forum_batch(_batch(dict(base)))[0] is None
    # thread_id only -> ok
    ok = dict(base, thread_id=UUID)
    assert fa.parse_forum_batch(_batch(ok))[0] is not None
    # a research-only kind ('finding') is NOT a forum kind
    assert fa.parse_forum_batch(_batch(dict(base, new_thread_title="T", kind="finding")))[0] is None


def test_write_note_scope_thread_pairing() -> None:
    # thread scope without thread_id -> violation
    bad = {"type": "write_note", "content": "A note body.", "scope": "thread"}
    assert fa.parse_forum_batch(_batch(bad))[0] is None
    # room scope with thread_id -> violation
    bad2 = {"type": "write_note", "content": "A note body.", "scope": "room", "thread_id": UUID}
    assert fa.parse_forum_batch(_batch(bad2))[0] is None
    # thread scope + thread_id -> ok
    ok = {"type": "write_note", "content": "A note body.", "scope": "thread", "thread_id": UUID}
    assert fa.parse_forum_batch(_batch(ok))[0] is not None


def test_extra_fields_are_forbidden() -> None:
    bad = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True, "extra": 1}
    assert fa.parse_forum_batch(_batch(bad))[0] is None
    # batch-level extras are forbidden too
    raw = _batch({"type": "yield"})
    raw["unknown_top"] = 1
    assert fa.parse_forum_batch(raw)[0] is None


def test_research_specific_actions_are_not_forum_types() -> None:
    # The forum schema MUST NOT accept research-only families (spec: the
    # mode-specific unions are disjoint outside the 4 shared families).
    for research_only in ("propose_claim", "assess", "submit_synthesis", "challenge_claim"):
        raw = json.dumps(_batch({"type": research_only, "whatever": 1}))
        batch, err = fa.parse_forum_batch(raw)
        assert batch is None and err == "structural_rejection"


# --- batch constraints ------------------------------------------------------------


def test_batch_must_have_1_to_4_actions() -> None:
    # 0 actions -> violation
    raw = {"schema_version": 2, "summary": "s", "actions": []}
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate(raw)
    # 5 actions -> violation
    five = [
        {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True} for _ in range(5)
    ]
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": five})


def test_tool_request_must_be_last_and_unique() -> None:
    tool = {"type": "tool_request", "tool": "web_search", "args": {"query": "q"}}
    react = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True}
    # tool_request NOT last -> violation
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [tool, react]})
    # two tool_requests -> violation
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [react, tool, tool]})
    # tool_request last -> ok
    ok = fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [react, tool]})
    assert ok.actions[-1].type == "tool_request"


def test_forum_read_must_be_last_in_batch() -> None:
    react = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True}
    read = {"type": "forum_read", "read": {"read": "list_topics", "limit": 5}}
    # read BEFORE the action it observes -> violation
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [read, react]})
    # read last -> ok
    ok = fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [react, read]})
    assert ok.actions[-1].type == "forum_read"


def test_yield_xor_tool_request_and_position() -> None:
    y = {"type": "yield"}
    tool = {"type": "tool_request", "tool": "web_search", "args": {}}
    react = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True}
    # yield + tool_request in the same batch -> violation
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [react, y, tool]})
    # yield not last (and not alone) -> violation
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [y, react]})
    # yield last -> ok
    ok = fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [react, y]})
    assert ok.actions[-1].type == "yield"
    # yield alone -> ok
    alone = fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [y]})
    assert alone.actions[0].type == "yield"


# --- salvage (the shared engine, forum model as arbiter) --------------------------


def test_forum_salvage_repairs_unescaped_quote() -> None:
    # The 27B's dominant corruption class: a literal " INSIDE a string value.
    # The good doc is the same batch with a clean rationale.
    good_rationale = "The source is reliable"
    good = json.dumps(
        _batch(
            {
                "type": "cast_ballot",
                "ballot_id": UUID,
                "proposal_version": "v1",
                "choice": "approve",
                "rationale": good_rationale,
                "expected_vote_revision": 0,
            }
        )
    )
    # Inject an unescaped quote around the word 'source' (a content quote,
    # not a string terminator) — json.loads dies on it.
    fumbled_rationale = 'The "source" is reliable'
    fumbled = good.replace(good_rationale, fumbled_rationale)
    try:
        json.loads(fumbled)
        raise AssertionError("fumbled doc should not parse")
    except json.JSONDecodeError:
        pass
    salvaged = salvage_batch(fumbled, fa.ForumActionBatch)
    assert isinstance(salvaged, fa.ForumActionBatch), "salvage did not accept a schema-valid repair"
    assert salvaged.actions[0].type == "cast_ballot"
    # The salvage ESCAPES the unescaped content quotes (the T-ACT-1 repair), so
    # the recovered rationale is the model's text WITH the quotes — the repair
    # makes the JSON valid without dropping any content.
    assert salvaged.actions[0].model_dump()["rationale"] == fumbled_rationale


def test_forum_salvage_repairs_tail_bracket() -> None:
    # Content complete, but the tail closer run is one short (a documented
    # 27B tail fumble). The balancer restores the missing closer.
    good = json.dumps(_batch({"type": "yield"}))
    assert good.endswith("}]}")
    fumbled = good[:-3] + "]}"
    try:
        json.loads(fumbled)
        raise AssertionError("fumbled doc should not parse")
    except json.JSONDecodeError:
        pass
    salvaged = salvage_batch(fumbled, fa.ForumActionBatch)
    assert isinstance(salvaged, fa.ForumActionBatch)
    assert salvaged.actions[0].type == "yield"


def test_forum_salvage_repairs_trailing_stray_closer() -> None:
    # The 27B's second-dominant forum corruption (15/17 genuine attempt-5
    # cases, ADR-SDX-024): a COMPLETE valid batch plus one EXTRA trailing
    # closer. json.loads dies with "Extra data"; _balance_brackets refuses the
    # extra-closer direction, so this is the one class the old engine dropped.
    # Exercised through the PRODUCTION path (parse_forum_batch opts the flag
    # in; the research path stays closed by its contract).
    good = json.dumps(_batch({"type": "yield"}))
    assert good.endswith("}]}")
    # stray single closer after the complete value
    fumbled = good + "}"
    try:
        json.loads(fumbled)
        raise AssertionError("fumbled doc should not parse")
    except json.JSONDecodeError:
        pass
    batch, err = fa.parse_forum_batch(fumbled)
    assert err is None, f"parse_forum_batch should have salvaged the stray-closer batch, got {err!r}"
    assert batch is not None and batch.actions[0].type == "yield"
    # a stray closer RUN ("]}") is also recovered
    fumbled_run = good + "]}"
    batch_run, err_run = fa.parse_forum_batch(fumbled_run)
    assert err_run is None and batch_run is not None


def test_forum_salvage_trailing_does_not_swallow_second_doc() -> None:
    # A genuine second JSON value after the batch is NOT a stray-closer run —
    # the repair must refuse (the trailing run contains "{" / quotes) so the
    # batch the model intended is never silently truncated to its prefix.
    good = json.dumps(_batch({"type": "yield"}))
    trailing_doc = good + ' {"unrelated": 1}'
    try:
        json.loads(trailing_doc)
        raise AssertionError("fumbled doc should not parse")
    except json.JSONDecodeError:
        pass
    batch, err = fa.parse_forum_batch(trailing_doc)
    assert batch is None and err == "structural_rejection"


def test_research_path_still_refuses_trailing_closer() -> None:
    # ADR-SDX-024 is FORUM-only: the shared engine's trailing-closer candidate
    # is OFF by default, so the RESEARCH contract (a stray extra closer after a
    # complete batch is "a real mid-document break, not a tail fumble") holds
    # unchanged. This is the pin test_salvage_refuses_mid_document_extra_close
    # guards, restated against the flag-gated engine.
    from agora.core.actions import salvage_batch
    from agora.core.forum_actions import ForumActionBatch

    broken = '{"summary":"s","actions":[{"type":"yield"}]}]}'
    # default flag (research) -> refused
    assert salvage_batch(broken, ForumActionBatch) is None
    # explicit opt-in (forum) -> rescued
    rescued = salvage_batch(broken, ForumActionBatch, allow_trailing_closers=True)
    assert rescued is not None


# --- ADR-SDX-038: prefix-object salvage for MID-STRING breaks --------------------
# The r10+r11 dominant forum corruption (offline A/B: 25/60 json-breaks, the
# existing trailing-closer salvage rescued 0/60): a long post body hits
# finish=stop INSIDE the string, so the actions array never closes. The actions
# BEFORE the break point are complete, brace-balanced objects — the prefix
# salvage walks the raw string, keeps the PREFIX that is individually schema-
# valid, and re-validates it with the FULL batch model (caps / batch constraints
# / extra=forbid — the model is the final arbiter; nothing is fabricated).


def _sdx_post(body: str = "A forum post body.") -> dict:
    return {
        "type": "publish_post",
        "new_thread_title": "A new thread",
        "kind": "comment",
        "body": body,
        "intent": "hypothesis",
    }


def _sdx_reaction(post_id: str = UUID) -> dict:
    return {"type": "set_reaction", "post_id": post_id, "reaction": "useful", "enabled": True}


def _mid_string_break() -> str:
    # A 3-action SDX batch truncated INSIDE the 3rd action's body (the 27B's
    # finish=stop mid-string break): actions #0 and #1 are complete objects,
    # #3 is cut off mid-string with no closing brace.
    good = json.dumps(
        {
            "schema_version": 4,
            "summary": "s",
            "actions": [
                _sdx_post("First post body."),
                _sdx_reaction(),
                _sdx_post("Second long post body that keeps going and goin"),
            ],
        }
    )
    # Truncate inside the 3rd action's body string (drop the tail so the 3rd
    # object never closes).
    cut = good.index('"Second long post body') + 30
    return good[:cut]


def test_prefix_salvage_recovers_mid_string_break_sdx038() -> None:
    broken = _mid_string_break()
    try:
        json.loads(broken)
        raise AssertionError("broken doc should not parse")
    except json.JSONDecodeError:
        pass
    # Flag ON -> the 2 complete prefix actions are recovered (the 3rd, cut
    # off mid-string, is dropped — not fabricated).
    batch, err = fa.parse_forum_batch(broken, sdx=True, prefix_salvage=True)
    assert err is None, f"prefix salvage should have recovered the prefix, got {err!r}"
    assert batch is not None
    assert [a.type for a in batch.actions] == ["publish_post", "set_reaction"]
    # The recovered content is the model's OWN text (no fabrication):
    assert batch.actions[0].model_dump()["body"] == "First post body."
    assert batch.actions[1].model_dump()["reaction"] == "useful"


def test_prefix_salvage_off_is_byte_identical_rejection_sdx038() -> None:
    # The flag OFF (default) -> the parse path is unchanged: the mid-string
    # break is a structural_rejection (no salvage), exactly pre-038 behavior.
    broken = _mid_string_break()
    batch, err = fa.parse_forum_batch(broken, sdx=True)  # prefix_salvage default False
    assert batch is None and err == "structural_rejection"


def test_prefix_salvage_break_at_action0_is_unrecoverable_sdx038() -> None:
    # Break INSIDE the first action (nothing complete before the break) ->
    # no complete prefix to dispatch -> None (the measured 8/60 class).
    broken = (
        '{"schema_version":4,"summary":"s","actions":'
        '[{"type":"set_reaction","post_id":"' + UUID + '","reaction":"usefu'
    )
    batch, err = fa.parse_forum_batch(broken, sdx=True, prefix_salvage=True)
    assert batch is None and err == "structural_rejection"


def test_prefix_salvage_stops_at_first_invalid_object_sdx038() -> None:
    # A complete-but-SCHEMA-INVALID object (a cast_ballot missing its required
    # rationale) FIRST in the array, followed by a complete VALID object that
    # is itself cut off mid-string: the prefix stops at the invalid first
    # object — a valid object after an invalid one is never dispatched (the
    # measured 0-delta invariant: all-valid == prefix-only on the 60 r10+r11
    # breaks, so the prefix rule is the safe choice).
    invalid = {
        "type": "cast_ballot",
        "ballot_id": UUID,
        "proposal_version": "v1",
        "choice": "approve",
    }  # no rationale -> schema-invalid
    valid_tail = _sdx_reaction()
    head = '{"schema_version":4,"summary":"s","actions":['
    broken = head + json.dumps(invalid) + "," + json.dumps(valid_tail)
    broken = broken[:-1]  # break inside the trailing valid object
    try:
        json.loads(broken)
        raise AssertionError("broken doc should not parse")
    except json.JSONDecodeError:
        pass
    # The first object is schema-invalid (no rationale) -> the prefix is EMPTY
    # -> the salvage fails: the valid reaction that follows is NEVER dispatched
    # after the invalid one.
    batch, err = fa.parse_forum_batch(broken, sdx=True, prefix_salvage=True)
    assert batch is None and err == "structural_rejection"


def test_prefix_salvage_never_dispatches_over_cap_sdx038() -> None:
    # A complete post whose body EXCEEDS the 8,000 cap is schema-INVALID — it
    # must not enter the prefix (caps are enforced by the element validator,
    # the offline A/B's 0-over-cap-contamination invariant).
    over_cap = _sdx_post("x" * 8500)  # > 8000
    good_after = _sdx_reaction()
    broken = json.dumps({"schema_version": 4, "summary": "s", "actions": [over_cap, good_after]})
    # cut off inside a 3rd (nonexistent) object:
    broken = broken[:-3] + ',{"typ'
    try:
        json.loads(broken)
        raise AssertionError("broken doc should not parse")
    except json.JSONDecodeError:
        pass
    batch, err = fa.parse_forum_batch(broken, sdx=True, prefix_salvage=True)
    # The over-cap post is invalid -> prefix is empty -> the whole salvage
    # fails (never dispatch the over-cap action).
    assert batch is None and err == "structural_rejection"


def test_prefix_salvage_validator_lockstep_sdx038() -> None:
    # The validator (workflow._forum_batch_validator) is the lockstep twin of
    # the controller's parse: flag OFF rejects the mid-string break, flag ON
    # accepts the prefix (so a valid output is never a repair round-trip).
    from agora.runtime.workflow import _forum_batch_validator

    broken = _mid_string_break()
    assert _forum_batch_validator(broken, sdx=True) is False  # default: no salvage
    assert _forum_batch_validator(broken, sdx=True, prefix_salvage=True) is True


# --- ADR-SDX-039: skip-invalid salvage for CLASS (c) complete-JSON invalids ----
# r12's dominant residual class (20/28 invalids = 4.76% of act: calls; 71% of
# the remaining invalids): json.loads SUCCEEDS, but model_validate fails on one
# schema-invalid action (over-cap body / malformed field) and the whole batch
# dies. The corruption semantics INVERT vs class (b): a genuinely valid action
# FOLLOWS the invalid one, so skip-invalid recovers what stop-at-first cannot
# (offline A/B: 43/140 vs 22/140; 0 over-cap survivors).


def _complete_schema_invalid_batch() -> str:
    # A COMPLETE, valid-JSON SDX batch with ONE schema-invalid action at #0
    # (a cast_ballot missing its required rationale) followed by two complete
    # VALID actions — the exact r12 shape (first-invalid index distribution
    # {0: 115, 1: 18, 2: 4}: 82% break at action #0).
    invalid = {
        "type": "cast_ballot",
        "ballot_id": UUID,
        "proposal_version": "v1",
        "choice": "approve",
    }  # no rationale -> schema-invalid
    return json.dumps(
        {
            "schema_version": 4,
            "summary": "vote then two posts",
            "actions": [invalid, _sdx_post("First good post body."), _sdx_reaction()],
        }
    )


def test_schema_salvage_recovers_class_c_skip_invalid_sdx039() -> None:
    raw = _complete_schema_invalid_batch()
    # Sanity: it IS complete JSON but the full batch IS schema-invalid.
    json.loads(raw)
    try:
        fa.SdxForumActionBatch.model_validate(json.loads(raw))
        raise AssertionError("the fixture should be schema-invalid")
    except Exception:
        pass
    batch, err = fa.parse_forum_batch(raw, sdx=True, schema_salvage=True)
    assert err is None, f"schema salvage should have recovered the valid tail, got {err!r}"
    assert batch is not None
    # Skip-invalid: the invalid #0 is dropped, the TWO valid followers are kept
    # (the class-(b) stop-at-first rule would recover NOTHING here).
    assert [a.type for a in batch.actions] == ["publish_post", "set_reaction"]
    assert batch.actions[0].model_dump()["body"] == "First good post body."
    # The model's OWN summary is preserved (never fabricated, never truncated):
    assert batch.summary == "vote then two posts"


def test_schema_salvage_flag_off_is_byte_identical_rejection_sdx039() -> None:
    # Default OFF -> the pre-039 path: a class-(c) batch is a structural
    # rejection exactly as before (the feature is genuinely gated).
    batch, err = fa.parse_forum_batch(_complete_schema_invalid_batch(), sdx=True)
    assert batch is None and err == "structural_rejection"


def test_schema_salvage_does_not_rescue_class_b_sdx039() -> None:
    # The sibling flags target DISJOINT classes: a mid-string break (json.loads
    # fails) must NOT be touched by schema_salvage — the prefix path owns it.
    broken = _mid_string_break()
    batch, err = fa.parse_forum_batch(broken, sdx=True, schema_salvage=True)
    assert batch is None and err == "structural_rejection"
    # And the prefix flag does NOT rescue a complete class-(c) batch (json.loads
    # succeeds, so the prefix branch is never entered for it).
    batch, err = fa.parse_forum_batch(_complete_schema_invalid_batch(), sdx=True, prefix_salvage=True)
    assert batch is None and err == "structural_rejection"


def test_schema_salvage_never_dispatches_the_invalid_action_sdx039() -> None:
    # An over-cap body is schema-invalid at #1 with a valid post at #0 and a
    # valid reaction at #2: skip-invalid keeps #0 and #2 and NEVER dispatches
    # the over-cap action (the Pydantic element validator is the arbiter).
    over_cap = _sdx_post("x" * 8500)  # > 8000 cap
    raw = json.dumps(
        {
            "schema_version": 4,
            "summary": "s",
            "actions": [_sdx_post("Survivor A body."), over_cap, _sdx_reaction()],
        }
    )
    json.loads(raw)
    batch, err = fa.parse_forum_batch(raw, sdx=True, schema_salvage=True)
    assert err is None and batch is not None
    assert [a.type for a in batch.actions] == ["publish_post", "set_reaction"]
    assert batch.actions[0].model_dump()["body"] == "Survivor A body."
    # Nothing over-cap survives into the batch:
    assert all(len(a.model_dump().get("body", "")) <= 8000 for a in batch.actions)


def test_schema_salvage_all_invalid_is_rejection_sdx039() -> None:
    # Nothing survives (every action schema-invalid) -> None: a batch is the
    # whole-batch-or-nothing contract, an empty one is not dispatchable.
    raw = json.dumps(
        {
            "schema_version": 4,
            "summary": "s",
            "actions": [
                {"type": "cast_ballot", "ballot_id": UUID, "proposal_version": "v1", "choice": "approve"},
                {"type": "set_reaction", "post_id": UUID},  # missing reaction
            ],
        }
    )
    batch, err = fa.parse_forum_batch(raw, sdx=True, schema_salvage=True)
    assert batch is None and err == "structural_rejection"


def test_schema_salvage_drops_summary_over_cap_sdx039() -> None:
    # The summary is the model's OWN text: over the 600 cap it is dropped to
    # "" (never truncated mid-text, never fabricated) — the actions still
    # survive.
    raw = json.dumps(
        {
            "schema_version": 4,
            "summary": "s" * 700,
            "actions": [
                {"type": "cast_ballot", "ballot_id": UUID, "proposal_version": "v1", "choice": "approve"},
                _sdx_post("Good body."),
            ],
        }
    )
    batch, err = fa.parse_forum_batch(raw, sdx=True, schema_salvage=True)
    assert err is None and batch is not None
    assert batch.summary == ""
    assert [a.type for a in batch.actions] == ["publish_post"]


def test_schema_salvage_validator_lockstep_sdx039() -> None:
    # The validator is the lockstep twin of the controller's parse: flag OFF
    # rejects the class-(c) batch, flag ON accepts the recovered tail — so a
    # salvageable output is never a repair round-trip in the live retry loop.
    from agora.runtime.workflow import _forum_batch_validator

    raw = _complete_schema_invalid_batch()
    assert _forum_batch_validator(raw, sdx=True) is False  # default: no salvage
    assert _forum_batch_validator(raw, sdx=True, schema_salvage=True) is True


# --- Attempt-15 candidate (ADR-SDX-039): truncation salvage for the OVER-CAP floor ---
# The `overcap_empty_keptset` class: a COMPLETE batch whose ONLY defect is a
# string field a few chars over its cap. The skip-invalid salvage (Lever 1)
# cannot reach it — dropping the only action empties the kept-set. Measured
# r12+r13+r14 (probe_truncation_reach.py): 56/56 recover by truncating to cap.


def _overcap_yield_batch() -> str:
    # Single-action SDX batch, yield.reason 550 chars vs the 500 cap — the
    # exact measured shape (r14: yield.reason 517-729, single-action batches).
    return json.dumps(
        {
            "schema_version": 4,
            "summary": "yielding with a too-long reason",
            "actions": [{"type": "yield", "reason": "r" * 550}],
        }
    )


def test_truncate_salvage_recovers_single_action_overcap() -> None:
    raw = _overcap_yield_batch()
    json.loads(raw)  # complete JSON
    try:
        fa.SdxForumActionBatch.model_validate(json.loads(raw))
        raise AssertionError("the fixture should be schema-invalid (550 > 500)")
    except Exception:
        pass
    # Lever 1 (skip-invalid) CANNOT reach this: dropping the only action
    # empties the kept-set.
    batch, err = fa.parse_forum_batch(raw, sdx=True, schema_salvage=True)
    assert batch is None and err == "structural_rejection"
    # The truncation salvage recovers it: the over-cap action IS kept,
    # truncated to the cap.
    batch, err = fa.parse_forum_batch(raw, sdx=True, truncate_salvage=True)
    assert err is None and batch is not None
    assert [a.type for a in batch.actions] == ["yield"]
    action = batch.actions[0].model_dump()
    assert len(action["reason"]) == 500  # exactly at cap, not over
    # Lossy PRESERVATION: the kept text is the model's own prefix, not
    # fabricated or reworded.
    assert action["reason"] == "r" * 500
    # The model's OWN summary is preserved.
    assert batch.summary == "yielding with a too-long reason"


def test_truncate_salvage_flag_off_is_byte_identical_rejection() -> None:
    # Default OFF -> the pre-039 path: the over-cap batch is a structural
    # rejection exactly as before (the feature is genuinely gated).
    batch, err = fa.parse_forum_batch(_overcap_yield_batch(), sdx=True)
    assert batch is None and err == "structural_rejection"


def test_truncate_salvage_never_touches_non_pure_overcap() -> None:
    # PURE over-cap class only: a batch with a shape-invalid action mixed in
    # (missing required field) must NOT be truncated into acceptance — the
    # shape error is the real defect, structural rejection as before.
    raw = json.dumps(
        {
            "schema_version": 4,
            "summary": "s",
            "actions": [
                {"type": "set_reaction", "post_id": UUID},  # missing reaction (shape)
                {"type": "yield", "reason": "r" * 550},  # over cap
            ],
        }
    )
    batch, err = fa.parse_forum_batch(raw, sdx=True, truncate_salvage=True)
    assert batch is None and err == "structural_rejection"


def test_truncate_salvage_multi_field_overcap() -> None:
    # Two over-cap fields in one batch (post body 8500 + yield reason 600):
    # both truncated, both actions kept.
    raw = json.dumps(
        {
            "schema_version": 4,
            "summary": "s",
            "actions": [
                _sdx_post("b" * 8500),  # > 8000 cap
                {"type": "yield", "reason": "r" * 600},  # > 500 cap
            ],
        }
    )
    batch, err = fa.parse_forum_batch(raw, sdx=True, truncate_salvage=True)
    assert err is None and batch is not None
    assert [a.type for a in batch.actions] == ["publish_post", "yield"]
    post = batch.actions[0].model_dump()
    yld = batch.actions[1].model_dump()
    assert len(post["body"]) == 8000 and post["body"] == "b" * 8000
    assert len(yld["reason"]) == 500 and yld["reason"] == "r" * 500


def test_truncate_salvage_disjoint_from_schema_salvage() -> None:
    # Disjoint reach, independently attributable: the multi-action class-(c)
    # shape (over-cap at #1, valid followers) is recovered by Lever 1 alone
    # (truncate flag OFF) — the two flags do not mask each other's telemetry.
    over_cap = _sdx_post("x" * 8500)
    raw = json.dumps(
        {
            "schema_version": 4,
            "summary": "s",
            "actions": [_sdx_post("Survivor A body."), over_cap, _sdx_reaction()],
        }
    )
    batch, err = fa.parse_forum_batch(raw, sdx=True, schema_salvage=True)
    assert err is None and batch is not None
    assert [a.type for a in batch.actions] == ["publish_post", "set_reaction"]
    # And the single-action over-cap shape is recovered by the truncate flag
    # alone (schema flag OFF) — the inverse direction of the disjointness.
    batch, err = fa.parse_forum_batch(_overcap_yield_batch(), sdx=True)
    assert batch is None  # no flags -> rejection
    batch, err = fa.parse_forum_batch(_overcap_yield_batch(), sdx=True, truncate_salvage=True)
    assert err is None and batch is not None


def test_truncate_salvage_validator_lockstep() -> None:
    # The validator is the lockstep twin of the controller's parse: flag OFF
    # rejects the over-cap batch, flag ON accepts the truncated recovery — so
    # a salvageable output is never a repair round-trip in the live retry loop.
    from agora.runtime.workflow import _forum_batch_validator

    raw = _overcap_yield_batch()
    assert _forum_batch_validator(raw, sdx=True) is False  # default: no salvage
    assert _forum_batch_validator(raw, sdx=True, truncate_salvage=True) is True


def test_forum_salvage_never_fabricates_content() -> None:
    # A truncated batch that ends inside a string (no closing quote) is true
    # truncation, beyond the repair's classes -> None (no fabrication).
    truncated = '{"schema_version": 2, "summary": "s", "actions": [{"type": "ca'
    assert salvage_batch(truncated, fa.ForumActionBatch) is None
    # Parses as JSON but fails the schema (a missing required field): salvage
    # must NOT invent the field -> None so the repair loop gets Pydantic feedback.
    content = json.dumps({"schema_version": 2, "actions": [{"type": "set_reaction", "post_id": UUID}]})
    assert salvage_batch(content, fa.ForumActionBatch) is None
    # Non-batch content -> None.
    assert salvage_batch("hello world", fa.ForumActionBatch) is None


def test_forum_salvage_via_parse_forum_batch_string_path() -> None:
    good = json.dumps(
        _batch(
            {
                "type": "cast_ballot",
                "ballot_id": UUID,
                "proposal_version": "v1",
                "choice": "approve",
                "rationale": "The evidence supports the proposal as scoped.",
                "expected_vote_revision": 0,
            }
        )
    )
    fumbled = good.replace("The evidence", 'The "evidence"')
    batch, err = fa.parse_forum_batch(fumbled)
    assert err is None and batch is not None
    assert _dump0(batch)["choice"] == "approve"


def test_salvage_is_model_parameterized() -> None:
    # The SAME engine serves both unions with each model as the arbiter. A
    # genuinely BROKEN doc (unescaped quote) carrying a FORUM-only action is
    # repaired to a schema-valid FORUM batch by the forum model ...
    broken = (
        '{"schema_version":2,"summary":"s","actions":'
        '[{"type":"cast_ballot","ballot_id":"' + UUID + '","proposal_version":"v1",'
        '"choice":"approve","rationale":"The "source" is reliable",'
        '"expected_vote_revision":0}]}'
    )
    try:
        json.loads(broken)
        raise AssertionError("broken doc should not parse")
    except json.JSONDecodeError:
        pass
    forum_repaired = salvage_batch(broken, fa.ForumActionBatch)
    assert isinstance(forum_repaired, fa.ForumActionBatch)
    # ... and the SAME doc is rejected by the research model — cast_ballot is
    # not a research action, so no repair can make it schema-valid there.
    assert salvage_batch(broken, ActionBatch) is None


# --- research union regression (schema v1 unchanged) --------------------------------


def test_research_union_regression_unchanged() -> None:
    # A research batch still parses through the untouched research path
    # (the salvage refactor parameterized the model; behavior is identical).
    research_raw = json.dumps(
        {
            "schema_version": 1,
            "summary": "s",
            "actions": [
                {
                    "type": "publish_post",
                    "new_thread_title": "A finding thread",
                    "kind": "finding",
                    "body": "A research finding body.",
                    "citations": [{"passage_id": "a" * 36, "relation": "supports"}],
                },
                {"type": "yield", "reason": "done", "assignment_completed": True},
            ],
        }
    )
    parsed, err = parse_batch(research_raw)
    assert err is None, err
    assert parsed is not None
    assert [a.type for a in parsed.actions] == ["publish_post", "yield"]
    # The research salvage path (research model as arbiter) still repairs.
    fumbled = research_raw.replace("A research finding body.", 'A "research" finding body.')
    parsed2, err2 = parse_batch(fumbled)
    assert err2 is None and parsed2 is not None
    assert parsed2.actions[-1].type == "yield"


def test_research_batch_rejects_forum_only_action() -> None:
    # The RESEARCH union is disjoint: a forum-only action is structurally
    # rejected there (the mode-specific unions stay separate).
    react = json.dumps(
        {
            "schema_version": 1,
            "summary": "s",
            "actions": [
                {
                    "type": "cast_ballot",
                    "ballot_id": UUID,
                    "proposal_version": "v1",
                    "choice": "approve",
                    "rationale": "A research batch must not accept ballot actions.",
                }
            ],
        }
    )
    parsed, err = parse_batch(react)
    assert parsed is None and err is not None
    # Salvage does NOT bridge the gap (the research model is the arbiter).
    assert salvage_batch(react, ActionBatch) is None


def test_forum_batch_rejects_research_schema_version() -> None:
    # The forum batch is schema v2 (ge=2): a v1 batch is rejected.
    raw = {"schema_version": 1, "summary": "s", "actions": [{"type": "yield"}]}
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate(raw)


# --- policy layer: forum actions are policy-reachable -------------------------------


def test_forum_policy_observer_denied_and_unknown_action_denied() -> None:
    # The pure policy gate (SOC 6.1 + 4.2): an observer permits NOTHING,
    # and an unknown action is denied in a forum session.
    from agora.core.social import forum_action_allowed

    ok, _code = forum_action_allowed(
        "publish_post",
        kind=soc.RunKind.FORUM_SESSION,
        phase=soc.ForumPhase.FORUM,
        role=soc.ForumRole.OBSERVER,
        permissions=None,
    )
    assert ok is False
    ok2, code2 = forum_action_allowed(
        "not_a_real_action",
        kind=soc.RunKind.FORUM_SESSION,
        phase=soc.ForumPhase.FORUM,
        role=soc.ForumRole.PARTICIPANT,
        permissions=None,
    )
    assert ok2 is False
    assert code2 == soc.DenialCode.UNKNOWN_FORUM_ACTION
    # A FORUM-ONLY action in a RESEARCH run is denied by the same guard
    # (the unions are mode-specific; research is governed by base policy).
    ok3, code3 = forum_action_allowed(
        "cast_ballot",
        kind=soc.RunKind.RESEARCH_PROTOCOL,
        phase="INDEPENDENT",
        role=soc.ForumRole.PARTICIPANT,
        permissions=None,
    )
    assert ok3 is False
    assert code3 == soc.DenialCode.NOT_A_FORUM_SESSION


# --- SDX v4 batch constraints (the r7 path — SdxForumActionBatch) -------------
# Probe-3 (ADR-SDX-022) hand-rolled the v4 model for the grammar caps, so the
# v4 validator's own constraint branch never ran under coverage. The v2 (base)
# batch has its own pins above; these are the v4 equivalents — identical rules,
# but a DIFFERENT validator (the one production SDX dispatch validates with).


def _sdx_batch(*actions: dict) -> dict:
    return {"schema_version": 4, "summary": "s", "actions": list(actions)}


def test_sdx_tool_request_must_be_last_and_unique() -> None:
    tool = {"type": "tool_request", "tool": "web_search", "args": {"query": "q"}}
    react = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True}
    # two tool_requests -> violation
    with pytest.raises(ValidationError):
        fa.SdxForumActionBatch.model_validate(_sdx_batch(react, tool, tool))
    # tool_request NOT last -> violation
    with pytest.raises(ValidationError):
        fa.SdxForumActionBatch.model_validate(_sdx_batch(tool, react))
    # tool_request last -> ok
    ok = fa.SdxForumActionBatch.model_validate(_sdx_batch(react, tool))
    assert ok.actions[-1].type == "tool_request"


def test_sdx_forum_read_must_be_last_in_batch() -> None:
    react = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True}
    read = {"type": "forum_read", "read": {"read": "list_topics", "limit": 5}}
    # read BEFORE the action it observes -> violation
    with pytest.raises(ValidationError):
        fa.SdxForumActionBatch.model_validate(_sdx_batch(read, react))
    # read last -> ok
    ok = fa.SdxForumActionBatch.model_validate(_sdx_batch(react, read))
    assert ok.actions[-1].type == "forum_read"


def test_sdx_yield_alone_last_and_xor_tool() -> None:
    y = {"type": "yield"}
    tool = {"type": "tool_request", "tool": "web_search", "args": {}}
    react = {"type": "set_reaction", "post_id": UUID, "reaction": "useful", "enabled": True}
    # two yields -> violation
    with pytest.raises(ValidationError):
        fa.SdxForumActionBatch.model_validate(_sdx_batch(y, y))
    # yield + tool_request in the same batch -> violation
    with pytest.raises(ValidationError):
        fa.SdxForumActionBatch.model_validate(_sdx_batch(y, tool))
    # yield last -> ok
    ok = fa.SdxForumActionBatch.model_validate(_sdx_batch(react, y))
    assert ok.actions[-1].type == "yield"


def test_base_batch_at_most_one_yield() -> None:
    # the v2 batch shares the rules — pin the two-yield raise on it too
    # (the v2 pin above only exercises yield-alone / yield-XOR-tool).
    y = {"type": "yield"}
    with pytest.raises(ValidationError):
        fa.ForumActionBatch.model_validate({"schema_version": 2, "actions": [y, y]})


# --- structural-rejection salvage branches ------------------------------------


def test_parse_forum_batch_unrepairable_is_structural_rejection() -> None:
    # no JSON at all -> json.loads fails, salvage finds nothing to repair,
    # the caller gets the structural_rejection code (the repair loop still
    # gets its feedback message).
    batch, err = fa.parse_forum_batch("The model rambled instead of emitting JSON.")
    assert batch is None
    assert err == "structural_rejection"


def test_parse_batch_unrepairable_is_structural_rejection() -> None:
    # same branch on the RESEARCH v1 parser (parse_batch).
    batch, err = parse_batch("not json at all")
    assert batch is None
    assert err == "structural_rejection"


# --- format_batch_error: no-offset fallback (ADR-0052 defensive branch) --------


def test_format_batch_error_without_pos_uses_head_fallback(monkeypatch) -> None:
    # json.JSONDecodeError always carries .pos; a bare ValueError (some
    # backends / wrappers) does not — the formatter must degrade to the
    # first-600-chars window instead of raising AttributeError.
    import json as _json

    from agora.core.policy import format_batch_error

    def _boom(_s: str):
        raise ValueError("unparseable (no offset available)")

    monkeypatch.setattr(_json, "loads", _boom)
    msg = format_batch_error('{"summary": "s", "actions": []}', forum=True, sdx=True)
    assert msg is not None
    assert "Parse error: unparseable (no offset available)" in msg
    assert "Start of the broken output" in msg
    assert "first 31 chars" in msg  # full input (31 < 600, no truncation)


# --- §21.5 lockstep: taught caps == enforced caps (attempt-7 ADR) -------------


def _schema_string_caps(model) -> dict[tuple[str, str], int]:
    """Every (action_type, str_field) -> max_length across the batch model's
    discriminated-union members (introspected by the `type` Literal default)."""
    import agora.core.actions as _ac

    caps: dict[tuple[str, str], int] = {}
    for _mod in (fa, _ac):
        for _name, _obj in vars(_mod).items():
            if not (isinstance(_obj, type) and hasattr(_obj, "model_fields")):
                continue
            _tf = _obj.model_fields.get("type")
            if _tf is None or not isinstance(getattr(_tf, "default", None), str):
                continue
            for _f, _fi in _obj.model_fields.items():
                _mx = None
                for _m in _fi.metadata or ():
                    _c = getattr(_m, "max_length", None)
                    if _c is not None:
                        _mx = _c
                if _mx is not None:
                    caps[(_tf.default, _f)] = int(_mx)
    return caps


def _taught_caps(sdx: bool) -> dict[tuple[str, str], int]:
    """Every cap the grammar TEXT teaches (caps_rules + the tags line).

    caps_rules forms:
      'publish_post' 'body' <=8000 chars
      'cast_ballot' 'rationale' 10-2000
      'flag_content' / 'open_moderation_case' 'note' <=300
    plus: 'at most 6 tags' -> publish_post.tags.
    """
    import re as _re

    text = fa.forum_action_schema_text(sdx=sdx)
    caps: dict[tuple[str, str], int] = {}
    # ADR-SDX-029: the original regex required the literal word "chars" after
    # the number, which only 'publish_post' 'body' <=8000 chars uses — so the
    # pin silently covered 2 of 10 taught caps (note/rationale were NEVER
    # protected, exactly the fields ADR-SDX-028 re-caps). This form handles
    # N-way slash chains ('a' / 'b' / 'c' 'field') and range caps (10-2000).
    cap_rx = _re.compile(
        r"((?:'\w+'\s*/\s*)*'\w+')\s+'(\w+)'(?:\s*<=)?\s*(?:(\d+)\s*-\s*)?(\d+)(?:\s*chars?)?"
    )
    for m in cap_rx.finditer(text):
        chain, field, _lo, hi = m.group(1), m.group(2), m.group(3), m.group(4)
        for a in _re.findall(r"'(\w+)'", chain):
            caps[(a, field)] = int(hi)
    tm = _re.search(r"at most (\d+) tags", text)
    if tm:
        caps[("publish_post", "tags")] = int(tm.group(1))
    return caps


@pytest.mark.parametrize("sdx", [False, True], ids=["v2-flag-off", "v3-sdx"])
def test_teach_caps_match_schema_caps_sdx027(sdx: bool) -> None:
    """§21.5 lockstep (the ADR-0058 class): every length cap the forum grammar
    TEACHES must equal the cap the Pydantic model ENFORCES, for both flag
    states. attempt-7 (SDX-026) root-caused a 300-vs-500 taught/forced scare to
    a probe artifact, and the full arm's 21/32 invalids were string_too_long —
    the model over-ran a *taught* cap. A taught/forced divergence would make the
    model follow the number it was taught and pay a repair round-trip for the
    difference, indistinguishable from model discipline. This pin fails the
    build if any taught cap ever drifts from the schema cap (either direction),
    so a future field re-cap is forced to touch both in the same change.
    """
    schema = _schema_string_caps(fa._forum_batch_model(sdx))
    taught = _taught_caps(sdx)
    assert taught, "taught-caps parser returned nothing — caps_rules format changed; update the regex"
    mismatch = {k: (taught[k], schema.get(k)) for k in taught if schema.get(k) != taught[k]}
    assert not mismatch, (
        f"§21.5 lockstep violated (sdx={sdx}): taught != enforced for {mismatch!r} — "
        "the model is taught one number and the schema rejects at another"
    )


@pytest.mark.parametrize("sdx", [False, True], ids=["v2-flag-off", "v3-sdx"])
def test_no_static_body_range_taught_sdx038(sdx: bool) -> None:
    """ADR-SDX-038 (attempt-11 verdict): the SDX-037 body soft-target is
    REVERTED — attempt-11 showed a static taught range anchors the 27B to the
    TOP of the range (cap-as-target on a range; accepted-body register
    drifted 2784→5811→6056 across reps) and the register is a drifting
    session property a taught range cannot hold. No static body range may be
    re-taught in either flag state; the enforced cap stays 8,000 (taught in
    the main HARD LENGTH CAPS line, unchanged). The correct lever is
    session/activation length, not a body range."""
    text = fa.forum_action_schema_text(sdx=sdx)
    assert "aim for 3,000" not in text
    assert "LENGTH TARGET" not in text
    # The enforced body cap is still taught at 8000 (revert touched nothing
    # but the removed soft-target sentence).
    assert "publish_post' 'body' " in text and "<=8000" in text


@pytest.mark.parametrize("sdx", [False, True], ids=["v2-flag-off", "v3-sdx"])
def test_body_soft_target_not_parsed_as_enforced_cap_sdx037(sdx: bool) -> None:
    """ADR-SDX-037 lever 1 (pin risk, explicit in the ADR): the soft-target
    phrase is worded WITHOUT the "'action' 'field' <=N chars" form the
    `_taught_caps` regex parses, so it must NOT register as an enforced cap.
    The parser must still return EXACTLY the enforced caps set — and the
    `publish_post.body` taught value must remain the 8,000 enforced cap, not
    the 6,000 soft target. If a future edit re-words the target into the
    parsed form, this fails and forces the taught/enforced split back in line."""
    schema = _schema_string_caps(fa._forum_batch_model(sdx))
    taught = _taught_caps(sdx)
    # The soft target added NO new (action, field) taught-cap entries.
    extra = {k: v for k, v in taught.items() if k not in schema}
    assert not extra, f"soft target parsed as an enforced cap (sdx={sdx}): {extra!r}"
    # The enforced body cap is still taught at 8000, not drifted to the soft target.
    assert taught.get(("publish_post", "body")) == 8000, (
        "publish_post.body taught cap drifted off the 8,000 enforced cap — "
        f"got {taught.get(('publish_post', 'body'))!r}"
    )


@pytest.mark.parametrize("sdx", [False, True], ids=["v2-flag-off", "v3-sdx"])
def test_stance_independence_clause_sdx039_lever2(sdx: bool) -> None:
    """ADR-SDX-039 Lever 2 (attempt-14, r14): the stance-independence Part A
    clause is an sdx-ONLY static one-liner in ``stance_rules`` — the SAME
    surface ADR-SDX-037 lever 2 (the "your FIRST action is 'declare_stance'"
    line) used, so §21.5-lockstep-safe (no grammar change; re-weights the
    existing legal stance vocabulary). ON (sdx=True) = the clause is present;
    OFF (sdx=False) = byte-identical to pre-lever (the whole SDX stance block
    is absent, so the clause is too). The clause text is the ADR-drafted
    verbatim sentence; this pin fails the build if it drifts out of the
    grammar text (probe/production drift, the ADR-0058 class)."""
    text = fa.forum_action_schema_text(sdx=sdx)
    assert ("YOUR OWN assessment of the evidence in the thread" in text) == sdx
    assert ("'support' is not a default" in text) == sdx
    assert ("do not soften a real objection" in text) == sdx
    if sdx:
        # The ADR-SDX-037 first-action line it stacks on must survive intact.
        assert "your FIRST action is 'declare_stance'" in text
