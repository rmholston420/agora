# EXP REQ 04 Phase 0 fixed-parser re-fire — prep (2026-12-25)

The Dec 24 Phase 0 live result was corrected post-hoc
(`exp-req-04-phase0-retrieval-coverage-correction-2026-12-24.md`):
the parser missed inline `[p-XXXX]` prose citations, so the
original "16/16" reading was a parse artifact, not a model result.
The post-hoc rescore of stored answers is directional only. The
authoritative number requires a re-fire with the fixed parser.

## Frozen re-fire parameters

- Same motion set and draw count as the Dec 24 Phase 0 fire
  (source of truth: `phase0-20261224.json` in the EXP REQ 04 runs
  directory; re-verify the query list against it before firing —
  do not reconstruct from memory).
- Fixed parser: inline `[p-XXXX]` prose citations must be counted
  alongside structured citation fields (see the correction doc).
- `stale` is never inferred; success only from explicit markers.
- Salt every draw's prompt head uniquely (persistent prefix cache
  would otherwise serve byte-identical prompts from cache and
  poison the timing columns).

## Pre-flight (fail-closed)

1. `:8090` health 200; no other live burn on the slot.
2. `git status --short` clean.
3. Fixed-parser unit tests green (the parser change ships with its
   own regression test before the fire).
4. `global_social` day budget reset.

## Expected output

A `phase0-<YYYYMMDD>-refire.json` plus a short verdict note
comparing the corrected citation rate against the directional
post-hoc rescore. If the re-fire rate differs from the rescore by
more than the draw-count noise, investigate before banking either.

## Ordering

GPU-serialized behind the EXP REQ 08 replication fire, EXP REQ 13
burn, and EXP REQ 14 Arm B fire. ETA ≈ 20–40 min once the slot is
free (Phase 0 prompt set is small).
