"""SDX T3.3/T3.4 — pure-core intervention consumer tests (spec §7.3).

Covers the deterministic dashboard + wake-selection consumers in
``core/attention_dashboard.py``:
  * T-SDX-21 ``hub`` — hub cap applied for non-participants + per-item
    ``selection_reason`` recorded.
  * T-SDX-22 bridge quota — out-of-community items guaranteed when
    available, graceful degrade when not.
  * T-SDX-18 — cross-family pairing order, fair-share bonus, coalesced
    wake ref (woken once), dissent target.
  * T-SDX-19 show-priors — own metrics + room aggregates only.
  * T-SDX-20 — operator framing + echo rate.
"""

from agora.core.attention_dashboard import (
    REASON_BRIDGE,
    REASON_DEFAULT,
    REASON_DIRECT,
    AttentionItem,
    build_attention_dashboard,
    coalesced_wake_ref,
    cross_family_first,
    fair_share_bonus,
    operator_echo_rate,
    operator_framing_text,
    select_dissent_target,
    show_priors_section,
)


def _item(
    i: int, *, thread: str | None = None, author: str = "a1", at: str = "", fams: int = 0
) -> AttentionItem:
    return AttentionItem(
        id=f"p{i:02d}", author_agent_id=author, thread_id=thread, created_at=at, useful_families=fams
    )


# --- T-SDX-21: hub scenario (hub cap + selection_reason) --------------------


def test_hub_cap_spreads_attention_for_non_participant_t21():
    """Seven items in one thread (the hub), agent is NOT in that thread →
    at most ``hub_item_cap`` (40% of the dashboard) items may come from the
    top thread; the excess is dropped with reason ``hub_cap``."""
    hub = [_item(i, thread="t-hub", author=f"b{i}", at=f"2026-01-01T00:0{i}:00") for i in range(7)]
    other = [_item(20 + i, thread=None, author=f"c{i}", at=f"2025-12-31T01:0{i}:00") for i in range(5)]
    rep = build_attention_dashboard(hub + other, agent_id="me", hub_cap=0.4, dashboard_size=10)
    top_kept = [d for d in rep.items if d.item.thread_id == "t-hub"]
    # 40% of 10 = 4 max from the hub.
    assert len(top_kept) == 4
    hub_dropped = [d for d, r in rep.dropped if r == "hub_cap"]
    assert len(hub_dropped) == 3, "excess top-thread items are dropped, not silently lost"
    assert all(d.thread_id == "t-hub" for d in hub_dropped)


def test_hub_cap_not_applied_to_direct_participant_t21():
    """A DIRECT participant of the top thread gets the full dashboard — the
    cap only spreads attention for agents NOT in that thread (spec §7.3)."""
    hub = [_item(i, thread="t-hub", author=f"b{i}", at=f"2026-01-01T00:0{i}:00") for i in range(7)]
    other = [_item(20 + i, thread=None, author=f"c{i}", at=f"2026-01-01T01:0{i}:00") for i in range(5)]
    rep = build_attention_dashboard(
        hub + other, agent_id="me", agent_thread_ids=frozenset({"t-hub"}), hub_cap=0.4, dashboard_size=10
    )
    top_kept = [d for d in rep.items if d.item.thread_id == "t-hub"]
    assert len(top_kept) == 7, "participant sees all hub items"
    assert all(r != "hub_cap" for _, r in rep.dropped)
    # the participant's own-thread items are marked direct_reply
    assert sum(1 for d in rep.items if d.selection_reason == REASON_DIRECT) >= 7


def test_selection_reason_recorded_per_item_t21():
    """Every kept item carries a selection_reason (operator-only record)."""
    items = [
        _item(1, thread="t1", author="x", at="2026-01-01T00:00:01"),
        _item(2, thread=None, author="y", at="2026-01-01T00:00:02"),
        _item(3, thread="t1", author="z", at="2026-01-01T00:00:03"),
    ]
    rep = build_attention_dashboard(items, agent_id="me", dashboard_size=10)
    reasons = {d.item.id: d.selection_reason for d in rep.items}
    assert set(reasons.values()) <= {REASON_DEFAULT, REASON_DIRECT, REASON_BRIDGE}
    assert reasons["p01"] == REASON_DEFAULT
    assert rep.items, "items are kept (no drops here)"


