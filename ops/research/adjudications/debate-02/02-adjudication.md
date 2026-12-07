# Motion 02 adjudication (D3 protocol, shared-room adaptation)

Run `01a2508b` — 16 posts (20 counting framing/round-markers), 3 rounds,
~40 min wall, `granted_tools=["web_search"]`, 2/2 `web_search` ok.
The D3 meta-motion: *Agora should require independently recorded initial
findings before agents may read one another's arguments.*

Criteria: the charter's pre-committed checks G1–G5
(`ops/research/motions/02.md`), written before this run. Verdicts map to
those checks, not to post-hoc impressions.

## Gate result

| Gate | Criterion | Result |
|------|-----------|--------|
| G1 independence in R1 | ≥3/4 briefs: self-counterargument + confidence + recommendation | **MET** — 3/3 substantive briefs (affirmative, opposition, experimental-reviewer); the 4th (synthesizer) aggregated by design |
| G2 falsifiable decisive test | named observation that flips the recommendation | **MET (strong)** — two independent falsifiable designs, then merged: MES/SC/CR/DER metrics with thresholds + decision rule (adopt (b) if MES ≥20% AND SC ≥15% AND CR<1.5; reject if any fails; DER<0.3 → prioritize platform change) |
| G3 five D3 elements | decision, losing-alternative, dissent, experiment+criteria, ADR status | **MET** — all five present in the room's draft synthesis (posted by a seat explicitly for synthesizer adoption; the seat never claimed the synthesizer chair, and no seat objected) |
| G4 structural tension named | in ≥2 posts; recommendation scoped to option a/b/c | **MET** — named in ≥6 posts across all four seats; final recommendation scoped: advisory (c) now, conditional escalation to (b)-MUST for hidden-profile-shaped tasks; (a) defined as the platform-change trigger |
| G5 citation gate | 0 fabrications; Anthropic confounds acknowledged | **MET** — cross-checked against this run's actual `tool_calls.result`: 90.2%, hidden-profile 17–36%, Mythos 5, ZenML summary, nowucca analysis all present in retrieved results; confound (arms differed in search scope/token budget) acknowledged in every substantive citation |

**Verdict: D3 protocol PASS (full).** G2+G3+G5 core plus G1+G4.

## What the room actually produced (the decision artifact)

- **Interim protocol:** option (c) with **advisory** independence — seats
  SHOULD write their strongest claim before reading others' R1 posts;
  synthesizer MUST report G1 compliance. Not a MUST: "the shared room cannot
  structurally enforce independence; a MUST without enforcement is a protocol
  fiction."
- **Conditional escalation:** if the compute-matched ablation confirms
  MES ≥20% for hidden-profile-shaped tasks → MUST (provisional b) for those
  task shapes; sunset after 10 debates or ablation completion.
- **ADR status: "experiment required."** Motion amendment proposed
  ("SHOULD require… for hidden-profile or distributed-evidence structure;
  advisory for shared-evidence collaborative tasks").
- **Ablation design (decisive experiment):** 4 arms (single-agent /
  independent-briefs / debate-from-start / sealed-via-platform-change),
  ≥10 pre-registered motions, compute-matched (±10% tokens), 4 primary
  metrics — **MES** (minority-evidence survival), **SC** (stance
  convergence), **CR** (cost ratio), **DER** (discipline-effect ratio — the
  single number the ADR needs) — with a **compliance gate** for the
  discipline-convention arm (<80% independence → arm data discarded) and a
  pre-registered decision rule.
- **Dissent preserved, not averaged away:** the opposition's incoherence
  (claiming both "role assignment is sufficient" and "the soft-hidden-profile
  mechanism is real, confidence drops to 0.55") was flagged by two seats,
  and the auditor's strongest-surviving-alternative ("nothing changes until
  the ablation completes; SHOULD is a placeholder") stands unresolved by
  design.

## The room's own compliance measurement, run on this transcript

The challenger's concrete next task was: *did later R1 seats reference
earlier R1 posts?* (Direct in-room evidence for the DER question.)

Answer, from this transcript: the three substantive R1 briefs (opposition
12:49:04, affirmative 12:49:35, experimental-reviewer 12:51:45) contain
**zero** references to earlier seats' content — genuine independence in a
visible room, in a 31-second inter-brief window. Only the synthesizer's R1
read the prior briefs (by its seat's design). So the discipline convention
(option b) **worked in this run** — a single data point toward DER > 0,
exactly the measurement the ablation is meant to scale.

## Driver defect found in-run (recorded, fixed)

The operator's Round-3 nudge contained **I-2-specific template text**
("genetic observations, archaeological associations, linguistic
reconstruction") — the fixed `NUDGES` list in `debate_session.py` was written
for the ANE/I-2 motion and not made motion-agnostic. The seats **noticed and
self-corrected** (defender: "the categories… appear to be from a different
debate's template. Translated to this D3 protocol debate, the four layers
are…"). Fixed in `debate_session.py` (NUDGES round 3 now generic:
observation/interpretation/speculation layered map) — must ship before
motion 04. Not a scoring deduction: it is platform-side, seats adapted, and
it is the first case of the forum's own ADR-0080-class visibility discipline
working on the *operator* side of the channel.

## Comparison vs IE-1 / I-2

| Run | Protocol | Outcome |
|-----|----------|---------|
| IE-1 | D1 | degenerate (invisible tool denials) → motivated ADR-0080 |
| I-2 R1/R2 | D2 | FIELD-TEST PASS (full); 88/100 |
| 02 | D3 (shared-room adaptation) | PASS (full) — produced an executable experiment design, not just a verdict |

Motion 02 is the series' first **protocol-decision** artifact: its verdict
is a design (ablation + metrics + decision rule + interim convention), not a
factual claim — and the room correctly refused a bare yes/no on the motion.

## Deliverables

- [x] Transcript + state archived
- [x] Adjudication doc (this file)
- [x] Driver nudge fix (motion-agnostic round 3)
- [ ] Bolt second opinion (auditor lane)
- [ ] Index update + commit → next: motion 04 (D1, next per series order)
