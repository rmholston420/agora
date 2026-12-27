# Hermes compression profile sweep — design (2026-12-27, batch-12 #29)

Extends the fast-lane A/B (`compression-fast-lane-ab-design-2026-12-27.md`,
batch-12 #22) from a single treatment (`reasoning_effort: none`) to a
profile sweep over effort levels. Design only — no config changed.
Human-GO-gated, same as #22.

## Source-verified constraints (checked 2026-12-27)

- `agent/auxiliary_client.py::resolve_compression_fast_lane()`:
  certifies the fast lane **only** when
  `parse_reasoning_effort(config["reasoning_effort"])` returns
  `enabled: False` (i.e. `none` / `false` / `disabled` / YAML `false`)
  **and** provider/model match the requested route exactly
  (`custom` / `mu_d`). Any enabled effort returns
  `CompressionFastLane(False, None)`.
- `hermes_constants.parse_reasoning_effort`: bare strings are strict
  (a typo returns `None` → caller default); dict form
  `{"enabled": true, "effort": <level>}` passes the level through
  verbatim. The wire layer tolerates unknown names via
  `agent.reasoning_effort.clamp_effort` — tolerance is not evidence
  the server honoured the level.
- `auxiliary.compression` currently has **no** `reasoning_effort` key
  (archived: `compression-config-dump-20261227.yaml`); the main model
  runs `reasoning_effort: medium` at top level — the sweep touches
  only the auxiliary compression block.
- `_compression_fast_lane_controls()` only applies certified controls
  when `max_tokens is None`; the current block sets
  `max_tokens: 12288`, so the fast-lane control path is currently
  inert even if `none` were set — verify at fire time whether the
  certification probe still passes with `max_tokens` set, and record
  the answer rather than assuming. (This is a design question for the
  #22 fire, not a blocker for writing this sweep.)

## Arms (frozen)

| Arm | `auxiliary.compression.reasoning_effort` | Fast-lane certified? |
|---|---|---|
| A (control) | absent (server-default thinking) | no |
| B | `none` | yes, if route matches |
| C | `low` | no — wire-effort arm |
| D | `medium` | no — wire-effort arm |
| E | `high` | no — wire-effort arm |

One arm at a time, default profile only first (as in #22). Comparator
for every arm: frozen v1 (`compression-baseline-2026-12-27.json`).

## Wire-probe gate (new for this sweep)

Before any C/D/E window, send one compression-shaped auxiliary call
per effort level and record: HTTP status, whether the response
carries reasoning content, and completion tokens. An effort level
that produces no observable change vs A is **not** a distinct arm —
bank it as "no wire effect on mu_d" and drop it, rather than
publishing a latency number for a knob that did nothing. This gate
exists because `clamp_effort` tolerance can silently absorb a level
the server ignores.

## Endpoints (frozen, same family as #22)

Primary: `median_total_duration_ms`, `median_summary_generation_ms`
(last-5 committed `llm_summary` window per arm, `compression_baseline.py`).
Secondary: `median_tokens_reclaimed` ≥ 0.8 × control; zero `failed` /
`abort` outcomes in treatment arms. Quality guard: ≥3 summaries per
arm spot-checked for load-bearing facts before any latency claim.

## Decision rule

Adopt an arm only if median summary-generation drops ≥30% vs frozen
v1 with fidelity intact and zero failures. If B (`none`) wins, C–E
are moot unless the operator wants the fidelity/latency frontier.
Rollback after every arm regardless of outcome; promotion is a
separate operator decision. The 75% threshold floor under 512K
windows is deliberate upstream anti-thrash behavior — the sweep never
touches `compression.threshold`.
