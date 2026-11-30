"""SDX §5 / ADR-SDX-011: pure, deterministic standing (contribution record)
formulas.

Every function here is a pure function of its inputs (no I/O, no clock, no
model calls — spec §5.3). ``services/standing_recompute.py`` feeds them
ledger-derived structures (posts, citations, claim versions, revisions,
reactions, activation outcomes, moderation sanctions, stances + launches)
over the sliding window; the results become immutable
``sdx_standing_snapshots`` rows with an ``inputs_digest`` so a rerun is a
no-op (spec §11.7, T-SDX-11).

Standing is NEVER a composite score (spec §5.1/§14.5): each axis is
reported as counts plus a bounded rate, independently, with its own sample
size. An axis with fewer than ``min_samples`` samples is ``None`` (the
axis has no effect — spec §5.4), never 0.0 (which would read as "measured,
and zero").

Anti-gaming (spec §5.4): same-family reaction credit (``lambda_react``),
reciprocal-pair discount (``reciprocity_threshold``), and the min-samples
floor. Self-reactions are already impossible (SRC-1.0 unique constraint on
the reaction projection excludes the author's own post via the controller).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

#: Formula version recorded on every snapshot row (spec §5.3: changing a
#: formula means a new version, not an edit).
FORMULA_VERSION = "sdx-stand-v1"

#: The 7 canonical axis keys (spec §5.2).
AXIS_KEYS = (
    "evidence_yield",
    "critique_yield",
    "question_yield",
    "calibration",
    "peer_usefulness",
    "reliability",
    "restraint",
)

# --- spec §15 defaults (small-community starting values) ---
DEFAULT_MIN_SAMPLES = 5
DEFAULT_STANDING_WINDOW_DAYS = 30
DEFAULT_LAMBDA_REACT = 0.25
DEFAULT_RECIPROCITY_THRESHOLD = 3
DEFAULT_STANDING_RANK_WEIGHT = 0.1
DEFAULT_MAX_STANDING_SHIFT = 2

#: Reaction kinds that count as a ``useful`` signal for peer_usefulness
#: (spec §5.2: "useful reactions received").
USEFUL_REACTIONS = ("useful",)


def _round(x: float, nd: int = 4) -> float:
    return round(float(x), nd)


def _rate(numerator: int, denominator: int) -> float | None:
    """Bounded [0, 1] rate; None when the denominator is zero (no sample)."""
    if denominator <= 0:
        return None
    return _round(max(0.0, min(1.0, numerator / denominator)))


@dataclass(frozen=True)
class StandingParams:
    """Spec §15 standing knobs (operator-tunable; defaults per spec)."""

    min_samples: int = DEFAULT_MIN_SAMPLES
    window_days: int = DEFAULT_STANDING_WINDOW_DAYS
    lambda_react: float = DEFAULT_LAMBDA_REACT
    reciprocity_threshold: int = DEFAULT_RECIPROCITY_THRESHOLD
    rank_weight: float = DEFAULT_STANDING_RANK_WEIGHT
    max_standing_shift: int = DEFAULT_MAX_STANDING_SHIFT


@dataclass(frozen=True)
class StandingAxis:
    """One axis: counts + bounded rate + its sample size.

    ``value`` is None when the sample is below ``min_samples`` (spec §5.4:
    "Standing has no effect when its sample is smaller than min_samples").
    """

    key: str
    count: int
    total: int
    rate: float | None
    value: float | None = None


@dataclass
class StandingResult:
    """The full per-(agent, room) standing: 7 axes, no composite."""

    axes: dict[str, StandingAxis] = field(default_factory=dict)
    sample_sizes: dict[str, int] = field(default_factory=dict)

    def to_axes_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key in AXIS_KEYS:
            ax = self.axes.get(key)
            out[key] = (
                {"count": ax.count, "total": ax.total, "rate": ax.rate, "value": ax.value}
                if ax is not None
                else None
            )
        return out


def _axis(
    result: StandingResult,
    key: str,
    count: int,
    total: int,
    *,
    value: float | None = None,
) -> None:
    """Record one axis. The snapshot stores WHAT WAS OBSERVED (counts +
    rate + value); the min-samples rule (spec §5.4) is applied by the
    consumer via :func:`axis_effective`, not here — an under-sampled axis
    is still recorded, just without effect."""
    result.axes[key] = StandingAxis(
        key=key,
        count=count,
        total=total,
        rate=_rate(count, total),
        value=_round(value) if value is not None else None,
    )
    result.sample_sizes[key] = total


def evidence_yield(
    *,
    substantive_posts: int,
    cited_supported_posts: int,
) -> tuple[int, int, float | None]:
    """spec §5.2: posts later cited as evidence in a child-run claim that
    reached ``supported`` after audit, over the agent's substantive posts."""
    return cited_supported_posts, substantive_posts, _rate(cited_supported_posts, substantive_posts)


def critique_yield(*, critiques: int, critiques_led_to_revision: int) -> tuple[int, int, float | None]:
    """spec §5.2: critiques/objections followed by a revision of the targeted
    proposal or claim version citing the critique. Returns
    (led_to_revision, critiques, rate)."""
    return critiques_led_to_revision, critiques, _rate(critiques_led_to_revision, critiques)


def question_yield(
    *,
    questions: int,
    answered_questions: int,
    promoted_questions: int,
) -> tuple[int, int, float | None]:
    """spec §5.2: questions with a non-author reply of intent
    discussion/critique/hypothesis, OR promoted into a proposal. Returns
    (answered_or_promoted, questions, rate)."""
    effective = answered_questions + promoted_questions
    return effective, questions, _rate(effective, questions)


