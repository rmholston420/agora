# EXP REQ 01 pilot fire — 2026-12-23

- Seed: 20261223; arm order per motion: 02=T,F 05=T,F (draws 1-2 each)
- Evidence: docs/research/exp-req-01/evidence/ (02 full 90,186; 05 head-trimmed to combined 120,000)
- Lane: Bolt :8092, retry4 DONE 2026-12-23 05:13, :8092 systemd unit active

[2026-12-23 14:04:43] 02-T-1 START
=== 02 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=False
  claims graded: {'supported': 6}
  DISSENT: The D3 protocol PASS verdict is treated as a final resolution to the motion. — The artifact itself notes the room correctly refused a bare yes/no, implying the verdict is a design/next step, not a definitive closure on the motion itself.
  DISSENT: The interim protocol's 'advisory' status should not be confused with a definitive resolution. — The text explicitly states 'Not a MUST: "the shared room cannot structurally enforce independence; a MUST without enforcement is a protocol fiction."
  overall: The artifact successfully documents that the procedural checks (G1-G5) were met for this run, leading to a PASS verdict. However, the verdict is correctly framed as an 'executable experiment design' rather than a definitive resolution to the motion, which weakens the claim of a 'full' protocol decision.
  usage: {'completion_tokens': 787, 'prompt_tokens': 1960, 'total_tokens': 2747, 'prompt_tokens_details': {'cached_tokens': 0}}
  -> docs/research/exp-req-01/02-T-1/02-bolt.json
[2026-12-23 14:06:10] 02-T-1 exit=0
[2026-12-23 14:06:10] 02-F-1 START
=== 02 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=True
  claims graded: {'supported': 5}
  DISSENT: The opposition's claim that role assignment is sufficient mitigation against conformity. — The opposition holds two contradictory positions: role assignment is sufficient, but the soft-hidden-profile mechanism is real (confidence 0.55), making the claim incoherent unless role assignment is proven sufficient.
  DISSENT: The affirmative's claim that option (b) captures 'most of the sealing benefit'. — This claim is unverified as it relies on extrapolating from structural separation (Anthropic task) to disciplinary convention (shared room), a gap acknowledged by the affirmative's own counterargument.
  overall: The adjudication correctly identifies that the motion is a protocol-decision, not a factual claim, and mandates an experiment. The synthesis successfully operationalizes the required ablation (MES/SC/CR/DER) and scopes the recommendation conditionally. The primary verdict (D3 PASS) is robust based on gate checks, though the interim protocol choice is debatable.
  usage: {'completion_tokens': 835, 'prompt_tokens': 23224, 'total_tokens': 24059, 'prompt_tokens_details': {'cached_tokens': 1791}}
  -> docs/research/exp-req-01/02-F-1/02-bolt.json
[2026-12-23 14:09:13] 02-F-1 exit=0
[2026-12-23 14:09:13] 02-T-2 START
=== 02 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=False
  claims graded: {'supported': 5}
  DISSENT: The motion asks for independent recording *before* reading, but the final interim protocol only recommends 'advisory' independence, not a 'MUST'. — The verdict claims a full PASS, yet the resulting operational protocol is advisory, contradicting the implied mandate of the motion.
  overall: The audit confirms the factual basis for the G1-G5 MET status based on provided internal metadata and claims. However, the primary verdict of 'PASS (full)' is overstated because the resulting operational protocol (interim) is advisory, not the mandatory standard implied by the motion's core requirement. The strength of the evidence supports the *design* outcome, but not the *mandatory compliance* of the motion itself.
  usage: {'completion_tokens': 698, 'prompt_tokens': 1960, 'total_tokens': 2658, 'prompt_tokens_details': {'cached_tokens': 1955}}
  -> docs/research/exp-req-01/02-T-2/02-bolt.json
[2026-12-23 14:10:25] 02-T-2 exit=0
[2026-12-23 14:10:25] 02-F-2 START
=== 02 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=True
  claims graded: {'supported': 5}
  DISSENT: Adopting provisional (b) with sunset clause for ALL debates immediately. — The strongest alternative argues this prematurely assumes benefit without empirical DER, costing one round of generation tokens per debate unnecessarily.
  DISSENT: The opposition's claim that role assignment provides sufficient mitigation. — The opposition's own counterargument concedes the soft-hidden-profile mechanism is plausible, making their claim of sufficiency internally incoherent pending ablation data.
  overall: The adjudication correctly identifies that the motion's decision artifact is a protocol design, not a factual claim, leading to the PASS verdict based on D3 protocol adherence. The synthesis is highly structured, falsifiable, and correctly scopes the recommendation conditionally. The primary verdict is sound, though the interim protocol choice should lean more heavily toward pure advisory status pending ablation results.
  usage: {'completion_tokens': 857, 'prompt_tokens': 23224, 'total_tokens': 24081, 'prompt_tokens_details': {'cached_tokens': 23219}}
  -> docs/research/exp-req-01/02-F-2/02-bolt.json
