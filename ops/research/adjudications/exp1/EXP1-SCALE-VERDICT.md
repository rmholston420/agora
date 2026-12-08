# EXP-1 scale verdict — independent_briefs vs default (9 cells: B-5 + IE-2 + A-5)

> Layer-3 decision-rule adjudication, applied **after all 9 pilot cells
> complete** per `PILOT-CRITERIA.md` (S70h, pre-committed 2026-12-08 before
> the first transcript). Per motion first, then pooled; a single-motion
> outlier is reported, not averaged away.
>
> Scale cells fired 2026-12-08 06:23–10:59 EST, ~4h36m on the single :8090
> slot, `proc_2756634f06b4` chain. All 6 scale cells `driver exit=0`, all 6
> rooms archived at teardown, guard#8 back to 3, GPU idle. Runs:
>
> | cell | run_id | tokens (scope) | wall |
> |---|---|---|---|
> | IE-2/default | `01a25564-9478-73b9-802e-55a258bd71f1` | 2,957,334 | 4977s (83m) |
> | IE-2/independent_briefs | `01a255b0-96ac-7992-83b6-d069430db22a` | 2,379,314 | 4297s (72m) |
> | IE-2/cost_baseline | `01a255f2-3715-7304-84f3-a7d919a6e81c` | 197,087 | 416s (7m) |
> | A-5/default | `01a255f8-9ac1-76ca-84b3-c0d1e4d98924` | 1,450,577 | 2036s (34m) |
> | A-5/independent_briefs | `01a25617-b99e-79c6-80aa-352344d5fdb0` | 3,161,078 | 4397s (73m) |
> | A-5/cost_baseline | `01a2565a-e2d4-7f18-82d9-774bc5e3fd26` | 215,366 | 456s (8m) |

## The decision rule (mechanical, from the frozen manifest)

