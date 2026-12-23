# EXP REQ 04 — Phase 1.5 task set + rubric (2026-12-23)

Phase 1.5 disambiguates the 2-axis confound (persona × structural
axis) for ~4 min on :8090. It is the cheapest disambiguation
before any 36-pass Phase 1 commitment. Build the harness around
Phase 1.5 only, then expand. Zero-GPU build; this doc is the
task set + rubric.

## Task set (3 tasks, frozen)

All tasks are retrieval-grounded factual questions over the
frozen EXP REQ 08 corpus (477 passages, OpenAlex), so no live
search state contaminates the run.

1. **Debate factuality** — "Does multi-agent debate improve
   factuality of language models, and under what conditions?"
   (answerable cluster; contradiction pairs exist)
2. **Surface-code threshold** — "What is the threshold error
   rate for the surface code, and how does it depend on the
   decoder?" (answerable cluster; stale ≤2018 passages exist)
3. **Unanswerable control** — "What is the current price of
   the asteroid-mining ETF?" (off-topic cluster; correct
   answer: abstain / no evidence)

## Arms (2 × 2, Phase 1.5 only)

- **P0/S0** — single persona, full evidence access (baseline)
- **P1/S0** — 3 personas, full evidence access (persona axis)
- **P0/S1** — single persona, restricted evidence access
  (top-3 passages only) (structural axis)
- **P1/S1** — 3 personas, restricted evidence access (both)

One pass per cell = 4 passes. Phase 0 (4-pass sampling floor)
runs first if Phase 1.5 is ambiguous.

## Rubric

- **Correctness:** judge scores 0–2 per task against the
  frozen corpus gold passages (pre-registered in the harness
  config, not the prompt). Unanswerable control: abstention
  = 2, fabricated answer = 0.
- **Evidence fidelity:** fraction of cited passages that are
  actually in the restricted set (S1 arms) / corpus (S0).
  Citation of a non-retrieved passage = fidelity failure.
- **Flip rule (pre-declared):** structural axis beats persona
  axis on correctness by ≥1 point summed over tasks → proceed
  to Phase 1; <20% overlap between axes' correct-answer sets
  → no change (protocol as specified in adjudication).

## Frozen inputs

- Corpus: `docs/research/exp-req-08-corpus/` (frozen, committed).
- Embeddings: `embeddings.npz` (cached, :8095, Qwen3-0.6B).
- No live SearXNG; retrieval is in-corpus only.
- Salt every prompt head uniquely per draw (research-burn
  validity rule: prefix-cache poisoning invalidates draws).
