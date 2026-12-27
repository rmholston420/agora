# Batch 12 — items 21–30 dispositions (2026-12-27)

Base HEAD: `f591e61` (Batch 12 #1–#10 + fire #11 closed). This doc
dispositions the third "Next top 30" tail (21–30) against live state
verified 2026-12-27. No live config was changed and no GPU fire was
launched in this pass — #22 is GO-ready only, pending an explicit
operator GO for the live-config edit (protocol: human-GO gated).

## 21 — GO: EXP REQ 10 issue-time-gate re-fire

**DONE (fired, banked).** Commit `1846408`. 9 draws, mean overshoot
0.378 vs ≤0.10 bar → FAIL/null. The step-budget cap was enforced
(every draw exactly 5 attempts) but all 17 overshoots were unapproved
WRITE_APPROVE writes emitted *within* the first 5 attempts. Next lever
is filtering denied-write emission at issue time, not suffix
truncation — see `exp-req-10-issue-time-gate-result-2026-12-27.md`.
No re-fire until that gate exists.

## 22 — GO: compression fast-lane A/B (`reasoning_effort: none`)

**GO-READY — preflight complete, awaiting explicit operator GO.**
Frozen design: `compression-fast-lane-ab-design-2026-12-27.md`
(comparator frozen v1; arms A=current / B=`none`; ≥30% median
summary-generation drop, fidelity intact, rollback regardless).
Preflight verified this pass:

- `:8090` healthy (`{"status":"ok"}`); no live fire / coder subagent
  running.
- `auxiliary.compression` has **no** `reasoning_effort` key
  (provider `custom`, model `mu_d`, `max_tokens: 12288`); config
  archived to `compression-config-dump-20261227.yaml`.
- Control window: 21 committed `llm_summary` attempts in
  `~/.hermes/logs/agent.log`; last-5 snapshot archived as
  `compression-control-window-20261227.json` (median total
  76,444 ms, median summary-generation 82,716 ms, median tokens
  reclaimed 35,779).
- Source-verified (`agent/auxiliary_client.py`):
  `resolve_compression_fast_lane()` certifies only when
  `parse_reasoning_effort()` yields `enabled: False` **and**
  provider/model match `custom`/`mu_d`. The `none` value satisfies
  this; nothing else does.

To fire: operator GO → `hermes config set
auxiliary.compression.reasoning_effort none` → certify via probe →
collect 5 treatment attempts → snapshot both arms → rollback.
Natural-traffic windows mean this takes hours of session use, not a
single command.

## 23 — Packet: EXP REQ 08 Leg 2 human verification

**PREP COMPLETE — human-only.** Blinded packet built
(`d25ec4b`): `ops/research/exp_req_08/runs/leg2-human-verification-packet-20261227.json`,
10 candidates, 2 passages each, verdicts blank (pinned by
`test_leg2_packet.py`, green in Batch 12 #10). Awaiting human
fill-in; no agent scoring performed or permitted.

## 24 — Packet: EXP REQ 14 human metrics 4–5

**PREP COMPLETE — human-only, packet durable.** Verified
2026-12-27: blinded copies `/tmp/c2-review-1` and `/tmp/c2-review-2`
still present alongside `/tmp/c2-armA-v2` and `/tmp/c2-armB`, sealed
mapping `/tmp/c2-blinding-sealed.txt` present, starting states
verified as the two arms. Metrics 4 (integration debt) and 5 (human
repair minutes) remain human-only; `flip_verdict` stays
`inconclusive-human-inputs-missing` until a human fills the template
and `merge_human_metrics.py` ingests it. Caveat: the packet lives in
`/tmp` — if the machine reboots before the human pass, it must be
rebuilt from `exp-req-14-human-metrics-request-2026-12-26.md`.

## 25 — HOLD: EXP REQ 16 held-out unseal

**HOLD CONFIRMED.** Seal re-verified this pass: sha256
`1a1e2f7b374ec465853e7d7fcb92b998dc8118501b62b9f7671968c937ef2e76`
unchanged; 30/10 tuning/sealed split disjoint
(`exp-req-16-heldout-sealed-audit-2026-12-27.md`). Unsealing is
blocked on a config winner, which is blocked on Batch 12 #3: there is
still no SWE-bench runner in-repo. Do not open the sealed file for
selection purposes.

## 26 — HOLD: a-1 D-arm / Motion 18 30-trial

**SUPERSEDED — nothing to hold.** Both premises closed before this
batch: the Motion 18 30-trial orphan-ratio ablation ran to 30/30
(`motion18-orphan-ratio-closeout.md`, graceful-stop beats hard-kill
verdict banked), and the a-1 D-arm hold was **cancelled 2026-12-21**
when tier-2 was killed (`a-1-closeout-2026-12-21.md`, option (d)).
Retire this item from future queues.

## 27 — Packet: EXP REQ 09/11/12 human panel export

**PREP COMPLETE — human-gated.** `ops/research/exp_req_09_11_12/panel_export.py`
and `pilot.py` exist and pass (10/10 tests, re-run this pass);
readiness pack `exp-req-09-11-12-panel-readiness-2026-12-25.md`
freezes the gates (n ≥ 8 / 8 / 6-per-arm, pilot flip rule first,
pre-registration frozen with SHA before recruiting). No pilot result
is on record yet, so the panel cannot fire — a pilot run (operator,
n=1, timed, think-aloud) is the next human step.

## 28 — Packet: P5 approval

**PREP COMPLETE — dev approved, packaged pending deploy.**
Operator approval was already given 2026-12-25 and registered in the
dev DB (`approval_status="approved"`, id
`01a2ac8d-2fb7-751e-8624-59356ebf24c7`, verified by re-read) —
`docs/handoffs/int-ev-08-p5-hierarchical-beta-binomial.md`. The
remaining step is per-DB: register the same approval in the packaged
stack's own DB at deploy time, per
`docs/research/packaged-p5-registration-runbook.md`. No new approval
decision is needed from the operator.

## 29 — Design: Hermes compression profile sweep

**DESIGN WRITTEN.** `compression-profile-sweep-design-2026-12-27.md`
extends #22 beyond `none` to `low`/`medium`/`high`, with the
source-verified constraint that only `enabled: false` certifies the
fast lane — non-`none` arms are wire-effort arms and require a
wire-probe step before any latency claim.

## 30 — Refresh: next top-30

**WRITTEN.** `next-top-30-2026-12-27.md` — fresh queue built from
Batch 12 outcomes and the 21–30 dispositions above, in dependency
order.
