"""ADR-0066 (f4) — pure unit tests for the FORUM AGENT-EXECUTION slice.

Complements test_forum_actions.py (action-schema parsing) and the SOC-3/5
integration tests (session lifecycle). Covers the EXECUTION wiring:

  (a) family routing — _family_for_run forum vs research (the Phase crash-site
      guards in context_loader/tools dispatch off run.kind, same discriminator);
  (b) participation_identity — stored forum_participation → (role, flags)
      (list, single-value, None, corrupted role);
  (c) forum_action_allowed / role_allows — pure policy matrix (observer,
      missing permission, non-forum session, non-dispatchable phase);
  (d) ForumActionController applier/event-map integrity — 13/13 keys, both
      maps aligned, subclass wiring (execute_batch/_check_references present);
  (e) _forum_batch_validator — the run_model_step family-aware validator;
  (f) format_batch_error(forum=True) — repair feedback uses the FORUM grammar
      (research regression: forum=False unchanged);
  (g) read cap constant + DecisionStepOut.forum_reads surface.
"""

from __future__ import annotations

import dataclasses
import json

import pytest

from agora.core import events
from agora.core.policy import format_batch_error
from agora.core.social import (
    FORUM_ACTIONS,
    FORUM_AGENT_PHASES,
    FORUM_PHASE_VALUES,
    FORUM_READS_PER_ACTIVATION,
    SDX_MODERATION_ACTIONS,
    SDX_STANCE_ACTIONS,
    DenialCode,
    ForumRole,
    PermissionFlag,
    RunKind,
    forum_action_allowed,
    participation_identity,
    role_allows,
)
from agora.db.models import Run
from agora.runtime.workflow import (
    _batch_validator,
    _family_for_run,
    _forum_batch_validator,
)
from agora.services.controller import BatchExecution
from agora.services.forum_controller import (
    _FORUM_APPLIERS,
    _FORUM_EVENT_MAP,
    ForumActionController,
)

FORUM_V2 = 2
RESEARCH_V1 = 1


def _forum_read_json() -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "scan",
            "actions": [{"type": "forum_read", "read": {"read": "list_topics", "limit": 5}}],
        }
    )


def _yield_v1_json() -> str:
    return json.dumps(
        {
            "schema_version": RESEARCH_V1,
            "summary": "done",
            "actions": [{"type": "yield", "reason": "complete"}],
        }
    )


# ---------------------------------------------------------------------------
# (a) family routing
# ---------------------------------------------------------------------------


def test_family_for_run_forum_session() -> None:
    assert _family_for_run(Run(kind=RunKind.FORUM_SESSION.value)) == "forum"


@pytest.mark.parametrize("kind", ["research_protocol", "hybrid", ""])
def test_family_for_run_research_kinds(kind: str) -> None:
    # Every non-forum kind (including pre-SOC default rows) stays research —
    # the research path is bit-for-bit the pre-ADR-0066 path.
    assert _family_for_run(Run(kind=kind)) == "research"


# ---------------------------------------------------------------------------
# (b) participation_identity
# ---------------------------------------------------------------------------


def test_participation_identity_none_defaults() -> None:
    role, flags = participation_identity(None)
    assert role is ForumRole.PARTICIPANT
    assert flags is None


def test_participation_identity_list_permissions() -> None:
    role, flags = participation_identity(
        {
            "role": "participant",
            "permissions": ["post", "react", "vote"],
        }
    )
    assert role is ForumRole.PARTICIPANT
    assert flags is not None
    assert flags["post"] is True
    assert flags["react"] is True
    assert flags["vote"] is True
    assert flags["propose"] is False
    # every known flag materializes (explicit False, not absent)
    assert set(flags) == {f.value for f in PermissionFlag}


def test_participation_identity_single_value_permission() -> None:
    # A corrupted/legacy row carrying a bare string (not a list) degrades
    # to the single-flag set — never raises.
    _role, flags = participation_identity({"role": "participant", "permissions": "post"})
    assert flags is not None
    assert flags["post"] is True
    assert flags["react"] is False


def test_participation_identity_corrupted_role_degrades() -> None:
    role, flags = participation_identity({"role": "not-a-role", "permissions": ["post"]})
    assert role is ForumRole.PARTICIPANT
    assert flags is not None and flags["post"] is True


