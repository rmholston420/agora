# EXP REQ baseline ladder — template checklist (B0–B8)

Date: 2026-12-25. Adopted from the model-councils synthesis
(`docs/research/model-councils-synthesis-usefulness-2026-12-25.md`,
§10.1) as the standard arm set for future EXP REQ fires. An experiment
that cannot name its rung's comparator is not fire-ready.

| Rung | Configuration | Question it isolates | Agora status |
|---|---|---|---|
| B0 | Strong single answer | What does the model do unaided? | Present (one_shot in EXP REQ 08; single_agent in EXP REQ 02) |
| B1 | Optimized single agent, full budget | Is a council better than good individual execution? | Partial (free_form/model_trigger) |
| B2 | Independent samples + vote | Is the gain merely ensembling? | **Missing** — add as `independent_panel` (EXP REQ 08 addendum) |
| B3 | Independent samples + blind synthesis | Is synthesis enough without interaction? | Partial (synthesis gates exist; no blind-synthesis arm) |
| B4 | Matched private revision | Does seeing peers improve on thinking again privately? | **Missing** — add (EXP REQ 08 addendum) |
| B5 | Anonymous peer review + synthesis | Does comparative review add value? | Partial (forum rounds; anonymity not enforced) |
| B6 | One-round debate | Does actual communication help? | Missing (selective_debate is gated B6; full_debate is ungated B6) |
| B7 | Selective verified debate | Does targeted verification justify orchestration? | Missing (claim-routed verification design, 2026-12-25) |
| B8 | Longer / full-mesh debate | Is additional communication beneficial or destructive? | Missing (full_debate single-round; multi-round not built) |

## Rules for every fire using this ladder

1. **Resource matching reported three ways:** equal model-call count,
   equal input+output token budget, equal wall-clock deadline. No
   single budget definition answers every question.
2. **Decomposition, not just final score:** wrong→correct,
   correct→wrong, net corrected = wrong→correct − correct→wrong,
   correct-minority rescue rate. Consensus growth is never a metric.
3. **Measurement discipline (Lian):** freeze prompts, seeds,
   extraction rules before the final test; validated answer reading
   with a stratified human-audited sample; report sensitivity to
   parsing/tie policy; never drop missing runs silently.
4. **Salt every draw's prompt head** (prefix-cache poisoning voids
   timing columns; EXP REQ 13 lessons). ≥3 draws per cell before any
   lever is declared converged.
5. **Adoption rule:** enable debate for a task class only when it
   beats B1, B2, B3, and B4 on a predeclared metric at acceptable
   local cost without an unacceptable rise in destructive revisions
   or unsupported claims. Otherwise keep the independent panel or
   the single-agent route.

## Existing coverage

EXP REQ 04 (single vs multi), 08 Leg 1/2 (retrieval arms), 13
(exact/semantic/fused navigation), 14 (C2 battery) each cover
subsets of the ladder. The ladder is the checklist for the next
fires, not a retroactive re-grading of closed ones.
