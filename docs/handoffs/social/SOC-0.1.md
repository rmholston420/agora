# Handoff — SOC-0.1 Repository and gate inventory

## State at handoff

- Packet: `docs/tasks/social/SOC-0.1.md` (FULL identifier map + 8-item drift report).
- Status board stub: `docs/SOCIAL_STATUS.md`.
- Commits: `3b33a0c` (packet + stub + format fix), `e5a2525` (gate baseline), and this
  final commit (full map + D8 + handoff).
- Branch: `main` (only branch). Base at draft: `8dc0cbb`.
- Working tree: clean (docs only + the 7 whitespace-only `ruff format` fixes in
  `3b33a0c`).

## What exists now (verified ground truth)

- **Migration head `p98fix`** (both packaged + dev). **46 tables** in schema `agora`.
- **SOC §5.2 existing tables all present** (rooms, runs, run_members, room_members,
  threads, posts, wake_items, agent_notes, activations, context_bundles,
  budget_reservations) — full column lists recorded in the packet (Map A).
- **All 24 SOC §5.3 new tables ABSENT** (verified against the live 46-table list) —
  Map B. `resource_budget_scopes`/`reservation_allocations` confirmed absent
  (flat `budget_reservations` only).
- **Action union** (`core/actions.py`): 14 members; only `publish_post`,
  `write_note`, `tool_request`, `yield` are reusable for the forum union — Map C.
- **Event catalog** (`core/events.py`): 57 base types; **no `forum.*` type exists**;
  all 27 SOC types are new — Map D.
- **`db/repo/` is an EMPTY package** — models live in a single `db/models.py`
  (1,335 lines). SOC 17's `db/repo/social.py` establishes a new repo pattern;
  convention to be recorded at SOC-1.1 — Map F.

## Gate evidence (recorded)

- Base check at `8dc0cbb`: **pytest 2065 passed / 18 deselected** (2:37), ruff check
  clean, mypy clean (95 files). `ruff format --check` initially FAILED on 7 files
  lagging from recent commits — fixed whitespace-only, affected tests re-run green
  (28 passed). Post-fix full gate green = the recorded SOC baseline.

## Key findings for SOC-0.2 (amendment package)

1. **D8 is the headline.** ADR-0039 (P9.4) already shipped `RoomMode.open_forum` with
   an **unbounded** `OPEN_FORUM` phase + cadence wake-producer
   (`runtime/open_forum.py`). SOC 3.1 wants **bounded** `FORUM → FORUM_CLOSING → DONE`
   sessions with wall/token/activation caps and renewal holds. Same room mode,
   incompatible run semantics. SOC-0.2 MUST supersede/extend ADR-0039 (in the SOC 1.3
   map). No `OPEN_FORUM`-phase run exists in the DB, so the supersede is data-safe.
   **Operator decides at SOC-G0; not picked here.**
2. **D3** — budget is flat; SOC 9.1 hierarchical scopes + 9.2 lock-order extension
   touch every reserve/settle consumer. `budget_reservations` stays the settlement
   ledger; scope tables are new.
3. **D4** — do one versioned `context_bundles` manifest bump now (attention snapshot +
   SDX `selection_reason` later) so SDX is additive, not a second bump.
4. **D6** — capability reports are mode/schema-fingerprinted; ADR-0046 says
   `json_schema` 400s and `json_object` is borderline on the local 27B. The SOC v2
   forum capability suite (SOC-T41) will likely select `json_object`/`prompted`
   non-deterministically — the probe must record the winner per profile; live dispatch
   is fail-closed until a matching report exists.

## Open / next

- **Next task: SOC-0.2 (amendment package)** — blocked on operator approval at
  SOC-G0, and gated on the D8 ADR-0039 decision.
- **D7 window:** packaged stack is running the in-flight §23 v6 round on :8090; no
  `app-up`/recreate/migration until it lands (~evening 2026-11-25).

## Out of scope (held)

No code, no migration files, no SOC-0.2 drafting, no SDX work, no packaged-stack
recreate. Docs + the whitespace format fix only.
