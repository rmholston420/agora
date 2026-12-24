"""§23.2 metrics — pure computation over a run snapshot.

Pure by design (§24: no automated test uses live inference; the collectors are
the only DB-bound layer). ``compute_metrics`` takes a :class:`RunSnapshot` —
plain data, the shape the DB collector (``collect.py``) fills — and returns the
§23.2 metric rows. Every rate carries an explicit numerator + denominator and
degrades to ``None`` (reported as "not observed", §23.2) when the denominator
is zero or the data is unavailable — it NEVER fabricates a value.

Metric map (§23.2 → this module):
- quote verification (exact/normalized) + denominators → ``quote_*``
- unsupported synthesis-finding rate → ``finding_*`` (findings with no refs)
- material disagreement preservation → ``disagreement_*`` (contested findings)
- unique domains + shared-origin dependence → ``domain_*``
- tokens per supported finding (zero-denom handled) → ``tokens_per_finding``
- physical requests, invalid-output rate, repairs, tool failures → ``model_*``/``tool_*``
- wall/active/paused times, recovery success → ``wall_s``/``active_s``/``paused_s``/``recovery_*``
- GPU temp/VRAM peaks, coverage, power, thermal holds → ``gpu_*``
- unknown/estimated usage, missing observations → ``unknown_usage_*``/``missing_observations``

A ledger ``supported`` label is not objective truth (§23.2): ``supported``
counts are reported as ledger labels, never as ground-truth correctness.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

#: Metric definition version. Bump when a formula's meaning changes
#: (v2: forum stance diversity is normalized Shannon entropy over the
#: per-position distribution — the old distinct/stances ratio fell as
#: unanimity grew; token totals gained completeness flags).
METRIC_VERSION = "23.2-2"


@dataclass(frozen=True)
class ModelCallRow:
    """One ``model_calls`` row (attempt-level; the repair unit)."""

    outcome: str  # ok | invalid_output | ...
    attempt: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None


@dataclass(frozen=True)
class ToolCallRow:
    """One ``tool_calls`` row."""

    tool: str
    outcome: str  # ok | failed
    denial_reason: str | None = None


@dataclass
class RunSnapshot:
    """All the authoritative data a run needs for §23.2 metrics.

    Filled by ``collect.py`` from the DB; the metric functions below are pure
    over it so they are unit-testable with synthetic snapshots.
    """

    run_id: str
    room_id: str
    topic_id: str
    arm: str
    mode: str
    state: str  # final run.state
    stop_reason: str | None
    kind: str  # runs.kind (SOC 3.1) — research_protocol | forum_session (NOT NULL)
    profile_version_id: str | None
    profile_model_id: str | None = None
    server_fingerprint: str | None = None
    suite_version: str | None = None
    selected_mode: str | None = None
    code_revision: str | None = None
    budget: dict[str, Any] = field(default_factory=dict)
    spent: dict[str, Any] = field(default_factory=dict)
    wall_s: float | None = None
    paused_s: float | None = None
    active_s: float | None = None  # wall - paused when both known, else None
    recovery_ok: bool | None = None  # None = not observed (no fault/recovery in scope)
    model_calls: tuple[ModelCallRow, ...] = ()
    tool_calls: tuple[ToolCallRow, ...] = ()
    citation_modes: tuple[str, ...] = ()  # verification_mode per post_citations
    supported_findings: int = 0
    contested_findings: int = 0
    supported_with_refs: int = 0  # supported findings carrying >=1 ref/link
    unique_domains: int = 0
    max_citations_per_source: int = 0  # shared-origin dependence (max over sources)
    gpu_samples: int = 0
    gpu_covered: int = 0
    gpu_max_temp: float | None = None
    gpu_max_vram: int | None = None
    gpu_max_power: int | None = None
    gpu_thermal_holds: int = 0
    unknown_usage_calls: int = 0  # model_calls with a null/estimated usage field
    #: runs.uncertain projection (§11.5 BudgetLedger.recompute): per-dimension
    #: amounts SETTLED without reliable usage (unknown/estimated). The §23.2
    #: "unknown/estimated usage" metric reads this, not just null model_calls.
    uncertain: dict[str, Any] = field(default_factory=dict)
    #: auditor-assessed support (§23.2) — from assessments with target_type='claim'
    assess_claim_total: int = 0
    assess_supported: int = 0
    assess_partially_supported: int = 0
    assess_not_supported: int = 0
    #: forum quality (§SDX) — forum_session runs only. None (not observed for
    #: this run kind) for research runs; a forum run with an empty forum
    #: (e.g. solo: no stances/edges) reports 0 for the counts and None for the
    #: rate-style derived metrics (never fabricated).
    forum_post_count: int | None = None
    forum_author_count: int | None = None
    forum_stance_count: int | None = None
    forum_stance_positions: int | None = None  # distinct position labels
    forum_stance_oppose: int | None = None  # stances with position='oppose'
    forum_stance_distribution: tuple[int, ...] | None = None  # stance counts per position
    forum_interaction_edges: int | None = None
    #: latest room-scoped S3 dynamics scalars (attention_hhi, modularity, ...)
    forum_dynamics: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "room_id": self.room_id,
            "topic_id": self.topic_id,
            "arm": self.arm,
            "mode": self.mode,
            "kind": self.kind,
            "state": self.state,
            "stop_reason": self.stop_reason,
            "profile_version_id": self.profile_version_id,
            "profile_model_id": self.profile_model_id,
            "server_fingerprint": self.server_fingerprint,
            "suite_version": self.suite_version,
            "selected_mode": self.selected_mode,
            "code_revision": self.code_revision,
            "budget": dict(self.budget),
            "spent": dict(self.spent),
            "wall_s": self.wall_s,
            "paused_s": self.paused_s,
            "active_s": self.active_s,
            "recovery_ok": self.recovery_ok,
        }


def _stance_diversity(distribution: tuple[int, ...] | None) -> float | None:
    """Normalized Shannon entropy of a per-position stance distribution.

    0.0 = unanimous, 1.0 = uniform across distinct positions. None when
    the distribution was not collected. Sample-size invariant: repeating
    the same stance mix (e.g. (10, 10) vs (1, 1)) keeps the value.
    """
    if not distribution:
        return None
    counts = [c for c in distribution if c > 0]
    total = sum(counts)
    if total <= 0:
        return None
    if len(counts) <= 1:
        return 0.0
    entropy = -sum((c / total) * math.log2(c / total) for c in counts)
    return entropy / math.log2(len(counts))


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None  # not observed — never fabricate
    return numerator / denominator


def _count(rows: tuple[ModelCallRow, ...], outcome: str) -> int:
    return sum(1 for r in rows if r.outcome == outcome)


def compute_metrics(s: RunSnapshot) -> dict[str, Any]:
    """Compute the §23.2 metric rows for one run snapshot (pure)."""
    m = s.model_calls
    total_calls = len(m)
    ok_calls = _count(m, "ok")
    invalid_calls = _count(m, "invalid_output")
    # repairs = attempts beyond the first, i.e. total physical calls - logical
    # decisions. A logical decision is identified by (logical_key); here
    # approximated by counting rows with attempt==1 as the decision count.
    decisions = sum(1 for r in m if r.attempt == 1) or 0
    repairs = max(0, total_calls - decisions)

    tokens_in = sum(r.prompt_tokens or 0 for r in m)
    tokens_out = sum(r.completion_tokens or 0 for r in m)
    tokens_total = tokens_in + tokens_out
    # Token totals are observed-only sums: a null usage field contributes
    # nothing, so flag incompleteness explicitly instead of implying the
    # total is complete.
    tokens_unknown_calls = sum(
        1 for r in m if r.prompt_tokens is None or r.completion_tokens is None
    )
    tokens_complete = total_calls > 0 and tokens_unknown_calls == 0

    cits = s.citation_modes
    cit_total = len(cits)
    cit_exact = sum(1 for c in cits if c == "exact_match")
    cit_norm = sum(1 for c in cits if c == "normalized_match")
    cit_notfound = sum(1 for c in cits if c == "not_found")

    total_findings = s.supported_findings + s.contested_findings
    unsupported = s.supported_findings - s.supported_with_refs
    tokens_per_finding = _rate(tokens_total, s.supported_with_refs)

    active_s = s.active_s
    if active_s is None and s.wall_s is not None and s.paused_s is not None:
        active_s = max(0.0, s.wall_s - s.paused_s)

    coverage = _rate(s.gpu_covered, s.gpu_samples)

    # --- uncertainty (§23.2 "unknown/estimated usage"): the per-dimension
    # amounts settled WITHOUT reliable usage (runs.uncertain, §11.5). This is
    # the ledger's own uncertainty projection — distinct from (and in addition
    # to) the null-usage model_calls counted as unknown_usage_calls.
    uncertain_max_tokens = 0.0
    uncertain_dims = 0
    for k, v in (s.uncertain or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            uncertain_dims += 1
            if k == "max_tokens":
                uncertain_max_tokens = float(v)

    # --- auditor-assessed support (§23.2; a ledger label, NOT ground truth) ---
    ass_total = s.assess_claim_total
    ass_support_rate = _rate(s.assess_supported, ass_total)

    # --- forum quality (§SDX) — forum_session runs only ---
    # Derived rates degrade to None (not observed) on zero denominators, and to
    # None for a research run (the forum_* counts are None) — never fabricated.
    # forum_stance_position_diversity = normalized Shannon entropy of the
    # per-position stance distribution (0 = unanimous, 1 = uniform over the
    # distinct positions). The old distinct-labels/stances ratio fell as
    # unanimity grew (1/n), so it is reported separately as coverage.
    # None when the distribution was not collected.
    forum_stance_position_diversity = _stance_diversity(s.forum_stance_distribution)
    forum_stance_position_coverage = None
    if s.forum_stance_count and s.forum_stance_positions is not None:
        forum_stance_position_coverage = _rate(s.forum_stance_positions, s.forum_stance_count)
    forum_disagreement_rate = None
    if s.forum_stance_count and s.forum_stance_oppose is not None:
        forum_disagreement_rate = _rate(s.forum_stance_oppose, s.forum_stance_count)
    forum_interaction_density = None
    if s.forum_post_count and s.forum_interaction_edges is not None:
        forum_interaction_density = _rate(s.forum_interaction_edges, s.forum_post_count)
    # S3 dynamics scalars (latest room-scoped snapshot per key). Absent (e.g.
    # the composition metric lineage_composition) stay None -> "n/a".
    dyn = s.forum_dynamics or {}

    return {
        "metric_version": METRIC_VERSION,
        # --- quote verification (§23.2, with denominators) ---
        "citations_total": cit_total,
        "citations_exact": cit_exact,
        "citations_normalized": cit_norm,
        "citations_not_found": cit_notfound,
        "quote_exact_rate": _rate(cit_exact, cit_total),
        "quote_normalized_rate": _rate(cit_norm, cit_total),
        "quote_verified_rate": _rate(cit_exact + cit_norm, cit_total),
        # --- synthesis findings (ledger label, NOT objective truth) ---
        "findings_total": total_findings,
        "findings_supported": s.supported_findings,
        "findings_contested": s.contested_findings,
        "findings_supported_with_refs": s.supported_with_refs,
        "findings_unsupported": unsupported,
        "finding_unsupported_rate": _rate(unsupported, s.supported_findings),
        # --- material disagreement preservation (contested kept, not collapsed) ---
        "disagreement_contested_preserved": s.contested_findings,
        "disagreement_preservation_rate": _rate(s.contested_findings, total_findings),
        # Explicit basis: this is contested / ALL findings, not contested /
        # pre-synthesis disagreement (a pre/post denominator is not yet
        # collected). Do not read it as retention of original disagreement.
        "disagreement_preservation_basis": "contested / all_findings",
        # --- source diversity / shared-origin dependence ---
        "domains_unique": s.unique_domains,
        "shared_origin_max_citations": s.max_citations_per_source,
        # --- auditor-assessed support (§23.2; ledger label, NOT ground truth) ---
        "assessments_claims_total": ass_total,
        "assessments_claims_supported": s.assess_supported,
        "assessments_claims_partially_supported": s.assess_partially_supported,
        "assessments_claims_not_supported": s.assess_not_supported,
        "assess_supported_rate": ass_support_rate,
        # --- efficiency ---
        "tokens_per_supported_finding": tokens_per_finding,
        # --- physical requests / invalid / repairs / tool failures ---
        "model_calls_total": total_calls,
        "model_calls_ok": ok_calls,
        "model_calls_invalid_output": invalid_calls,
        "invalid_output_rate": _rate(invalid_calls, total_calls),
        "logical_decisions": decisions,
        "repairs": repairs,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens_total": tokens_total,
        "tokens_unknown_calls": tokens_unknown_calls,
        "tokens_complete": tokens_complete,
        "tool_calls_total": len(s.tool_calls),
        "tool_calls_failed": sum(1 for t in s.tool_calls if t.outcome == "failed"),
        "tool_failure_rate": _rate(sum(1 for t in s.tool_calls if t.outcome == "failed"), len(s.tool_calls)),
        # --- time / recovery ---
        "wall_s": s.wall_s,
        "paused_s": s.paused_s,
        "active_s": active_s,
        "recovery_ok": s.recovery_ok,
        # --- GPU ---
        "gpu_samples": s.gpu_samples,
        "gpu_sample_coverage": coverage,
        "gpu_max_temp_c": s.gpu_max_temp,
        "gpu_max_vram": s.gpu_max_vram,
        "gpu_max_power_w": s.gpu_max_power,
        "gpu_thermal_holds": s.gpu_thermal_holds,
        # --- unknown / estimated usage ---
        "unknown_usage_calls": s.unknown_usage_calls,
        "unknown_usage_rate": _rate(s.unknown_usage_calls, total_calls),
        # --- uncertainty (runs.uncertain projection, §11.5 / §23.2) ---
        "uncertain_dimensions": uncertain_dims,
        "uncertain_max_tokens": uncertain_max_tokens,
        # --- run outcome ---
        "kind": s.kind,
        "state": s.state,
        "stop_reason": s.stop_reason,
        # --- forum quality (§SDX) — forum_session runs only; None = not observed ---
        "forum_post_count": s.forum_post_count,
        "forum_author_count": s.forum_author_count,
        "forum_stance_count": s.forum_stance_count,
        "forum_stance_positions": s.forum_stance_positions,
        "forum_stance_oppose": s.forum_stance_oppose,
        "forum_interaction_edges": s.forum_interaction_edges,
        "forum_stance_position_diversity": forum_stance_position_diversity,
        "forum_stance_position_coverage": forum_stance_position_coverage,
        "forum_disagreement_rate": forum_disagreement_rate,
        "forum_interaction_density": forum_interaction_density,
        # S3 dynamics scalars (latest room-scoped snapshot per key)
        "forum_attention_hhi": dyn.get("attention_hhi"),
        "forum_author_activity_gini": dyn.get("author_activity_gini"),
        "forum_modularity": dyn.get("modularity"),
        "forum_cross_cluster_exposure": dyn.get("cross_cluster_exposure"),
        "forum_lineage_homophily": dyn.get("lineage_homophily"),
        "forum_burst_score": dyn.get("burst_score"),
        "forum_neglected_questions": dyn.get("neglected_questions"),
    }


#: Metric keys that are *rates* (rendered as percentages in the Markdown report).
RATE_KEYS = frozenset(
    {
        "quote_exact_rate",
        "quote_normalized_rate",
        "quote_verified_rate",
        "finding_unsupported_rate",
        "disagreement_preservation_rate",
        "invalid_output_rate",
        "tool_failure_rate",
        "gpu_sample_coverage",
        "unknown_usage_rate",
        "assess_supported_rate",
        "forum_stance_position_diversity",
        "forum_stance_position_coverage",
        "forum_disagreement_rate",
        "forum_interaction_density",
    }
)

#: Metric keys shown as integers (never fabricated when None → "n/a").
INT_KEYS = frozenset(
    {
        "citations_total",
        "citations_exact",
        "citations_normalized",
        "citations_not_found",
        "findings_total",
        "findings_supported",
        "findings_contested",
        "findings_supported_with_refs",
        "findings_unsupported",
        "disagreement_contested_preserved",
        "domains_unique",
        "shared_origin_max_citations",
        "assessments_claims_total",
        "assessments_claims_supported",
        "assessments_claims_partially_supported",
        "assessments_claims_not_supported",
        "model_calls_total",
        "model_calls_ok",
        "model_calls_invalid_output",
        "logical_decisions",
        "repairs",
        "tokens_in",
        "tokens_out",
        "tokens_total",
        "tokens_unknown_calls",
        "tool_calls_total",
        "tool_calls_failed",
        "gpu_samples",
        "gpu_max_temp_c",
        "gpu_max_vram",
        "gpu_max_power_w",
        "gpu_thermal_holds",
        "unknown_usage_calls",
        "uncertain_dimensions",
        "forum_post_count",
        "forum_author_count",
        "forum_stance_count",
        "forum_stance_positions",
        "forum_stance_oppose",
        "forum_interaction_edges",
    }
)

#: Metric keys shown as floats.
FLOAT_KEYS = frozenset(
    {
        "tokens_per_supported_finding",
        "wall_s",
        "paused_s",
        "active_s",
        "uncertain_max_tokens",
        "forum_attention_hhi",
        "forum_author_activity_gini",
        "forum_modularity",
        "forum_cross_cluster_exposure",
        "forum_lineage_homophily",
        "forum_burst_score",
        "forum_neglected_questions",
    }
)
