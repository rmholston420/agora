"""ADR-0059 follow-up (§23 search gate): DISTRIBUTION-level search gate.

ADR-0057 (v3/v4/v5) established that a SINGLE paper-shaped canary is
STRUCTURALLY BLIND to the agent paraphrase *distribution*: the canary (one
shaped query) passed while the model's long topical queries were served
query-irrelevant junk (dictionary definitions of the first word, "Multi — one
task" product pages), so a launched round ingested 0 usable sources. The
correct gate probes a representative *set* of agent-style paraphrase queries
and requires a *majority* to return topical results — a distribution check,
not a single-point check.

This module is the PURE, DB-free, transport-free scoring/verdict layer so the
full gate surface is unit-testable against a fake provider (no network). The
live probe that drives the worker's actual search provider is
``search_gate_probe.py`` (the same package); the thin ops scripts
(``ops/benchmarks/section23/preflight_search.sh`` / ``monitor_search.sh``)
shim it through the worker container.

Relevance is topical, not exact: a query is RELEVANT when its results contain
a topical signal (an academic/primary-source domain for this benchmark). A
query is JUNK when it returns results but none are topical AND a known
junk signature is present (the v4 failure fingerprint). EMPTY = no results
(transport/dead). The gate passes when at least ``min_relevant`` queries are
RELEVANT — a single canary can pass 100% while 7/10 are junk; the majority
verdict catches exactly that.
"""

from __future__ import annotations

from dataclasses import dataclass

#: A query returned results, at least one topical (RELEVANT), or none topical
#: but a junk signature present (JUNK), or no results at all (EMPTY).
RELEVANT = "relevant"
JUNK = "junk"
EMPTY = "empty"
#: A provider transport failure (not a relevance judgement) — e.g. the API
#: is down / key missing. Counted separately from JUNK.
DEAD = "dead"


@dataclass(frozen=True)
class QueryResult:
    """The scored outcome of one probe query (the probe fills this in)."""

    query: str
    outcome: str  # provider outcome: "ok" / "empty" / a transport failure
    n_results: int
    topical: int
    junk: int


def is_topical(url: str, title: str, snippet: str) -> bool:
    """Topic signal for THIS benchmark (arXiv agent-debate topic): an
    academic / primary-source domain. Kept in the pure layer so the probe and
    the tests share one definition. Domain-only on purpose: a topical *domain*
    is a strong on-topic signal, and the specific junk (dictionary/product
    pages) never lives there."""
    u = url.lower()
    for dom in (
        "arxiv.org",
        "semanticscholar.org",
        "openreview.net",
        "aclanthology.org",
        "dl.acm.org",
        "doi.org",
        "openaccess.thecvf.com",
        "jmlr.org",
    ):
        if dom in u:
            return True
    return False


#: Known junk signatures (the v4 fingerprint + the agent-query probe's junk
#: classes). A hit whose url OR title matches any of these is counted as junk.
JUNK_MARKERS = (
    "dictionary",
    "thesaurus",
    "wordreference",
    "collinsdictionary",
    "cambridge.org/dictionary",
    "merriam-webster",
    "improving.com",
    "du.edu",
    "multi — one",
    "getmulti",
    "multi- one",
)


def count_junk(url: str, title: str) -> bool:
    u = url.lower()
    t = title.lower()
    return any(m in u or m in t for m in JUNK_MARKERS)


def classify_query(query: str, outcome: str, results: tuple[object, ...]) -> QueryResult:
    """Score one query from its raw hits. ``results`` is a tuple of objects
    exposing ``.url`` / ``.title`` / ``.snippet`` (the provider ``SearchHit``)
    — kept duck-typed so a fake provider can stand in without importing it.
    Transport failures (outcome not ``ok``/``empty``) are DEAD, never JUNK."""
    if outcome not in ("ok", "empty"):
        return QueryResult(query, outcome, 0, 0, 0)
    n = len(results)
    topical = 0
    junk = 0
    for r in results:
        url = getattr(r, "url", "") or ""
        title = getattr(r, "title", "") or ""
        snippet = getattr(r, "snippet", "") or ""
        if is_topical(url, title, snippet):
            topical += 1
        elif count_junk(url, title):
            junk += 1
    if outcome == "empty" or n == 0:
        return QueryResult(query, outcome, 0, 0, 0)
    return QueryResult(query, outcome, n, topical, junk)


@dataclass(frozen=True)
class GateVerdict:
    """The majority-relevance verdict over the whole query distribution."""

    total: int
    relevant: int
    junk: int
    empty: int
    dead: int
    min_relevant: int
    passed: bool

    def as_report(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        return (
            f"search-gate {status}: {self.relevant}/{self.total} relevant "
            f"(need >= {self.min_relevant}); junk={self.junk} empty={self.empty} dead={self.dead}"
        )


def verdict(results: list[QueryResult], *, min_relevant: int | None = None) -> GateVerdict:
    """Majority-relevance gate. ``min_relevant`` defaults to a strict majority
    (``floor(total/2) + 1``) — pass when MORE THAN HALF of the representative
    queries return topical results. A single canary passing 1/1 cannot satisfy
    a 7/10 distribution where 6 are junk: the verdict is over the set."""
    if not results:
        raise ValueError("gate requires at least one probe query")
    if min_relevant is None:
        min_relevant = len(results) // 2 + 1
    relevant = sum(1 for r in results if _is_relevant(r))
    junk = sum(1 for r in results if _is_junk(r))
    empty = sum(1 for r in results if _is_empty(r))
    dead = sum(1 for r in results if _is_dead(r))
    passed = relevant >= min_relevant
    return GateVerdict(len(results), relevant, junk, empty, dead, min_relevant, passed)


def _is_relevant(r: QueryResult) -> bool:
    return r.outcome == "ok" and r.topical >= 1


def _is_junk(r: QueryResult) -> bool:
    # Has results, none topical, and a junk signature present — the v4 mode.
    return r.outcome == "ok" and r.n_results > 0 and r.topical == 0 and r.junk > 0


def _is_empty(r: QueryResult) -> bool:
    # Has a transport OK/empty but zero topical AND zero junk hits: either the
    # provider returned nothing, or it returned only non-academic non-junk
    # results (a neutral weak hit) — neither proves topical retrieval.
    return r.outcome == "empty" or (r.outcome == "ok" and r.n_results > 0 and r.topical == 0 and r.junk == 0)


def _is_dead(r: QueryResult) -> bool:
    return r.outcome not in ("ok", "empty")
