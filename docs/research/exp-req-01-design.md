# EXP REQ 01 — audit-cost A/B: pre-registered design (2026-12-22)

Status: **designed, not fired.** Pre-registration only — the harness
needs one timing wrapper before firing. CPU-lane only (Bolt :8092);
zero :8090. Do not fire while cbbench retry4 holds the 12 cores.

## Row

Appendix A row 01 (motion 01, D3): verdict "One substrate, per-mode
config; thin default (settled)"; experiment required: "audit-cost A/B".
The "thin default" is settled; what is unmeasured is what the thin
audit costs vs. the full audit, and whether thin misses anything.

## What the audit lane is (ground truth)

`ops/research/second_opinion_bolt.py` grades every claim in an
adjudication artifact as supported / unsupported / unverifiable,
optionally with `--evidence` notes appended to the input. Historical
invocations (STATUS.md, debate-series-index.md) used artifact only.
The harness already records `usage` (tokens) and `finish_reason` in
the output JSON; it does **not** record wall time.

## Arms

- **Thin (T):** `--motion <ID> --artifact <adjudication.md>` only.
  The production default.
- **Full (F):** `--motion <ID> --artifact <adjudication.md>
  --evidence <transcript excerpt>`. No `docs/research/evidence/`
  directory exists, so the evidence input is defined here as the
  motion's own transcript (`ops/research/adjudications/debate-<ID>/
  *-transcript.md`), trimmed to keep total input under the harness's
  120,000-char cap. The transcript is the primary evidence the
  adjudication was written from, so this is the honest "full" input.

## Fixed motion set and draws

- 10 closed motions with adjudication artifacts present on disk
  (start: 01, 02, 03, 04, 05, 06, 07, 08, 09, 11 — confirm artifact
  existence at fire time; drop any missing, do not substitute).
- n = 3 independent draws per arm per motion (temperature 1.0 as
  shipped) → 60 calls per arm, 120 total.
- Arm order randomized per motion; lane health checked once at start
  (`_lane_ok`), not per call.

## Cost function (fixed before firing)

Per call: `prompt_tokens + completion_tokens` from `usage`, input
chars, and wall-clock seconds (new timing wrapper). Primary cost =
mean tokens per motion per arm; secondary = mean wall seconds.
Human review minutes are out of scope (no human in the loop).

## Quality floor (pre-registered; "cheaper" must not mean "less work")

Thin is acceptable iff, pooled over the 10 motions × 3 draws:

1. **Verdict agreement ≥ 80%** — thin's `agrees_with_primary_verdict`
   matches full's on ≥ 80% of paired draws.
2. **No systematic grade drift** — mean supported-claim count in T is
   within ±1 of F, and the fraction of claims flipping
   supported ↔ unsupported between paired arms is ≤ 20%.
3. **Claim coverage** — thin grades ≥ 80% as many claims as full.

If any floor fails, the verdict is "thin default not cost-justified";
no post-hoc re-scoping of the floor is allowed.

## Harness delta before firing

- Wrap the HTTP call in `second_opinion_bolt.py` with wall-time
  timing; record `wall_s` alongside `usage` in the output JSON.
  No prompt, schema, or sampling changes.
- Fire driver: loop motions × arms × draws, randomized arm order,
  one motion's draws contiguous; log every call to
  `docs/research/exp-req-01/<motion>-<arm>-<draw>.json` (new dir).
- Analysis: paired comparison per motion; report means, ranges, and
  floor verdicts. No cherry-picking draws.

## ETA

Harness delta ~30 min. Burn: 120 Bolt calls at CPU decode speed —
plan 2–4 h, run only when the 12 cores are free (post-retry4).
Analysis ~30 min.
