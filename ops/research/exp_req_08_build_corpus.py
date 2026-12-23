"""EXP REQ 08 — purpose-built frozen evidence corpus (2026-12-22).

Source: OpenAlex API (arXiv 429; Semantic Scholar quota exhausted).
same scholarly record with abstracts). Distinct real abstracts, one
record per paperId, no fixture domains.

Strata (operational construction, per exp-req-08-audit.md):
  answerable   - real abstracts in the 06 query-mix clusters
                 (multi-agent debate / factuality, surface code / QEC)
  stale        - answerable-cluster abstracts from <=2018 (superseded
                 generation; flagged, not removed)
  contradictory- same-cluster pairs whose abstracts carry opposite
                 polarity markers (improves vs does-not/hurts/no-effect)
  derivative   - deterministic near-duplicates of answerable records
                 (case/punctuation/whitespace variants) flagged
                 derivative_of; tests dedup, not natural web copying
  unanswerable - real abstracts from off-topic clusters (astrophysics,
                 food science) + the query mix: by construction no
                 passage is on-topic for the debate/QEC queries.
Queries: the 25-query mix from exp_req_08_calibration.py (imported).

Output: docs/research/exp-req-08-corpus/ (passages.jsonl, queries.json,
manifest.json). Polite pacing: >=1.1s between S2 requests.
"""
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

QUERIES = [
    "Du 2023", "Du 2023 multiagent debate", "Improving Factuality and Reasoning in Language Models through Multiagent Debate",
    "multiagent debate factuality", "debate factuality reasoning language models", "factuality through debate",
    "multi-agent debate LLM", "debate improves factuality", "reasoning language models debate",
    "Improving Factuality", "multiagent debate paper", "Du et al 2023 debate",
    "factuality reasoning", "language models multiagent", "debate-based factuality",
    "surface code threshold", "quantum error correction surface code", "threshold theorem surface code",
    "multiagent systems debate", "LLM debate hallucination", "hallucination reduction debate",
    "factuality benchmark debate", "reasoning improvement debate", "agent debate consensus",
    "multiagent debate evaluation",
]

OUT = Path(__file__).resolve().parent.parent.parent / "docs" / "research" / "exp-req-08-corpus"
OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "agora-exp-req-08-corpus-build (local research; contact lawapa.naljor@gmail.com)"}
POS = re.compile(r"\b(improves?|improved|increases?|reduces?|outperforms?|better|enhances?|boosts?)\b", re.IGNORECASE)
NEG = re.compile(r"\b(does not|do not|no significant|no improvement|fails? to|hurts?|degrades?|worse|limited|mixed results|no effect)\b", re.IGNORECASE)

CACHE = OUT / ".cache"; CACHE.mkdir(parents=True, exist_ok=True)

def _reconstruct(inv):
    if not inv: return ""
    pos = sorted((idx, w) for w, idxs in inv.items() for idx in idxs)
    return " ".join(w for _, w in pos)

def fetch(query, limit=100, offset=0, year_max=None):
    key = CACHE / f"{hashlib.md5(f'oa|{query}|{limit}|{offset}|{year_max}'.encode()).hexdigest()}.json"
    if key.exists():
        return json.loads(key.read_text())
    params = {"search": query, "per-page": min(limit, 100), "page": offset // 100 + 1,
              "select": "id,doi,title,publication_year,primary_location,abstract_inverted_index",
              "mailto": "lawapa.naljor@gmail.com"}
    if year_max:
        params["filter"] = f"publication_year:1900-{year_max}"
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    for attempt, wait in enumerate((10, 30, 60, 120)):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            key.write_text(json.dumps(data)); return data
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            print(f"429 attempt {attempt} — backing off {wait}s", flush=True); time.sleep(wait)
    raise RuntimeError(f"OpenAlex 429 persisted for {query!r} offset={offset}")

def collect(query, n=120, year_max=None):
    rows, offset = [], 0
    while len(rows) < n:
        data = fetch(query, offset=offset, year_max=year_max)
        rows.extend(data.get("results", []))
        if len(data.get("results", [])) < 100:
            break
        offset += 100; time.sleep(1.2)
    return rows[:n]

