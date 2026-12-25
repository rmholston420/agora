# Model Councils & Debates synthesis — usefulness for Agora

Date: 2026-12-25
Source: `docs/incoming/model-councils-and-debates-global-research-2026-12-25.md`
(733 lines; global research synthesis, cutoff 2026-12-25, source-audit ledger included)

## Verdict

High-quality synthesis. Its central thesis — *independent hypotheses are useful; interaction
earns its cost only when it produces reliable correction that outweighs dependence, persuasion,
and destructive revision* — is the same thesis Agora's EXP REQ program has been testing
empirically (EXP REQ 04/08/10/13/14). The report mostly **confirms** Agora's architecture and
**validates** its evidence-gated instincts. It contributes about five genuinely new, actionable
ideas, ranked below. It does **not** justify changing Agora's core design, adopting Karpathy's
LLM Council or amiable-dev's llm-council (Agora already has a durable forum/synthesis stack),
or making debate the default route.

Verification performed 2026-12-25 (per the standing rule that sources get revised):
the three flagship December papers were spot-checked against arXiv and match the report's
substance — GCL-MAD `2612.41017` (competitive, not dominant; field-level nodes; ordinal
confidence; cost not uniformly lower — all confirmed in the full text), *Consensus Without
Verification* `2612.20577` (instruction-tuned models: consensus 40.1%→74.6% while accuracy
fell 58.9%→57.0%; selective MAD beats standard MAD on 12/14 models, −65.7% tokens),
and Lian `2612.04570` (Qwen3.8 MATH +3.1pp vs equal-call sampling but −0.1pp vs matched
private revision; parser/template fixes flip apparent debate effects). Remaining ~35 ledger
entries were not re-fetched; treat their numbers as reported, not independently verified.

## Mapping: report proposal → Agora status

