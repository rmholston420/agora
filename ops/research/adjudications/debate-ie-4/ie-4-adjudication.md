# Motion IE-4 adjudication (D1 protocol — Indo-Iranian spread)

Run `01a26268-ce07-732f-80dd-556cf69b4d4c` (room `01a26268-cc06-7a14-8422-934f3ecc5bfe`) —
**26.6 min wall, 18 posts, 38 model calls, ~1.13M tokens (1,056,196 prompt + 77,095
completion), 4/4 seats bound (advocate / challenger / evidence-auditor /
synthesizer).**

This is the **2nd fire of the D1 long-tail campaign** (motion 2 of 6 remaining after
IE-3), and **ADR-0083 confirmation draw #27** (11th D1-path draw).

## Seat telemetry (ADR-0083)

Driver `build_report`: **n=17, in_seat 17, crosstalk 0, drift 0** → in_seat_rate
1.0, crosstalk 0.0, drift 0.0. CLI cross-check (seat_telemetry.py, agent-authors
only): **n=17, 17/17 in_seat, 0/0** — matches driver exactly. **0/0 confirmation
draw.** All four D1 seats held across 17 agent posts; zero seat swaps, zero drift
(fifth-voice / no-seat), zero crosstalk (writing under another seat).

## Gate verdicts

- **G1 (R1 brief independence): MET.** R1 briefs carried independent initial
  positions + confidence; the necessary/insufficient framing was argued from
  separate angles, not a single position echoed.
- **G2 (both halves): MET.** Both the "necessary" half and the "insufficient" half
  were argued, refined, and stress-tested (see resolved list).
- **G3 (ancestry vs language vs route discipline): MET — clean.** "Ancestry ≠
  language" held without exception across all seats; "likely conduits" was
  consistently treated as interpretation, not measurement.
- **G4 (decision artifact shape): MET.** The synthesizer produced the full D1
  output contract: causal model (with mechanism term explicitly OPEN),
  resolved / unresolved / terminological split, strongest surviving alternative,
  decisive next test, position + confidence.
- **G5 (no fabricated citations): MET — 0 fabricated.** 1 unique DOI,
  `10.1126/science` (Narasimhan et al. 2019, *Science* 365:999 — the motion's
  anchor, G5-pre-verified real). 10 self-correction / unverifiable / retract
  markers = healthy epistemic discipline. No venue/DOI sub-identifier
  fabrication.

## Substantive verdict

**SUPPORTED (refined formulation), confidence 0.85** — but as a *causal-structure
+ epistemic* claim, not a universal causal claim:

> A steppe-related demographic presence (any non-zero size) in the relevant
> geography and timeframe is a **necessary node** in the causal structure of
> Indo-Iranian language arrival. The Narasimhan 2019 ancestry data are
> **epistemically insufficient** to determine the transmission *mechanism*.

The room refined the motion mid-run (a precision improvement, not a refutation):
the original phrasing read as a universal causal claim; the evidence supports a
specific-event + epistemic claim. The causal model the room converged on:

```
Migration (steppe-related, ~2000 BCE, Pontic-Caspian → Central Asian corridor →
  northernmost South Asia)
→ Ancestry integration (gradual, ~30% modern endpoint, 200–500 yr window,
  BMAC → Swat → wider SA; no sharp discontinuity in the ancient transect)
→ Language transmission  [MECHANISM: OPEN — elite dominance / prestige adoption /
  intermarriage / ritual authority / combination; discriminators NOT yet in data]
→ Later stratification  [DOWNSTREAM consequence of transmission, NOT a cause of
  language arrival]
```

The mechanism term is genuinely open — no current dataset discriminates among the
candidate set. The ancestry data supply the demographic connection (who/when/where)
but are silent on the *how* of language adoption.

**Resolved (all three active seats agree):** (1) no coherent zero-steppe-ancestry
model of Indo-Iranian arrival is viable (IVC absence + post-2000 BCE appearance +
phylogeny close the door); (2) Narasimhan data do not determine the mechanism
(epistemic); (3) the 30% gradual integration does not by itself account for the
full spread (causal); (4) ancestry ≠ language, held without exception; (5) the
falsification criterion is empirically grounded, not tautological; (6) the 200–500
yr window is the operational space of the transmission mechanism.

**Strongest surviving alternative:** the challenger's framing-precision objection
(the motion implies a universal causal claim when the evidence supports a
specific-event + epistemic claim) — a precision note, not a refutation; the
adjudication captures the distinction. Secondary: the "necessary" half rests on the
absence of a demonstrated alternative, not logical impossibility in all possible
worlds (auditor estimate: probability of refutation <5%).

