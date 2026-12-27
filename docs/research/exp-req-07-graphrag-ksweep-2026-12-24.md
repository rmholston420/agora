# EXP REQ 07 — GraphRAG arm: k-sweep + strata report (2026-12-24)

## Method
CPU-only, deterministic, frozen 477-passage corpus
(`docs/research/exp-req-08-corpus/`), EXP REQ 04 pre-registered gold
(`real_tasks()`). Unanswerable task (asteroid-mining ETF, empty gold)
excluded from recall, reported separately. Dense = keyword
(title+abstract) arm; graph = entity-overlap graph + 1-hop expansion.
No GPU, no model calls.

## Result — mean recall over the 2 answerable tasks

| k  | dense | graph |
|----|-------|-------|
| 3  | 0.75  | 0.00  |
| 5  | 0.75  | 0.25  |
| 10 | 0.75  | 0.25  |
| 20 | 1.00  | 0.25  |
| 30 | 1.00  | 0.25  |
| 50 | 1.00  | 0.25  |

Dense wins at **every** k. The graph arm saturates at 0.25 from k=5
and stays there through k=100 (extension, 2026-12-27 batch-12 #9);
only k=477 (full corpus) lifts it to 1.00. Dense saturates at 1.00
by k=20. Entity-overlap edges are dominated by boilerplate passages, so the
1-hop expansion adds noise rather than signal on this corpus.

## Strata reading
The anchor decision was (c) with narrow triggers (strata 3–4 only),
because the measured query mix was 18% relational (< the 35% trigger).
The k-sweep confirms that restraint: graph expansion does not pay
even on the two answerable tasks, so there is no evidence to widen
the trigger beyond strata 3–4. The graph arm is a directional
baseline (n=2), not a production candidate.

## Next
If a GraphRAG variant is pursued, it needs entity disambiguation
before expansion — raw capitalized-word overlap is not sufficient.
No such work is queued; this is a negative result, recorded as such.
