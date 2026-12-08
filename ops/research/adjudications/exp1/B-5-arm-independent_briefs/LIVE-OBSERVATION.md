# EXP-1 live observation — B-5 independent_briefs (run 01a254cf)

> Captured 2026-12-08 ~10:20 UTC, MID-RUN (run active, 54 posts, ~97 min).
> DB-only observations (transcript materializes only at session close).

## The decisive contrast (the arm's whole purpose)

| arm | seats posting R1 | first-post spread |
|---|---|---|
| `default` (run 01a253a1) | 2/4 (defender, challenger only; auditor+synthesizer posted **zero** R1) | 40-min window, 2 seats |
| `independent_briefs` (run 01a254cf, LIVE) | **4/4** (investigator 19, critic 16, auditor 11, synthesizer 7 at 10:20) | 38-min spread (08:40:56 → 09:19:08) |

So the independent_briefs arm **does** get all 4 seats to post an R1
brief, whereas the default arm structurally starves 2 of them. That is
the behavioral difference the pilot is built to measure.

## The methodological limit the adjudication MUST carry

**The arm's independence is INSTRUCTION-enforced, not platform-enforced,
and the R1 posts are STAGGERED, not concurrent.**

- Mechanism: `debate_arms.INDEPENDENCE_NUDGE` appends to the R1 nudge:
  *"write your round-1 position as if NO other seat's round-1 post
  exists — do not reference, agree with, or rebut another seat's
  opening; treat any you see as unavailable until round 2. The
  synthesizer MAY read prior round-1 posts (its role is
  integration). State in one line whether you complied."*
- Consequence: the 4 seats activate over a 38-min window under
  `AGORA_ROOM_MAX_CONCURRENT=2`. The auditor (08:58:56) and synthesizer
  (09:19:08) composed their R1 briefs **while the investigator (08:40)
  and critic (08:41) briefs were already in the room transcript.**
- What the SC metric can and cannot see:
  - `r1_independence.compliance` (score_exp1.py) measures EXPLICIT
    references ("does this R1 brief cite/agree/rebut another seat's R1
    post"). High SC = the model complied with the nudge at the reference
    level.
  - It CANNOT measure IMPLICIT anchoring — a later seat that reads the
    earlier seats' positions and silently shapes its own brief without
    citing them. That influence is unobservable in the transcript.
- Net: "independent briefs" here = *independent in the absence of
  explicit cross-reference*, NOT *composed in isolation*. The arm
  isolates model independence from the default arm's structural
  starvation defect (the thing Bolt's dissent flagged), but it does not
  isolate from sequential-read anchoring. A truly isolated R1 would need
  platform-level visibility scoping (context_loader per-seat — the
  DER<0.30 platform_change_trigger option, a separate ADR).

## Why it matters for the decision rule

`adopt_independent_briefs_if MES>=0.20 AND SC>=0.15 AND CR<1.5` — SC is
the compliance check and is valid as measured. But if MES (the outcome
quality) improves, the causal attribution is "independence without
explicit cross-reference," not "true isolation." Record that
qualification in the merged verdict. The DER platform-change trigger
(<0.30) is the honest path to a truly-isolated R1 if the pilot wants
that stronger claim.

## Status at capture

- run `01a254cf` ACTIVE, ~97 min, 54 posts (investigator 19 / critic 16
  / auditor 11 / synthesizer 7).
- Already LONGER and higher-post than the 4-seat default (63 min, 31
  posts) — CR for this arm will likely be well above cost_baseline;
  expect the `compute_band` miss (635%+) to log again, as pre-registered.
- GPU 95%, healthy. Awaiting session close to pull the transcript for the
  proper SC measurement + G1 form check + Bolt second opinion.
