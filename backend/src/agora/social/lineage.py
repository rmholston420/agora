"""SDX Phase S1 (ADR-SDX-002): model lineage + effective independence.

Spec §4.1/§4.2. All computation is deterministic (no model call):

* ``family`` is operator-declared (file hashes cannot detect fine-tunes);
  the console shows it as declared, not verified.
* Two clustering levels: **family cluster** (same ``family``) and
  **weights cluster** (same ``weights_id``, quantization ignored).
* ``n_effective = Σ over family clusters f of (1 + λ·(|A∩f| − 1))``,
  ``λ`` default 0.25 — a display/alerting statistic only (never ballot
  arithmetic; spec §1.3).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

DEFAULT_LAMBDA_FAMILY = 0.25


def sampling_class_for(temperature: float, top_p: float = 1.0) -> str:
    """Bucket (temperature, top_p) into a sampling class (spec §4.1).

    ``deterministic`` at temperature 0; otherwise by temperature band
    (top_p is recorded but not part of the bucket boundary — a
    high-top-p draw at low temperature is still a low-variance sample).
    """
    if temperature <= 0.0:
        return "deterministic"
    if temperature < 0.3:
        return "low"
    if temperature <= 0.8:
        return "medium"
    return "high"


def compute_fingerprint(
    *,
    family: str,
    weights_id: str,
    quant: str,
    runtime: str,
    system_prompt_hash: str,
    sampling_class: str,
) -> str:
    """sha256 of the six components, stable order, ``sha256:``-prefixed."""
    raw = "|".join((family, weights_id, quant, runtime, system_prompt_hash, sampling_class))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IndependenceCount:
    """Effective-independence statistic for a set of agents (spec §4.2)."""

    n_raw: int
    n_weights: int
    n_family: int
    n_effective: float
    family_sizes: dict[str, int]


def effective_independence(
    family: str,
    *,
    weights_ids: list[str] | None = None,
    lam: float = DEFAULT_LAMBDA_FAMILY,
) -> IndependenceCount:
    """Compute n_raw / n_weights / n_family / n_effective for a SET of agents.

    ``family`` is one agent's family; pass one element per agent. Callers
    typically use :func:`independence_for_lineages` with a list of
    lineages (one per agent).
    """
    return independence_for_lineages([{"family": family, "weights_id": (weights_ids or [""])[0]}], lam=lam)


def independence_for_lineages(
    lineages: list[dict[str, str]], *, lam: float = DEFAULT_LAMBDA_FAMILY
) -> IndependenceCount:
    """Spec §4.2 over ``lineages`` = [{family, weights_id}, …] (one per agent).

    Example (spec §4.2): three ``qwen3`` + two ``llama-4`` →
    (1 + 0.25·2) + (1 + 0.25·1) = 2.75.
    """
    family_sizes: dict[str, int] = {}
    weights: set[str] = set()
    for lg in lineages:
        family_sizes[lg["family"]] = family_sizes.get(lg["family"], 0) + 1
        if lg.get("weights_id"):
            weights.add(lg["weights_id"])
    n_raw = len(lineages)
    n_weights = len(weights)
    n_family = len(family_sizes)
    n_effective = sum(1 + lam * (size - 1) for size in family_sizes.values())
    return IndependenceCount(
        n_raw=n_raw,
        n_weights=n_weights,
        n_family=n_family,
        n_effective=round(n_effective, 4),
        family_sizes=dict(sorted(family_sizes.items())),
    )
