"""Budget semantics (spec §11.5/§11.6, T6.3).

Pure helpers only — no DB, no clock, no actor identity (P3 split). The
DB-backed :class:`~agora.services.budgets.BudgetLedger` calls these on the
LOCKED run rows so ``spent + reserved + new`` is always computed from
current, authoritative state (never a stale UI projection).

Stable: the budget dimension names are persisted on ``runs.budget`` /
``runs.spent`` / ``runs.reserved`` / ``runs.uncertain`` — do not rename them.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

#: §11.5 default run limits. A run stores its own frozen copy in
#: ``runs.budget``; these are only the fallback when a dimension is absent.
DEFAULT_BUDGET: dict[str, float] = {
    "max_tokens": 2_000_000,
    "max_tool_calls": 300,
    "max_activations": 200,
    "max_wall_seconds": 7200,
    "max_fetch_bytes": 200_000_000,
}

#: §11.5: warn once per crossed resource threshold.
WARN_FRACTION = 0.8

#: The reserved-then-settled token dimension. Token usage is the only budget
#: dimension with a "reserve before inference, settle with actual usage"
#: lifecycle (§11.5); tool_calls / activations settle in whole units.
TOKEN_DIM = "max_tokens"

#: §11.5: the reserved-synthesis control key (a FRACTION of the token budget,
#: not a spendable limit) and its default.
SYNTHESIS_RESERVE_FRACTION = "synthesis_reserve_fraction"
DEFAULT_SYNTHESIS_RESERVE_FRACTION = 0.10


def synthesis_reserve_fraction(budget: dict[str, Any]) -> float:
    """The run's reserved-synthesis fraction (default 0.10). Out-of-range or
    non-numeric stored values fall back to the default."""
    value = (budget or {}).get(SYNTHESIS_RESERVE_FRACTION)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 0.0 <= value < 1.0:
        return float(value)
    return DEFAULT_SYNTHESIS_RESERVE_FRACTION


def effective_budget(budget: dict[str, Any], *, phase_is_synthesis: bool = False) -> dict[str, float]:
    """Spendable limits for a run's stored budget (merged over the §11.5
    defaults), for the given phase.

    Stored values win (the operator may lower a limit); any dimension the run
    did not set falls back to the default; non-numeric stored values are
    ignored for that dimension. ``synthesis_reserve_fraction`` is a CONTROL
    key, not a spendable dimension — it is excluded here and consumed by
    :func:`synthesis_reserve_fraction`.

    §11.5 "Research cannot spend reserved synthesis resources": during the
    research phases the spendable token cap is ``max_tokens × (1 − fraction)``;
    at ``SYNTHESIS`` the reserve is released (``phase_is_synthesis=True``) so
    the full ``max_tokens`` is spendable.
    """
    merged: dict[str, float] = dict(DEFAULT_BUDGET)
    for key, value in (budget or {}).items():
        if key == SYNTHESIS_RESERVE_FRACTION:
            continue
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            merged[key] = float(value)
    if not phase_is_synthesis:
        merged[TOKEN_DIM] = merged[TOKEN_DIM] * (1.0 - synthesis_reserve_fraction(budget))
    return merged


def _num(mapping: dict[str, Any] | None, key: str) -> float:
    value = (mapping or {}).get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def remaining(
    budget: dict[str, Any],
    spent: dict[str, Any],
    reserved: dict[str, Any],
    *,
    phase_is_synthesis: bool = False,
) -> dict[str, float]:
    """Per-dimension ``max(0, limit - spent - reserved)`` for every numeric
    budget dimension. ``reserved`` is included so an in-flight reservation
    counts against availability (T-BUD-1)."""
    limits = effective_budget(budget, phase_is_synthesis=phase_is_synthesis)
    out: dict[str, float] = {}
    for key, limit in limits.items():
        out[key] = max(0.0, limit - _num(spent, key) - _num(reserved, key))
    return out


def overspends(
    budget: dict[str, Any],
    spent: dict[str, Any],
    reserved: dict[str, Any],
    quantities: dict[str, float],
    *,
    phase_is_synthesis: bool = False,
) -> bool:
    """True if reserving ``quantities`` would push any dimension past its
    limit, using locked/current accounting (§11.5). A dimension not present in
    the run's budget is judged against the §11.5 default."""
    limits = effective_budget(budget, phase_is_synthesis=phase_is_synthesis)
    for key, qty in quantities.items():
        limit = limits.get(key)
        if limit is None:
            continue  # non-numeric / unknown dimension: not budgeted
        used = _num(spent, key) + _num(reserved, key) + float(qty)
        if used > limit:
            return True
    return False


