# SOC-4 — forum agent actions + events (§13.2 catalog)

**Status:** COMPLETE (gate recorded below; merged to main)
**Branch:** `task/SOC-4-forum-actions-events`
**Depends on:** SOC-1 (pure policies, `a907712`), SOC-2 (migration `soc1`,
`20d3853`), SOC-3 (bounded sessions + controls, `dda965f`)
**Gate:** self-verify (pure core layer — **no migration, no :8090**)
**Spec:** SOC 1.0 §13.2 (room-local event catalog); ADR-0061 §4 (SOC-4 scope)
+ §8 (ladder gate)

## Context

SOC-3 landed the bounded FORUM **session lifecycle + §3.3 controls**, but the
forum **agents** could not yet *act* (no action schema for forum runs) and the
room-local **event catalog** (§13.2) was only partially wired (SOC-3 used
interim event names that diverged from the spec). SOC-4 closes both on the
pure core layer:

- A **forum action union (schema v2)** so a `kind=forum_session` run can emit
  the 13 forum action types (9 forum-only + 4 shared-by-reference with
  research), parsed/validated with the same salvage/repair machinery research
  uses.
- The **full §13.2 room-local event catalog** (27 types) with typed
  extra-forbid payload models, reconciling SOC-3's interim names to the spec.

ADR-0061 §8 row for SOC-4: *"forum agent actions + events — forum union
parse/repair; research union regression unchanged."* That is this slice's
completion criterion. Everything is pure core (no DB migration, no model
dispatch), so the whole slice verifies on the dev DB / unit layer without
:8090.

## Scope (in)

1. **`core/forum_actions.py` (NEW, 443 lines):** the forum action union.
   - 13 forum action types: 9 forum-only (`publish_post`, `reply_thread`,
     `set_reaction`, `create_proposal`, `cast_ballot`, `change_vote`, `close_ballot`,
     `write_note`, `forum_read`) + 4 shared-by-reference from research
     (`tool_request`, `yield`, and the two others reused as-is).
   - `ForumActionBatch` (schema_version=2, `summary`, `actions` ≤4) with a
     discriminated-union `actions` field; `parse_forum_batch(raw)` accepting
     both a JSON **string** and a **dict**.
   - `forum_read` = discriminated union on a `read` `Literal` with per-name
     `*Read` wrapper models (one per readable resource family).
   - Forum-specific shapes: `publish_post` (intent/tags/scope), `write_note`
     (intent/scope); reaction enum (SOC-R02) = `useful` / `interesting` /
     `needs_investigation`.
   - Bounds reuse the SOC constants (`POST_BODY_MIN/MAX`, `POST_TITLE_MAX`,
     `POST_TAG_CHARS_MAX`, `POST_TAGS_MAX`, `MENTIONS_PER_POST_MAX`,
     `NOTE_CONTENT_MIN/MAX`, `NOTE_TAGS_MAX`, `NOTE_TAG_CHARS_MAX`).

2. **`core/actions.py` (MODIFIED):** the salvage engine is now
   **model-parameterized** — `salvage_action_batch(raw)` → `salvage_batch(raw,
   model)`. The research path passes `ActionBatch`; the forum path passes
   `ForumActionBatch`. Behavior for research is byte-identical (regression
   pinned by the gate test).

3. **`core/events.py` (MAJOR REWRITE):** the full §13.2 room-local catalog —
   **27 event types** with typed extra-forbid payload models in
   `EVENT_PAYLOAD_MODELS`. SOC-3's interim names were **reconciled to §13.2**:
   kept/renamed to `forum.session_closed` / `forum.archived` / `forum.unarchived`
   / `forum.renewal_held` / `forum.renewal_released`; removed the non-spec
   `session_closing` / `session_summary` / `room_archived` / `room_unarchived` /
   `session_resumed`. SOC-4 owns the catalog contract; emission of each type
   lands with its owning slice (SOC-5/7/8/9/10 wire their own).

4. **`services/mutations.py` (MODIFIED):** `MutationRequest` gains an optional
   `secondary_events: list[dict]`; `execute()` step 6 emits each as a separate
   `Event` row with an advancing `room_seq` **in the same transaction** as the
   primary mutation. The dataclass holds the same list reference (no
   deep-copy).

5. **`services/forum_sessions.py` (MODIFIED):** `close_session` fills
   `duration_seconds`; emits `forum.session_started` + `forum.session_closed`.