def test_participation_identity_empty_permissions_list() -> None:
    # An explicit empty list is a real "no extra flags" set (all False),
    # distinct from None (which means "role defaults apply").
    _role, flags = participation_identity({"role": "participant", "permissions": []})
    assert flags is not None
    assert all(v is False for v in flags.values())


# ---------------------------------------------------------------------------
# (c) pure policy matrix
# ---------------------------------------------------------------------------


def _perm(*flags: str) -> dict[str, bool]:
    return {f.value: (f.value in flags) for f in PermissionFlag}


def test_observer_permits_nothing() -> None:
    for flag in PermissionFlag:
        assert role_allows(ForumRole.OBSERVER, _perm("post", "react", "vote"), flag) is False
        allowed, denial = forum_action_allowed(
            "publish_post",
            kind=RunKind.FORUM_SESSION,
            phase="FORUM",
            role=ForumRole.OBSERVER,
            permissions=_perm("post"),
        )
        assert allowed is False
        assert denial is DenialCode.MISSING_PERMISSION


def test_missing_permission_denied() -> None:
    allowed, denial = forum_action_allowed(
        "create_proposal",
        kind=RunKind.FORUM_SESSION,
        phase="FORUM",
        role=ForumRole.PARTICIPANT,
        permissions=_perm("post"),  # no propose flag
    )
    assert allowed is False
    assert denial is DenialCode.MISSING_PERMISSION


def test_permission_granted_allowed() -> None:
    allowed, denial = forum_action_allowed(
        "cast_ballot",
        kind=RunKind.FORUM_SESSION,
        phase="FORUM",
        role=ForumRole.PARTICIPANT,
        permissions=_perm("vote"),
    )
    assert allowed is True
    assert denial is None


def test_non_forum_session_rejects_forum_only_action() -> None:
    allowed, denial = forum_action_allowed(
        "create_proposal",  # a FORUM_ONLY action
        kind=RunKind.RESEARCH_PROTOCOL,
        phase="INDEPENDENT",
        role=ForumRole.PARTICIPANT,
        permissions=_perm("propose"),
    )
    assert allowed is False
    assert denial is DenialCode.NOT_A_FORUM_SESSION


def test_non_agent_phase_denied() -> None:
    # FORUM_CLOSING is system-only; DONE is terminal (both in FORUM_PHASE_VALUES).
    closing = "FORUM_CLOSING"
    assert closing in FORUM_PHASE_VALUES
    assert closing not in FORUM_AGENT_PHASES
    allowed, denial = forum_action_allowed(
        "publish_post",
        kind=RunKind.FORUM_SESSION,
        phase=closing,
        role=ForumRole.PARTICIPANT,
        permissions=_perm("post"),
    )
    assert allowed is False
    assert denial is DenialCode.PHASE_NOT_AGENT_DISPATCHABLE


def test_unknown_forum_action_denied() -> None:
    allowed, denial = forum_action_allowed(
        "propose_claim",  # research-only type
        kind=RunKind.FORUM_SESSION,
        phase="FORUM",
        role=ForumRole.PARTICIPANT,
        permissions=_perm("post"),
    )
    assert allowed is False
    assert denial is DenialCode.UNKNOWN_FORUM_ACTION


# ---------------------------------------------------------------------------
# (d) ForumActionController applier/event-map integrity
# ---------------------------------------------------------------------------


def test_applier_and_event_maps_carry_all_permitted_families() -> None:
    # SOC 6.1 base 13 + SDX §11.1 stance families (ADR-SDX-005) + the S4
    # moderation family (ADR-SDX-008): the maps carry EVERY permitted forum
    # action family.
    expected = FORUM_ACTIONS | SDX_STANCE_ACTIONS | SDX_MODERATION_ACTIONS
    assert set(_FORUM_APPLIERS) == expected
    assert set(_FORUM_EVENT_MAP) == expected
    assert len(_FORUM_APPLIERS) == len(expected) == 22
    assert all(callable(v) for v in _FORUM_APPLIERS.values())


def test_event_map_types_are_catalog_events() -> None:
    # Every mapped event type is a real catalog entry (the SOC-10d
    # completeness gate enforces this for the REST surface; pin it for the
    # agent-execution surface too).
    for etype, _builder in _FORUM_EVENT_MAP.values():
        assert etype in events.EVENT_PAYLOAD_MODELS, f"{etype} not in event catalog"


