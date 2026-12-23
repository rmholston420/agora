"""Motion 03-F6 / ADR-0015 option (c) reconciliation rule — contract tests.

These encode the F6 spec's frozen decision rule and pre-registered control as
executable assertions (docs/research/motion03f6-reconciliation-mechanicality-
spec.md; ops/research/adjudications/debate-03/03-adjudication.md). The live
2-h F6-config-c burn measures the operational cost (5a/5b/5c) on top of this
mechanical core; these tests pin the rule's semantics so the burn measures
only timing, not logic.
"""

from __future__ import annotations

from agora.core.reconciliation import (
    MAX_REEXECUTE,
    StepRecord,
    code_signature_hash,
    reconcile,
    verify_control,
)


def _step(ordinal: int, name: str, cv: str | None, sig=("String",)) -> StepRecord:
    return StepRecord(
        ordinal=ordinal,
        name=name,
        signature_hash=code_signature_hash(name, sig),
        code_version=cv,
    )


# ---- pre-registered F6 control --------------------------------------------


def test_f6_control_isolates_the_variable():
    """The control (step 3: String -> (String, Vec<String>), same name, same
    count) MUST be hash-detectable while deliberately NOT name-detectable."""
    # name unchanged ("step3"), param TYPES changed (String -> String + Vec<String>)
    ctl = verify_control(
        old_name="step3",
        new_name="step3",
        old_sig=("String",),
        new_sig=("String", "Vec<String>"),
    )
    assert ctl["hash_detects"] is True  # replay-incompatible -> flagged
    assert ctl["name_detects"] is False  # name comparison must NOT see it
    assert ctl["isolated"] is True


def test_code_signature_hash_is_stable_and_sensitive():
    # stable under reformatting (whitespace) ...
    a = code_signature_hash("step3", (" String ", " Vec<String> "))
    b = code_signature_hash("step3", ("String", "Vec<String>"))
    assert a == b
    # ... but sensitive to a real signature change (type count)
    c = code_signature_hash("step3", ("String",))
    assert a != c
    # and to a type reorder
    d = code_signature_hash("step3", ("Vec<String>", "String"))
    assert a != d


# ---- the F6 scenario: exactly one step's code version changed --------------


def _f6_steps() -> tuple[StepRecord, ...]:
    """A 3-step run; step 3 was checkpointed under an OLD code version, the
    rest under the CURRENT one (the pre-registered control applied mid-run)."""
    return (
        _step(1, "step1", cv="V2"),
        _step(2, "step2", cv="V2"),
        _step(3, "step3", cv="V1"),  # old version -> flagged
    )


def test_f6_flags_exactly_one_step_and_is_bounded():
    d = reconcile("V2", _f6_steps())
    assert d.flagged == (3,)
    assert d.stand_authority == (1, 2)
    assert d.bounded is True
    assert d.trust_decisions == 0  # fully mechanical (5c = 0)
    assert d.action == "re-execute-flagged"
    assert d.verdict == "ADVANCE"  # flagged <=1, bounded, 5c<=1


def test_reconcile_is_deterministic_on_re_run():
    """The 're-run reproduces the same flag set' ADVANCE half, proven (not
    just measured live): two independent calls on the same input are equal."""
    a = reconcile("V2", _f6_steps())
    b = reconcile("V2", _f6_steps())
    assert a.flagged == b.flagged == (3,)
    assert a.stand_authority == b.stand_authority
    assert a.trust_decisions == b.trust_decisions
    assert a.deterministic is True


def test_no_code_change_flags_nothing():
    steps = (_step(1, "step1", cv="V2"), _step(2, "step2", cv="V2"))
    d = reconcile("V2", steps)
    assert d.flagged == ()
    assert d.action == "none"
    assert d.trust_decisions == 0
    assert d.verdict is None  # nothing to reconcile is not an ADVANCE/FLIP signal


def test_no_checkpoint_is_not_flagged():
    """A step with no checkpoint yet (first run) is not a reconciliation case."""
    steps = (_step(1, "step1", cv=None), _step(2, "step2", cv="V2"))
    d = reconcile("V2", steps)
    assert d.flagged == (2,) or d.flagged == ()  # step1 (None) never flagged
    assert 1 not in d.flagged


# ---- the FLIP condition: majority-flagged is judgment-dependent -----------


def test_majority_flagged_is_flip():
    """flagged fraction > 50% -> FLIP (the reconciliation is no longer bounded
    / mechanical — the inverted-c alternative should be considered)."""
    steps = (
        _step(1, "step1", cv="V1"),
        _step(2, "step2", cv="V1"),
        _step(3, "step3", cv="V2"),
    )
    d = reconcile("V2", steps)  # 2 of 3 = 66.7% > 50%
    assert d.flagged == (1, 2)
    assert d.bounded is False  # 2 > MAX_REEXECUTE
    assert d.trust_decisions == 1  # operator must choose among >1 changed steps
    assert d.action == "operator-trust-required"
    assert d.verdict == "FLIP"


def test_empty_run_is_no_op():
    d = reconcile("V2", ())
    assert d.flagged == () and d.action == "none" and d.trust_decisions == 0


def test_max_reexecute_constant_is_one():
    assert MAX_REEXECUTE == 1


# --- F6 flag gate: flag off must be a true no-op (verified 2026-12-22) ---


async def test_f6_flag_off_checkpoint_step_is_no_op(monkeypatch):
    from agora.runtime import reconcile_code_version as rcv
    from agora.settings import AgoraSettings

    recorded: list = []
    monkeypatch.setattr(
        rcv,
        "record_step_checkpoint",
        lambda *a, **k: recorded.append((a, k)),
    )
    settings = AgoraSettings()
    settings.AGORA_FEATURE_F6_CODE_RECONCILE = False
    await rcv.checkpoint_step(settings, object, activation_id="a1", step_name="s1")
    assert recorded == []


async def test_f6_flag_on_checkpoint_step_records(monkeypatch):
    from agora.runtime import reconcile_code_version as rcv
    from agora.settings import AgoraSettings

    recorded: list = []
    monkeypatch.setattr(
        rcv,
        "record_step_checkpoint",
        lambda *a, **k: recorded.append((a, k)),
    )
    settings = AgoraSettings()
    settings.AGORA_FEATURE_F6_CODE_RECONCILE = True
    await rcv.checkpoint_step(settings, lambda: None, activation_id="a1", step_name="s1")
    assert len(recorded) == 1


async def test_f6_decorator_flag_off_passthrough_and_propagates(monkeypatch):
    from agora.runtime import reconcile_code_version as rcv
    from agora.settings import AgoraSettings

    recorded: list = []
    monkeypatch.setattr(
        rcv,
        "record_step_checkpoint",
        lambda *a, **k: recorded.append((a, k)),
    )
    settings = AgoraSettings()
    settings.AGORA_FEATURE_F6_CODE_RECONCILE = False
    deco = rcv.f6_instrumented(get_settings=lambda: settings, get_session_factory=lambda: None)

    @deco
    async def ok_step(activation_id):
        return 42

    @deco
    async def boom_step(activation_id):
        raise ValueError("boom")

    assert await ok_step("a1") == 42
    try:
        await boom_step("a1")
        raise AssertionError("exception swallowed")
    except ValueError:
        pass
    assert recorded == []
