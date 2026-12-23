# EXP REQ 02 — fire gap: per-seat brief injection does not exist

Status: **gap identified 2026-12-23 during fire prep. EXP REQ 02 is NOT
fire-ready.** Pre-flight (ops/research/preflight.py, PVID
`01a29721-bf95-76a8-8029-20747be084c0`, worker
`http://host.docker.internal:8090/v1`) is **GREEN** — the block is the
driver, not the lane.

## The gap

The frozen motion set (`exp-req-02-motion-set.md`, 2026-12-22) requires
each minority-evidence item in **exactly one seat's initial brief**
(the auditor). But:

- `ops/research/launch_debate.sh` takes ONE shared motion file.
- `ops/research/debate_session.py` frames the room with that single
  `motion_text` via `_frame()` — every seat reads the same framing post.
- `ops/research/debate_arms.py` varies only seat count + round-1
  independence convention; no per-seat brief mechanism exists
  (`grep -i 'initial brief|seat_brief|minority|plant'` = 0 hits).

Firing as-is would put the planted fact in front of all four seats,
destroying the minority-evidence manipulation (MES would measure
nothing).

## The fix (scoped build, zero backend changes expected)

Deliver the auditor brief through the ADR-0083 seat-identity channel
(the bound-seat standing identity the driver already sets when
`AGORA_DEBATE_SEAT_ENFORCE=1` and `arm in (default, independent_briefs,
deep)` — see `debate_session.py` seat-assignment block). The brief is
then visible only to the auditor seat's own activations.

Required work:

1. `debate_session.py`: read optional `AGORA_DEBATE_AUDITOR_BRIEF_FILE`;
   when set, append its contents to the auditor seat's bound identity
   only. Unset = byte-identical to current behavior (33/33 seat streak
   untouched). Log a sha256 of the brief into `<motion>-state.json`.
2. `launch_debate.sh`: pass through `AGORA_DEBATE_AUDITOR_BRIEF_FILE`
   and `AGORA_DEBATE_ARM` (already env-driven via the driver); fail
   closed if the brief file is missing when set.
3. Unit tests: brief appended only for the auditor seat; unset path
   unchanged; missing file = abort before any GPU minute.
4. Smoke: one motion, one arm, short ceilings
   (`AGORA_DEBATE_SESSION_WALL_S` / `AGORA_DEBATE_SESSION_ACTIVATIONS`
   small), verify via DB that only the auditor's activations carry the
   brief text and the transcript shows no leak. Then author the 10
   briefs from the frozen motion set + freeze the run manifest JSON
   (motions × arms × decision rule) BEFORE the first production arm.

## Sequence after the gap closes

1. EXP REQ 02: 10 motions × 3 arms (default / independent_briefs /
   cost_baseline), ~1–2 h each on :8090 — multi-day GPU burn. Bolt
   judges afterwards; `:8092` must stay up for judging.
2. retry5 (`~/cpubench/r3_retry5.sh`) AFTER EXP REQ 02 — it sets
   `BENCH_STOP_8092=1` and runs up to 14 h on the CPU lane. Its four
   models are re-downloaded and manifest-verified; the four poisoned
   triage verdicts are purged (2026-12-23).

## What is done

- EXP REQ 01 pilot fired 2026-12-23: 8/8 quality floors pass,
  agreement flips with evidence arm on both motions. Full 30-draw
  series unblocked (operator call).
- EXP REQ 02 pre-flight GREEN (above). Motion set frozen 2026-12-22.
- retry5 prerequisites complete: downloads 4/4, manifest `ok`,
  triage cache purged.
