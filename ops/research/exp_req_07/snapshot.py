"""EXP REQ 07 — GraphRAG vs dense RAG calibration-anchor tooling.

Source: docs/research/exp-req-07-scope.md (Appendix A row 07,
motion 07, D3 adjudication 2026-12-10).

Corpus identification (measured 2026-12-24, dev podman DB :5435):
the Agora `passages` table — 9,154 passages, ~713,284 tokens
(chars/4), 5,845 source versions. Far above the 120K threshold,
so the "<80K -> (c) a priori" branch does NOT apply; the full
stratified comparison regime is triggered.

Decision rules (frozen from the adjudication):
- corpus < 80K tokens -> (c) confirmed a priori, no experiment
- 80K-120K+ -> full stratified comparison
- query mix >70% precise-lookup -> (c) regardless of scale
- 35-40%+ relational/corpus-wide -> convergence regime
  (choice is a policy judgment)
- <35% relational -> (c) with narrow triggers (strata 3-4 only)

Query stratification is by STRUCTURAL properties only — never by
whether the graph answered better (tautology fix).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Iterable, Mapping


# ---------------------------------------------------------------- snapshot

@dataclass
class CorpusSnapshot:
    passages: int
    approx_tokens: int  # chars/4, documented heuristic
    source_versions: int  # "doc count" proxy
    alias_pairs: int  # duplicate passage texts across source versions
    entity_density: float  # passages per source version
    synthetic: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def snapshot_from_rows(rows: Iterable[Mapping], *, synthetic: bool = False) -> CorpusSnapshot:
    """Rows need: text, source_version_id. Pure function for tests."""
    seen: dict[str, set] = {}
    total_chars = 0
    versions: set = set()
    n = 0
    for row in rows:
        n += 1
        total_chars += len(str(row.get("text", "")))
        versions.add(row["source_version_id"])
        seen.setdefault(hashlib.sha1(str(row.get("text", "")).encode()).hexdigest(), set()).add(row["source_version_id"])
    return CorpusSnapshot(
        passages=n,
        approx_tokens=total_chars // 4,
        source_versions=len(versions),
        alias_pairs=sum(1 for v in seen.values() if len(v) > 1),
        entity_density=(n / len(versions)) if versions else 0.0,
        synthetic=synthetic,
    )


# ------------------------------------------------------------ stratification

class Quantifier(str, Enum):
    NONE = "none"
    ALL = "all"  # every/all/any
    COUNT = "count"  # how many/most/many
    RANKING = "ranking"  # most/least/first/last


_RELATION_WORDS = {"depends", "related", "between", "via", "through", "uses", "part of", "subset", "chain", "graph"}
_CORPUS_WIDE = {"all", "every", "any", "entire", "across", "whole", "anywhere"}


@dataclass
class QueryStratum:
    named_entities: int
    hop_depth: int  # relation-word count, capped at 3
    corpus_wide: bool
    quantifier: Quantifier
    precise_lookup: bool
    relational: bool

    def to_dict(self) -> dict:
        return asdict(self)


def classify_query(query: str) -> QueryStratum:
    text = query.lower()
    tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9_-]*", query)
    # crude named-entity proxy: capitalized tokens not at sentence start
    named = sum(1 for i, t in enumerate(tokens) if t[:1].isupper() and i > 0)
    hops = sum(1 for w in _RELATION_WORDS if w in text)
    corpus_wide = any(w in text for w in _CORPUS_WIDE)
    if any(w in text for w in ("most", "least", "first", "last", "top", "bottom")):
        quant = Quantifier.RANKING
    elif any(w in text for w in ("how many", "how much", "number of", "count", "many", "most")):
        quant = Quantifier.COUNT
    elif any(w in text for w in ("all", "every", "any")):
        quant = Quantifier.ALL
    else:
        quant = Quantifier.NONE
    relational = hops >= 1 or corpus_wide or quant in (Quantifier.ALL, Quantifier.RANKING)
    precise = (not relational) and named >= 1 and len(tokens) <= 8
    return QueryStratum(named, min(hops, 3), corpus_wide, quant, precise, relational)


def mix_summary(queries: Iterable[str]) -> dict:
    strata = [classify_query(q) for q in queries]
    if not strata:
        return {"n": 0, "precise_lookup": 0.0, "relational": 0.0, "corpus_wide": 0.0}
    return {
        "n": len(strata),
        "precise_lookup": sum(s.precise_lookup for s in strata) / len(strata),
        "relational": sum(s.relational for s in strata) / len(strata),
        "corpus_wide": sum(s.corpus_wide for s in strata) / len(strata),
    }


# ------------------------------------------------------------ decision rules

def decision_rule(snapshot: CorpusSnapshot, mix: Mapping) -> str:
    if snapshot.approx_tokens < 80_000:
        return "(c) confirmed a priori (corpus <80K)"
    if mix.get("precise_lookup", 0.0) > 0.70:
        return "(c) regardless of scale (>70% precise-lookup)"
    if mix.get("relational", 0.0) >= 0.35:
        return "convergence regime (35-40%+ relational): policy judgment"
    return "(c) with narrow triggers (strata 3-4 only)"
