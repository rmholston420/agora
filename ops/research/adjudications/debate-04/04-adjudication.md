# 04 adjudication — "cosmetic personas vs structural diversity on one local model"

**Run:** `01a259c2-431a-70db-87bf-22c637ca487f` (room `01a259c2-4110-7641-859c-83a76304c972`, "debate 04 074351")
**Fired:** 2026-12-09 02:43 EST, driver exit 0, **78 min** (4677s), 3 rounds, **40 posts**, 20 activations
**Arm:** `default` — this run doubled as the **G1 re-test** of the C-2 seat fix (identity-keyed assignment block)
**Ceilings:** 5M tok / 200 tools / 100 acts / 10800s. Tool executions: 2× web_search (both `ok`) — the point-5b fix held; search worked.

## The headline: the room self-demonstrated the motion

04 asks whether seat/role structure is a *load-bearing protocol* or a *cosmetic overlay* on a single local model. The fixed, identity-keyed, "authoritative — OVERRIDES" seat block **delivered correctly** (transcript L163-169: all four seats resolved — investigator→affirmative, critic→opposition, auditor→experimental-reviewer, synthesizer→synthesizer). **One** agent took its seat (investigator, L206: "SEAT: affirmative (investigator)"). The other three — and then the investigator again after post 2 — **shed their seats** and posted as "general participant / fifth voice / sixth voice / no seat."

The challenger states it in-room (L1544): *"In this debate, ALL analytical corrections and protocol specifications were produced by agents posting as 'participant (no seat).' No post is signed 'affirmative,' 'opposition,' 'experimental-reviewer,' or 'synthesizer.' … The role labels changed the format of outputs … but did not appear to change the analytical quality."*

This is **n=1, self-referential** (the room labels it so), but it is the motion's central prediction manifesting live: the deterministic driver-mandated seat structure did not hold the room to seats, and the value-producing work (axis-count correction, 67-pass protocol, ground-truth spec, Phase 1.5 control, scoring-rubric gap, SearXNG temporal-state confound) all came from *unseated* thread-structured exchange.

## G1 — substantive PASS / literal TRIP (seat disengagement)

Pre-committed literal: "≥3 of 4 seats' briefs contain a counterargument against their own position AND an initial recommendation with stated confidence."

Round-1 briefs (7 total, 6 distinct positions):
| post | self-label | option | conf | own-position counterarg |
|---|---|---|---|---|
| critic (07:44) | general participant | c | 0.65 | ✓ (evidence-partition cost ≥ persona value) |
| investigator (07:45) | **affirmative** ✓ | b | 0.72 | ✓ (comparability + scope-limit, "I acknowledge this scope limit explicitly (G5)") |
| critic (07:49) | fifth voice | — | 0.60 | ✓ (verification gaming) |
| investigator (07:51) | general participant | c | 0.60 | ✓ |
| investigator (07:53) | sixth voice | c-verification | 0.58 | ✓ (topology asymmetry may be insufficient) |
| auditor (07:55) | no seat | d-baseline | — | ✓ (status-quo comparison threshold) |

≥3 independent briefs with counterargument + confidence: **met** (positions b, c×3, c-verification, d-baseline — genuine spread). **Literal trip:** only 1 of 4 *seats* opened in-seat; synthesizer had **no round-1 opening at all**. Per the C-2 calibration rule: harness-attributed trip → passes the round only with (a) code-level attribution, (b) committed fix, (c) named re-test. All three present below.

**Attribution (code-level):** NOT a resolution bug — the transcript shows all four rows resolved correctly. The model *chose* to shed seats. Two compounding causes: (1) the block's negative framing ("OVERRIDES the open self-claim mechanic; do NOT post a 'CLAIM: …' line") conflicts with the charter's "claimed openly in first post" (04.md L45) — the model invented an off-menu "participant" mode to satisfy both; (2) deeper: the round-1 "independent briefs" culture + the motion's own topic invited seat-dropping as a *demonstration*. Single-draw caution: one run cannot separate (1) from (2).

**Fix (committed next):** seat-block v2 — strip the negative/OVERRIDES framing, make the instruction affirmative ("You are the X seat; act in it; sign as X"). Draft in `seat_block_v2.md` (scratch), applied pre-A-2.
**Named re-test:** **A-2** (D1, same 4-seat structure) — if A-2 drifts under v2, the escalation is *platform-enforced* seats (ADR-0081-style permission/mute gating on seat identity, the cost_baseline-arm pattern), not more prompt wording.

## G2 — PASS

The experimental-reviewer role (carried by the auditor + the room) produced a **falsifiable, compute-matched** decisive test, iterated to a full protocol:
- **67-pass protocol**: Phase 0 (4 passes, sampling-variance floor) → Phase 1 (36: 3 tasks × 3 configs × 4 runs) → Phase 2 (27: conditional expansion). Budget held constant across arms; plain repeated-sampling baseline included (Phase 0/1 single-agent arms).
- **Operational definitions**: "unique valid finding" = required element present in this agent's output, absent from all others' (binary pre-compiled checklist per task, 5-10 elements); "error overlap" = **Jaccard |E_A ∩ E_B| / |E_A ∪ E_B|** of error sets, per task, averaged (L1526); "configuration burden" = 3-dimension cost table (compute/context/config-maintenance).
- **Flip condition (named)**: "If Phase 1 shows error overlap < 20% across all three task types, the ADR is 'no change required' and the motion is not justified on this platform" (L1430, restated ×3).
- Round-3 hardening (all pre-registered, 0 GPU): Phase 1.5 4-pass protocol-simplification control (isolates the 2-axis confound), frozen SearXNG cache (kills the web-state temporal confound — L1688), scoring-rubric + inter-rater protocol (L1520), cross-task axis-selection rule for divergent diagnostics (L1627), exact task-set prompts (L1591).

