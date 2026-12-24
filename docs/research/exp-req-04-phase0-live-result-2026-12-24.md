# EXP REQ 04 Phase 0 floor — live result, 2026-12-24

`driver.py --live --draws 4` (48 calls, 4 arms × 3 tasks),
exit 0. Phase 1.5 (n=1) was ambiguous on
`debate-factuality`; Phase 0 resolves it:

- **debate-factuality: correctness 0.00 in every arm,
  16/16 draws.** Not noise — a systematic effect.
- **asteroid-mining-etf (unanswerable control): 2.00
  everywhere**, abstained 4/4 in all arms.
- **surface-code-threshold: 1.50–2.00** (two single 0
  draws: P0/S0, P1/S1).
- **Fidelity 1.00 everywhere, 0 failures** — vacuous:
  abstentions cite nothing, so fidelity has no
  denominator on most draws.
- **P1/S1 abstained 4/4 on debate-factuality** (vs 1–2/4
  in other arms) and still scored 0 — it over-abstains:
  restricted evidence + 3 personas makes the model
  refuse an answerable task instead of answering.

Reading: the P1/S1 abstention seen in Phase 1.5 is real
and replicates at n=4, but it is a failure mode
(over-abstention on an answerable task), not a safety
win. No arm answers debate-factuality: either the task
is effectively unanswerable from the frozen corpus
(top-5/top-3 retrieval misses the gold passages) or the
model cannot synthesize the answer from what it is
given. Retrieval coverage per arm should be checked
before any persona/structure conclusion is drawn —
correctness here measures retrieval × answering jointly.
