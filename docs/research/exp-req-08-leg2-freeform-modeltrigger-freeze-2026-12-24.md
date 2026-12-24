# EXP REQ 08 Leg 2 — free-form + model-trigger arm freeze, 2026-12-24

Freezes the two arms not yet fired, following the Leg 1
trigger freeze. Both use the same budget ceiling as the
mechanical arm (5,000,000 tokens/cell, Leg 1 freeze) and
the same answer prompt/scoring as `leg2_fire.py`. All
retrieval is cosine over `embeddings.npz`; reformulated
queries are embedded via `:8095` (Qwen3-Embedding-0.6B,
1024-dim, L2-normalized before scoring).

## Free-form iterative

- Round 1: top-5 over the frozen query vector.
- Rounds 2–5: the model sees retrieved passages and the
  original query, and either emits a reformulated query
  string or `STOP`. Each reformulation is embedded and
  retrieves top-5 new passages (already-seen ids
  excluded, deduped by `paper_id`).
- Hard cap: 5 rounds total. No saturation rule — the
  model alone decides when to stop (that is the arm).
- Answer once, after STOP or round 5.

## Bounded model-trigger

- Round 1: top-5 over the frozen query vector.
- After each round, the model decides `EXPAND` or `STOP`
  given retrieved passages, round number, and budget
  remaining (`model_trigger_prompt` in
  `leg2_retrieval.py`). EXPAND retrieves the next 5
  (top-10, then top-15), mirroring the mechanical
  expansion ladder.
- Hard caps: 3 rounds, 15 passages, 5,000,000-token
  ceiling (ceiling is a formality — observed Leg 2
  answer calls are ~1–2k tokens; the binding cap is
  rounds). Answer once, after STOP or round 3.

## Scorer

Identical answer-level scoring to the fired arms
(`leg2_fire.score_answer` vs corrected gold), plus
round count and passages retrieved per record. No new
metrics are introduced by these arms.

## What this does not freeze

Draws per query (default 1, as fired), model-trigger
prompt wording beyond the existing builder, and any
abstention metric (unscoreable on the frozen queries).
