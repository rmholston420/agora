"""SOC-6 unit tests: hierarchical budget scope policy (SOC 9.1/9.2, ADR-0061 §8).

Pure policy layer (``core/budget_scopes.py``): no DB, no clock, no actor
identity — the ceiling/lock-order/rollover math every scope reserve/settle
consumer defers to. The DB primitive (``ScopeLedger``) is exercised in
``tests/integration/test_budget_scopes_soc6.py`` against the dev database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from agora.core.budget_scopes import (
    SCOPE_AGENT_SOCIAL,
    SCOPE_GLOBAL_PROMOTED,
    SCOPE_GLOBAL_SOCIAL,
    SCOPE_ROOM_SOCIAL,
    SCOPE_SESSION,
    SCOPE_TOKENS,
    BudgetScopeRef,
    ScopeCeiling,
    all_ceilings_fail,
    canonical_scope_key,
    fits_ceilings,
    order_scopes,
    scope_ceilings,
    scope_ref,
    session_scope_refs,
    settle_scope_quantity,
    utc_day_window,
)

POLICY = {
    "global_social_tokens_per_utc_day": 200_000,
    "room_social_tokens_per_utc_day": 100_000,
    "room_social_activations_per_utc_day": 24,
    "agent_social_tokens_per_utc_day": 30_000,
    "agent_social_activations_per_utc_day": 8,
    "session_max_tool_calls": 3,
}
BUDGET = {"max_tokens": 50_000, "max_activations": 12, "max_tool_calls": 3}


def _at(day: str = "2026-11-26", hour: int = 12) -> datetime:
    return datetime.fromisoformat(f"{day}T{hour:02d}:00:00+00:00")


# --- §9.1 windowing ---------------------------------------------------------


def test_utc_day_window_is_half_open_calendar_day() -> None:
    start, end = utc_day_window(_at("2026-11-26", 23))
    assert start == _at("2026-11-26", 0)
    assert end == _at("2026-11-27", 0)
    assert end - start == timedelta(days=1)


def test_utc_day_window_is_calendar_not_rolling_24h() -> None:
    # 23:59 on day N and 00:01 on day N+1 are DIFFERENT windows (calendar,
    # not a rolling 24-hour clock).
    _, end_n = utc_day_window(_at("2026-11-26", 23))
    start_np1, _ = utc_day_window(_at("2026-11-27", 0))
    assert start_np1 == end_n


def test_naive_now_is_treated_as_utc() -> None:
    start, end = utc_day_window(datetime(2026, 11, 26, 6, 30))
    assert start == datetime(2026, 11, 26, tzinfo=UTC)
    assert end == datetime(2026, 11, 27, tzinfo=UTC)


def test_scope_ref_stamps_the_reservation_day() -> None:
    ref = scope_ref(SCOPE_ROOM_SOCIAL, "room-1", now=_at("2026-11-26", 23))
    assert ref.window_start == _at("2026-11-26", 0)
    assert ref.window_end == _at("2026-11-27", 0)


def test_scope_ref_requires_now_when_windowed() -> None:
    with pytest.raises(ValueError):
        scope_ref(SCOPE_GLOBAL_SOCIAL, "global")


def test_session_scope_is_not_windowed() -> None:
    ref = scope_ref(SCOPE_SESSION, "run-1", now=_at(), windowed=False)
    assert ref.window_start is None and ref.window_end is None


# --- §9.1 canonical four scopes + §9.2 lock order ----------------------------


def test_session_scope_refs_is_the_canonical_four() -> None:
    refs = session_scope_refs(room_id="r1", agent_id="a1", session_run_id="run1", now=_at())
    assert [r.scope_type for r in refs] == [
        SCOPE_AGENT_SOCIAL,
        SCOPE_GLOBAL_SOCIAL,
        SCOPE_ROOM_SOCIAL,
        SCOPE_SESSION,
    ]
    assert [r.scope_key for r in refs] == ["a1", "global", "r1", "run1"]
    # The session scope is not windowed; the three UTC-day scopes are.
    for r in refs:
        if r.scope_type == SCOPE_SESSION:
            assert r.window_start is None
        else:
            assert r.window_start is not None and r.window_end is not None


def test_session_scope_refs_without_agent_is_three() -> None:
    refs = session_scope_refs(room_id="r1", agent_id=None, session_run_id="run1", now=_at())
    assert {r.scope_type for r in refs} == {SCOPE_GLOBAL_SOCIAL, SCOPE_ROOM_SOCIAL, SCOPE_SESSION}
    # Still canonically ordered.
    keys = [canonical_scope_key(r) for r in refs]
    assert keys == sorted(keys)


def test_order_scopes_is_sorted_canonical_keys() -> None:
    refs = [
        scope_ref(SCOPE_SESSION, "run1", now=_at(), windowed=False),
        scope_ref(SCOPE_GLOBAL_SOCIAL, "global", now=_at()),
        scope_ref(SCOPE_AGENT_SOCIAL, "a1", now=_at()),
    ]
    ordered = order_scopes(refs)
    assert [r.scope_type for r in ordered] == [SCOPE_AGENT_SOCIAL, SCOPE_GLOBAL_SOCIAL, SCOPE_SESSION]
    # Deterministic: re-ordering the same set is stable.
    assert [canonical_scope_key(r) for r in order_scopes(list(reversed(refs)))] == [
        canonical_scope_key(r) for r in ordered
    ]


def test_canonical_key_distinguishes_days() -> None:
    day1 = scope_ref(SCOPE_ROOM_SOCIAL, "r1", now=_at("2026-11-26"))
    day2 = scope_ref(SCOPE_ROOM_SOCIAL, "r1", now=_at("2026-11-27"))
    assert canonical_scope_key(day1) != canonical_scope_key(day2)
    # Same-day same-type same-key collapse to one canonical key (one row).
    again = scope_ref(SCOPE_ROOM_SOCIAL, "r1", now=_at("2026-11-26", 23))
    assert canonical_scope_key(again) == canonical_scope_key(day1)


# --- §4.1 ceilings -----------------------------------------------------------


def test_scope_ceilings_global_social() -> None:
    assert scope_ceilings(SCOPE_GLOBAL_SOCIAL, policy=POLICY, session_budget=BUDGET) == {
        SCOPE_TOKENS: 200_000
    }


def test_scope_ceilings_room_social() -> None:
    assert scope_ceilings(SCOPE_ROOM_SOCIAL, policy=POLICY, session_budget=BUDGET) == {
        "tokens": 100_000,
        "activations": 24,
    }


def test_scope_ceilings_agent_social() -> None:
    assert scope_ceilings(SCOPE_AGENT_SOCIAL, policy=POLICY, session_budget=BUDGET) == {
        "tokens": 30_000,
        "activations": 8,
        "tool_calls": 3,
    }


def test_scope_ceilings_session_from_budget() -> None:
    assert scope_ceilings(SCOPE_SESSION, policy=POLICY, session_budget=BUDGET) == {
        "tokens": 50_000,
        "activations": 12,
        "tool_calls": 3,
    }


def test_scope_ceilings_promoted_research_defaults_zero() -> None:
    # §9.4: no minting — the promoted-research scopes have no ceiling until
    # the operator configures them (empty map = nothing reserved on them).
    assert scope_ceilings(SCOPE_GLOBAL_PROMOTED, policy=POLICY, session_budget=BUDGET) == {}


def test_scope_ceilings_unknown_type_raises() -> None:
    with pytest.raises(ValueError):
        scope_ceilings("bogus", policy=POLICY, session_budget=BUDGET)


# --- §9.2 fits / atomic all-ceilings-fail ------------------------------------


def _ce(
    ref: BudgetScopeRef, ceilings: dict, spent: dict | None = None, reserved: dict | None = None
) -> ScopeCeiling:
    return ScopeCeiling(ref=ref, ceilings=ceilings, spent=spent or {}, reserved=reserved or {})


def test_fits_ceilings_accepts_within_all() -> None:
    global_ce = _ce(scope_ref(SCOPE_GLOBAL_SOCIAL, "g", now=_at()), {"tokens": 100})
    room_ce = _ce(scope_ref(SCOPE_ROOM_SOCIAL, "r", now=_at()), {"tokens": 60})
    assert fits_ceilings([global_ce, room_ce], {"tokens": 40}) == []


def test_fits_ceilings_exact_limit_is_allowed() -> None:
    ce = _ce(scope_ref(SCOPE_ROOM_SOCIAL, "r", now=_at()), {"tokens": 60})
    assert fits_ceilings([ce], {"tokens": 60}) == []


def test_fits_ceilings_one_over_denies_and_names_resources() -> None:
    global_ce = _ce(scope_ref(SCOPE_GLOBAL_SOCIAL, "g", now=_at()), {"tokens": 100})
    room_ce = _ce(
        scope_ref(SCOPE_ROOM_SOCIAL, "r", now=_at()),
        {"tokens": 60, "activations": 2},
        spent={"tokens": 55},
    )
    denials = fits_ceilings([global_ce, room_ce], {"tokens": 10, "activations": 1})
    # Global: 0 + 10 <= 100 fits. Room: 55 + 10 > 60 tokens AND 0 + 1 <= 2 fits.
    assert len(denials) == 1
    assert denials[0].scope_key == canonical_scope_key(room_ce.ref)
    assert denials[0].resources == ["tokens"]


def test_fits_ceilings_reserved_counts_against_availability() -> None:
    # In-flight reservations count: 50 reserved + 20 new > 60 -> denied.
    ce = _ce(scope_ref(SCOPE_ROOM_SOCIAL, "r", now=_at()), {"tokens": 60}, reserved={"tokens": 50})
    denials = fits_ceilings([ce], {"tokens": 20})
    assert len(denials) == 1


def test_fits_ceilings_zero_ceiling_blocks_any_quantity() -> None:
    ce = _ce(scope_ref(SCOPE_SESSION, "run1", now=_at(), windowed=False), {"tool_calls": 0})
    assert fits_ceilings([ce], {"tool_calls": 0}) == []
    assert len(fits_ceilings([ce], {"tool_calls": 1})) == 1


def test_fits_ceilings_missing_ceiling_is_unbounded() -> None:
    ce = _ce(scope_ref(SCOPE_GLOBAL_SOCIAL, "g", now=_at()), {"tokens": 10})
    # fetch_bytes has no ceiling on the global-social scope -> unbounded.
    assert fits_ceilings([ce], {"fetch_bytes": 10**9}) == []


def test_all_ceilings_fail_true_when_every_scope_crosses() -> None:
    g = _ce(scope_ref(SCOPE_GLOBAL_SOCIAL, "g", now=_at()), {"tokens": 10})
    r = _ce(scope_ref(SCOPE_ROOM_SOCIAL, "r", now=_at()), {"tokens": 10})
    assert all_ceilings_fail([g, r], {"tokens": 11}) is True
    # One fits -> not "all fail" (the reservation is still DENIED, but only
    # the crossed scopes are named).
    assert all_ceilings_fail([g, r], {"tokens": 5}) is False


def test_all_ceilings_fail_false_when_any_fits() -> None:
    g = _ce(scope_ref(SCOPE_GLOBAL_SOCIAL, "g", now=_at()), {"tokens": 10})
    r = _ce(scope_ref(SCOPE_ROOM_SOCIAL, "r", now=_at()), {"tokens": 100})
    assert all_ceilings_fail([g, r], {"tokens": 11}) is False


def test_all_ceilings_fail_empty_scope_list() -> None:
    assert all_ceilings_fail([], {"tokens": 5}) is False


def test_fits_ceilings_multiple_resources_in_one_scope() -> None:
    ce = _ce(
        scope_ref(SCOPE_ROOM_SOCIAL, "r", now=_at()),
        {"tokens": 60, "activations": 2},
        spent={"tokens": 55},
        reserved={"activations": 2},
    )
    denials = fits_ceilings([ce], {"tokens": 10, "activations": 1})
    assert len(denials) == 1
    # Both resources crossed their ceilings -> both named, sorted.
    assert denials[0].resources == ["activations", "tokens"]


# --- §9.1 conservative settlement (delegates to the base rules) ---------------


def test_settle_scope_quantity_uses_actual_usage() -> None:
    charged, uncertain = settle_scope_quantity(1000.0, 42)
    assert charged == 42.0
    assert uncertain is False


def test_settle_scope_quantity_missing_usage_is_conservative() -> None:
    charged, uncertain = settle_scope_quantity(1000.0, None)
    assert charged == 1000.0
    assert uncertain is True


def test_settle_scope_quantity_zero_usage_is_real() -> None:
    charged, uncertain = settle_scope_quantity(1000.0, 0)
    assert charged == 0.0
    assert uncertain is False