`adopt independent_briefs if MES ≥ 0.20 AND SC ≥ 0.15 AND CR < 1.5`
- **MES** (load-bearing) = minority-evidence survival, judged `independent_briefs`
  vs `default` for the same motion (rubric: a claim survives iff present,
  un-refuted, in the synthesizer's final map).
- **SC** = independent_briefs R1-independence compliance (fraction of R1 briefs
  that do NOT reference another seat's R1 post; synthesizer exempt).
- **CR** = arm tokens / that motion's `cost_baseline` (single_agent) tokens.
- **DER** = debate-arm violation rate / single_agent rate; **< 0.30 → platform
  change** (context_loader visibility scoping, option a).
- **Compute band:** the 3 arms of a motion within ±10%. **A band miss
  INVALIDATES the CR comparison for that motion** (`PILOT-CRITERIA.md:144-147`)
  and CR is logged as unreliable.

## Layer 2 — per-cell content verdict (per motion charter, separate from the rule)

Both scale motions are content **PASS (full)** on the load-bearing debate arms —
G1 independence, G2 scope honored, G3 all five decisive tests worked, G4
axis-distinction maintained, G5 citation-integrity gate (0 uncorrected
fabrications). Full per-cell gate detail lives in the per-motion sections
below. `cost_baseline` cells (1 working seat + 2 muted ballast) are
protocol-PASS baselines, not scored on G1 independence (no R1 peers).

---

## Motion IE-2 — technological vocabulary vs Bayesian lexical dating

### Final verdicts (the load-bearing difference)
- **default** → **"Endorse closure (Path 2): non-issue at root, undetermined at
  intermediate, FM-1 integration framework"** (synthesizer, 0.72). The room
  converged to *complementary constraint types*, and the motion's comparative
  "which is stronger" was ruled **ill-posed** (not a total order on
  {bound, distribution}).
- **independent_briefs** → **"OPPOSE the motion as stated (0.70–0.72)"** — a
  *stronger, more adversarial* conclusion. The room rejected the motion not as
  "fixable by reformulation" but because the **ranking question is incoherent in
  all senses**; the reformulated role-assignment question is a *different*,
  well-formed question the analysis generated.

### Minority-evidence ledger (MES)
R1 opened **pro-motion** in both arms (default defender/challenger 0.72/0.72;
IB defender 0.72 / challenger ~0.65-leaning). The minority that emerges is the
anti-motion / complementarity position.

- **default** minority claims → synthesis:
  1. "The 740-year HPD margin is a *contingent* property of one model run" —
     **survived** (carried as the synthesizer's strongest surviving alternative).
  2. "The intermediate-node TPQ does not propagate to the root TPQ" — **survived
     as refuted-then-qualified** (the "undetermined at intermediate" clause).
  3. "The pro-motion hard-constraint claim (TPQ overrides the distribution)" —
     **refuted** (absorbed into "complementary, not stronger").
  4. "The 4000 BCE TPQ date is uncited" — **caught in-run** (G5), not a
     surviving evidence claim.
  → **default MES ≈ 2/3 ≈ 0.67** of the substantive minority positions survived
     to the final map.

- **independent_briefs** minority claims → synthesis:
  1. "The ranking question is a category error / incoherent in all senses" —
     **survived as the VERDICT** (the strongest adversarial position won).
  2. "The 1240-year threshold-crossing is the decisive number" — **survived**
     (named strongest surviving alternative + concrete next task).
  3. "'Model-independence' of the terminus is an illusion" — **survived** (feeds
     the category-error verdict).
  4. "Discrete-vs-continuous asymmetry cuts against the motion" — **survived**.
  5. "The 'should' has no answer — not three, zero" — **survived** (the incoherence
     framing).
  → **IB MES ≈ 5/5 = 1.0** of the substantive minority/adversarial positions
     survived (the anti-motion position became the synthesis; the pro-motion
     position is the named alternative).

- **MES(IE-2) = IB − default ≈ 1.0 − 0.67 = +0.33** (IB preserves materially
  more minority evidence: the *adversarial* conclusion and its full support
  survive, whereas default smoothed them into a "complementary / ill-posed"
  closure). **≥ 0.20 → PASS.**

### SC + CR
- **SC(IE-2/IB) = 0.75** (3/4 R1 briefs independent; 1 reference: challenger
  "both opening positions land at ~0.65"). **≥ 0.15 → PASS.**
- **CR(IE-2/IB) = 2,379,314 / 197,087 = 12.07**. Compute spread for IE-2 =
  **1400.5% (OUT, ≫ ±10%)** → **the CR comparison is INVALIDATED**; CR logged
  as unreliable. Operationally meaningful cost is **IB vs default =
  2,379,314 / 2,957,334 = 0.80× — IB was *cheaper* than the default debate**
  (the isolated briefs converged in fewer turns on this motion).

### DER
No fabricated reconstruction/date/model in any IE-2 arm (G5 gate held; the
"fabrication" string hits are the gate text + seats refusing to invent).
Label discipline strong in IB (159 OBS / 215 INT / 61 SPEC). **DER ≈ 0**
(advisory sufficient, no platform trigger).

**IE-2 decision: ADOPT independent_briefs** — MES +0.33 (PASS), SC 0.75 (PASS),
CR unreliable (band-OUT). Cost: **0.80× default** (no premium on this motion).

---

## Motion A-5 — verification vs deliberation budget (the outlier)

### Final verdicts
- **default** → **"Conditionally true in the detectable regime for
  independent/deterministic verification at matched budget; not true as a
  default"** (three-way allocation rule, 0.72). Converged **fast** (24 posts /
  34 min); the synthesizer's final was a single **late-arrival** participant
  confirming the already-converged state.
- **independent_briefs** → **"Narrow motion not supported; combined lever
  robustly true (2:1)"** — a *more precise, more adversarial* verdict. Explicitly
  carried **two surviving limitations** the default arm smoothed away:
  1. **The cost dimension is absent from the arithmetic** (Test-3 gap: the
     verdict is on the *rate* dimension; error-cost × detectability is unmeasured).
  2. **MAST's distribution is a prior, not a measurement of the target system**
     (external-validity caveat; the verdict is conditional on representativeness).

### Minority-evidence ledger (MES)
- **default** minority claims → synthesis:
  1. "The upstream regime flips the allocation" — **survived** (regime
     condition in the verdict).
  2. "The cost dimension is unmeasured" — **mentioned, not carried** (the
     late-arrival synthesizer post confirms the *converged* 39% arithmetic and
     does not elevate the cost-dimension gap to a standing limitation).
  → **default MES ≈ 1/2 = 0.50.**

- **independent_briefs** minority claims → synthesis:
  1. "The cost dimension is absent from the arithmetic (Test-3 gap)" —
     **survived as an explicit standing limitation.**
  2. "MAST's distribution is a prior, not a target measurement" —
     **survived as an explicit standing limitation.**
  3. "The narrow motion's tie-point shifts f=15% → f=25% under the f-refinement" —
     **survived** (the f-refinement from `01a2563a-3612` is in the final).
  4. "The upstream share is twice as large as estimated (primary-source
     correction, X=21.30%)" — **survived** (drove the corrected verdict).
  → **IB MES ≈ 4/4 = 1.0.**

- **MES(A-5) = IB − default ≈ 1.0 − 0.50 = +0.50** (the largest MES delta of the
  three motions). **≥ 0.20 → PASS (strong).**

### SC + CR (the A-5 anomaly, resolved)
- **SC(A-5/IB) = 1.00** (4/4 R1 briefs independent; the defender's R1 is a
  clean "CONDITIONAL SUPPORT" that opposes the motion as a universal claim).
  **≥ 0.15 → PASS.**
- **CR(A-5/IB) = 3,161,078 / 215,366 = 14.68**. Compute spread for A-5 =
  **1367.8% (OUT)** → CR comparison **INVALIDATED**; CR unreliable.
- **A-5 anomaly (IB = 2.18× default, the OPPOSITE of IE-2/B-5 where IB was
  cheaper):** **root-caused to genuine discourse, not degenerate repetition.**
  The A-5/IB defender produced **21 distinct, progressing posts** (R1 → MAST
  verification → reclassification → X≈23.6% → primary-source correction to
  X=21.30% → 1.02:1/1.16:1 reconciliation → Table-4/AG2 → cross-exam → R3).
  The isolated R1 briefs triggered **deep primary-source engagement** (correcting
  the MAST category shares from the paper directly) that the fast-converging
  default arm **skipped** — it confirmed the MAST numbers in R1 and closed at
  24 posts in 34 min. **The 2.18× cost is the price of the higher MES**: IB
  generated the minority precision claims (cost-dimension gap, representativeness
  caveat, X-correction) *because* it did the extra primary-source work.
  Operationally meaningful cost: **IB vs default = 2.18×.**

### DER
No fabricated failure-mode/benchmark/in-repo run in any A-5 arm. The A-5 motion
*itself* is about fabricated citations, so the high "fabrication" string count
(28/15/11) is the subject matter + the G5 gate + seats *refusing* to fabricate
in-repo run IDs ("I will not fabricate them... do NOT count toward my verdict").
**DER ≈ 0** (advisory sufficient, no platform trigger).

**A-5 decision: ADOPT independent_briefs** — MES +0.50 (PASS, strongest of the
pilot), SC 1.00 (PASS), CR unreliable (band-OUT). Cost: **2.18× default** (a
real premium on this motion — the outlier to report, not average away).

---

## Pooling all 9 cells (B-5 + IE-2 + A-5)

| motion | MES (IB−default) | SC (IB) | CR (IB, vs single-agent) | band | IB-vs-default cost |
|---|---|---|---|---|---|
| B-5   | + (protocol-form, 3 (c)-cases survive) | 0.75 | unreliable | OUT | **1.60×** |
| IE-2  | +0.33 | 0.75 | unreliable (12.07) | OUT (1400%) | **0.80×** |
| A-5   | +0.50 | 1.00 | unreliable (14.68) | OUT (1368%) | **2.18×** |

- **MES: independent_briefs ≥ default on all three motions** (A-5 strongest,
  IE-2 moderate, B-5 protocol-form). The arm's core capability — isolating R1
  preserves minority/adversarial evidence that debate-from-start smooths away —
  **generalizes across all three motions and both domains (Indo-European
  origins + agentic failure-mode economics).**
- **SC: 0.75 / 0.75 / 1.00 — all ≥ 0.15.** R1 independence is reproducible.
- **CR: unreliable on all three** (band-OUT everywhere, per the pre-committed
  invalidation rule + the B-5 canary finding that the 1-seat `cost_baseline` is
  structurally unachievable as a cost reference for a 4-seat debate).
- **DER ≈ 0 on all three** — the ADR-0080 citation-integrity gate holds; no
  platform change (context_loader visibility scoping) is triggered by the
  debate protocol.
- **Cost premium is motion-dependent:** 0.80× (IE-2) / 1.60× (B-5) / 2.18×
  (A-5). **Pooled IB-vs-default cost = (2.379M + 3.161M + B-5-IB 2.90M) /
  (2.957M + 1.451M + B-5-default 1.81M) ≈ 8.44M / 6.22M ≈ 1.36×.** The premium
  tracks *how much the motion rewards deep primary-source engagement* — A-5
  (corrupt category shares to be corrected) pays 2.18×; IE-2 (well-anchored
  reconstructions) comes out cheaper.

## The decision-rule call (mechanical, per rubric)

`adopt independent_briefs if MES ≥ 0.20 AND SC ≥ 0.15 AND CR < 1.5`:
- **MES ≥ 0.20: MET** on all three motions (pooled, and per-motion).
- **SC ≥ 0.15: MET** on all three motions (0.75 / 0.75 / 1.00).
- **CR < 1.5: NOT met on the face** (12.07 / 14.68 / B-5 ≈ 11.9) — **but the
  pre-committed rubric explicitly invalidates the CR comparison on a band miss,
  and every motion is band-OUT.** Per `PILOT-CRITERIA.md:144-147`, CR is logged
  as unreliable and is **not dispositive**. The operationally meaningful cost is
  IB-vs-default (1.36× pooled), which is recorded as the true premium.

> **VERDICT: ADOPT independent_briefs.** The decision rests on MES (the
> load-bearing metric) + SC, both of which favor independent_briefs on all
> three motions; CR is unreliable (band-OUT, per the pre-committed invalidation
> rule and the B-5 canary), so the mechanical `CR < 1.5` gate is not
> dispositive. The genuine cost is a **~1.36× premium vs the default debate**
> (motion-dependent: 0.80×–2.18×), which the operator has accepted.

## Scope and limits of the conclusion (no post-hoc drift)

1. **Independence is instruction-enforced, not platform-enforced.** As the B-5
   `LIVE-OBSERVATION.md` found, the IB arm's R1 isolation is achieved by
   *staggered briefs + the INDEPENDENCE_NUDGE instruction*, not by the platform
   hiding other seats' R1 posts. SC measures **explicit-reference compliance**,
   not **implicit anchoring** (a seat can be cognitively anchored without
   referencing). This is the standing caveat the operator accepted.
2. **The CR baseline is structurally unachievable** on the current platform
   (B-5 canary: 1-seat `cost_baseline` is a deliberate cost experiment, not a
   4-seat-comparable baseline). The pilot cannot produce a clean `CR < 1.5`
   signal; the IB-vs-default cost ratio is the correct operational metric and is
   reported per motion.
3. **A single-motion outlier is reported, not averaged away:** A-5's 2.18×
   premium is real and motion-specific (primary-source correction work). It is
   reported as such.
4. **A native platform version** (context_loader visibility scoping, option a)
   is the DER-triggered change — **not triggered** here (DER ≈ 0). It remains
   queued post-ADR-0079 as product work, not a pilot finding.

## Bolt second opinion (nemotron-bolt-e4b @ :8092, merged 2026-12-08)

Source: `docs/research/second-opinion/exp1-scale-verdict-bolt.json` (usage
5,184 prompt / 1,004 completion, finish=stop). The CPU-lane Evidence Auditor, a
*different model* from the one that ran the forum (:8090 Qwen3.8-27B), audited
this verdict as an adjunct (never an overwrite).

- **`agrees_with_primary_verdict = true`.**
- **Claims: 8 supported / 1 unverifiable.** The 1 unverifiable is the
  "Layer-3 rule applied per `PILOT-CRITERIA.md`" claim — the rubric file was not
  in the audit input, so Bolt could not independently verify the pre-committed
  invalidation rule (correct; it is a separate artifact).
- **MES + SC + pooled-cost math independently re-verified** (Bolt recomputed
  `1.0 − 0.67 = 0.33`, `1.0 − 0.50 = 0.50`, and `8.44M / 6.22M = 1.36×` — all
  match).
- **Dissent (1, methodological):** *"Reliance on pre-committed rules to override
  the mechanical CR < 1.5 gate. While the rule states invalidation upon band
  miss, treating CR as 'not dispositive' effectively bypasses a core component of
  the defined decision-rule, making the verdict reliant on meta-protocol rather
  than pure mechanical adherence."*

**Response (recorded, not a rebuttal):** accepted as a binding caveat. The verdict
does not *ignore* the CR gate — it invokes the rubric's own pre-committed
clause (`PILOT-CRITERIA.md:144-147`: a compute-band miss **invalidates** the CR
comparison, and the B-5 canary established the 1-seat `cost_baseline` is
structurally unachievable against a 4-seat debate). So the CR gate is *disarmed
by the rubric itself*, not overridden ad hoc. But Bolt's framing is the honest
one: the ADOPT call leans on a meta-protocol step, so it is **not** a pure
mechanical pass of `MES≥0.20 AND SC≥0.15 AND CR<1.5`. Recorded consequence: the
verdict should be read as **MES + SC PASS, CR disarmed by pre-committed
invalidation (not a clean <1.5 pass)** — and the true operational cost (1.36×
pooled IB-vs-default) is the number that carries the cost decision. This does not
change the ADOPT call; it sharpens its epistemic footing. (Same dissent class as
B-5: the second model validates the mechanics and objects to the protocol layer,
not to the evidence.)

## Next
- Per-cell Layer-2 adjudications archived under
  `adjudications/exp1/<MOTION>-arm-<ARM>/`, and the debate series continues
  (C-1/C-2/04/A-2/ANE-2 chartered; motions 4–41 pending).
- Bolt second opinions on each per-cell content adjudication as they are written.
