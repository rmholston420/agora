"""ADR-0059 follow-up (§23 search gate): live distribution probe.

Runs INSIDE the worker container (``docker exec <worker> python -m
agora.eval.search_gate_probe``). Builds the worker's ACTUAL search provider
via ``build_search_provider(load_settings())`` — the same composition the
agents call at runtime (Tavily + operator key + hardened fetcher, or SearXNG,
or fake) — and drives it over a representative set of agent-style paraphrase
queries, then applies the pure :func:`search_gate.verdict` (majority
relevance).

Why through the real provider path (not a raw curl of SearXNG): the v4/v5
contamination happened because the gate probed the wrong/simpler surface than
what the agents actually called. Probing ``build_search_provider`` over the
worker's own settings is the only way the gate tests the same surface the run
uses.

Exit codes (consumed by the ops preflight/monitor scripts):
  0 — PASS (>= min_relevant topical queries)
  1 — FAIL (fewer than min_relevant topical; junk/empty majority)
  2 — DEAD (every probe query hit a provider transport failure)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from agora.eval.search_gate import classify_query, verdict
from agora.settings import load_settings
from agora.tools.search import build_search_provider

#: The §23 agent-debate-value topic — the agent's REAL paraphrase classes
#: (extracted from r0/r1, the distribution the single canary was blind to).
#: These are long topical queries, the exact shape that got junk on bing and
#: clean topical results on Tavily. Edit ops/benchmarks/section23/agent_queries.json
#: (or pass --queries) to retarget a topic without a rebuild.
DEFAULT_QUERIES: tuple[str, ...] = (
    "Du et al 2023 Improving Factuality and Reasoning Language Models Multiagent Debate arxiv",
    "multi-agent debate LLM factual accuracy Du 2023 Liang 2024 arXiv empirical results",
    "multi-agent debate LLM improving factuality reasoning Du et al 2023 paper",
    "multi-agent LLM debate does not improve accuracy counter-evidence sycophancy error amplification 2024",
    "multi-agent LLM debate improves factual accuracy empirical study 2023 2024",
    "Chen et al 2023 Society of Minds multi-agent LLM debate arXiv",
    "LLM multi-agent debate sycophantic convergence unreliable accuracy degradation arXiv 2024",
    "multi-agent debate LLM failure modes sycophantic convergence error amplification counter-evidence 2024",
    "multi-agent LLM debate limitations sycophancy error amplification counter-evidence 2024",
    "Du et al 2023 improving factuality reasoning language models multiagent debate arXiv 2305.14325",
)


def _load_queries(path: str | None) -> list[str]:
    if not path:
        queries = list(DEFAULT_QUERIES)
    else:
        p = Path(path)
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("queries") or []
        queries = [str(q).strip() for q in data if str(q).strip()]
        if not queries:
            raise ValueError(f"no queries in {path}")
    return queries


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings()
    provider = build_search_provider(settings)
    queries = _load_queries(args.queries)
    if args.max_queries is not None and args.max_queries > 0:
        queries = queries[: args.max_queries]
    results = []
    for q in queries:
        res = await provider.search(q, limit=args.limit)
        scored = classify_query(q, res.outcome, res.hits)
        results.append(scored)
        tag = (
            "RELEVANT"
            if scored.topical
            else "JUNK"
            if scored.junk
            else "EMPTY"
            if scored.n_results == 0
            else "DEAD"
        )
        print(
            f"  [{tag:8}] n={scored.n_results:2d} topical={scored.topical} junk={scored.junk} "
            f"outcome={res.outcome} :: {q[:56]}",
            file=sys.stderr,
        )
    v = verdict(results, min_relevant=args.min_relevant)
    print(v.as_report(), file=sys.stderr)
    print(
        json.dumps(
            {
                "provider": settings.AGORA_SEARCH_PROVIDER,
                "total": v.total,
                "relevant": v.relevant,
                "junk": v.junk,
                "empty": v.empty,
                "dead": v.dead,
                "min_relevant": v.min_relevant,
                "passed": v.passed,
            }
        )
    )
    if v.dead == v.total:
        return 2
    return 0 if v.passed else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="§23 distribution-level search gate probe")
    ap.add_argument("--queries", help="JSON file with a query list (or {queries:[...]}).")
    ap.add_argument(
        "--min-relevant", type=int, default=None, help="Strict majority (floor(n/2)+1) by default."
    )
    ap.add_argument(
        "--max-queries",
        type=int,
        default=None,
        help="Probe only the first N queries (cheap subset, e.g. the mid-run monitor).",
    )
    ap.add_argument("--limit", type=int, default=10, help="Per-query result cap (provider clamps to 1..10).")
    args = ap.parse_args(argv)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