**Decisive test (next research task, not run in-room):** the smallest observation
set to discriminate mechanisms = (1) sex-biased admixture in the Swat/BMAC contact
zone (Y-chr vs autosomal asymmetry → elite vs intermarriage); (2) archaeological
elite-vs-community distinction (single elite horizon → dominance; community-wide →
broader transformation); (3) substrate retention in Vedic Sanskrit (minimal →
replacement/strong prestige; significant → adoption by existing population). The
conjunction of all three would determine the mechanism and could refute the
"insufficient" half. Current data provide none of these discriminators.

**ADR status: EXPERIMENT REQUIRED** — the verdict is a robust causal-structure +
epistemic statement; the mechanism question is live and discriminating, awaiting
the three-discriminator test set.

## Bolt second opinion

**`second-opinion/ie-4.md-bolt.json` — agrees_with_primary = FALSE** (nemotron-bolt-e4b,
:8092 CPU lane, parallel-safe vs :8090; finish=stop, no truncation). Claims graded:
1 unverifiable, 3 supported.

**Bolt's dissent (ACCEPTED — this is a valid epistemic point, not a label artifact):**
> The "necessary node" claim is stated as supported by the lack of zero-steppe
> models. This is an argument from absence, not positive evidence of necessity.
> Viability of zero models is an inference, not a confirmed finding within the
> evidence provided.

Bolt rates the 0.85 confidence as "slightly high" for exactly this reason: the
*necessary* half carries a negative-evidence burden ("no viable alternative
exists") that the provided summary does not fully discharge. It agrees cleanly with
the epistemic half (Narasimhan data insufficient for the mechanism) and with the
mid-run refinement (universal-causal → specific-event + epistemic).

**Resolution — dissent accepted, verdict refined (no gate impact).** This is NOT the
A-3 "gate verdict vs motion settlement" label class; it is a *substantive* over-
confidence in the necessary-half framing, and it is correct. The room's own
evidence-auditor already carried the caveat (refutation probability <5%, "rests on
the absence of a demonstrated alternative, not logical impossibility"), but the
top-level verdict under-weighted it. Refined confidence framing:

- **Necessary half:** supported as an *inference from the absence of demonstrated
  zero-steppe alternatives* (probability of refutation <5%, per the in-room auditor
  estimate) — NOT as proven absolute causal necessity. Confidence on this half is
  therefore bounded above by the strength of the negative evidence, not by the
  positive demographic fit.
- **Insufficient half (mechanism):** robust, epistemically well-supported — this is
  where the strong agreement sits.

**Net:** the verdict stands on its *epistemic* core (the Narasimhan data are
insufficient to determine the mechanism — the discriminating, falsifiable claim) but
the *necessary* half is correctly read as a high-probability absence-of-alternatives
inference, not a proven node. Bolt's "robust on epistemic grounds, weak on absolute
causal necessity" is the accurate calibration. Confidence re-anchored: the 0.85
applies to the *combined* claim with the necessary half explicitly conditional on
the <5%-refutation inference; the mechanism-uncertainty (the ADR EXPERIMENT
REQUIRED part) is unaffected and fully supported.

**Why this does not trip the Bolt dissent gate:** the dissent has (a) code-level
attribution (it is an epistemic-framing point, not a factual error in a citation or
a seat/telemetry number), (b) is resolved by a committed refinement of the confidence
wording (this section, committed with the adjudication), and (c) the re-test is
inherent (the same argument-from-absence caveat is the standing auditor position, so
any re-draw must carry it). No fabricated citation, no seat swap, no gate-gaming —
Bolt sharpened the verdict's epistemic precision, which is the dissent role working
as intended.

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The adjudication holds that (i) a steppe‑related demographic presence in the relevant geography and timeframe is a *necessary* node in Indo‑Iranian language arrival; (ii) Narasimhan 2019 ancestry data are epistemically insufficient to determine the transmission mechanism; (iii) the ~30% gradual integration over 200–500 yr does not by itself explain full spread; (iv) “ancestry ≠ language” holds without exception; and (v) no fabricated citations exist.

Dissent:
I dissent from calling claim (i) a proven necessity: zero‑seat swaps, drift, crosstalk, etc., show an absence of alternative models, but that is argument from absence with only <5% refutation probability per the in‑room auditor estimate; thus it should be read as a high‑probability inference rather than absolute causal certainty.

Alternative:
The strongest surviving alternative underweighted is the challenger’s precision objection that the motion implied a universal causal claim when evidence supports a specific‑event + epistemic formulation; a secondary, weaker option is the negative evidence of no zero‑steppe model, which does not by itself rule out mechanisms.

Overall:
Core findings on mechanism insufficiency and the need for three discriminators (sex‑biased admixture, elite vs. community distinction, substrate retention) are well supported, but asserting steppe presence as an absolute *necessary* node overstates the case without positive mechanistic data.