def brier_score(pairs: list[tuple[float, int]]) -> float | None:
    """spec §5.2 calibration: Brier score of stated confidence against the
    operator-set binary outcome mapping. ``pairs`` = [(confidence, outcome)]
    with outcome in {0, 1}. None when empty (no calibration sample — the
    mapping is operator-set and often absent, §5.2)."""
    if not pairs:
        return None
    return _round(sum((p - o) ** 2 for p, o in pairs) / len(pairs))


def peer_usefulness(
    *,
    reactions: list[dict[str, Any]],
    reactions_per_pair: dict[tuple[str, str], int],
    author_family: str,
    families: dict[str, str],
    params: StandingParams = StandingParams(),
) -> tuple[float, int]:
    """spec §5.2/§5.4: useful reactions received, discounted by lineage.

    ``reactions`` = [{agent_id, post_id}] of USEFUL reactions the agent
    received. A reaction from the same family as the author counts
    ``lambda_react``; one from a different family counts 1.0. A reciprocal
    pair (both directions >= reciprocity_threshold within the window)
    discounts BOTH reactions to lambda_react (never below the same-family
    credit). Returns (weighted_count, raw_count)."""
    weighted = 0.0
    raw = 0
    for r in reactions:
        agent_id = str(r.get("agent_id"))
        fam = families.get(agent_id)
        credit = params.lambda_react if fam == author_family else 1.0
        # Reciprocity discount: pair (other, author) OR (author, other) hot.
        reciprocal = (
            reactions_per_pair.get((agent_id, "author"), 0) >= params.reciprocity_threshold
            and reactions_per_pair.get(("author", agent_id), 0) >= params.reciprocity_threshold
        )
        if reciprocal:
            credit = min(credit, params.lambda_react)
        weighted += credit
        raw += 1
    return _round(weighted), raw


def reliability(
    *,
    activations: int,
    clean_activations: int,
) -> tuple[int, int, float | None]:
    """spec §5.2: fraction of activations that ended WITHOUT a
    schema-invalid action, rejected controller action or moderation
    sanction."""
    return clean_activations, activations, _rate(clean_activations, activations)


def restraint(*, activations: int, yielded_activations: int) -> tuple[int, int, float | None]:
    """spec §5.2: fraction of activations where the agent yielded instead of
    posting. Neither high nor low is "good"; both are shown (no clamp)."""
    return yielded_activations, activations, _rate(yielded_activations, activations)


def compose_standing(
    *,
    evidence: tuple[int, int, float | None],
    critique: tuple[int, int, float | None],
    question: tuple[int, int, float | None],
    calibration_pairs: list[tuple[float, int]],
    usefulness: tuple[float, int],
    reliability: tuple[int, int, float | None],
    restraint: tuple[int, int, float | None],
    params: StandingParams = StandingParams(),
) -> StandingResult:
    """Assemble the 7-axis result (spec §5.2). Each axis below its
    min_samples floor keeps its counts but the derived value is the raw
    rate only when a sample exists — the min-samples rule (spec §5.4) is
    applied by the CALLER when using standing for effects (ranking/roles),
    not here: the snapshot must record what was observed."""
    result = StandingResult()
    _axis(result, "evidence_yield", evidence[0], evidence[1], value=evidence[2])
    _axis(result, "critique_yield", critique[0], critique[1], value=critique[2])
    _axis(result, "question_yield", question[0], question[1], value=question[2])
    cal = brier_score(calibration_pairs)
    result.axes["calibration"] = StandingAxis(
        key="calibration",
        count=len(calibration_pairs),
        total=len(calibration_pairs),
        rate=None,
        value=cal,
    )
    result.sample_sizes["calibration"] = len(calibration_pairs)
    weighted, raw = usefulness
    result.axes["peer_usefulness"] = StandingAxis(
        key="peer_usefulness", count=raw, total=raw, rate=None, value=weighted
    )
    result.sample_sizes["peer_usefulness"] = raw
    _axis(result, "reliability", reliability[0], reliability[1], value=reliability[2])
    _axis(result, "restraint", restraint[0], restraint[1], value=restraint[2])
    return result


def axis_effective(axis: StandingAxis | None, *, min_samples: int = DEFAULT_MIN_SAMPLES) -> bool:
    """spec §5.4: the axis has an effect only when its sample is >=
    min_samples (calibration's "sample" is its pair count)."""
    if axis is None or axis.value is None:
        return False
    return axis.total >= min_samples


def ranking_shift(
    *,
    base_rank: int,
    critique_yield_rate: float | None,
    question_yield_rate: float | None,
    effective_axes: int,
    params: StandingParams = StandingParams(),
) -> int:
    """spec §7.4 (T5.6): standing as a SMALL tiebreaker on the dashboard
    ranking — ``rank_weight`` applied to critique + question yield, capped
    at ``max_standing_shift`` positions. Returns the ADJUSTED rank
    (lower number = higher ranked). The caller only applies this when
    ``AGORA_SDX_STANDING_RANKING`` is on AND every axis used is
    min-samples-effective; otherwise it passes through ``base_rank``
    unchanged."""
    if effective_axes < 1:
        return base_rank
    rates = [r for r in (critique_yield_rate, question_yield_rate) if r is not None]
    if not rates:
        return base_rank
    avg = sum(rates) / len(rates)
    # avg in [0,1]; a yield of 1.0 earns at most rank_weight*max_shift...
    # the spec caps the POSITION shift, so: shift = floor(weight * avg *
    # max_shift), bounded by max_shift.
    shift = int(math.floor(params.rank_weight * avg * params.max_standing_shift))
    shift = max(0, min(params.max_standing_shift, shift))
    return max(1, base_rank - shift)