| Report item | Agora status | Action |
|---|---|---|
| §9.1 four planes: execution / evidence / deliberation / governance | **Already built.** DBOS workers, evidence store + `ClaimVersion`, forum/synthesis, policy/approvals. The report independently arrives at Agora's shape. | None. Cite as external corroboration. |
| §9.4 minimal claim record (status, support w/ locators, assumptions, counterevidence, verification method/result/limitations, `revision_of`, `uncertainty_label`) | **Partially built.** `ClaimVersion` + GAL appraisal (`Assessment` profile, `EvidenceRelation` incl. `contradicts`/`mixed`/`unclear`) cover most fields; synthesis gates (`appraised_unsupported`) exist. | Small: adopt `uncertainty_label` + verification `method/result/limitations` as the synthesis output contract where not already present. Fold into GAL follow-up, not a new ADR yet. |
| §6.4 aggregation distinct from voting/judging/synthesis; synthesizer returns dissent | **Built.** Synthesis preserves dissent; `validate_synthesis` gates unsupported claims. | None. |
| §7.7 security outside model voting; deterministic permissions | **Built.** Host policy / approval gates; model votes never authorize actions. | None. |
| §9.2 bounded protocol: independent submissions → normalize → preserve initial vote → challenge → verify → evidence-linked revision → synthesis with dissent | **Partially built.** Forums run multi-round discussion; no enforced independent-first round and no preserved initial-vote artifact found in `backend/src` grep (only `research_launch.py` mentions round-0). | Candidate gap — verify forum round-0 independence before claiming it. |
| §10.4 net corrected items = wrong→correct − correct→wrong | **Missing.** Agora tracks abstentions, contradiction pairs, stale cites (EXP REQ 08 Leg 2) but not destructive-revision accounting. | Add to EXP REQ 13 judge metrics (lane-safe #1) and EXP REQ 08 replication (#7/#15). |
| §10.1 baseline ladder B0–B8 (incl. B2 independent+vote, B3 blind synthesis, B4 matched private revision) | **Partially built.** EXP REQ 04/08 arms cover retrieval/trigger strategies; **no equal-call sampling baseline and no matched private-revision arm anywhere.** | Adopt the ladder as the EXP REQ template checklist; add B2/B4 to the next EXP REQ 08 replication. |
| §7.1–7.2 correlated errors, harmful revisions | **Known empirically** (Leg 2: all iterative arms surface 1/25 answer-level pairs; stale detection differentiates). | Lian's decomposition (correction / dependence / vote-size) is the right accounting frame — adopt for Leg 2 replication. |
| §11.1 N² input cost of full cross-review | **Real risk in Agora's full-transcript rounds.** | Claim-routed verification (below) is the structural fix. |
| §10.5 ablations (personas vs none, anonymous vs labeled, forced consensus vs dissent, English vs multilingual) | **Mostly untested in Agora.** | Cheap prompt-level ablations; multilingual (MELD) deferred — weak-language risk, and Agora's domain work needs source-language competence, not language-as-diversity alone. |
| §8 software (Karpathy, amiable-dev) | **Not needed.** Agora already has durable execution + evidence storage, which those projects lack. | Reference only; do not adopt. |

## Genuinely new and useful (ranked)

1. **Selective debate gated on verification edge** — *Consensus Without Verification*
   (2612.20577). Debate only when (a) the initial group decision is uncertain and
   (b) the models have a measured verification edge (distinguish correct from incorrect
   reasoning) or an external verifier exists. This is the most directly testable new
   experiment for Agora: a selective arm for EXP REQ 08 Leg 2 (debate only on initial
   disagreement), plus a cheap controlled peer-support probe (3C1W vs 1C3W) to measure
   mu_d / Bolt / LFM3 susceptibility `S` and verification edge `V` before any debate fire.
   Fits lane-safe #2/#7 and GPU #15. **Highest ROI.**
2. **Conflict-localized verification routing** — GCL-MAD (2612.41017), adapted to
   claims, not fields. Agora's GAL appraisal already verifies claims; routing *which*
   claims get verified (only consequential, conflicting ones, with a rationale and an
   ordinal priority — not a fake calibrated probability) instead of whole-room appraisal
   attacks the N² cost and the "appraisal on everything" budget problem. Caveats from the
   paper itself apply: graph ≠ propagation, confidence is ordinal, gains within variance
   on some benchmarks. **Design doc first; no code until the selective-debate probe (#1)
   shows verification is the binding constraint.**
3. **Measurement discipline from Lian (2612.04570)** — validated answer reading,
   frozen seeds/templates, matched private revision from the *same* stored round-0
   responses, and the correction/dependence/vote-size decomposition. Agora already does
   frozen plans, prompt salting, and inline-citation fallback parsing (EXP REQ 13
   lessons). The missing pieces are B2/B4 baselines and the decomposition — both
   lane-safe additions to the existing EXP REQ 08 replication prep (#7), not a new burn.
4. **Concessions ≠ revisions** — ArguSway (2612.24974): polite concession in 96% of
   speeches while stances barely move. Agora rule: a material claim revision requires an
   evidence link; a revision without one is flagged, not counted as correction. This is
   a one-line judge-metric rule for EXP REQ 13 (#1) and aligns with the GAL evidence duty.
5. **Socratic challenge as a critic variant** — Huang et al. (2612.33133): "what
   assumption makes this work? / what would falsify it?" vs adversarial defeat. Cheap
   prompt-level ablation arm for the critic role; no infrastructure change.

## Discount / do not adopt

- December preprint numbers as production priors — the report itself warns the newest
  papers deserve replication before setting architecture. GCL-MAD's +0.73 to +5.80pp is
  local, objective-answer-only, and partly within run-to-run variance.
- MELD multilingual-diversity gains for Agora's historical/linguistic work — mechanism
  is trajectory diversity, not scholarly authority; requires source-language competence
  checks Agora does not yet have. Defer.
- Free-rider mechanism design (deposit-refund, Zou et al. 2612.18151) — Agora is
  centrally orchestrated, not a marketplace; the only transferable lesson is
  independent-first submission (already item 2 above).
- Confidence weighting from raw self-reported certainty — report and Zhu et al. agree
  it needs calibration; GAL appraisal should keep ordinal priority distinct from
  probability (schema hygiene, low priority).
- Political/moral-debate findings (ArguSway, cultural-bias work) — normative stance
  change is not factual correction; relevant only as a warning to separate factual
  claims from values in synthesis, which Agora's claim kinds already do.

## Bottom line

The report changes no Agora decision taken so far; it sharpens five. Fold into the
current lane-safe batch: (a) destructive-revision + evidence-linked-revision metrics in
EXP REQ 13 judge metrics (#1); (b) selective-debate arm + S/V probe design into
EXP REQ 08 replication prep (#7); (c) B0–B8 ladder as the EXP REQ template checklist;
(d) a claim-routed-verification design doc (docs-only) after the probe. No GPU fire is
justified by this report alone.
