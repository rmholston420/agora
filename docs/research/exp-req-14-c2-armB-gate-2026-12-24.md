# EXP REQ 14 C2 — arm B gate, 2026-12-24

**RESOLVED 2026-12-25.** The blocker below was closed in `81a07f4`
(arm-differentiated briefs) and `683b910` (Arm A self-contradiction
fix). `build_brief` now emits a SLICED brief for arm B (one feature
per session, stop at slice boundary, F3 cross-cutting exception
touches all monetary fields without implementing other features) and
an UNCONSTRAINED brief for arm A (batching permitted). Tests:
`test_coder_driver.py` (7 passed) asserts the differentiation,
including the F3 exception. Arm B is unblocked on briefs; remaining
blocker is the budget re-size (#2, 250k ceiling below one feature's
cost) — see `exp-req-14-c2-budget-resize-study-2026-12-24.md` and
the re-freeze in `14-c2-battery-refreeze-v2-2026-12-24.md`.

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
