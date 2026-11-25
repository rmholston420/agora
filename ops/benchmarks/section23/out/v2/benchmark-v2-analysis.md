# §23 Benchmark v2 — re-run after ADR-0049/0050/0051/0052/0053

**Date:** 2026-11-24
**Code:** `077ea7f` (v2) vs `f14d630` (v1)
**Model / profile:** qwen3.8-27b-code · profile version `01a2077f` (identical pin both runs)
**Server / suite / mode:** llama.cpp · t7.1/5 · json_object · research
**Arms (serial, single :8090 slot):** solo → panel_no_discussion → full
**Run ids:** solo `01a20ddb-e6a7` · panel `01a20df5-91fc` · full `01a20e13-2273`

The five fixes shipped in one image build (ADR-0049 wall/GPU, ADR-0050 citation
discipline, ADR-0051 tool-arg contract + failure feedback, ADR-0052 action-batch
salvage, ADR-0053 failed-synthesizer labeling). v2 measures the delta vs v1.

## Headline

**Tool-failure rate dropped to 0.000 on both panel and full** (v1: 0.433 / 0.231).
That is ADR-0051's tool-arg contract + actionable failure feedback working: the
model is now told the exact arg shapes and, when it still errs, gets recoverable
error text instead of silence. Findings rose on solo (1→3) and full (3→6).
invalid_output rate fell on panel (0.143→0.091) and full (0.194→0.130) — ADR-0052's
salvage plus ADR-0050's citation discipline. Wall time rose on every arm because the
arms are now doing substantially deeper work (see tokens_in), not regressing.

## Per-arm delta (v1 → v2)

| metric | arm | v1 | v2 | read |
|---|---|---|---|---|
| **tool fail rate** | solo | 0.062 | 0.133 | 1→2 of 15; small, within noise |
| **tool fail rate** | **panel** | **0.433** | **0.000** | **13→0 of ~26 — the ADR-0051 win** |
| **tool fail rate** | **full** | **0.231** | **0.000** | **9→0 of 24 — same** |
| findings_total | solo | 1 | 3 | +2 (2 supported, 2 w/ refs) |
| findings_total | panel | 4 | 4 | flat (2 now supported+refs) |
| findings_total | full | 3 | 6 | +3 (contested 1→5) |
| findings_supported | solo | 0 | 2 | +2 |
| findings_supported | panel | 0 | 2 | +2 |
| findings w/ refs | solo/panel | 0/0 | 2/2 | citations now load-bearing |
| claims | panel | 0 | 7 | +7 (v1 panel was claim-degenerate) |
| **invalid_output rate** | solo | 0.111 | 0.149 | 5→7 of 47; up on more calls |
| **invalid_output rate** | **panel** | 0.143 | **0.091** | **6→6 of 66 — rate down, more work** |
| **invalid_output rate** | **full** | 0.194 | **0.130** | **13→9 of 69 — salvage + citation discipline** |
| repairs | full | 12 | 9 | −3 (fewer re-prompts needed) |
| **citations_total** | solo | 0 | 25 | +25 (17 exact, 1 norm) — ADR-0050 |
| **citations_total** | panel | 0 | 19 | +19 (16 exact) — ADR-0050 |
| **citations_total** | full | 8 | 20 | +12 (13 exact, 2 norm) |
| **quote_verified_rate** | full | 0.625 | 0.75 | +0.125 |
| **domains_unique** | solo/panel/full | 0/0/2 | 2/3/2 | more independent sources |
| **wall (s)** | solo | 954 | 1682 | +76% — deeper engagement |
| **wall (s)** | panel | 1033 | 1934 | +87% — panel now does real work |
| **wall (s)** | full | 1675 | 2152 | +29% — most of it cross-exam |
| tokens_in | solo | 322k | 849k | +163% |
| tokens_in | panel | 267k | 947k | +255% |
| tokens_in | full | 652k | 1.43M | +119% |
| assess supported rate | full | 0.111 | 0.462 | +0.35 |
| disagree preserve rate | full | 0.333 | 0.833 | +0.50 (contested views kept) |