6. **`services/forum_controls.py` (MODIFIED):** stop/archive result dicts
   carry the close facts + `released_hold`.

7. **`api/commands.py` (MODIFIED):** forum control command dispatch now emits
   the §13.2 names, wires `secondary_events`, and routes forum resume: §13.2
   has **no** `forum.session_resumed` — a pre-read picks the primary (stopped
   i.e. hold-set → `forum.renewal_released`; paused i.e. no hold → base
   `run.resumed`). Stop/archive emit TWO facts (session closed = primary +
   renewal hold set = secondary) in the same transaction.

8. **Tests:**
   - `tests/unit/test_forum_actions.py` (NEW, 555 lines / 41 tests) — the ADR-0061
     §8 gate: all 13 forum types parse (JSON string + dict paths), `forum_read`
     discriminated union, salvage (unescaped-quote + tail-bracket repair under
     the forum model), the **research union regression unchanged** (13 members,
     forum-only types do not leak in), and the `forum_action_allowed` policy
     gate.
   - `tests/integration/test_forum_soc3.py` (MODIFIED): all 12 assertions
     updated to §13.2 names + secondary-event assertions.
   - `tests/unit/test_contracts.py` parametrize grows over the 27 catalog types.

## Scope (out)

- Forum **attention/scheduler** (SOC-5), budget scopes (SOC-6),
  proposals/ballots **API** (SOC-7), research bridge (SOC-8), accounting
  cutover (SOC-9), **API/UI routes** (SOC-10). `commit_failure`'s
  failure-path `renewal_held` is catalog-ready but has **no live caller** yet
  (SOC-5 wires the scheduler). The mode stays `mode_not_enabled` until
  SOC-G2.

## Acceptance

- A `kind=forum_session` batch parses via `parse_forum_batch` for all 13 forum
  types (both string and dict paths); `forum_read` resolves the right `*Read`
  wrapper.
- The salvage engine, parameterized on `ForumActionBatch`, repairs the 27B's
  dominant corruption classes (unescaped quote, tail-bracket) exactly as it
  does for the research `ActionBatch`.
- The research union is **unchanged** (13 members; no forum-only type leaks
  into it) — no regression from the salvage refactor.
- The full §13.2 catalog (27 room-local types) has a typed extra-forbid
  payload model; SOC-3 interim event names are gone.
- A forum control mutation can emit a secondary event (advancing `room_seq`)
  in the same transaction; stop/archive emit both facts.
- `research`/`debate` lifecycle UNCHANGED (full suite green, no regressions).

## GATE

- **ruff (canonical, backend/):** `uv run ruff check .` → All checks passed;
  `uv run ruff format --check .` → 182 files already formatted.
- **mypy (canonical, backend/):** `uv run mypy src/agora` → Success: no issues
  in **100** source files (99 + the new `core/forum_actions.py`).
- **Full canonical suite (dev DB 127.0.0.1:5435, `soc1`):** `uv run pytest
  tests/` → **2182 passed / 18 deselected** (baseline 2120 + 41
  `test_forum_actions.py` + 21 `test_contracts.py` catalog parametrize). No
  regressions.
- **SOC-4 unit gate** (`tests/unit/test_forum_actions.py`, ADR-0061 §8):
  41/41 — 13 forum types parse (JSON + dict), `forum_read` discriminated
  union, salvage unescaped-quote + tail-bracket repair (forum model), the
  model-parameterized case (the same broken doc is schema-valid under the
  forum model and rejected under the research model), research union
  regression (13 members unchanged, no forum-only leak), and the
  `forum_action_allowed` policy gate.
- **SOC-3 integration** (`tests/integration/test_forum_soc3.py`): 12/12 — all
  assertions reconciled to §13.2 names + secondary-event assertions.
- **Salvage contract (documented in the gate test):** the unescaped-quote
  repair *escapes* content quotes (keeps them as string content — the JSON
  becomes valid; it does NOT delete them), and a repaired value must still
  satisfy the model (e.g. an enum field is rejected if the repaired content
  is not a valid enum value). `salvage_batch` returns `object | None`; callers
  `isinstance`-narrow.

Verdict: **PASS** — forum agent action union (schema v2) + full §13.2 event
catalog verified on the pure core layer without :8090; research union
regression unchanged. Mode stays `mode_not_enabled` until SOC-G2 (machinery
behind `AGORA_SOC_FORUM_ENABLED`, default off).
