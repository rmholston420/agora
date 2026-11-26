"""SOC-6 — hierarchical resource budget scopes (SOC 9.1/9.2).

PURE policy layer (no DB, no clock, no actor identity) for the hierarchical
social budget scopes. The DB primitive (``ScopeLedger``) lives in
``services/budgets.py``; this module is the math it (and every SOC-9 consumer)
defers to, so the ceiling/lock-order/rollover rules have one source of truth.

Spec authority: SOC 1.0 §9.1 (hierarchical scopes), §9.2 (locking), §4.1
(ceiling defaults). ADR-0061 D3 + §8.

Design (mirrors the flat ``core/budgets.py`` + ``BudgetLedger``):
  * A **scope** is a ``(type, key, UTC window)`` tuple with a resource ceiling
    map (``{resource: limit}``) and durable ``spent``/``reserved`` projections.
  * A **social physical model attempt** reserves across FOUR scopes at once
    (§9.1): global-social UTC-day, room-social UTC-day, agent-social UTC-day,
    and the session. The ceiling map uses consistent per-scope resource names
    (``tokens`` / ``activations`` / ``tool_calls`` / ``fetch_bytes``), so the
    same quantity map fits every scope.
  * **Reserve before dispatch. A reservation that cannot fit ALL ceilings fails
    atomically** (§9.2) — no scope row is touched when any ceiling would be
    crossed.
  * **Windowing** (§9.1): scopes are half-open UTC calendar days
    ``[00:00, next 00:00)``. A request is charged to its reservation day; a
    request crossing midnight retains its original allocation and settles there
    (never released by rollover). New attempts after midnight reserve the
    current day's scopes.

``now`` is injectable everywhere (tests pin the clock); the pure functions
never call the real clock.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from typing import Any

from agora.core.budgets import settle_quantity

#: --- scope resource dimensions (consistent per-scope names, §9.1) ---------
#: A social model attempt reserves these across every scope it crosses. The
#: names deliberately differ from the flat run-budget dimension names
#: (``max_tokens`` / ``max_tool_calls`` / ...) so a scope ceiling map and a run
#: budget map can never be conflated by an accidental key match.
SCOPE_TOKENS = "tokens"
SCOPE_ACTIVATIONS = "activations"
SCOPE_TOOL_CALLS = "tool_calls"
SCOPE_FETCH_BYTES = "fetch_bytes"

#: --- scope types (SOC 5.3 ``resource_budget_scopes.scope_type``) ----------
SCOPE_GLOBAL_SOCIAL = "global_social"
SCOPE_ROOM_SOCIAL = "room_social"
SCOPE_AGENT_SOCIAL = "agent_social"
SCOPE_SESSION = "session"
SCOPE_GLOBAL_PROMOTED = "global_promoted_research"
SCOPE_ROOM_PROMOTED = "room_promoted_research"

#: The canonical four scopes a social model attempt reserves across (§9.1).
SOCIAL_SCOPE_TYPES = (
    SCOPE_GLOBAL_SOCIAL,
    SCOPE_ROOM_SOCIAL,
    SCOPE_AGENT_SOCIAL,
    SCOPE_SESSION,
)

#: Every scope type the ledger knows (includes the §9.4 promoted-research
#: scopes, which child launch envelopes reserve — SOC-8 wires those).
ALL_SCOPE_TYPES = SOCIAL_SCOPE_TYPES + (SCOPE_GLOBAL_PROMOTED, SCOPE_ROOM_PROMOTED)


def _ensure_utc(now: datetime) -> datetime:
    """Normalize to an aware UTC datetime (naive input is treated as UTC)."""
    if now.tzinfo is None:
        return now.replace(tzinfo=UTC)
    return now.astimezone(UTC)


def utc_day_window(now: datetime) -> tuple[datetime, datetime]:
    """The half-open UTC calendar day containing ``now``: ``[start, end)``.

    §9.1: scope windows are half-open UTC calendar days ``[00:00, next
    00:00)``. Both bounds are aware UTC datetimes. A request is charged to the
    day of its reservation; it keeps that day even if it crosses midnight.
    """
    now = _ensure_utc(now)
    start = datetime.combine(now.date(), time(0, 0), tzinfo=UTC)
    return start, start + timedelta(days=1)


@dataclass(frozen=True)
class BudgetScopeRef:
    """Identity of one budget scope row: ``(type, key, UTC window)``.

    This is the natural key of ``resource_budget_scopes``
    (``uq_resource_budget_scope (scope_type, scope_key, window_start,
    window_end)``). The window bounds are the half-open UTC day for a
    UTC-day scope and ``None`` for a non-windowed scope (the session, and the
    promoted-research scopes whose window is set by their own policy).
    """

    scope_type: str
    scope_key: str
    window_start: datetime | None = None
    window_end: datetime | None = None


def scope_ref(
    scope_type: str,
    scope_key: str,
    *,
    now: datetime | None = None,
    windowed: bool = True,
) -> BudgetScopeRef:
    """Build a ``BudgetScopeRef``, stamping the UTC-day window for a windowed
    scope (``now`` injectable so a test can pin the reservation day)."""
    if windowed:
        if now is None:
            raise ValueError("a windowed scope requires ``now`` (the reservation day)")
        start, end = utc_day_window(now)
        return BudgetScopeRef(scope_type, scope_key, start, end)
    return BudgetScopeRef(scope_type, scope_key, None, None)


def canonical_scope_key(ref: BudgetScopeRef) -> str:
    """The canonical lock-sort key for a scope row (§9.2).

    Scopes are locked in **sorted canonical-key** order. The key orders by
    (type, key, window_start) — the window keeps two reservations on the same
    (type, key) on different days distinct (they are different rows).
    """
    win = ref.window_start.isoformat() if ref.window_start is not None else ""
    return f"{ref.scope_type}|{ref.scope_key}|{win}"


def order_scopes(refs: list[BudgetScopeRef]) -> list[BudgetScopeRef]:
    """Return ``refs`` in §9.2 canonical lock order (sorted canonical keys)."""
    return sorted(refs, key=canonical_scope_key)


def session_scope_refs(
    *,
    room_id: str,
    agent_id: str | None,
    session_run_id: str,
    now: datetime,
    global_key: str = "global",
) -> list[BudgetScopeRef]:
    """The canonical four scopes (§9.1) a social attempt in this session
    reserves across, in §9.2 canonical order.

    ``agent_id`` may be ``None`` (a room-level exploration attempt with no
    acting agent); the agent-social scope is then omitted and the three
    remaining scopes are returned (still canonically ordered).

    ``global_key`` is the operator-deployed global-social scope key (default
    ``"global"`` — one machine-wide scope per UTC day). It is a parameter so a
    test can stand up an isolated global scope without sharing the
    machine-wide row's accumulated projections.
    """
    refs = [
        scope_ref(SCOPE_GLOBAL_SOCIAL, global_key, now=now),
        scope_ref(SCOPE_ROOM_SOCIAL, room_id, now=now),
        scope_ref(SCOPE_SESSION, session_run_id, now=now, windowed=False),
    ]
    if agent_id is not None:
        refs.append(scope_ref(SCOPE_AGENT_SOCIAL, agent_id, now=now))
    return order_scopes(refs)


def scope_ceilings(
    scope_type: str, *, policy: dict[str, Any], session_budget: dict[str, Any]
) -> dict[str, Any]:
    """The ceiling map for a scope type, from the frozen §4.1 policy / session
    budget (the one source of the numbers — never re-derived per callsite).

    Returns ``{resource: limit}`` using the per-scope resource names. A ceiling
    of ``0`` means "not allowed" (e.g. a session with ``max_tool_calls=0``);
    a missing key means "unbounded" for that resource on that scope.
    """
    p = policy or {}
    b = session_budget or {}
    if scope_type == SCOPE_GLOBAL_SOCIAL:
        return {SCOPE_TOKENS: int(p.get("global_social_tokens_per_utc_day", 0))}
    if scope_type == SCOPE_ROOM_SOCIAL:
        return {
            SCOPE_TOKENS: int(p.get("room_social_tokens_per_utc_day", 0)),
            SCOPE_ACTIVATIONS: int(p.get("room_social_activations_per_utc_day", 0)),
        }
    if scope_type == SCOPE_AGENT_SOCIAL:
        return {
            SCOPE_TOKENS: int(p.get("agent_social_tokens_per_utc_day", 0)),
            SCOPE_ACTIVATIONS: int(p.get("agent_social_activations_per_utc_day", 0)),
            SCOPE_TOOL_CALLS: int(p.get("session_max_tool_calls", 0)),
        }
    if scope_type == SCOPE_SESSION:
        return {
            SCOPE_TOKENS: int(b.get("max_tokens", 0)),
            SCOPE_ACTIVATIONS: int(b.get("max_activations", 0)),
            SCOPE_TOOL_CALLS: int(b.get("max_tool_calls", 0)),
        }
    if scope_type in (SCOPE_GLOBAL_PROMOTED, SCOPE_ROOM_PROMOTED):
        # §9.4: operator-configured promoted-research scopes; default allowance
        # is ZERO until configured (no minting). SOC-8 wires the launch
        # envelope that reserves these.
        return {}
    raise ValueError(f"unknown budget scope type: {scope_type!r}")


@dataclass
class ScopeCeiling:
    """One scope for a reserve/settle: its identity + ceiling + current
    durable projections (``spent``/``reserved``)."""

    ref: BudgetScopeRef
    ceilings: dict[str, Any]
    spent: dict[str, Any] = field(default_factory=dict)
    reserved: dict[str, Any] = field(default_factory=dict)


@dataclass
class ScopeDenial:
    """Which scope blocked a reservation, and the resources that would have
    crossed their ceiling (machine-readable, no silent success)."""

    scope_key: str
    resources: list[str] = field(default_factory=list)


def fits_ceilings(
    ceilings: list[ScopeCeiling],
    quantities: dict[str, Any],
) -> list[ScopeDenial]:
    """§9.2: does ``quantities`` fit EVERY scope's ceiling at once?

    Returns the list of scopes that would be crossed (empty = fits all). A
    reservation that cannot fit all ceilings **fails atomically** — the caller
    must NOT write any scope row / allocation when this is non-empty. A scope
    with no ceiling for a resource is unbounded for that resource; a ceiling of
    ``0`` is a hard block (the projected total ``spent + reserved + quantity``
    must stay ``<= limit``, and ``0`` forces the quantity to be ``0``).
    """
    denials: list[ScopeDenial] = []
    for ce in ceilings:
        crossed: list[str] = []
        for resource, qty in quantities.items():
            limit = ce.ceilings.get(resource)
            if limit is None:
                continue  # unbounded on this scope for this resource
            limit = float(limit)
            projected = _num(ce.spent, resource) + _num(ce.reserved, resource) + float(qty)
            if projected > limit:
                crossed.append(resource)
        if crossed:
            denials.append(ScopeDenial(scope_key=canonical_scope_key(ce.ref), resources=sorted(crossed)))
    return denials


def all_ceilings_fail(
    ceilings: list[ScopeCeiling],
    quantities: dict[str, Any],
) -> bool:
    """True when EVERY provided scope would be crossed (the §8 acceptance case
    "atomic all-ceilings-fail"): the reservation is denied and, because it fits
    none, no scope row may be touched."""
    denials = fits_ceilings(ceilings, quantities)
    return len(ceilings) > 0 and len(denials) == len(ceilings)


def settle_scope_quantity(reserved_qty: float, usage_total: int | None) -> tuple[float, bool]:
    """Settle one scope resource with conservative rules (§9.1: reuse the base
    conservative settlement). Delegates to the flat :func:`settle_quantity` so
    the two ledgers cannot drift on the repair/interrupt/uncertainty rules."""
    return settle_quantity(reserved_qty, usage_total)


def _num(mapping: dict[str, Any] | None, key: str) -> float:
    value = (mapping or {}).get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


__all__ = [
    "SCOPE_TOKENS",
    "SCOPE_ACTIVATIONS",
    "SCOPE_TOOL_CALLS",
    "SCOPE_FETCH_BYTES",
    "SCOPE_GLOBAL_SOCIAL",
    "SCOPE_ROOM_SOCIAL",
    "SCOPE_AGENT_SOCIAL",
    "SCOPE_SESSION",
    "SCOPE_GLOBAL_PROMOTED",
    "SCOPE_ROOM_PROMOTED",
    "SOCIAL_SCOPE_TYPES",
    "ALL_SCOPE_TYPES",
    "BudgetScopeRef",
    "ScopeCeiling",
    "ScopeDenial",
    "utc_day_window",
    "scope_ref",
    "canonical_scope_key",
    "order_scopes",
    "session_scope_refs",
    "scope_ceilings",
    "fits_ceilings",
    "all_ceilings_fail",
    "settle_scope_quantity",
]
