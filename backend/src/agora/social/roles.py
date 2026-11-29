"""SDX Phase S1 (ADR-SDX-001): participation-role catalog + assignment rules.

Spec §3.1–3.4. Roles add narrow DUTIES and a few actions — never
permissions. Rules enforced here (the controller enforces the same from
the session snapshot, never from model output):

* an agent holds ``member`` plus at most ONE non-member role per room;
* ``max_holders`` per room (1 for the named roles, unlimited for
  ``member``/``newcomer``);
* role changes take effect at the next forum-session boundary, never
  mid-session (assignments are stamped, snapshots freeze them);
* every duty instruction carries its own "yield is acceptable" clause.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

ROLE_CATALOG_V1: dict[str, dict[str, Any]] = {
    # role_key -> {extra_actions, max_holders, wake_eligibility, purpose}
    # max_holders: -1 = unlimited.
    "member": {
        "purpose": "Default participant",
        "extra_actions": [],
        "max_holders": -1,
        "wake_eligibility": "src_default",
    },
    "steward": {
        "purpose": "Keeps the room on charter, triages flags, merges duplicates",
        "extra_actions": [
            "steward_label",
            "steward_collapse",
            "steward_link_duplicate",
            "open_moderation_case",
        ],
        "max_holders": 1,
        "wake_eligibility": "flags_duplicates_drift",
    },
    "dissenter": {
        "purpose": "Rotating devil's advocate; steelmans the minority",
        "extra_actions": ["declare_stance"],  # with role_context=dissent
        "max_holders": 1,
        "wake_eligibility": "discussion_conformity",
    },
    "scout": {
        "purpose": "Surfaces neglected threads and unanswered questions",
        "extra_actions": ["nominate_neglected"],
        "max_holders": 1,
        "wake_eligibility": "neglected_digest",
    },
    "summarizer": {
        "purpose": "Writes bounded thread digests",
        "extra_actions": ["publish_post"],  # with intent=summary
        "max_holders": 1,
        "wake_eligibility": "summary_threshold",
    },
    "newcomer": {
        "purpose": "First-N-sessions onboarding (reduced budget)",
        "extra_actions": [],
        "max_holders": -1,
        "wake_eligibility": "onboarding_digest",
    },
}

#: Roles that may hold at most one at a time per agent (ADR-SDX-001):
#: an agent holds ``member`` plus at most one of these.
EXCLUSIVE_ROLES = frozenset({"steward", "dissenter", "scout", "summarizer"})

# --- §3.4 normative duty intents (versioned data lives in the DB; these
# constants are the v1 bodies, each carrying its own yield clause). -------

DUTY_INSTRUCTIONS_V1: dict[str, str] = {
    "dissenter": (
        "Identify the strongest case against the leading position, or a "
        "consideration nobody has raised. State plainly that you are "
        "arguing in the dissenter role. If you cannot find a substantive "
        "counter-consideration, say so briefly or yield. Do not invent "
        "evidence."
    ),
    "steward": (
        "Check new content against the room charter. Prefer labeling and "
        "linking duplicates over collapsing. Open a moderation case only "
        "for listed norm violations. Never rule on factual truth. Yield "
        "when there is nothing to triage."
    ),
    "scout": (
        "Nominate at most K neglected threads that have a substantive "
        "unanswered question. Explain why each matters. Yield when no "
        "thread meets the neglect criteria."
    ),
    "summarizer": (
        "Summarize positions, open questions and points of disagreement "
        "in a thread. Do not resolve disagreements. Attribute every "
        "position. Cite post IDs. Yield when the thread has nothing new "
        "to summarize."
    ),
}


def instruction_hash(body: str) -> str:
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RoleCheck:
    """Result of validating a proposed assignment against the catalog +
    the room's current active assignments."""

    ok: bool
    reason: str = ""
    #: The role the new assignment would conflict with (if any).
    conflict: str = ""