def dims_crossing_warn(
    budget: dict[str, Any],
    spent: dict[str, Any],
    reserved: dict[str, Any],
    quantities: dict[str, float],
    *,
    phase_is_synthesis: bool = False,
) -> list[str]:
    """Dimensions whose ``used / limit`` crosses 80% *because of* ``quantities``
    (was below, becomes >=). §11.5: warn once per crossed threshold."""
    limits = effective_budget(budget, phase_is_synthesis=phase_is_synthesis)
    crossed: list[str] = []
    for key, qty in quantities.items():
        limit = limits.get(key)
        if not limit or limit <= 0:
            continue
        before = _num(spent, key) + _num(reserved, key)
        after = before + float(qty)
        if before / limit < WARN_FRACTION and after / limit >= WARN_FRACTION:
            crossed.append(key)
    return sorted(crossed)


def usage_tokens(usage: dict[str, Any] | None) -> int | None:
    """Total tokens from a provider usage dict, or ``None`` when absent.

    Accepts the OpenAI-style ``prompt_tokens``/``completion_tokens`` shape the
    gateway records, or a pre-summed ``total_tokens``. ``None`` signals
    "no usable usage" -> the caller must conservatively charge (§11.5).
    """
    if not usage:
        return None
    total = usage.get("total_tokens")
    if isinstance(total, (int, float)) and not isinstance(total, bool):
        return int(total)
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    if isinstance(prompt, (int, float)) and isinstance(completion, (int, float)):
        return int(prompt) + int(completion)
    return None


def settle_quantity(reserved_qty: float, usage_total: int | None) -> tuple[float, bool]:
    """Map a reservation to ``(actual_charged, uncertain)`` for settlement.

    - Real usage available  -> charge the actual, not uncertain.
    - Missing / interrupted usage -> charge the RESERVED amount (conservative:
      never charge less than reserved for an operation that dispatched), and
      flag it uncertain (§11.5 "missing or interrupted usage is explicitly
      uncertain and conservatively charged").
    """
    if usage_total is None:
        return float(reserved_qty), True
    return float(usage_total), False


def deadline_after(seconds: float | None, *, now: datetime | None = None) -> datetime | None:
    """A deadline ``seconds`` from now (UTC), or ``None`` when absent."""
    if not seconds or seconds <= 0:
        return None
    return (now or datetime.now(UTC)) + timedelta(seconds=float(seconds))


def derive_deadlines(
    budget: dict[str, Any], *, now: datetime | None = None
) -> tuple[datetime | None, datetime | None]:
    """§11.6: the run's (research_deadline, hard_deadline) from its frozen budget.

    The deadlines are EXPLICIT absolute operator keys (``research_deadline_seconds``
    / ``hard_deadline_seconds``, seconds from run start). They are ``None``
    unless supplied: the DEFAULT wall budget is the pause-aware ACTIVE wall
    (``max_wall_seconds`` via :func:`~agora.services.budgets.active_wall`), which
    ``research_exhausted`` enforces on its own — deriving an absolute deadline
    from it would let operator pauses consume the budget, contradicting §11.6
    ("operator pause suspends that timer").
    """
    return (
        deadline_after((budget or {}).get("research_deadline_seconds"), now=now),
        deadline_after((budget or {}).get("hard_deadline_seconds"), now=now),
    )
