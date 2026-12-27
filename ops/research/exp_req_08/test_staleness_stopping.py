"""Pure tests for the staleness-aware stopping rule (no GPU, no fire)."""

from exp_req_08.staleness_stopping import (
    AppraisedPassage,
    RoundAppraisal,
    decide,
    staleness_flags_in,
)


def app(passages, verdict_changed=False):
    return RoundAppraisal(tuple(passages), verdict_changed)


def test_staleness_flag_stops_and_surfaces_flag():
    d = decide(1, app([AppraisedPassage("p-0001", ("superseded",))], verdict_changed=True))
    assert d.stop and d.reason == "staleness_flag"
    assert d.flagged == (("p-0001", "superseded"),)


def test_staleness_flag_wins_over_max_rounds():
    d = decide(5, app([AppraisedPassage("p-0002", ("retracted",))]))
    assert d.reason == "staleness_flag"


def test_all_staleness_flags_recognised():
    for flag in ("superseded", "retracted", "version-mismatch"):
        d = decide(1, app([AppraisedPassage("p-0001", (flag,))]))
        assert d.stop and d.reason == "staleness_flag", flag


def test_non_staleness_flags_do_not_stop():
    d = decide(1, app([AppraisedPassage("p-0001", ("low-quality",))], verdict_changed=True))
    assert not d.stop and d.reason == "new_signal"


def test_new_signal_continues_below_cap():
    d = decide(2, app([AppraisedPassage("p-0001")], verdict_changed=True))
    assert not d.stop and d.reason == "new_signal"


def test_max_rounds_stops_even_with_new_signal():
    d = decide(5, app([AppraisedPassage("p-0001")], verdict_changed=True))
    assert d.stop and d.reason == "max_rounds"


def test_no_new_signal_stops():
    d = decide(1, app([AppraisedPassage("p-0001")], verdict_changed=False))
    assert d.stop and d.reason == "no_new_signal"


def test_custom_max_rounds():
    assert decide(3, app([], verdict_changed=True), max_rounds=3).reason == "max_rounds"
    assert not decide(2, app([], verdict_changed=True), max_rounds=3).stop


def test_staleness_flags_in_order_and_filtered():
    passages = (
        AppraisedPassage("p-1", ("low-quality",)),
        AppraisedPassage("p-2", ("retracted", "superseded")),
        AppraisedPassage("p-3"),
    )
    assert staleness_flags_in(passages) == (("p-2", "retracted"), ("p-2", "superseded"))
