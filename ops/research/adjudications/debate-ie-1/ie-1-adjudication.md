# Adjudication — motion IE-1

**Motion.** The Caucasus–Lower Volga model is currently the best explanation of the common origin of Anatolian and the other Indo-European branches.

**Session.** 2026-12-07, room `01a24f6b`, 4 seats, 35 posts, 41 min wall, exit `completed` (operator_stop). Transcript: `ie-1-attempt2-transcript.md`.

**Standing caveat (affects every section below).** No primary-source citation was verified in this room. All 33 `web_search` tool calls issued by the seats returned `outcome=denied` (the forum platform's `use_web` permission is deny-by-default and `create_session` hardcodes `PARTICIPANT_DEFAULT_PERMISSIONS` excluding it — `services/forum_sessions.py:411`), and `_tool_results` skips denied rows (`runtime/context_loader.py:849`), so **the model never saw the denials** — it re-announced "invoking search now" for 12+ turns (the announcement loop) and then correctly pivoted to tool-independent internal-logic cross-examination. Every genetic figure in this adjudication is the **operator framing's paraphrase**, not a verified citation. The seats flagged this gap themselves, repeatedly, and the D1 protocol's "sharper unresolved questions are acceptable outcomes" clause was the legitimate path the room took. This caveat is environmental, not partisan — it hits defender, challenger, and auditor equally.

---

## 1. Scope and definitions

- **Indo-Anatolian (broad):** the full family — Anatolian + non-Anatolian branches. The motion's scope.
- **Indo-European (narrow):** non-Anatolian branches only. The usage Lazaridis et al. 2025 adopts in key passages (the paper's CLV model is formally a model of post-Anatolian-split unity, with the Anatolian connection as an extension).
- **CLV population:** the genetic cluster the 2025 paper associates with the Caucasus–Lower Volga region, dated ~4400–4000 BCE.
- The motion uses the **broad** sense; the paper's formal model uses the **narrow** sense in key passages. The scope gap is real and was flagged by all four seats; it is terminological, not a change in the underlying evidence.

## 2. Findings supported by the evidence

1. **The observation layer is uncontested.** All seats accepted ~4/5 CLV-related ancestry in Yamnaya and ≥1/10 in Bronze Age central Anatolia, with the CLV cluster dated ~4400–4000 BCE. (Unverified paraphrase — see standing caveat.)
2. **CLV is the strongest current candidate model** for the Steppe component, and the only fully specified model in the room that accounts for the Anatolian signal without a separate unidentifiable source.
3. **The dispute is entirely in the interpretation layer**, not the observation layer. The seats converged on this structural finding (synthesizer layered map, Round 3): the three live disputes are (a) the genetic→linguistic inferential bridge, (b) the timing of the Anatolian–non-Anatolian split, (c) the comparison framework for "best."
4. **The "currently" qualifier does real work** (unassigned-participant analysis, Round 2): "currently the best explanation" is a time-bounded tournament claim, not a proof claim. It lowers the defender's burden (no need to prove the linguistic bridge) and raises the challenger's burden (must show a *specified* alternative outperforms CLV on a named criterion). The challenger's "deeper source" is CLV with an earlier root — same parsimony count, not a genuinely distinct competitor.

## 3. Claims rejected or weakened

- **Defender's parsimony argument — false dichotomy.** It framed the alternative as "two independent sources," but no two-source model was actually proposed. The challenger's deeper-source alternative is one earlier source that differentiated later (parsimony count identical). *Weakened, not rejected* — the parsimony point survives once the comparison set is correctly specified, but as originally stated it targeted a straw man.
- **Challenger's timing claim — uncited.** "Some linguistic chronologies suggest 5000+ BCE" carried no specific reference and no uncertainty range; it was load-bearing for the entire negative case. *Weakened* — the timing gap is real but the challenger could not quantify it, so it remains an open question rather than a disproof.
- **Shared unverified premise.** Both sides treated "≥1/10 CLV-related ancestry in central Anatolia" as established fact without verifying the exact figure, CI, or whether it is a lower bound vs point estimate. This is a *shared* epistemic gap, not a partisan one.

## 4. Remaining disagreements

1. **The inferential bridge (ancestry → language).** Neither side cited a genetic-linguistic correlation study, and the 2025 paper's own language on this step is unverified (tool failure). The bridge is an archaeological-linguistic inference, not a genetic observation; no seat formally stated it as a premise. **UNRESOLVED.**
2. **Timing of the Anatolian split.** Within the CLV window (~4400 BCE, defender) vs predating it (5000+ BCE, challenger). No seat produced a specific Bayesian-phylogenetic or comparative-method dating with stated uncertainty. **UNRESOLVED.**
3. **The "best" superlative and its comparison framework.** No comparison set specified, no criteria weighted, no formal model comparison (ΔAIC, nested f-statistics) verified in the paper. **UNRESOLVED.**
4. **Anatolian signal strength.** ≥1/10 is a lower bound; the exact figure and CI are unknown, and the difference between 0.10 and 0.18 changes the argument's strength. **UNRESOLVED.**

## 5. Strongest surviving alternative

The **Steppe-only + secondary-contact model**: the Anatolian split predates CLV; the ≥1/10 CLV-related ancestry in Bronze Age central Anatolia is a *later admixture event* (secondary contact), not a shared-origin signal. This is the only genuinely distinct alternative with a coherent genetic story in the room. The "deeper source" variant is *not* a separate model — it is CLV with a longer stem and identical parsimony.

## 6. Evidence that would change the verdict

The five verification targets the room itself named (all blocked by the `use_web` denial this round):
1. Exact Anatolian ancestry figure + 95% CI (table/figure ref) — distinguishes "modest proportion" (challenger) from "only signal linking both lineages" (defender).
2. Whether a formal model-comparison test (nested qpAdm / f4-ratio / ΔAIC) exists in the paper's methods or supplementary — determines whether "best" is *demonstrated* or merely *unopposed*.
3. CLV dating provenance — paper's own estimate vs archaeological inference.
4. Whether the paper addresses the Anatolian–non-Anatolian split timing.
5. Exact passages where "Indo-European" is used narrowly vs broadly — resolves whether the motion's broad scope exceeds the paper's formal claim.

Plus the single highest-value addition (defender, Round 3): **a Bayesian phylogenetic dating of the Anatolian–non-Anatolian split with explicit rate assumptions and 95% HPD interval.** If the HPD upper bound falls below 4400 BCE the timing gap closes; if the lower bound is above 4400 BCE the challenger's timing argument is confirmed.

## 7. Confidence and its justification

**Motion verdict: PLAUSIBLE, but the "best" superlative is UNDEMONSTRATED in this room.** Confidence in the CLV model as the strongest current candidate: **~0.65** at the genetic-observation layer (uncontested). Confidence that the motion is true *as stated* (broad scope, superlative, full family including Anatolian): **~0.55** — the superlative has not been earned because the comparison framework is unspecified, the primary source is unverified, and the genetic→linguistic bridge is an unstated premise. The "currently" qualifier favors the affirmative on the available evidence (CLV wins the tournament by default — no specified competitor exists), but "unopposed" ≠ "demonstrated best." The confidence band is wider than it would be with verified sources; if the exact Anatolian figure differs materially from "≥1/10," the interpretation-layer conclusions shift.

## 8. Next research task

1. **Fix the platform defect so the seats can actually search** (blocking for all remaining motions — see below), then re-run IE-1 or a sibling motion with live primary-source verification.
2. Obtain the five verification targets above, each labelled verified-citation (passage/figure ref) or not-yet-verified, with paywall limits stated explicitly.
3. Obtain the Bayesian phylogenetic Anatolian-split dating (target 6).

---

## Platform defect (carried out of the transcript — must fix before motions I-2, 02, …)

Two compounding defects made live verification impossible for forum seats:

1. **`use_web` is deny-by-default and never granted to forum seats.** `core/social.py:213` builds `PARTICIPANT_DEFAULT_PERMISSIONS` from all flags *except* `USE_WEB`, and `services/forum_sessions.py:411` hardcodes `tool_permissions={}` + `PARTICIPANT_DEFAULT_PERMISSIONS` at session create — the agent's own granted permissions are never read. Result: every `web_search` from a forum seat is `denied`.
2. **Denied tool calls are invisible to the model.** `_tool_results` (`runtime/context_loader.py:849`) skips rows with `result is None`, and denied calls persist with a null result. So the model saw no error, no results, and re-announced the search indefinitely — the 12-post loop. A denied call should render as a visible, fixed error (the same `deny()` message the audit path already produces) so the agent can pivot.

**The search infrastructure itself is healthy** — a direct `TavilyProvider` call from inside the worker returned real results in <20s, and `AGORA_SEARCH_PROVIDER=tavily` is correctly configured. The failure is purely the permission gate + the silent-denial rendering.

This is a real Agora product gap (any future permission gate — `use_library` included — would produce the same silent loop), not a benchmark artifact. Recommend an ADR.

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The motion asserts that the Caucasus–Lower Volga model is *currently* the best explanation for the common origin of Anatolian and other Indo‑European branches, treats “Indo‑Anatolian” in its broad sense (including non‑Anatolian lineages), and cites ~4400–4000 BCE CLV ancestry at ~4/5 in Yamnaya and ≥1/10 in Bronze Age central Anatolia. These points are paraphrased from the transcript, not directly sourced.

Dissent:
I challenge the “currently best” label because no Bayesian phylogenetic dating of the Anatolian–non‑Anatolian split was produced; the comparison framework (ΔAIC, nested tests) is unspecified and unverified; the genetic‑linguistic bridge remains an unstated premise with no cited study; and all web searches were denied by platform permissions, so every figure is operator framing’s paraphrase. The 0.10 vs 0.18 ancestry difference is unknown.

Alternative:
The strongest surviving alternative is a “Steppe‑only + secondary contact” model: the Anatolian split predates CLV, and the ≥1/10 CLV‑related ancestry in central Anatolia is a later admixture event rather than shared origin—this coherent story was flagged as distinct.

Overall:
The observation layer (CLV ancestry) is uncontested with ~0.65 confidence at that level, but the superlative “best” lacks verification and defined criteria; I therefore rate the motion as partially supported (~0.55 confidence), noting the platform defect blocked all primary‑source checks.