def norm(p):
    loc = p.get("primary_location") or {}
    src = (loc.get("source") or {}).get("display_name") or ""
    return {"paper_id": p.get("id") or p.get("doi") or "", "title": p.get("title") or "",
            "abstract": _reconstruct(p.get("abstract_inverted_index")), "year": p.get("publication_year"),
            "venue": src, "url": p.get("doi") or p.get("id") or "",
            "arxiv_id": ""}

def main():
    clusters = {
        "debate": ["multi-agent debate large language models", "multiagent debate factuality reasoning"],
        "surface-code": ["surface code quantum error correction threshold", "quantum error correction surface code decoder"],
        "offtopic": ["extragalactic background light astrophysics", "fermentation food science probiotics"],
    }
    seen, passages = {}, []
    def add(p, stratum, **extra):
        p = norm(p)
        if not p["paper_id"] or len(p["abstract"]) < 200 or p["paper_id"] in seen:
            return False
        seen[p["paper_id"]] = stratum
        rec = {"id": f"p-{len(passages):04d}", **p, "stratum": stratum, **extra}
        passages.append(rec); return True

    for cluster, queries in clusters.items():
        for q in queries:
            print(f"[{cluster}] {q}", flush=True)
            for p in collect(q, n=60):
                add(p, "unanswerable" if cluster == "offtopic" else "answerable", cluster=cluster)
            time.sleep(1.2)

    # stale: re-walk answerable clusters, keep only <=2018 (distinct papers)
    for q in clusters["debate"] + clusters["surface-code"]:
        for p in collect(q, n=60, year_max=2018):
            np_ = norm(p)
            if np_["paper_id"] not in seen and np_["year"] and np_["year"] <= 2018 and len(np_["abstract"]) >= 200:
                add(p, "stale", cluster="debate" if "debate" in q else "surface-code")
        time.sleep(1.2)

    # contradictory: pair answerable records with opposite polarity
    ans = [p for p in passages if p["stratum"] in ("answerable", "stale")]
    pos = [p for p in ans if POS.search(p["abstract"]) and not NEG.search(p["abstract"])]
    neg = [p for p in ans if NEG.search(p["abstract"])]
    pairs = []
    for a in pos[:15]:
        for b in neg:
            if a["cluster"] == b["cluster"] and a["id"] != b["id"]:
                pairs.append((a["id"], b["id"])); break
    for i, (a_id, b_id) in enumerate(pairs):
        for pid in (a_id, b_id):
            rec = next(p for p in passages if p["id"] == pid)
            rec.setdefault("contradiction_pairs", []).append(f"c-{i:02d}")

    # derivative: deterministic near-dupes of first 20 answerable
    base = [p for p in passages if p["stratum"] == "answerable"][:20]
    for p in base:
        passages.append({"id": f"d-{len([x for x in passages if x['id'].startswith('d-')]):02d}",
                         "paper_id": p["paper_id"], "title": p["title"].lower(),
                         "abstract": p["abstract"].rstrip(".") + "!", "year": p["year"],
                         "venue": p["venue"], "url": p["url"], "arxiv_id": p["arxiv_id"],
                         "stratum": "derivative", "cluster": p["cluster"],
                         "derivative_of": p["id"]})

    (OUT / "passages.jsonl").write_text("".join(json.dumps(p) + "\n" for p in passages))
    (OUT / "queries.json").write_text(json.dumps({"queries": QUERIES, "source": "exp_req_08_calibration.QUERIES (25-query mix)"}, indent=2))
    from collections import Counter
    manifest = {"built": "2026-12-22", "source": "OpenAlex API (arXiv 429, Semantic Scholar quota exhausted)",
                "n_passages": len(passages), "n_distinct_papers": len(seen),
                "by_stratum": Counter(p["stratum"] for p in passages),
                "by_cluster": Counter(p["cluster"] for p in passages),
                "n_queries": len(QUERIES), "n_contradiction_pairs": len(pairs),
                "notes": "derivative = deterministic near-dupes (dedup test only); stale = year<=2018; contradictory = opposite polarity markers within cluster"}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    print(json.dumps(manifest, indent=2, default=str))

if __name__ == "__main__":
    main()