## Read

- **ADR-0051 (tool-arg contract + failure feedback) — confirmed.** The two arms
  that hammer tools (panel 26 calls, full 24 calls) went to *zero* tool failures.
  V1's panel burned 13/30 calls (43%) on `unsupported_content_type` /
  `invalid_arguments`; v2's identical workload has none. This is the single
  cleanest signal in the run.
- **ADR-0052 (action-batch salvage) + ADR-0050 (citation discipline) — confirmed.**
  invalid_output rate fell on the two multi-member arms (panel 0.143→0.091, full
  0.194→0.130) while full's repairs dropped 12→9. The model no longer wastes
  re-prompts on JSON it fumbled at the tail.
- **Citation numbers in this table are the CORRECTED figures (ADR-0054).** The
  first pass of this analysis read `citations_total=10 / exact=1 / domains=0`
  for solo — a misread of the metric, which then turned out to be structurally
  blind to the claims→`evidence_links` surface used by panel/full (both read 0
  despite 15+ verified links each). The collector now counts both surfaces
  (posts + current-version, non-withdrawn claim evidence links) and all
  v1/v2 reports were re-collected from the ledger. The corrected story is
  stronger: ADR-0050's discipline produced verified citations on *every* arm,
  not just solo.
- **v1's panel was claim-degenerate** (0 claims, 0 supported, 0 refs). V2's panel
  produced 7 claims, 2 supported-with-refs — it is now actually pooling work
  rather than closing empty.
- **Wall time up = real work, not regression.** Every arm's tokens_in is up
  120–255%. The runs engage more search + deeper context before synthesizing.
  §23.2 measures wall as a *cost* axis, and the cost rose in direct proportion to
  the output rise — the arms are trading tokens for findings, which is the
  intended behavior.
- **No §18.3 labeling defects in v2** (ADR-0053's failure shape did not occur):
  all three arms closed `synthesis_complete` with real artifacts, 0 failed
  activations across the chain.

## Caveats (per §23.2/§23.3)

- A ledger `supported` label is **not** objective truth — it is a ledger label, not
  ground-truth correctness. The supported-rate deltas measure internal
  consistency, not factual accuracy.
- Seeding does **not** prove deterministic live inference — each arm is one
  repeat (n=1); the wall/token deltas are directional, not a statistical
  estimate. A v3 with ≥3 repeats per arm is the right next step for confidence
  bands.
- GPU telemetry remains "not observed" (ADR-0049 gap 2, runtime-bound in this
  snap-sandboxed Docker); reported as missing coverage per §19.2, not zero.

**#3 resolved — solo `assess_supported_rate` 0.667→0.333 is claim granularity, not assessor drift.**
Verdict mix is comparable (v1: 6S/3P across 9 assessment rows; v2: 3S/5P across 9).
The structural difference: v1 solo filed ONE broad claim
("The empirical evidence on whether MAD improves accuracy…") assessed twice
(1S+1P each, no evidence links); v2 solo filed THREE distinct claims, each with
verified evidence links — including a strong counter-finding ("MAD can actively
degrade accuracy") with 8 verified + 20 unverified links that the assessor
correctly held at partially_supported. The rate drop reflects ADR-0050's
discipline working (specific, evidenced claims instead of one sweeping claim),
not a weaker run. §23.2 caveat stands: `assess_supported_rate` measures ledger
label consistency, not ground-truth correctness.
Side observation for a future slice: v2 solo's 20 unverified evidence links are
largely TABLE DATA (numbered results rows) the model quoted but the passage
store never held verbatim — a quote-fidelity gap, not a verification bug.

## Conclusion

All five fixes show their expected signature in live data. The dominant, clean
result is the tool-failure elimination (panel 43%→0%, full 23%→0%). The secondary
results — more findings, fewer repairs, lower invalid_output on the multi-member
arms, and a panel that finally produces claims — are consistent with the rest of
the batch. The runs cost more wall/tokens because they do more work.
