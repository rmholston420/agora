# EXP REQ 08 — deduped evidence-set attempt (2026-12-22)

Script: `ops/research/exp_req_08_freeze_evidence_set.py`
Output: `docs/research/exp-req-08-evidence-manifest.json`

## Result: no usable evidence set exists in the live corpus

Greedy dedup (keep iff max cosine similarity to kept set ≤ 0.95,
deterministic by passage id) on the 3,571 real-domain embedded
passages (1,082 domains):

- Pre-dedup: mean pair similarity 0.653, **37.5% of pairs > 0.92**,
  19.3% > 0.95.
- **Kept: 23 passages (0.6%), 15 domains.** Post-dedup pairs are
  clean by construction (0% > 0.95), but 23 passages is not a corpus.

Verification: the real-domain passages contain only **63 distinct
texts** (md5 of `passages.text`), replicated 50–188× each under
test domains (`b-01d2659ce9.example`, `dup-00a93a9cd9.example`,
`corpus-038077c0b5.example`, `localhost:33395`, …). The live
`agora` DB is entirely synthetic fixture data — there is no
real evidence corpus to dedup.

## Consequence for EXP REQ 08

The frozen evidence set must be **purpose-built**: a real corpus
of distinct passages (e.g. arXiv abstracts sampled per stratum,
hundreds of distinct texts), frozen as data files with its own
manifest, then legs 1 and 3 re-run on it to ground the novelty
threshold, effective-source definition, and N=3. The 23-passage
manifest is retained as the negative result proving the live
corpus cannot serve. Do not build the 08 harness against the
live DB.
