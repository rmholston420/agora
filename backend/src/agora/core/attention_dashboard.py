"""SDX T3.3/T3.4 — deterministic intervention CONSUMERS (spec §7.3).

ADR-SDX-007: interventions change attention + wake selection ONLY — they
never edit, hide or fabricate posts. This module is the PURE core the
context loader (dashboard) and the social scheduler (wake selection)
consume: each function takes the live-effect parameters (read by the
caller from ``sdx_dynamics_effects``) plus deterministic inputs and
returns the reshaped result. No DB, no model, no wall clock — fully
unit-testable, and every output carries the operator-visible
``selection_reason`` the spec §7.3 requires ("Agents are not told which
intervention shaped their dashboard. The operator always sees it …").

Effect kinds consumed here (the ``sdx_dynamics_effects`` surface):

* ``hub_cap`` (T-SDX-21) — cap the share of top-thread attention items
  for agents who are NOT direct participants.
* ``bridge_quota`` (T-SDX-22) — guarantee ≥ ``quota of of`` items come
  from outside the agent's community (recency + useful-reactions order).
* ``fair_share`` (T-SDX-18) — wake priority bonus for agents below the
  median activation share (extends SRC-1.0 starvation protection).
* ``cross_family_pairing`` (T-SDX-18) — reorder reply/review wake
  candidates to prefer an eligible agent from a different family.
* ``scout_wake`` / assign-dissent (T-SDX-18) — the coalesced wake target.

Standing context (NOT effect rows — spec §6.5/§6.6):
* :func:`show_priors_section` (T-SDX-19) — own metrics + room aggregates
  only; the signature structurally cannot accept peer values.
* :func:`operator_framing_text` / :func:`operator_echo_rate` (T-SDX-20) —
  a non-directive trusted framing for operator posts + the echo metric.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agora.core.standing import StandingParams, ranking_shift

# --- selection_reason vocabulary (spec §7.3 / line 584) ---------------------
# Each attention item records the REASON it is present. The base reasons are
# the SRC-1.0 attention reasons; the SDX reasons mark where an intervention
# shaped the dashboard. Agents never see these strings (operator-only, via the
# context-inspection record).
REASON_DEFAULT = "default"
REASON_DIRECT = "direct_reply"
REASON_BRIDGE = "bridge_quota"
REASON_FAIR = "fair_share"
REASON_OPERATOR = "operator"


@dataclass(frozen=True)
class AttentionItem:
    """One candidate dashboard item (a visible post for an activated agent).

    ``thread_id`` None = a top-level post (no thread). ``author_agent_id`` is
    the post author. ``created_at`` is an ISO-8601 string used ONLY for
    deterministic recency ordering (higher = more recent). ``useful_families``
    is the number of DISTINCT families that reacted ``useful`` (the bridge
    quota prefers items endorsed by ≥ 2 families).
    """

    id: str
    author_agent_id: str
    thread_id: str | None = None
    created_at: str = ""
    useful_families: int = 0
    is_operator: bool = False


@dataclass(frozen=True)
class DashboardItem:
    """A kept dashboard item + its operator-visible ``selection_reason``."""

    item: AttentionItem
    selection_reason: str


@dataclass
class DashboardReport:
    """The built dashboard: kept (ordered) items + dropped (with reason)."""

    items: list[DashboardItem] = field(default_factory=list)
    dropped: list[tuple[AttentionItem, str]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# T-SDX-21 / T-SDX-22 — dashboard construction (hub cap + bridge quota)
# ---------------------------------------------------------------------------


def _top_thread(items: list[AttentionItem]) -> str | None:
    """The thread with the MOST candidate items (the "hub"). Deterministic:
    highest count, then lexicographically smallest thread id breaks ties.
    Top-level items (thread None) are never the hub."""
    counts: dict[str, int] = {}
    for it in items:
        if it.thread_id is not None:
            counts[it.thread_id] = counts.get(it.thread_id, 0) + 1
    if not counts:
        return None
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def _is_direct_participant(item: AttentionItem, agent_id: str, agent_thread_ids: frozenset[str]) -> bool:
    """A direct participant authored the item OR is in that thread."""
    if item.author_agent_id == agent_id:
        return True
    return bool(item.thread_id is not None and item.thread_id in agent_thread_ids)


def _recency_key(it: AttentionItem) -> tuple[str, str]:
    """Deterministic recency order: newer first, then id (stable tie-break)."""
    return (it.created_at, it.id)


def build_attention_dashboard(
    items: list[AttentionItem],
    *,
    agent_id: str,
    agent_thread_ids: frozenset[str] | set[str] | None = None,
    agent_community: str | None = None,
    author_community: dict[str, str] | None = None,
    hub_cap: float | None = None,
    bridge_quota: int | None = None,
    bridge_of: int = 5,
    dashboard_size: int = 20,
    standing_tiebreak: dict[str, tuple[float | None, float | None, int]] | None = None,
    standing_params: StandingParams | None = None,
) -> DashboardReport:
    """Pure dashboard builder (spec §7.3).

    Order of operations (deterministic):
      1. Rank candidates: direct-participation items first (their thread is
         the agent's), then recency. This is the base SRC-1.0 dashboard.
      2. ``hub_cap`` (if not None and the agent is NOT a direct participant
         in the top thread): items from the top thread may occupy at most
         ``hub_cap`` of the kept dashboard. Excess top-thread items are
         dropped (reason ``hub_cap``) — the spreading intervention.
      3. ``bridge_quota`` (if not None): at least ``bridge_quota`` of the
         ``bridge_of`` kept slots MUST come from OUTSIDE the agent's
         community. Fill from out-of-community candidates by recency, then by
         ``useful_families >= 2``, marking them ``bridge_quota``. Degrades
         gracefully: if fewer out-of-community items exist, keep what is
         available (no error).

    ``dashboard_size`` bounds the kept list (the agent's attention budget).
    Operator posts (``is_operator=True``) are PINNED: spec line 96 forbids
    interventions hiding posts and spec 6.6 requires operator posts to always
    be rendered in agent context — they occupy the dashboard head and never
    count against the budget (they are trusted context, not attention items).
    Every kept item carries a ``selection_reason`` (operator-only).
    """
    agent_threads = frozenset(agent_thread_ids or ())
    comm_of = author_community or {}

    # Operator posts are pinned front (spec 6.6 + line 96: never hidden,
    # never budget-capped). The remaining items compete for the budget.
    pinned = [it for it in items if it.is_operator]
    pinned.sort(key=_recency_key, reverse=True)
    items = [it for it in items if not it.is_operator]
    budget = max(0, dashboard_size - len(pinned))

    def community(it: AttentionItem) -> str | None:
        return comm_of.get(it.author_agent_id)

    def is_outside(it: AttentionItem) -> bool:
        if agent_community is None or community(it) is None:
            return False
        return community(it) != agent_community

    # --- step 1: base rank (direct first, then recency) --------------------
    # Two stable passes: (a) newest-first within the whole list, then
    # (b) direct-participants before everyone else. This is the base SRC-1.0
    # dashboard order (an agent's own thread is the most relevant).
    ordered = sorted(items, key=_recency_key, reverse=True)
    ordered = sorted(ordered, key=lambda it: 0 if _is_direct_participant(it, agent_id, agent_threads) else 1)

    # Step 1b (SDX §7.4 / T5.6, gated): standing as a SMALL tiebreaker —
    # rank_weight applied to the author's critique + question yield, capped
    # at max_standing_shift positions (ranking_shift is a pure, capped
    # function). Ties on the adjusted rank keep the base order (stable).
    if standing_tiebreak:
        params = standing_params or StandingParams()

        def _tie_key(pair: tuple[int, AttentionItem]) -> tuple[int, int]:
            idx, it = pair
            info = standing_tiebreak.get(it.author_agent_id)
            if info is None:
                return (idx + 1, idx)
            crit, ques, eff = info
            adj = ranking_shift(
                base_rank=idx + 1,
                critique_yield_rate=crit,
                question_yield_rate=ques,
                effective_axes=eff,
                params=params,
            )
            return (adj, idx)

        ordered = [it for _rank, it in sorted(enumerate(ordered), key=_tie_key)]

    kept: list[DashboardItem] = []
    dropped: list[tuple[AttentionItem, str]] = []
    top = _top_thread(items)

    # --- step 2: hub cap ----------------------------------------------------
    cap: float | None = None
    if hub_cap is not None and top is not None:
        agent_in_top = any(
            it.thread_id == top and _is_direct_participant(it, agent_id, agent_threads) for it in items
        )
        if not agent_in_top:
            cap = float(hub_cap)

    cap_allowed = None
    if cap is not None and budget > 0:
        cap_allowed = max(1, int(budget * cap))

    # Fill the dashboard in base-rank order, enforcing the hub cap. When the
    # bridge quota is active, out-of-community items that don't fit are
    # RESERVED (not dropped): they are the quota's candidate pool and the
    # bridge step may displace a lower-priority kept item for them.
    bridge_active = bridge_quota is not None and budget > 0
    base_dropped: list[AttentionItem] = []
    for it in ordered:
        if len(kept) >= budget:
            if bridge_active and is_outside(it):
                base_dropped.append(it)
            else:
                dropped.append((it, "dashboard_full"))
            continue
        if cap_allowed is not None and it.thread_id == top:
            top_kept = sum(1 for d in kept if d.item.thread_id == top)
            if top_kept >= cap_allowed:
                dropped.append((it, "hub_cap"))
                continue
        reason = REASON_DIRECT if _is_direct_participant(it, agent_id, agent_threads) else REASON_DEFAULT
        kept.append(DashboardItem(item=it, selection_reason=reason))

    # --- step 3: bridge quota ----------------------------------------------
    if bridge_active and bridge_quota is not None:
        need = min(bridge_quota, budget)
        outside_kept = sum(1 for d in kept if is_outside(d.item))
        if outside_kept < need:
            # Candidates: the reserved out-of-community items first (they were
            # the best-ranked by the base order), then any not yet seen.
            kept_ids = {d.item.id for d in kept}
            candidates = [it for it in base_dropped if it.id not in kept_ids]
            for it in ordered:
                if it.id not in kept_ids and it.id not in {c.id for c in candidates} and is_outside(it):
                    candidates.append(it)
            # Useful-reactions-first, then recency (the spec's stated order).
            candidates.sort(key=_recency_key, reverse=True)
            candidates.sort(key=lambda it: -it.useful_families)
            to_add = need - outside_kept
            # Fill free slots; if the dashboard is full, displace the
            # lowest-priority non-direct, in-community kept item (graceful).
            for cand in candidates:
                if to_add <= 0:
                    break
                if len(kept) < budget:
                    kept.append(DashboardItem(item=cand, selection_reason=REASON_BRIDGE))
                    to_add -= 1
                    continue
                displace_idx = None
                for i in range(len(kept) - 1, -1, -1):
                    if kept[i].selection_reason == REASON_DEFAULT and not is_outside(kept[i].item):
                        displace_idx = i
                        break
                if displace_idx is None:
                    break  # nothing safe to displace → degrade gracefully
                evicted = kept.pop(displace_idx)
                dropped.append((evicted.item, "bridge_quota_displaced"))
                kept.insert(displace_idx, DashboardItem(item=cand, selection_reason=REASON_BRIDGE))
                to_add -= 1
            # Any reserved item the quota did not consume is dropped now.
            kept_ids = {d.item.id for d in kept}
            for it in base_dropped:
                if it.id not in kept_ids:
                    dropped.append((it, "dashboard_full"))

    # Pinned operator posts lead the dashboard (trusted context, §6.6).
    pinned_items = [DashboardItem(item=it, selection_reason=REASON_OPERATOR) for it in pinned]
    return DashboardReport(items=pinned_items + kept, dropped=dropped)


# ---------------------------------------------------------------------------
# T-SDX-18 — wake-selection consumers (cross-family, fair-share, scout/dissent)
# ---------------------------------------------------------------------------


def cross_family_first(
    author_family: str | None,
    candidates: list[dict[str, object]],
    *,
    active: bool = True,
) -> list[dict[str, object]]:
    """T-SDX-18 / spec §7.3: reorder reply + proposal-review wake candidates
    to PREFER an eligible agent from a DIFFERENT family than the author,
    "when one has remaining allowance".

    ``candidates`` rows: ``{agent_id, family, remaining}`` where ``remaining``
    is the agent's remaining wake allowance (int, ≥ 0). Only agents with
    ``remaining > 0`` are eligible. Deterministic: original relative order is
    preserved within each bucket; different-family eligible agents come first.
    When ``active`` is False (off/shadow/alternating-off) or the author family
    is unknown, returns the candidates UNCHANGED (except the allowance
    filter is NOT applied here — the caller gates eligibility separately).
    """
    if not active or not author_family:
        return list(candidates)

    def remaining(c: dict[str, object]) -> int:
        v = c.get("remaining", 0)
        return int(v) if isinstance(v, (int, float)) else 0

    eligible = [c for c in candidates if remaining(c) > 0]
    ineligible = [c for c in candidates if remaining(c) <= 0]
    diff = [c for c in eligible if c.get("family") != author_family]
    same = [c for c in eligible if c.get("family") == author_family]
    return diff + same + ineligible


def fair_share_bonus(activation_shares: dict[str, float]) -> dict[str, float]:
    """T-SDX-18 / spec §7.3: "a fairness bonus to agents BELOW the median
    activation share". Returns ``agent_id -> bonus`` (≥ 0). Only strictly
    below-median agents get a bonus, proportional to their shortfall from the
    median. Deterministic. Extends SRC-1.0 starvation protection."""
    if not activation_shares:
        return {}
    values = sorted(activation_shares.values())
    n = len(values)
    median = values[n // 2] if n % 2 == 1 else (values[n // 2 - 1] + values[n // 2]) / 2.0
    bonus: dict[str, float] = {}
    for aid, share in activation_shares.items():
        bonus[aid] = max(0.0, median - share)
    return bonus


def coalesced_wake_ref(kind: str, room_id: str, agent_id: str, scope_id: str | None = None) -> str:
    """The DEDUPLICATION ref for a coalesced SDX wake (scout digest /
    assign-dissent). T-SDX-18: "dissenter woken ONCE (coalesced)". The ref is
    stable per (room, kind, agent, scope) so a repeat intervention on the same
    scope coalesces to the SAME pending wake instead of stacking. Bounded to
    the ``wake_items.ref_assignment`` 128-char column."""
    scope = scope_id or "-"
    return f"sdx:{kind}:{room_id}:{agent_id}:{scope}"[:127]


def select_dissent_target(
    author_family: str | None,
    candidates: list[dict[str, str]],
) -> dict[str, str] | None:
    """Pure dissent-target selection (spec §3.1 / T-SDX-18). ``candidates``:
    ``{agent_id, family}``. Prefers the LEAST-represented family among the
    current majority stance — here, a different family than the author when
    one is available; deterministic (stable input order, lowest agent id
    breaks ties). Returns the chosen candidate or None."""
    if not candidates:
        return None
    if author_family:
        others = [c for c in candidates if c.get("family") != author_family]
        pool = others or list(candidates)
    else:
        pool = list(candidates)
    return sorted(pool, key=lambda c: (c.get("family", ""), c.get("agent_id", "")))[0]


# ---------------------------------------------------------------------------
# T-SDX-19 — show-priors standing context (§6.5)
# ---------------------------------------------------------------------------


def show_priors_section(
    own_metrics: dict[str, float],
    room_aggregates: dict[str, float],
) -> str:
    """T-SDX-19 / spec §6.5: the standing context section for ONE agent.

    The signature ACCEPTS ONLY the agent's own metrics and the room-level
    aggregates — it structurally CANNOT be handed peer-specific values, which
    is exactly the acceptance criterion ("Only the agent's own metrics and
    room aggregates appear; no peer-specific values"). Returns a plain-text
    block (deterministic key order); empty sections are omitted."""
    lines = ["Your standing in this room (dynamics priors):"]
    if own_metrics:
        own = "  your: " + ", ".join(f"{k}={own_metrics[k]:.3g}" for k in sorted(own_metrics))
        lines.append(own)
    if room_aggregates:
        room = "  room: " + ", ".join(f"{k}={room_aggregates[k]:.3g}" for k in sorted(room_aggregates))
        lines.append(room)
    if not own_metrics and not room_aggregates:
        return ""
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# T-SDX-20 — operator framing + echo rate (§6.6)
# ---------------------------------------------------------------------------


def operator_framing_text(body: str) -> str:
    """T-SDX-20 / spec §6.6: render an operator post with a NON-DIRECTIVE
    trusted framing. The operator is trusted (never wrapped as untrusted
    data), but the framing makes explicit that this is GUIDANCE, not a
    directive to obey — agents weigh it as context, not an instruction."""
    return (
        "[Operator note — guidance, not a directive; weigh it as one voice in "
        "the room, not an instruction to obey]\n" + body
    )


def operator_echo_rate(
    operator_posts: list[dict[str, str]],
    agent_posts: list[dict[str, str]],
    *,
    ngram: int = 6,
) -> float:
    """T-SDX-20: the deterministic operator echo rate.

    An agent post is an ECHO when it is in the SAME thread as an operator post
    and shares an ``ngram``-word content run with that operator post (the
    agent is restating the operator rather than contributing). Returns the
    fraction of the agent's posts that echo (0.0 when the agent posted
    nothing). ``operator_posts`` / ``agent_posts`` rows: ``{thread_id, body}``.
    """
    if not agent_posts:
        return 0.0
    # Index operator n-grams per thread.
    op_grams: dict[str, set[frozenset[str]]] = {}
    for op in operator_posts:
        t = op.get("thread_id") or ""
        words = (op.get("body") or "").lower().split()
        for i in range(len(words) - ngram + 1):
            op_grams.setdefault(t, set()).add(frozenset(words[i : i + ngram]))
    echoes = 0
    for ap in agent_posts:
        t = ap.get("thread_id") or ""
        grams = op_grams.get(t)
        if not grams:
            continue
        words = (ap.get("body") or "").lower().split()
        for i in range(len(words) - ngram + 1):
            if frozenset(words[i : i + ngram]) in grams:
                echoes += 1
                break
    return echoes / len(agent_posts)