def test_forum_controller_overrides_research_seams() -> None:
    # The subclass overrides the research-specific seams (ADR-0066 decision:
    # subclass, inherit the audit/outcome machinery). _apply_action is NOT
    # overridden — the forum dispatch point is _forum_apply_action.
    own = set(vars(ForumActionController))
    for seam in ("execute_batch", "_check_references", "_forum_apply_action"):
        assert seam in own, f"ForumActionController does not override {seam}"


def test_batch_execution_has_forum_reads_slot() -> None:
    from agora.services.controller import BatchVerdict

    field = {f.name for f in dataclasses.fields(BatchExecution)}
    assert "forum_reads" in field
    b = BatchExecution(verdict=BatchVerdict(True, (), None), outcomes=[])
    assert b.forum_reads is None
    b.forum_reads = [{"read": {"read": "list_topics", "limit": 10}}]
    assert len(b.forum_reads) == 1


# ---------------------------------------------------------------------------
# (e) _forum_batch_validator — the run_model_step family-aware validator
# ---------------------------------------------------------------------------


def test_forum_validator_accepts_forum_v2() -> None:
    assert _forum_batch_validator(_forum_read_json()) is True


def test_forum_validator_rejects_research_v1() -> None:
    # A research-schema (v1) batch is NOT a valid ForumActionBatch.
    assert _forum_batch_validator(_yield_v1_json()) is False


def test_forum_validator_rejects_non_json() -> None:
    assert _forum_batch_validator("this is not json") is False


def test_research_validator_unchanged() -> None:
    # The research validator is the pre-ADR-0066 path: it accepts research v1
    # and rejects the forum v2 grammar (cross-family asymmetry).
    assert _batch_validator(_yield_v1_json()) is True
    assert _batch_validator(_forum_read_json()) is False


def test_forum_validator_rescues_complete_batch_plus_stray_closer() -> None:
    # ADR-SDX-026 (attempt-7 lockstep finding): a complete valid batch + one
    # stray trailing `}` is MALFORMED JSON (json.loads fails) — the old outer
    # json.loads gate returned False before the ADR-SDX-024 salvage was ever
    # reachable, so the live loop paid a repair round-trip for a shape that
    # parse_forum_batch rescues directly. The forum validator now passes the
    # string straight through, so the salvage fires at attempt 1.
    assert _forum_batch_validator(_forum_read_json() + "}") is True