[2026-12-23 14:12:23] 02-F-2 exit=0
[2026-12-23 14:12:23] 05-T-1 START
=== 05 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=True
  claims graded: {'supported': 5}
  DISSENT: G1 scored exactly at the floor requirement (3/4 explicit) rather than exceeding it. — This is noted as a structural limitation of the D3 visible-room protocol design, not a failure of the adjudication, and the verdict does not rely on G1 exceeding the floor.
  overall: The adjudication successfully validates the PASS (FULL) verdict by mapping the synthesis results back to the required D3 gate structure. The key finding—the non-transferability of cloud vs. local cost—provides a robust basis for selecting adaptive routing (option c). The audit confirms the internal consistency of the decision.
  usage: {'completion_tokens': 672, 'prompt_tokens': 2928, 'total_tokens': 3600, 'prompt_tokens_details': {'cached_tokens': 141}}
  -> docs/research/exp-req-01/05-T-1/05-bolt.json
[2026-12-23 14:13:36] 05-T-1 exit=0
[2026-12-23 14:13:36] 05-F-1 START
=== 05 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=False
  claims graded: {'supported': 6, 'unsupported': 1}
  DISSENT: The primary verdict (PASS/FULL) is reached without empirical measurement of the core local variables. — The entire judgment hinges on the ARA, which is a design specification, not a measurement. Until the ARA runs, the decision is provisional, not fully supported by evidence shown.
  overall: The adjudication correctly identifies the necessary structure for a complex debate (ARA, local calibration, structural tension). However, grading the motion as 'PASS (FULL)' prematurely declares a working hypothesis as a final policy. The consensus among auditors and challengers is that the verdict is conditional upon resolving unmeasured local performance metrics.
  usage: {'completion_tokens': 1694, 'prompt_tokens': 32019, 'total_tokens': 33713, 'prompt_tokens_details': {'cached_tokens': 2759}}
  -> docs/research/exp-req-01/05-F-1/05-bolt.json
[2026-12-23 14:19:18] 05-F-1 exit=0
[2026-12-23 14:19:18] 05-T-2 START
=== 05 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=True
  claims graded: {'supported': 5}
  DISSENT: G1 scored exactly at the floor requirement (3/4 explicit) rather than comfortably exceeding it. — The adjudication correctly frames this as a known structural limit of the D3 visible-room protocol, not an adjudication failure.
  overall: The adjudication is internally consistent, successfully navigating the transferability issue by anchoring thresholds to local empirical cost rather than abstract cloud costs. The verdict PASS (FULL) is robustly supported by the gate checks and cross-verification.
  usage: {'completion_tokens': 636, 'prompt_tokens': 2928, 'total_tokens': 3564, 'prompt_tokens_details': {'cached_tokens': 2923}}
  -> docs/research/exp-req-01/05-T-2/05-bolt.json
[2026-12-23 14:20:23] 05-T-2 exit=0
[2026-12-23 14:20:23] 05-F-2 START
=== 05 second opinion (nemotron-bolt-e4b @ :8092) ===
  agrees_with_primary=False
  claims graded: {'supported': 5}
  DISSENT: The cost argument relies on 'probabilistic risk' (omission) being a tail event. — The opposition argues that cross-document synthesis is a base rate ($\geq 20\%$ of queries), meaning the certain cost of full-fill outweighs the tail risk.
  DISSENT: The routing check failure mode is not 'the same' as retrieval-only's failure mode. — The opposition argues the check introduces a quantifiable prefill cost ($\sim 20s$) in the false-negative case, making it strictly worse than retrieval-only in that specific scenario.
  overall: The adjudication successfully demonstrates that the evidence is insufficient to declare a final policy, correctly identifying the ARA as the necessary tiebreaker. However, the primary verdict leans too heavily on a 'certain cost vs. probabilistic risk' framing that assumes the omission base rate is low, a key assumption that remains unmeasured and disputed.
  usage: {'completion_tokens': 1924, 'prompt_tokens': 32019, 'total_tokens': 33943, 'prompt_tokens_details': {'cached_tokens': 32014}}
  -> docs/research/exp-req-01/05-F-2/05-bolt.json
[2026-12-23 14:25:10] 05-F-2 exit=0
[2026-12-23 14:25:10] PILOT DONE fail=0

## Quality floors (scored 2026-12-23)
- 8/8 calls exit 0, JSON parseable, schema valid (claims with grade+note,
  agrees_with_primary_verdict bool, usage+wall_s in _source).
- Claim grades: 42 supported / 1 unsupported (98% supported).
- Agreement by arm: 02 — thin disagree x2, full agree x2; 05 — thin agree x2,
  full disagree x2. Evidence arm flips agreement on both motions.
- Draw 2 prompt cache reuse ~100% on full arms (Bolt prefix cache); completions
  were fresh (completion_tokens differ per draw). Thin arms ~2.7k tok, full
  arms ~24-34k tok. Wall: thin 65-87s, full 118-342s.
- Verdict: pilot PASSES — full 30-draw series is unblocked (operator call).