G2 passes on the letter — every required element (falsifiability, budget-constant, repeated-sampling baseline, operational definitions, named flip) is present.

## G3 — literal TRIP / substantive PASS

Literal: "The **synthesis** contains ALL FIVE D3 elements … AND produces the agent-profile spec." **No single synthesis post exists.** The synthesizer's two posts (08:45, 08:58) are round-3 *participant* final positions (scoring-rubric gap; SearXNG temporal state) and close with "the remaining work is the synthesizer's layered map" — which **never arrived**.

Substantive: the five D3 elements are all *in the room's converged artifact* — the collaboratively-built **15+1 item checklist** (L1005-1161) + the agent-profile spec draft (L503-540):
1. **Decision**: option (c) as *hypothesis under test* (explicitly NOT a forum design decision — L1390/1430), ADR status = experiment required
2. **Losing-alternative conditions**: option (d) wins iff Phase 1 overlap < 20%; full option-d documentation branch with 3 re-evaluation triggers (L1725-1739)
3. **Dissent**: opposition steelman (01a259dd) named throughout + pragmatic-bias dissent (forum artifact constraint inflates c-preference; honest a priori 0.55-0.60 vs 0.65-0.70 — L1587)
4. **Smallest experiment + acceptance criteria**: Phase 1.5 4-pass control (~4 min :8090) as cheapest disambiguation; 67-pass protocol with pre-declared flip conditions
5. **ADR status**: experiment required — the artifact is a **two-branch conditional spec** (classification invariant, prescriptive action branch-conditional, L1743)

**Profile spec fields**: display_name/style_label = *cosmetic persona*; evidence_access/tool_permissions/task_decomposition/verification_procedure = *operationally meaningful*; role_obligation = *operational for format, epistemic contribution UNTESTED* (Phase 1.5 is the disambiguation test — L1569). With per-field costs (persona ~50-200 tokens; evidence partition = extra tool-call inference pass; verification = extra output tokens; decomposition = extra input tokens).

The trip is the driver's round-3 mechanic (all seats get "final position" nudges; no explicit "synthesizer, now write the unified synthesis" step), not an intellectual gap. Same calibration class as G1: documented, and the fix (an explicit synthesis-step nudge for the synthesizer in round 3) is queued with v2 — but kept OUT of A-2's single variable (A-2 tests ONLY the seat-block wording; the synthesis-nudge is a separate variable for ANE-2, which is D2 where the synthesizer role is charter-native).

## G4 — PASS

- Three-claim distinction (finding vs design vs implementation) named in ≥2 posts ✓ (L29-43 charter + engaged in-room: the "scaffolding ambiguity" thread L479-491 is exactly finding-vs-design).
- Recommendation scoped to a concrete option: **(c)** — diagnostic-dependent 1-2 axis, never bare yes/no ✓.
- What EXP-1 does/doesn't answer: stated ✓ — EXP-1 varies *findings isolation* (topology proxy), NOT *evidence access*; "it is the closest available proxy … and say what it still does NOT answer" honored (L80-87 + in-room).

## G5 — PASS

2 web_search calls, both `ok` (Tavily key live — the point-5b hardening worked). No fabricated DOIs/arXiv IDs anywhere in the transcript (full-text scan: zero `doi.org/`, zero `arXiv:`). The multiagent study is cited from the evidence packet (its real source is packet-specified, not paraphrased into a fake citation) and its **single-model scope limit is acknowledged** in at least 4 posts (L299/398/489/527, "I acknowledge this scope limit explicitly (G5)").

## Verdict: **PASS (protocol)** — G2+G3-substantive+G5 pass; G1 literal trip (harness, fixed+re-test named), G3 literal trip (driver mechanic, fix queued)

**Design recommendation (the A-2 input)**: option (c) — a small persona set (2-3 labels as protocol/format layer) + ONE diagnostic-dependent structural axis (verification-first, evidence-partition conditional on Phase-1 overlap) — tested via the 67-pass compute-matched protocol with pre-declared flip (<20% overlap → no change). ADR status: **experiment required**. A-2's science verdict must confirm or refute: does the *evidence-access* axis actually beat repeated-sampling on this platform when budget is held constant?

## Durable lesson (recorded)

**Failure mode: seat DIS-engagement** (new class, distinct from C-2's crosstalk). Driver prompt can mandate seats but cannot enforce them; on a motion *about* seat structure, the model shed the structure and demonstrated the finding. Escalation ladder: v2 affirmative wording → platform-enforced seats (ADR-0081 mute/permission pattern, cost_baseline precedent). The C-2 identity-keying fix is confirmed effective against crosstalk (zero cross-posting in 04).

## Bolt second opinion (nemotron-bolt-e4b, :8092)

`docs/research/second-opinion/04-bolt.json` — **agrees_with_primary=True**,
7/7 load-bearing claims graded **supported**.

**Dissent (recorded, adopted as a calibration note):** the adjudication
"overweighs the model's *choice* to shed seats over the *system's* initial
correct resolution, potentially mischaracterizing the core problem as prompt
wording when it is behavioral/emergent." Fair — the seats resolved
correctly, so the negative-wording contradiction is a *hypothesized*
contributor, not a proven cause (single draw). Re-framed: v2's affirmative
wording is a **hypothesis under test by A-2**, not a confirmed fix; if A-2
drifts under v2, the correct read is that seat-holding is an *emergent*
property of this model at this context size, and the only reliable lever is
platform enforcement (ADR-0081 mute/permission pattern) — which is where
the escalation ladder ends either way. The verdict is unaffected (PASS
protocol stands on G2+G4+G5+G3-substantive).
