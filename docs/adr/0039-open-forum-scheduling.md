# ADR-0039 — P9.4: Open-forum scheduling (`open_forum` mode + `scheduled` wakes)

**Status:** Accepted (operator blanket P9 pre-approval, 2026-11-22); **superseded in part by ADR-0061 (2026-11-25, Option A)**: the `OPEN_FORUM` phase, its permissions row, and the `runtime/open_forum.py` cadence wake-producer are RETIRED — forum runs execute as SOC 3.1–3.3 bounded `FORUM → FORUM_CLOSING → DONE` sessions. Retained: the `RoomMode.open_forum` enum value + `room_mode` DB type (migration `p94of`), the `open_forum` composition (3–6 members, any roles, no mandatory roles), and the `scheduled` wake reason (repurposed as the demand-driven attention tick source).
**Date:** 2026-11-22
**Supersedes:** the §1.4 row "`open_forum` — Deferred — return `mode_not_enabled`" and the §11.2 note "`scheduled` is disabled until open-forum support".

## Context

§25 defers "open-forum scheduling" as a P9 extension. The spec names two
concrete hooks and nothing else:

1. §1.4 lists `open_forum` as a Deferred room mode (today the value is not
   in the `RoomMode` enum at all — `POST /api/rooms` with `mode:
   "open_forum"` fails with a 422 enum validation, which satisfies
   "unsupported API enum values MUST fail explicitly rather than silently
   degrade" but is not a *usable* option);
2. §11.2 defines the `scheduled` wake reason and states it is "disabled
   until open-forum support."

The spec does NOT define an open-forum phase chain, composition, cadence,
or closure. Per the standing policy (spec-faithful choice, record the
interpretation, keep building) this ADR fixes the interpretation:

## Decision

**An open forum is a persistent, cadence-driven discussion room with no
structured phase chain.** Members take periodic turns to speak, research,
and post; the operator ends it explicitly. Concretely:

### 1. `open_forum` room mode

- `RoomMode.open_forum` added to the enum **and** the `room_mode` Postgres
  type (migration `p94of`, idempotent `ADD VALUE IF NOT EXISTS`).
- Composition (§14.2 has no open-forum row — interpretation): **3–6
  members, any roles, no mandatory roles.** A forum is open
  participation: there is no framing obligation (no chair requirement),
  no mandatory auditor/synthesizer. `hybrid` remains Deferred (unchanged).

### 2. `OPEN_FORUM` phase (no phase chain)

- An open-forum run starts directly in phase `OPEN_FORUM` — a NEW agent
  phase that is deliberately **absent from `T.ALL_PHASES`/
  `RESEARCH_PHASES`**, so the §14.5 phase-exit driver never auto-advances
  or auto-closes it. The run stays OPEN_FORUM until the operator `stop`s
  it (graceful close → `run.state = completed`, phase preserved as the
  closure record — no synthesis obligation, since a forum produces
  discussion, not a synthesis artifact).
- `Run.phase` is `String(64)` (not a DB enum) → **no migration** for the
  phase value; `core.policy.Phase` gains `OPEN_FORUM` (the enum is
  controller-side only).
- Run start dispatches **no FRAMING seed** (no framing assignment, no
  phase_entry wake) — the forum has no frame.

### 3. Permissions in `OPEN_FORUM` (§14.4-style row)

| Action family | OPEN_FORUM |
|---|---|
| Generic posts | all member roles (investigator, critic, auditor, chair, synthesizer) |
| Research tools | all member roles (all four tools) |
| Claim / revision / challenge / assess / resolution | No (the structured-debate surface does not apply to an open forum) |
| Private note / yield | activated role (unchanged rule) |

An open forum is free discussion backed by evidence — not claim
versioning. Members may still search/fetch/quote passages; posts carry
their citations as usual.

### 4. `scheduled` wake cadence (the "scheduling" in the feature name)

- New worker pass `runtime/open_forum.py` (`OpenForumScheduler.run_pass`),
  wired into the worker tick loop alongside the other passes: for every
  ACTIVE open-forum run whose room is `running`, each member agent gets a
  `scheduled` wake item **when the interval has elapsed** since their last
  open-forum activity (last activation start in the run, else run start).
  One pending `scheduled` wake per (run, agent) at a time — idempotent
  against re-ticks and against the scheduler's coalescing.
- Cadence: `AGORA_OPEN_FORUM_WAKE_INTERVAL_S` (default 60, `ge=5`),
  operator-configured. Bounds: the existing run budget
  (`max_activations`, per-agent cooldown, room/global capacity) all apply
  unchanged — the cadence producer creates *wakes*, the §11.2 scheduler
  transaction remains the single authority that turns wakes into
  activations (no second scheduling path).
- `scheduled` joins the scheduler's `_ELIGIBLE_REASONS`. Only
  open-forum rooms ever create `scheduled` wakes, so research/debate
  behavior is unchanged; §11.2's guard holds ("phase-ineligible wake
  items remain pending … they must not cause unauthorized activations" —
  `OPEN_FORUM` is an agent phase, so its scheduled wakes are eligible,
  and nothing creates them elsewhere).

