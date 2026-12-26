# EXP REQ 10 — structural overshoot gate spec (2026-12-26)

Prompt hardening (P2) moved overshoot from 0.418 to 0.411 —
a null. The agent's prose was not the binding constraint, so
Phase 3 hardens the *structure*, not the prompt.

## Problem

Overshoot = the agent continuing past the task's terminal
condition. Prompt-level instructions do not move it because
the decision to continue is made before the prompt's wording
is re-read. The gate must be mechanical, evaluated on state,
not on text.

## Structural gate (frozen design, unfired)

A run is gated at every step boundary by a pure function over
the run's structured state:

1. **Terminal-condition check.** If the task's declared
   terminal condition (tests green for the target file set, or
   the acceptance predicate) is satisfied, the run is
   terminated immediately — no further tool calls, regardless
   of what the agent plans next.
2. **Step budget.** A hard cap on tool calls per task (frozen
   at the Phase 2 median + 1 IQR, computed from the P2 run
   logs, not hand-picked). Exceeding it terminates the run
   and marks the instance overshoot-failed.
3. **No-op detection.** Two consecutive tool calls with
   identical (tool, arguments) terminate the run.

The gate is a wrapper around the Hermes driver: it inspects
the transcript record after each `tool_result` and can abort
the `hermes -z` session. It never edits the prompt.

## Evaluation

- Arms: gate on vs gate off, same tasks, same config, n ≥ 20.
- Primary: overshoot rate (gate-on must be ≤ 0.10, the Phase 2
  target that prompt hardening missed).
- Guardrail: task-success rate must not drop by more than
  0.05 vs the ungated arm (the gate must not kill real work).
- A gate that meets overshoot only by failing everything is a
  null, not a win.

## Out of scope

- Prompt changes of any kind.
- Retuning the P2 prompt to "compensate" for the gate.
