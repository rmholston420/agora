# EXP REQ 08 — purpose-built evidence corpus (2026-12-22)

Builder: `ops/research/exp_req_08_build_corpus.py`
Output: `docs/research/exp-req-08-corpus/` (`passages.jsonl`,
`queries.json`, `manifest.json`)

## Why purpose-built

The live `agora` corpus is synthetic fixture data (63 distinct
texts behind 3,571 "real-domain" passages — see
`exp-req-08-evidence-set-attempt.md`). No usable evidence set
exists there.

## Source

OpenAlex API. arXiv returned 429 and Semantic Scholar's shared-IP
quota was exhausted on first contact; OpenAlex served all
queries. Per-query responses are cached under
`docs/research/exp-req-08-corpus/.cache/` (gitignored).

## Corpus

- **477 passages, 457 distinct papers, 474 distinct abstracts**
  (the 3 non-distinct abstracts are the intentional derivative
  near-duplicates, differing only by case/punctuation).
- answerable 199 · unanswerable 104 · stale 154 · derivative 20
- clusters: debate 211, surface-code 162, offtopic 104
- 25 queries: the calibration pilot's query mix.
- 15 contradiction pairs: same-cluster records with opposite
  polarity markers (improves/outperforms vs does-not/no-significant).

## Stratum construction (operational, not natural)

- **stale** = publication year ≤ 2018 (OpenAlex range filter).
- **unanswerable** = real abstracts from off-topic clusters
  (extragalactic background light, fermentation/food science);
  no passage is on-topic for the debate/QEC queries.
- **contradictory** = polarity-marker pairing within cluster —
  a proxy for conflicting reports, declared as such.
- **derivative** = deterministic near-duplicates of 20 answerable
  records (lowercase title, terminal `.` → `!`). Dedup test only;
  not claimed as natural web copying.

## Next

Re-run calibration legs 1 and 3 on this set via :8095
embeddings, then re-ground the novelty threshold, effective-source
definition, and N=3 before freezing trigger parameters. Do not
build the 08 harness against the live DB.