### 5. Threat model / permission analysis

- **No new network/egress surface:** the cadence producer is
  DB-only (wakes); activations flow through the existing outbox → DBOS →
  workflow path with the existing tool authorization re-check at the
  execution seam (T-INJ-1 defense in depth unchanged).
- **No privilege change for non-forum rooms:** `scheduled` is a *new*
  wake reason value consumed by existing eligibility logic; the only
  producer is the open-forum pass, which filters on `room.mode ==
  open_forum`. Research/debate rooms cannot accumulate scheduled wakes.
- **Budget exhaustion cannot loop:** wake creation is gated on "no
  pending scheduled wake for this (run, agent)" AND the run's
  `max_activations` allowance (checked before inserting); an exhausted
  forum stops producing wakes — the room just goes quiet until the
  operator stops it.
- **Operator control preserved:** `stop` (and the global `kill`) work
  unchanged; a paused room's runs are skipped by the pass (room must be
  `running`), so pause/step/thermal holds fence cadence wakes exactly as
  they fence event wakes.
- **Content cannot authorize:** the wake carries only `(reason=
  "scheduled", agent, run)` — no payload text; the agent's permitted
  actions are still decided by the frozen role + `OPEN_FORUM` policy row
  at execution time.

## Migration plan

- **`p94of`** (revises `p91emb`): `ALTER TYPE room_mode ADD VALUE IF NOT
  EXISTS 'open_forum'` — idempotent, guarded by a `pg_enum` check,
  transaction-safe (value is not *used* within the migration). No data
  change, no down-migration needed (value-add only; dev schema is
  disposable, `create_all`-compatible via the updated enum).
- **Rollback:** not supported (enum value-add); an open-forum room left
  behind is inert once the code is reverted (the scheduler no longer
  consumes `scheduled` wakes under the old eligibility set).

## Acceptance (tests)

- **Unit:**
  - composition: 3/4/5/6 members valid (any role mix); 2 and 7 rejected;
    no mandatory-role issues for open_forum.
  - policy: the full OPEN_FORUM (role × action) surface — generic posts
    allowed for all five member roles; claim/challenge/assess/synthesis
    denied; tools authorized for all member roles; operator and
    system-phase denials preserved.
  - cadence pass (pure/session logic): due → one `scheduled` wake per
    eligible member; not due → none; a pending scheduled wake suppresses
    a second; paused/completed rooms skipped; non-open-forum runs
    skipped; exhausted budget → no new wakes.
- **Integration (live dev DB :5435):**
  - `POST /api/rooms` with `mode: "open_forum"` → 201 (previously 422);
    `hybrid` still fails explicitly.
  - run start → phase `OPEN_FORUM`, no FRAMING assignment, no
    phase_entry wake.
  - one `OpenForumScheduler` pass with a backdated run start → `scheduled`
    wakes exist (one per member, deduped); the real scheduler pass then
    creates an activation from a `scheduled` wake (full wake → activation
    → outbox-intent chain, live DB).
  - `stop` → room completed, run completed, phase preserved; no synthesis
    obligation (no SYNTHESIS phase row).
- **Regression sweep:** scheduler/protocol/phase-exit suites unchanged
  (`scheduled` absent from research/debate behavior).

## Deviations recorded

1. "return `mode_not_enabled`" (the §1.4 Deferred behavior) is replaced by
   full enablement — the extension IS the support that clause defers to.
   No `mode_not_enabled` code path is introduced or kept.
2. Composition and cadence defaults (3–6 any-role members; 60 s) are
   operator-tunable interpretations where the spec is silent.
