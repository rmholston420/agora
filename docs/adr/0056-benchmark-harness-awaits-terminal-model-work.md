# ADR-0056: Benchmark harness treats `awaiting_operator` as terminal for model work

**Date:** 2026-11-24
**Status:** accepted
**Context:** §23 v3 benchmark (3 repeats × 3 arms)

## Problem

Run `01a21018-5cad` (solo repeat 1) ended its synthesis with a failed
synthesizer activation (`workflow dead` — the known 27B unparseable-JSON
failure mode). Per ADR-0049 / §18.3 the run was honestly routed
`SYNTHESIS --synthesis_fallback--> AWAITING_OPERATOR` and stopped
(`stop_reason=synthesis_fallback`, 0 synthesis artifacts).

The benchmark harness `_wait_terminal` only recognized
`completed / failed / cancelled / interrupted` as terminal. `awaiting_operator`
is **nonterminal in the app state machine** (§6.2 — it exists to await a
human operator), but no unattended benchmark can satisfy that interaction.
Result: the harness polled a finished run for its full 7200 s deadline and
would have `SystemExit`'d with **zero reports and 8/9 runs never launched**.

No room command could resolve it: `stop` requires a non-idle room (the room
had already settled to `idle`), and `pause`/`resume`/`step` have their own
preconditions. The operator-interaction surface has no close-out path for an
`awaiting_operator` run whose room is idle — a separate product gap, noted
for a future slice (a `resolve`/`accept-fallback` operator command).

## Decision

`_wait_terminal` now treats `awaiting_operator` as terminal **for benchmark
purposes** (added to a named `_TERMINAL_STATES` set with this rationale).
This changes nothing about the run's recorded outcome: the evaluator reads
`stop_reason` and `partial` from the DB ledger, so the failed synthesis is
scored as a failure — §18.3's "never label a failed synthesis successful"
holds. For an unattended run, `awaiting_operator` *is* the end of model
work; treating it as a stall turns a measurable data point (synthesis
reliability under the 27B) into a chain-kill.

## Consequences

- v3 (and future rounds) can measure synthesis-fallback frequency per arm
  instead of losing the whole round to it.
- The pre-fix run `01a21018-5cad` remains in the DB in
  `awaiting_operator` as a ledger artifact; the relaunched chain starts
  fresh runs and the stuck run is documented in the v3 analysis, not
  merged into the scored repeats.
- A human-operator-facing close-out command for `awaiting_operator` rooms
  is still missing (tracked, out of scope here).
