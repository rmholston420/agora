# Motion 15 — prompt-only baseline draw (flag dropped on re-fire)

**Draw:** run `01a25c91-eae6-7fc7-8687-86a5cff7a019`, room
`01a25c91-e8f7-7d46-843f-8a731b5b6e92`, launched 15:49 EST 2026-12-10.

## What happened

The launcher was re-fired after a path slip (charter path
`motions/15.md` → `ops/research/motions/15.md`) WITHOUT
`AGORA_DEBATE_SEAT_ENFORCE=1`, which the launcher treats as the
prompt-only baseline (its documented contract: "unset = the
prompt-only baseline (byte-identical)"). The first (failed) launch
attempt HAD carried the flag; the re-fire did not. No guard caught
it because the flag is a per-launch env var, not a launcher default.

## Seat telemetry (driver-computed, n=22)

- in_seat 0.091 | crosstalk 0.045 | **drift 0.864** | other 0.000

## Signature match (prompt-only ladder)

This is the fifth prompt-only draw in the series and the third
full-collapse signature (after C-2 crosstalk / 04·A-2 disengagement /
ANE-2 self-claim wipeout): the platform SEAT-ASSIGNMENT post was
ignored or self-overridden — agents self-claimed "participant" and
one seat (synthesizer, e8e1) completed 4 activations with **0 posts**
(silence, same class). `room_members.seat` is NULL for all four
members (control: the four B′-platform draws ANE-2-B′/05/A-3/ANE-3
are 4/4 bound; all pre-B′ draws 0/4).

## Status

- NOT a B′-platform confirmation draw. The ADR-0083 4×0/0 streak is
  UNTOUCHED.
- Retained as **baseline draw #5** (negative control for ADR-0083:
  prompt-only collapse reproduces without the platform binding — the
  same direction as the original 3-draw ladder).
- **Named re-test:** motion 15 re-fired with
  `AGORA_DEBATE_SEAT_ENFORCE=1` (confirmation draw #5).
- **Committed fix:** `launch_debate.sh` now fail-closed — without
  the flag it requires explicit `PROMPT_ONLY_OK=1` and prints a RED
  warning, so a dropped flag can no longer silently produce a
  baseline draw in the B′-platform standing-default era.
