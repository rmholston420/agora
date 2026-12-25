"""ADR-0091: exhaustive evidence gathering — pure core.

No I/O, no DB, no model calls. The gather workflow (phase 2) drives
fetching; this module owns the mechanical decisions that must not
depend on a model:

* :class:`Frontier` — query frontier: seed queries expand into
  follow-up queries; batches are popped deterministically.
* :func:`plan_batch` — which URLs to fetch next under batch/domain caps.
* :class:`CoverageLedger` — dedup by normalized content hash (the
  `SourceVersion` identity), rejection accounting by typed reason.
* :func:`is_saturated` — the pre-registered saturation rule: new-unique
  rate below threshold for k consecutive batches.
* :class:`GatherPlan` / :class:`GatherReport` — bounds and the
  explicit stopped-reason coverage record.

"Exhaustive" is a measured claim: the report carries the rate, the
consecutive-batch count, and the stopped reason. Never inferred.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass(frozen=True)
class GatherPlan:
    claim_id: str
    seed_queries: tuple[str, ...]
    max_sources: int = 5_000
    batch_size: int = 50
    per_domain_cap: int = 200
    saturation_threshold: float = 0.05  # new-unique / fetched
    saturation_k: int = 3  # consecutive batches below threshold
    max_wall_seconds: int = 3600

    def validate(self) -> tuple[str, ...]:
        d: list[str] = []
        if not self.seed_queries:
            d.append("no_seed_queries")
        if self.max_sources <= 0:
            d.append("max_sources_not_positive")
        if self.batch_size <= 0:
            d.append("batch_size_not_positive")
        if self.per_domain_cap <= 0:
            d.append("per_domain_cap_not_positive")
        if not 0.0 < self.saturation_threshold <= 1.0:
            d.append("saturation_threshold_out_of_range")
        if self.saturation_k < 1:
            d.append("saturation_k_not_positive")
        if self.max_wall_seconds <= 0:
            d.append("wall_time_not_positive")
        return tuple(d)


@dataclass(frozen=True)
class SearchHit:
    url: str
    domain: str


class Frontier:
    """Deterministic query frontier (FIFO, deduped by exact query)."""

    def __init__(self, seed_queries: tuple[str, ...] = ()) -> None:
        self._pending: deque[str] = deque()
        self._seen: set[str] = set()
        for q in seed_queries:
            self.expand((q,))

    def expand(self, queries: tuple[str, ...]) -> int:
        added = 0
        for q in queries:
            q = q.strip()
            if q and q not in self._seen:
                self._seen.add(q)
                self._pending.append(q)
                added += 1
        return added

    def pop_batch(self, n: int) -> tuple[str, ...]:
        out = tuple(self._pending.popleft() for _ in range(min(n, len(self._pending))))
        return out

    def __len__(self) -> int:
        return len(self._pending)


@dataclass
class CoverageLedger:
    """Fetch outcomes, deduped by normalized content hash."""

    seen_urls: set[str] = field(default_factory=set)
    unique_hashes: set[str] = field(default_factory=set)
    domain_counts: dict[str, int] = field(default_factory=dict)
    rejected: dict[str, int] = field(default_factory=dict)
    fetched: int = 0

    def record_fetch(self, hit: SearchHit, normalized_hash: str | None, rejection: str | None = None) -> str:
        """Record one fetch attempt. Returns 'unique' | 'duplicate' | 'rejected'."""
        if hit.url in self.seen_urls:
            return "duplicate"
        self.seen_urls.add(hit.url)
        self.fetched += 1
        if rejection is not None:
            self.rejected[rejection] = self.rejected.get(rejection, 0) + 1
            return "rejected"
        if normalized_hash is not None and normalized_hash in self.unique_hashes:
            return "duplicate"
        if normalized_hash is not None:
            self.unique_hashes.add(normalized_hash)
        self.domain_counts[hit.domain] = self.domain_counts.get(hit.domain, 0) + 1
        return "unique"

    @property
    def unique_count(self) -> int:
        return len(self.unique_hashes)

    @property
    def duplicates(self) -> int:
        """Content-duplicates among fetched items (repeat-URL hits are
        dropped before counting, so they are not included here)."""
        return self.fetched - self.unique_count - sum(self.rejected.values())


def plan_batch(
    hits: tuple[SearchHit, ...], plan: GatherPlan, ledger: CoverageLedger
) -> tuple[SearchHit, ...]:
    """Select the next fetch batch: batch cap + per-domain cap + max_sources."""
    out: list[SearchHit] = []
    remaining = plan.max_sources - ledger.unique_count
    for hit in hits:
        if len(out) >= plan.batch_size or len(out) >= remaining:
            break
        if ledger.domain_counts.get(hit.domain, 0) >= plan.per_domain_cap:
            continue
        if hit.url in ledger.seen_urls:
            continue
        out.append(hit)
    return tuple(out)


@dataclass(frozen=True)
class BatchStats:
    fetched: int
    unique: int

    @property
    def new_rate(self) -> float:
        return self.unique / self.fetched if self.fetched else 0.0


def is_saturated(recent: tuple[BatchStats, ...], plan: GatherPlan) -> bool:
    """Saturated iff the last k batches each fell below the new-unique threshold."""
    if len(recent) < plan.saturation_k:
        return False
    return all(s.new_rate < plan.saturation_threshold for s in recent[-plan.saturation_k:])


@dataclass(frozen=True)
class GatherReport:
    claim_id: str
    fetched: int
    unique: int
    duplicates: int
    rejected: dict[str, int]
    saturated: bool
    stopped_reason: str  # saturated | max_sources | wall_time | frontier_empty | budget

    def validate(self) -> tuple[str, ...]:
        d: list[str] = []
        if self.stopped_reason not in (
            "saturated", "max_sources", "wall_time", "frontier_empty", "budget"
        ):
            d.append("unknown_stopped_reason")
        if self.fetched < self.unique:
            d.append("fetched_below_unique")
        return tuple(d)