def test_forum_validator_still_rejects_genuinely_malformed() -> None:
    # ADR-SDX-026: the salvage is conservative — a payload whose trailing data
    # is NOT a pure bracket-closer run (a second document, or a mid-string
    # truncation) must still be rejected, never "fixed" by guessing.
    assert _forum_batch_validator(_forum_read_json() + '{"type":"yield"}') is False
    truncated = _forum_read_json()[: len(_forum_read_json()) // 2]
    assert _forum_batch_validator(truncated) is False


# ---------------------------------------------------------------------------
# (f) format_batch_error forum grammar
# ---------------------------------------------------------------------------


def test_format_batch_error_forum_v2_valid() -> None:
    assert format_batch_error(_forum_read_json(), forum=True) is None


def test_format_batch_error_cross_family_asymmetry() -> None:
    # The observable family split: each validator rejects the OTHER family's
    # schema version and accepts its own valid batch (the repair TEXT is
    # family-agnostic, so the accept/reject verdict is the discriminator).
    assert format_batch_error(_yield_v1_json(), forum=True) is not None
    assert format_batch_error(_forum_read_json()) is not None
    assert format_batch_error(_yield_v1_json()) is None
    assert format_batch_error(_forum_read_json(), forum=True) is None


def test_format_batch_error_forum_rejects_empty_actions() -> None:
    err = format_batch_error(
        json.dumps({"schema_version": FORUM_V2, "summary": "s", "actions": []}), forum=True
    )
    assert err is not None
    assert "at least 1 item" in err


# --- ADR-SDX-018: the repair prompt must diagnose the SDX (v4) grammar ---------
#
# The validator (_forum_batch_validator(sdx=True)) accepts the v4 SDX batch
# (stance family) when AGORA_FEATURE_SOCIAL_DYNAMICS is on. The repair
# diagnosis (format_batch_error) MUST re-parse against the SAME schema, else it
# reports a VALID declare_stance as an unknown tag and tells the model to remove
# an action it was taught to emit (spec §21.5 lockstep: validator/repair/probe).
SDX_V4 = 4


def _stance_v4_json() -> str:
    return json.dumps(
        {
            "schema_version": SDX_V4,
            "summary": "declare a stance",
            "actions": [
                {
                    "type": "declare_stance",
                    "target_kind": "hypothesis_post",
                    "target_id": "h1",
                    "position": "support",
                    "confidence": 0.7,
                    "rationale": "the cited evidence supports the hypothesis",
                    "evidence_refs": [],
                    "role_context": "organic",
                }
            ],
        }
    )


def test_format_batch_error_sdx_valid_stance_accepted_sdx018() -> None:
    # The lockstep fix: a VALID v4 stance batch is accepted when diagnosed
    # against the SDX schema (sdx=True) — exactly what the live worker's
    # validator accepts under AGORA_FEATURE_SOCIAL_DYNAMICS=1.
    assert format_batch_error(_stance_v4_json(), forum=True, sdx=True) is None


def test_format_batch_error_sdx_stance_rejected_on_v2_schema_sdx018() -> None:
    # The bug the fix removes, pinned: without sdx the SAME valid v4 batch is
    # re-parsed against the 13-family v2 model and the stance action is flagged
    # as an unknown tag — the repair prompt would tell the model to remove an
    # action it was taught to emit.
    err = format_batch_error(_stance_v4_json(), forum=True)  # old behavior
    assert err is not None
    assert "declare_stance" in err
    assert "does not match any of the expected tags" in err


def test_format_batch_error_sdx_invalid_diagnosed_on_right_schema_sdx018() -> None:
    # A genuinely INVALID v4 batch (a stance with an out-of-range confidence)
    # diagnosed against the SDX schema (sdx=True): the stance tag is RECOGNIZED
    # and the diagnosis surfaces the real failing FIELD (confidence), proving
    # the SDX schema validated the action rather than flagging it as an unknown
    # tag. ADR-SDX-021: with the flat 22-family union the error is a single
    # precise field line (loc actions.0.declare_stance.confidence), not the
    # 58-line class-name cascade the old nested union produced — so the
    # discriminator is now the field, not a class name.
    bad = json.loads(_stance_v4_json())
    bad["actions"][0]["confidence"] = 1.5  # out of [0.0, 1.0]
    err = format_batch_error(json.dumps(bad), forum=True, sdx=True)
    assert err is not None
    assert "declare_stance" in err  # SDX tag recognized (not an unknown tag)
    assert "confidence" in err  # the real failing field surfaces
    # Control: the SAME batch diagnosed with the v2-only path does NOT know the
    # stance family — it flags the tag as unknown (the pre-ADR-SDX-018 bug).
    old = format_batch_error(json.dumps(bad), forum=True)
    assert old is not None
    assert "does not match any of the expected tags" in old


def test_format_batch_error_sdx_flag_off_still_uses_v2_sdx018() -> None:
    # Feature-off lockstep: with sdx=False the SDX repair prompt keeps the v2
    # grammar (a stance batch is a structural rejection) — flag off = no SDX
    # actions in the schema (T-SDX-01), so the diagnosis matches that.
    err = format_batch_error(_stance_v4_json(), forum=True, sdx=False)
    assert err is not None
    assert "does not match any of the expected tags" in err


def test_forum_validator_sdx_lockstep_with_repair_sdx018() -> None:
    # The two halves the worker wires together must AGREE on a valid v4 batch:
    # the validator (sdx=True) accepts it AND the repair diagnosis (sdx=True)
    # returns None (nothing to repair) — so a valid batch never gets a spurious
    # repair message. This is the §21.5 invariant the live stack relies on
    # (AGORA_FEATURE_SOCIAL_DYNAMICS=1).
    assert _forum_batch_validator(_stance_v4_json(), sdx=True) is True
    assert format_batch_error(_stance_v4_json(), forum=True, sdx=True) is None
    # And they must DISAGREE on a genuinely-invalid v4 batch: the validator
    # rejects it (False) and the repair diagnosis is non-None (a real fix to
    # feed back) — both driven by the SAME SDX schema.
    bad = json.loads(_stance_v4_json())
    bad["actions"][0]["confidence"] = 1.5
    bad_json = json.dumps(bad)
    assert _forum_batch_validator(bad_json, sdx=True) is False
    assert format_batch_error(bad_json, forum=True, sdx=True) is not None


# --- ADR-SDX-021: de-noised SDX union signal + precise repair feedback --------
#
# The r7 live round's 68 forum invalid_output calls decomposed into 21 JSON
# corruption + 46 schema rejections (34 of them string_too_long@rationale).
# Two independent code defects amplified the cost: (1) the nested
# `ForumAction | DeclareStance | ...` union made Pydantic cascade-probe every
# base branch on ONE real defect (58 noise lines that corrupted the repair
# message); (2) format_batch_error omitted the model's actual string length and
# anchored JSON-parse context at the wrong end. These tests pin both fixes.


def test_sdx_mixed_batch_reports_single_precise_error_sdx021() -> None:
    # A valid declare_stance + a publish_post whose ONLY defect is an
    # over-length rationale: the flat 22-family union reports EXACTLY ONE
    # precise error (the string_too_long) — not the 58-line class-name cascade
    # the old nested union produced (S70h: the real r7 mixed batch went from
    # 58 errors to 1 after the flat-union fix, accept/reject unchanged).
    import uuid

    from pydantic import ValidationError

    from agora.core.forum_actions import SdxForumActionBatch

    mixed = {
        "schema_version": 4,
        "summary": "post + stance",
        "actions": [
            {
                "type": "publish_post",
                "new_thread_title": "t",
                "body": "b",
                "kind": "comment",
                "intent": "discussion",
                "tags": [],
                "mentions": [],
            },
            {
                "type": "declare_stance",
                "target_kind": "thread",
                "target_id": str(uuid.uuid4()),
                "position": "support",
                "confidence": 0.72,
                "rationale": "x" * 1500,  # > 1200 cap (ADR-SDX-029 re-cap)
                "evidence_refs": [],
            },
        ],
    }
    with pytest.raises(ValidationError) as excinfo:
        SdxForumActionBatch.model_validate(mixed)
    errs = excinfo.value.errors()
    assert len(errs) == 1, [e["type"] for e in errs]
    assert errs[0]["type"] == "string_too_long"
    assert tuple(errs[0]["loc"]) == ("actions", 1, "declare_stance", "rationale")


def test_repair_feedback_reports_actual_string_length_sdx021() -> None:
    # string_too_long now names the model's ACTUAL length and the cap, so the
    # repair can trim by a known amount instead of guessing (r7: 34/46 schema
    # rejections were over-length rationale).
    bad = json.loads(_stance_v4_json())
    bad["actions"][0]["rationale"] = "x" * 1500  # > 1200 cap (ADR-SDX-029 re-cap)
    err = format_batch_error(json.dumps(bad), forum=True, sdx=True)
    assert err is not None
    assert "your value was 1500 chars" in err
    assert "cap is 1200" in err


def test_repair_feedback_anchors_json_parse_error_position_sdx021() -> None:
    # The 27B's JSON corruption sits MID-document (r7 parse offsets 4.8k-7k
    # chars), so the feedback anchors the context window on the decoder's own
    # offset — not the first 600 chars, which never contain the broken quote.
    prefix = "x" * 5000  # push the broken char far past the old 600-char head
    broken = f'{{"summary": "{prefix}unescaped " quote here"}}'
    err = format_batch_error(broken, forum=True, sdx=True)
    assert err is not None
    assert "char " in err  # the decoder offset is named
    assert 'unescaped " quote' in err  # the context window is AROUND the spot
    assert "UNESCAPED double quote" in err  # the 27B's dominant root cause named


# ---------------------------------------------------------------------------
# (g) read cap + DecisionStepOut surface
# ---------------------------------------------------------------------------


def test_read_cap_is_soc01_default() -> None:
    assert FORUM_READS_PER_ACTIVATION == 3


def test_decision_step_out_forum_reads_default() -> None:
    from agora.runtime.workflow import DecisionStepOut

    field = {f.name for f in dataclasses.fields(DecisionStepOut)}
    assert "forum_reads" in field