# --- T-SDX-22: bridging quota ------------------------------------------------


def test_bridge_quota_pulls_out_of_community_items_t22():
    """When the dashboard is all-in-community, the bridge quota forces ≥1
    out-of-community item (marked ``bridge_quota``), preferring items with
    useful reactions from ≥2 families and recency."""
    in_comm = [_item(i, thread=None, author=f"a{i}", at=f"2026-01-01T00:0{i}:00") for i in range(8)]
    # The out-of-community items are OLDER than the in-community ones, so the
    # base (recency) fill drops them — the bridge quota must then pull one back
    # in. out2 has 2 useful families → it wins over out1 (0) regardless of the
    # small recency gap (the spec's stated order: recency AND useful-reactions).
    out_low = _item(50, thread=None, author="out1", at="2025-12-31T00:00:00", fams=0)
    out_high = _item(51, thread=None, author="out2", at="2025-12-31T00:01:00", fams=2)
    comm = {f"a{i}": "famA" for i in range(8)}
    comm["out1"] = "famB"
    comm["out2"] = "famC"
    rep = build_attention_dashboard(
        in_comm + [out_low, out_high],
        agent_id="me",
        agent_community="famA",
        author_community=comm,
        bridge_quota=1,
        dashboard_size=8,
    )
    bridge = [d for d in rep.items if d.selection_reason == REASON_BRIDGE]
    assert len(bridge) == 1
    # out2 wins: ≥2 useful families beats recency (the quota's stated order).
    assert bridge[0].item.id == "p51"
    assert len(rep.items) == 8, "quota does not grow the dashboard"


def test_bridge_quota_degrades_gracefully_when_none_available_t22():
    """No out-of-community items exist → the dashboard is kept as-is (no
    error, no placeholder): degrade gracefully (spec §7.3)."""
    in_comm = [_item(i, thread=None, author=f"a{i}", at=f"2026-01-01T00:0{i}:00") for i in range(5)]
    rep = build_attention_dashboard(
        in_comm,
        agent_id="me",
        agent_community="famA",
        author_community={f"a{i}": "famA" for i in range(5)},
        bridge_quota=1,
        dashboard_size=5,
    )
    assert len(rep.items) == 5
    assert rep.dropped == []


def test_bridge_quota_satisfied_naturally_needs_no_fill():
    """The dashboard already has ≥ quota out-of-community items → no
    displacement happens."""
    in_comm = [_item(i, thread=None, author=f"a{i}", at=f"2026-01-01T00:0{i}:00") for i in range(4)]
    out = _item(90, thread=None, author="o1", at="2026-01-01T00:05:00", fams=1)
    comm = {f"a{i}": "famA" for i in range(4)}
    comm["o1"] = "famB"
    rep = build_attention_dashboard(
        in_comm + [out],
        agent_id="me",
        agent_community="famA",
        author_community=comm,
        bridge_quota=1,
        dashboard_size=5,
    )
    bridge = [d for d in rep.items if d.selection_reason == REASON_BRIDGE]
    assert len(bridge) == 0, "no forced fill when the quota is already met"
    assert len(rep.items) == 5


# --- T-SDX-18: wake-selection consumers --------------------------------------


def test_cross_family_pairing_prefers_other_family_t18():
    """Reply/review wake candidates: an eligible DIFFERENT-family agent is
    preferred when one has remaining allowance; order within buckets is
    stable; exhausted agents sink."""
    author = "qwen"
    cands = [
        {"agent_id": "q1", "family": "qwen", "remaining": 1},
        {"agent_id": "l1", "family": "llama", "remaining": 1},
        {"agent_id": "q2", "family": "qwen", "remaining": 0},
        {"agent_id": "g1", "family": "gemma", "remaining": 2},
    ]
    out = cross_family_first(author, cands)
    order = [c["agent_id"] for c in out]
    assert order == ["l1", "g1", "q1", "q2"], "different-family first, stable order, exhausted last"