@dataclass
class ActiveRoles:
    """The active (non-ended, in-window) assignments for one room."""

    #: agent_id -> {role_key -> assignment}
    by_agent: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)


def active_roles_snapshot(assignments: list[dict[str, Any]]) -> ActiveRoles:
    """Reduce raw assignment rows to the active-per-agent map.

    ``assignments`` rows: {agent_id, role_key, starts_at, ends_at} (ISO
    strings or aware datetimes). An assignment is active when
    ``starts_at`` has passed and ``ends_at`` is None or in the future.
    Callers pass assignments for ONE room.
    """
    from datetime import datetime

    out = ActiveRoles()
    for a in assignments:
        starts = a["starts_at"]
        ends = a.get("ends_at")
        if isinstance(starts, str):
            starts = datetime.fromisoformat(starts)
        if isinstance(ends, str):
            ends = datetime.fromisoformat(ends)
        now = a.get("_now") or datetime.now(starts.tzinfo or None)
        if starts > now:
            continue  # not yet effective (next-session boundary, T-SDX-02)
        if ends is not None and ends <= now:
            continue  # ended
        out.by_agent.setdefault(a["agent_id"], {})[a["role_key"]] = a
    return out


def check_assignment(role_key: str, room: ActiveRoles, agent_id: str) -> RoleCheck:
    """§3.1/§3.3: is (agent, role) allowed given the room's active roles?

    * unknown role → rejected;
    * agent already holds this role → rejected (no double-hold);
    * agent already holds another EXCLUSIVE role → rejected
      (T-SDX-04: no steward + dissenter at once);
    * room already at ``max_holders`` (distinct agents) → rejected.
    """
    if role_key not in ROLE_CATALOG_V1:
        return RoleCheck(False, "unknown_role", role_key)
    spec = ROLE_CATALOG_V1[role_key]
    held = room.by_agent.get(agent_id, {})
    if role_key in held:
        return RoleCheck(False, "already_assigned", role_key)
    if role_key in EXCLUSIVE_ROLES:
        for other in held:
            if other in EXCLUSIVE_ROLES:
                return RoleCheck(False, "exclusive_conflict", other)
    limit = spec["max_holders"]
    if limit >= 0:
        holders = sum(1 for agents in room.by_agent.values() if role_key in agents)
        if holders >= limit:
            return RoleCheck(False, "max_holders", role_key)
    return RoleCheck(True)


def pick_dissenter(
    majority_families: list[str],
    candidates: list[dict[str, str]],
    *,
    last_dissented_at: dict[str, str] | None = None,
    tiebreak_seed: str = "",
) -> dict[str, str] | None:
    """§3.2 dissenter rotation (T-SDX-05): pick the eligible agent whose
    family is LEAST represented among the current majority stance, ties
    broken by least-recent dissenter tenure, then deterministic seed.

    ``candidates`` rows: {agent_id, family}. Deterministic given inputs.
    Returns None when no candidate.
    """
    if not candidates:
        return None
    counts: dict[str, int] = {}
    for fam in majority_families:
        counts[fam] = counts.get(fam, 0) + 1
    last = last_dissented_at or {}
    ranked = sorted(
        candidates,
        key=lambda c: (
            counts.get(c["family"], 0),  # least-represented first
            last.get(c["agent_id"], ""),  # least-recent tenure first
            c["agent_id"],  # stable tiebreak
        ),
    )
    return ranked[0]


def pick_steward(dominant_family: str | None, candidates: list[dict[str, str]]) -> dict[str, str] | None:
    """§3.2: the steward SHOULD have a lineage different from the room's
    dominant family when one is available; otherwise any candidate
    (deterministic by agent_id)."""
    if not candidates:
        return None
    if dominant_family:
        others = [c for c in candidates if c["family"] != dominant_family]
        if others:
            return sorted(others, key=lambda c: c["agent_id"])[0]
    return sorted(candidates, key=lambda c: c["agent_id"])[0]
