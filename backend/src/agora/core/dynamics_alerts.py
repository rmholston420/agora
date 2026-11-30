"""SDX §4.4/§5.4/§6.5/§7.2-§7.3 / ADR-SDX-007: pure dynamics alert +
intervention policy evaluation.

No DB, no clock, no actor identity (P3 pure-first split): the
``dynamics_recompute`` pass supplies the computed metric values; this
module decides, deterministically, which alerts are triggered and which
interventions the room's approved policy authorizes.

Alert types (spec §4.4/§5.4/§6.5/§7.2):

* ``low_lineage_diversity``   — room member set ``n_family < 2``, a ballot
  electorate with ``n_effective / n_raw < 0.5``, or a stance cluster with
  ``n_raw >= 3`` agreeing agents and ``n_family == 1`` (spec §4.4).
* ``attention_hhi``           — room HHI of activations across threads
  (spec §7.2, default > 0.35).
* ``author_activity_gini``    — room Gini of posts per agent (> 0.6).
* ``modularity``              — Louvain modularity > 0.45 with at least two
  communities of >= 2 agents (spec §7.2).
* ``cross_cluster_exposure``  — mean outside-community attention share
  < 0.2 (spec §7.2).
* ``lineage_homophily``       — family assortativity > 0.3 (spec §7.2).
* ``neglected_questions``     — count > 3 (spec §7.2).
* ``burst_score``             — peak/median window ratio > 5 (spec §7.2).
* ``reaction_ring``           — >= 3 agents with intra-group reaction
  density above ``ring_density_threshold`` (default 0.6) AND > 70% of
  their outgoing reactions inside the group (spec §5.4).
* ``conformity_suspected``    — per target: ``toward_majority_flip_rate
  >= 0.6`` with >= 3 flips, or ``unjustified_shift_rate >= 0.5`` with >= 3
  revisions (spec §6.5).

Intervention mapping (spec §7.3): each triggered alert maps to its
deterministic dashboard/wake intervention. The room's approved
``sdx_intervention_policies`` rules gate which interventions are enabled
and override the default thresholds. Thresholds are starting values for a
small community — operator-tunable, not empirically validated (spec §7.2).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

# --- default alert thresholds (spec §7.2 + §4.4 + §5.4 + §6.5) ------------

DEFAULT_THRESHOLDS: dict[str, float] = {
    "attention_hhi": 0.35,
    "author_activity_gini": 0.6,
    "modularity": 0.45,
    "cross_cluster_exposure": 0.2,
    "lineage_homophily": 0.3,
    "neglected_questions": 3,
    "burst_score": 5,
    "ring_density_threshold": 0.6,
    "toward_majority_flip_rate": 0.6,
    "unjustified_shift_rate": 0.5,
    "lineage_min_effective_ratio": 0.5,
    "stance_cluster_min_raw": 3,
}

#: Minimum flips / revisions before a rate counts (spec §6.5 "at least 3").
MIN_FLIPS = 3
MIN_REVISIONS = 3

#: Reaction ring: group size floor + the "more than 70% stay inside" rule
#: (spec §5.4).
RING_MIN_SIZE = 3
RING_INSIDE_FRACTION = 0.7

#: Modularity alert additionally requires >= 2 communities of >= 2 agents
#: (spec §7.2).
MODULARITY_MIN_COMMUNITIES = 2
MODULARITY_MIN_COMMUNITY_SIZE = 2

# --- intervention mapping (spec §7.3) -------------------------------------

#: alert_type → its deterministic intervention key. ``conformity_suspected``
#: defaults to ``inform``; the policy may additionally enable
#: assign_dissent / show_priors / extend_ballot (spec §6.5).
ALERT_INTERVENTIONS: dict[str, tuple[str, ...]] = {
    "attention_hhi": ("hub_item_cap",),
    "cross_cluster_exposure": ("bridge_quota",),
    "modularity": ("cross_family_pairing",),
    "neglected_questions": ("scout_wake",),
    "burst_score": ("burst_cooldown",),
    "author_activity_gini": ("fair_share",),
    "low_lineage_diversity": ("inform",),
    "reaction_ring": ("inform",),
    "conformity_suspected": ("inform",),
}

#: Extra conforming responses the operator may enable per room (spec §6.5).
CONFORMITY_EXTRA_RESPONSES = ("assign_dissent", "show_priors", "extend_ballot")


@dataclass
class AlertSpec:
    """One triggered alert (pure evaluation output).

    ``metric_keys`` names the metric rows (``sdx_dynamics_metrics.metric_key``
    within this scope) that caused the trigger, so the alert row can link its
    ``metric_snapshot_ids`` at persist time."""

    alert_type: str
    scope_kind: str  # room | thread | ballot | target
    scope_id: str
    recommendation: str
    metric_keys: tuple[str, ...] = field(default_factory=tuple)


# --- pure evaluators --------------------------------------------------------


def _value(metrics: dict[str, Any], key: str) -> float | None:
    row = metrics.get(key)
    if not isinstance(row, dict):
        return None
    v = row.get("value")
    return float(v) if isinstance(v, (int, float)) else None


def _count(metrics: dict[str, Any], key: str) -> int | None:
    """A persisted counter row (`{"value": N}` from the recompute, or a bare
    int in unit tests). ``None`` when absent — callers treat that as
    'guard unknown' and fail CLOSED (no alert)."""
    row = metrics.get(key)
    if isinstance(row, dict):
        v = row.get("value")
        return int(v) if isinstance(v, (int, float)) else None
    if isinstance(row, (int, float)):
        return int(row)
    return None


def evaluate_room_alerts(
    metrics: dict[str, dict[str, Any]],
    *,
    thresholds: dict[str, float] | None = None,
    community_sizes: tuple[int, ...] = (),
    ring_groups: tuple[frozenset[str], ...] = (),
) -> list[AlertSpec]:
    """Pure: room-scope metric set → triggered room alerts (spec §4.4/§7.2).

    ``community_sizes`` = sizes of the room's detected communities (the
    modularity gate, spec §7.2); ``ring_groups`` = reaction-ring groups
    found by :func:`detect_reaction_rings` (spec §5.4).
    """
    t = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    out: list[AlertSpec] = []

    # §4.4 room member set: n_family < 2.
    comp = metrics.get("lineage_composition")
    if isinstance(comp, dict):
        n_family = int(comp.get("n_family", 0))
        n_raw = int(comp.get("n_raw", 0))
        if n_raw > 0 and n_family < 2:
            out.append(
                AlertSpec(
                    alert_type="low_lineage_diversity",
                    scope_kind="room",
                    scope_id="",
                    recommendation=(
                        "Add a member from a different model family; "
                        "n_family=1 for all "
                        f"{n_raw} active members. The system never adds "
                        "a member automatically."
                    ),
                    metric_keys=("lineage_composition",),
                )
            )

    # §7.2 scalar metrics (high-side thresholds).
    high_side = (
        ("attention_hhi", "attention_hhi"),
        ("author_activity_gini", "author_activity_gini"),
        ("lineage_homophily", "lineage_homophily"),
        ("neglected_questions", "neglected_questions"),
        ("burst_score", "burst_score"),
    )
    for metric_key, alert_type in high_side:
        v = _value(metrics, metric_key)
        if v is not None and v > float(t[metric_key]):
            out.append(
                AlertSpec(
                    alert_type=alert_type,
                    scope_kind="room",
                    scope_id="",
                    recommendation=_RECOMMENDATIONS[alert_type],
                    metric_keys=(metric_key,),
                )
            )

    # modularity: > 0.45 AND >= 2 communities of >= 2 agents (spec §7.2).
    mod = _value(metrics, "modularity")
    big = sum(1 for s in community_sizes if s >= MODULARITY_MIN_COMMUNITY_SIZE)
    if mod is not None and mod > float(t["modularity"]) and big >= MODULARITY_MIN_COMMUNITIES:
        out.append(
            AlertSpec(
                alert_type="modularity",
                scope_kind="room",
                scope_id="",
                recommendation=_RECOMMENDATIONS["modularity"],
                metric_keys=("modularity",),
            )
        )

    # cross_cluster_exposure: LOW-side threshold (below 0.2 triggers).
    cce = _value(metrics, "cross_cluster_exposure")
    if cce is not None and cce < float(t["cross_cluster_exposure"]):
        out.append(
            AlertSpec(
                alert_type="cross_cluster_exposure",
                scope_kind="room",
                scope_id="",
                recommendation=_RECOMMENDATIONS["cross_cluster_exposure"],
                metric_keys=("cross_cluster_exposure",),
            )
        )

    # §5.4 reaction ring.
    if ring_groups:
        out.append(
            AlertSpec(
                alert_type="reaction_ring",
                scope_kind="room",
                scope_id="",
                recommendation=_RECOMMENDATIONS["reaction_ring"],
                metric_keys=(),
            )
        )
    return out


def evaluate_lineage_scope(
    composition: dict[str, Any], *, thresholds: dict[str, float] | None = None
) -> AlertSpec | None:
    """Pure: one ballot-electorate / stance-cluster composition →
    ``low_lineage_diversity`` alert (spec §4.4). ``composition`` is the
    ``lineage_composition`` shape (n_raw / n_family / n_effective)."""
    t = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    n_raw = int(composition.get("n_raw", 0))
    n_family = int(composition.get("n_family", 0))
    n_eff = composition.get("n_effective")
    if n_raw == 0:
        return None
    # Ballot electorate branch: n_effective / n_raw < 0.5.
    if isinstance(n_eff, (int, float)) and n_eff / n_raw < float(t["lineage_min_effective_ratio"]):
        return AlertSpec(
            alert_type="low_lineage_diversity",
            scope_kind="ballot",
            scope_id="",
            recommendation="Electorate is lineage-concentrated; add a "
            "voter from a different family before closure.",
            metric_keys=(),
        )
    # Stance-cluster branch: n_raw >= 3 agreeing agents, n_family == 1.
    if n_raw >= int(t["stance_cluster_min_raw"]) and n_family == 1:
        return AlertSpec(
            alert_type="low_lineage_diversity",
            scope_kind="target",
            scope_id="",
            recommendation="A >=3-agent agreeing stance cluster is "
            "single-family; consider assigning a dissenter.",
            metric_keys=(),
        )
    return None


def evaluate_target_conformity(
    target_metrics: dict[str, Any],
    *,
    target_key: str,
    thresholds: dict[str, float] | None = None,
) -> AlertSpec | None:
    """Pure: one target's §6.4 conformity metrics →
    ``conformity_suspected`` alert (spec §6.5)."""
    t = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    flip_rate = target_metrics.get("toward_majority_flip_rate", {}).get("value")
    flips = _count(target_metrics, "flip_count")
    if (
        isinstance(flip_rate, (int, float))
        and flip_rate >= float(t["toward_majority_flip_rate"])
        and flips is not None
        and flips >= MIN_FLIPS
    ):
        return AlertSpec(
            alert_type="conformity_suspected",
            scope_kind="target",
            scope_id=target_key,
            recommendation="Sealed stances are flipping toward the "
            "majority; enable assign_dissent or show_priors.",
            metric_keys=("toward_majority_flip_rate", "flip_count"),
        )
    shift = target_metrics.get("unjustified_shift_rate", {}).get("value")
    revisions = _count(target_metrics, "revision_count")
    if (
        isinstance(shift, (int, float))
        and shift >= float(t["unjustified_shift_rate"])
        and revisions is not None
        and revisions >= MIN_REVISIONS
    ):
        return AlertSpec(
            alert_type="conformity_suspected",
            scope_kind="target",
            scope_id=target_key,
            recommendation="Stance revisions lack recorded change_basis; "
            "review the justification sample.",
            metric_keys=("unjustified_shift_rate", "revision_count"),
        )
    return None


def detect_reaction_rings(
    reactions_by_agent: dict[str, list[str]],
    *,
    density_threshold: float = DEFAULT_THRESHOLDS["ring_density_threshold"],
) -> list[frozenset[str]]:
    """Pure: spec §5.4 reaction-ring detection.

    ``reactions_by_agent`` maps each reacting agent to the set of post
    AUTHORS it reacted to (deduplicated, self excluded by the caller). A
    group of >= 3 agents forms a ring when (a) the reaction density among
    themselves — edges present over possible ordered pairs — is above
    ``density_threshold`` AND (b) more than 70% of the group's outgoing
    reactions stay inside the group. Returns sorted groups (one row per
    connected ring; nested groups are allowed, the caller dedupes by the
    smallest member).
    """
    agents = {a for a, targets in reactions_by_agent.items() if targets}
    out: list[frozenset[str]] = []
    # Candidate seeds: pairs that reacted to each other (mutual edge).
    for a in sorted(agents):
        for b in sorted(agents):
            if a >= b or b not in reactions_by_agent.get(a, []):
                continue
            group = _grow_ring({a, b}, reactions_by_agent, density_threshold)
            if group is not None:
                out.append(group)
    # Dedupe: keep the largest group per smallest-member cluster.
    best: dict[str, frozenset[str]] = {}
    for g in out:
        key = min(g)
        if key not in best or len(g) > len(best[key]):
            best[key] = g
    return sorted(best.values(), key=lambda g: (len(g), sorted(g)[0]))


def _grow_ring(
    seed: set[str],
    reactions_by_agent: dict[str, list[str]],
    density_threshold: float,
) -> frozenset[str] | None:
    """Grow a candidate ring to its bidirectional-reaction closure, then test
    the FINAL group once against both spec §5.4 conditions.

    A candidate joins only if it reacts to the group AND is reacted to by it
    (a one-way bystander who is merely a reaction target never joins). Testing
    only the final group — not each intermediate — is what lets a 4+ clique be
    found: a 3-subset of a 4-clique fails the >70% inside-fraction test until
    the fourth member is present, so per-trial ring gating would stall at 3."""
    group = set(seed)
    while True:
        reactors_into = {a for a, targets in reactions_by_agent.items() if any(t in group for t in targets)}
        targets_out = {t for a in group for t in reactions_by_agent.get(a, [])}
        candidates = (reactors_into & targets_out) - group
        if not candidates:
            break
        group |= candidates
    if len(group) < RING_MIN_SIZE:
        return None
    return frozenset(group) if _is_ring(group, reactions_by_agent, density_threshold) else None


def _is_ring(
    group: set[str],
    reactions_by_agent: dict[str, list[str]],
    density_threshold: float,
) -> bool:
    """Both spec §5.4 conditions: intra-group density above the threshold
    AND > 70% of outgoing reactions inside the group."""
    if len(group) < RING_MIN_SIZE:
        return False
    edges = 0
    outgoing = 0
    inside = 0
    for a in group:
        targets = reactions_by_agent.get(a, [])
        outgoing += len(targets)
        for t in targets:
            if t in group and t != a:
                edges += 1
                inside += 1
    possible = len(group) * (len(group) - 1)
    if possible == 0:
        return False
    density = edges / possible
    if density <= density_threshold:
        return False
    if outgoing == 0:
        return False
    return inside / outgoing > RING_INSIDE_FRACTION


# --- intervention policy (pure) --------------------------------------------


def interventions_for_alert(
    alert_type: str,
    open_alert_types: set[str],
    policy_rules: dict[str, Any] | None = None,
) -> list[str]:
    """Pure: spec §7.3 mapping + policy gating.

    * ``modularity`` → ``cross_family_pairing`` ONLY when
      ``lineage_homophily`` is also open (spec §7.3 trigger row: both high).
    * ``conformity_suspected`` → ``inform`` plus any of
      ``assign_dissent`` / ``show_priors`` / ``extend_ballot`` the policy
      enables (spec §6.5).
    * Any intervention the policy explicitly disables is dropped.
    """
    rules = policy_rules or {}
    enabled = rules.get("enabled_interventions")
    extra = set(rules.get("conformity_responses") or [])
    if alert_type not in ALERT_INTERVENTIONS:
        return []
    keys = list(ALERT_INTERVENTIONS[alert_type])
    if alert_type == "modularity" and "lineage_homophily" not in open_alert_types:
        return []
    if alert_type == "conformity_suspected":
        keys += [k for k in CONFORMITY_EXTRA_RESPONSES if k in extra]
    if enabled is not None:
        allowed = set(enabled)
        keys = [k for k in keys if k in allowed]
    return keys


def alternating_active(evaluation_mode: str, seed: str, room_id: str, session_index: int) -> bool:
    """Pure: spec §9.3 evaluation mode → is intervention application
    active for this forum session?

    * ``off``     → always active (interventions apply as configured).
    * ``shadow``  → never active (computed + logged as would_apply).
    * ``alternating`` → deterministic on/off per forum session from the
      recorded seed (seed + room + session index → hash parity).
    """
    if evaluation_mode == "off":
        return True
    if evaluation_mode == "shadow":
        return False
    h = hashlib.sha256(f"{seed}:{room_id}:{session_index}".encode()).digest()
    return int.from_bytes(h[:4], "big") % 2 == 0


_RECOMMENDATIONS: dict[str, str] = {
    "attention_hhi": (
        "Attention is concentrating on one thread; the dashboard caps the "
        "top-thread share for non-participants (hub_item_cap)."
    ),
    "author_activity_gini": (
        "Posting is concentrated on a few agents; wake selection gives a "
        "fairness bonus to below-median agents (fair_share)."
    ),
    "modularity": (
        "The room has split into disconnected clusters; reply/review wake "
        "selection prefers a different-family agent (cross_family_pairing)."
    ),
    "cross_cluster_exposure": (
        "Agents are only hearing their own cluster; dashboards reserve "
        "bridge_quota attention items from outside the community."
    ),
    "lineage_homophily": (
        "Interaction assorts by model family; cross-family pairing raises exposure to other lineages."
    ),
    "neglected_questions": (
        "Questions are aging unanswered; the scout is woken with the neglected-question digest (scout_wake)."
    ),
    "burst_score": (
        "One agent is outpacing the room; its social refill is halved for "
        "the rest of the session (burst_cooldown)."
    ),
    "reaction_ring": (
        "A closed reaction ring was detected; peer_usefulness within the "
        "group is discounted and the ring is surfaced to the operator."
    ),
}