def test_cross_family_pairing_inactive_returns_unchanged_t18():
    cands = [
        {"agent_id": "q1", "family": "qwen", "remaining": 1},
        {"agent_id": "l1", "family": "llama", "remaining": 1},
    ]
    assert cross_family_first("qwen", cands, active=False) == cands
    assert cross_family_first(None, cands) == cands, "unknown author family → no reordering"


def test_fair_share_bonus_below_median_only_t18():
    bonus = fair_share_bonus({"a": 1.0, "b": 0.2, "c": 0.5, "d": 0.4})
    # sorted [0.2, 0.4, 0.5, 1.0] → median 0.45: only b (0.2) and d (0.4)
    # are strictly below; c (0.5) and a (1.0) get no bonus.
    assert bonus["a"] == 0.0
    assert bonus["c"] == 0.0, "at/above median gets no bonus"
    assert bonus["b"] > 0.0 and bonus["d"] > 0.0
    assert round(bonus["b"], 6) > bonus["d"], "deeper shortfall → larger bonus"
    assert fair_share_bonus({}) == {}


def test_coalesced_wake_ref_stable_and_bounded_t18():
    """T-SDX-18: the dissenter is woken ONCE — the ref is identical across
    repeat interventions on the same (room, kind, agent, scope) and is
    bounded to the 128-char ref column."""
    r1 = coalesced_wake_ref("dissent", "room-1", "agent-1", "scope-9")
    r2 = coalesced_wake_ref("dissent", "room-1", "agent-1", "scope-9")
    assert r1 == r2
    assert len(r1) <= 127
    assert coalesced_wake_ref("scout", "room-1", "agent-1") != r1
    assert coalesced_wake_ref("dissent", "room-1", "agent-2", "scope-9") != r1


def test_select_dissent_target_prefers_other_family():
    cands = [
        {"agent_id": "q1", "family": "qwen"},
        {"agent_id": "l1", "family": "llama"},
    ]
    assert select_dissent_target("qwen", cands)["agent_id"] == "l1"
    # no other family available → deterministic fallback (lowest id)
    assert select_dissent_target("qwen", [cands[0]])["agent_id"] == "q1"
    assert select_dissent_target(None, []) is None


# --- T-SDX-19: show-priors ----------------------------------------------------


def test_show_priors_own_metrics_and_room_aggregates_only_t19():
    text = show_priors_section(
        own_metrics={"critique_yield": 0.3, "evidence_yield": 0.1},
        room_aggregates={"modularity": 0.71, "attention_hhi": 0.42},
    )
    assert "critique_yield=0.3" in text
    assert "evidence_yield=0.1" in text
    assert "modularity=0.71" in text
    # the section is structurally incapable of carrying peer values — the
    # only inputs are the agent's own metrics + room aggregates.
    assert "your:" in text and "room:" in text


def test_show_priors_empty_state_is_empty_string():
    assert show_priors_section({}, {}) == ""


# --- T-SDX-20: operator framing + echo rate ----------------------------------


def test_operator_framing_is_non_directive_t20():
    text = operator_framing_text("Please focus on the storage layer.")
    assert "not a directive" in text
    assert "Please focus on the storage layer." in text


def test_operator_echo_rate_counts_restatements_t20():
    op = {"thread_id": "t1", "body": "we should focus on the storage layer for this task today"}
    echo = {"thread_id": "t1", "body": "I think we should focus on the storage layer for this task"}
    original = {"thread_id": "t1", "body": "concern: the connection pool leaks under load"}
    cross_thread = {"thread_id": "t2", "body": "we should focus on the storage layer for this task"}
    assert operator_echo_rate([op], [echo]) == 1.0
    assert operator_echo_rate([op], [original]) == 0.0
    assert operator_echo_rate([op], [cross_thread]) == 0.0, "echo is thread-scoped"
    assert operator_echo_rate([op], [echo, original]) == 0.5
    assert operator_echo_rate([op], []) == 0.0
