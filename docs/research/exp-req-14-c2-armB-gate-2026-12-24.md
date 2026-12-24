# EXP REQ 14 C2 — arm B gate, 2026-12-24

Arm A fired live 2026-12-24 (5/5 final, no death checkpoint;
`docs/research/exp-req-14-c2-armA-live-result-2026-12-24.md`).

**Arm B NOT fired:** the frozen spec defines Arm A = unconstrained,
Arm B = sliced (slice-first default with a named cross-cutting
exception, §1/§2), but `coder_driver.build_brief` currently emits
an identical brief for both arms apart from the label. Firing
`--arm B` would duplicate arm A under a different name and
invalidate the comparison. The harness needs arm-differentiated
briefs (sliced: one feature per session, commit/stop at each slice
boundary, F3 handled as the named cross-cutting exception) before
arm B can fire. Token accounting is now real via
`hermes --usage-file` (flat `total_tokens`), so arm B's 250k
budget guard will be charged correctly once the briefs differ.
