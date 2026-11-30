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


# ---------------------------------------------------------------------------
# (g) read cap + DecisionStepOut surface
# ---------------------------------------------------------------------------


def test_read_cap_is_soc01_default() -> None:
    assert FORUM_READS_PER_ACTIVATION == 3


def test_decision_step_out_forum_reads_default() -> None:
    from agora.runtime.workflow import DecisionStepOut

    field = {f.name for f in dataclasses.fields(DecisionStepOut)}
    assert "forum_reads" in field
