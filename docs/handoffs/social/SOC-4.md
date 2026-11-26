# SOC-4 Handoff — forum agent actions + §13.2 event catalog

**Commit:** branch `task/SOC-4-forum-actions-events`, merged to `main`.
**Gate:** SOC-3 bounded sessions + controls complete (`dda965f`); ADR-0061
§8 SOC-4 row ("forum union parse/repair; research union regression
unchanged"). Pure core layer — **no migration, no :8090**.

**Files:**
- `backend/src/agora/core/forum_actions.py` (NEW, 443)
- `backend/src/agora/core/actions.py` (salvage → model-parameterized)
- `backend/src/agora/core/events.py` (§13.2 catalog rewrite, 27 types)
- `backend/src/agora/services/mutations.py` (`secondary_events` step 6)
- `backend/src/agora/services/forum_sessions.py` (`duration_seconds`,
  start/close events)
- `backend/src/agora/services/forum_controls.py` (close facts +
  `released_hold`)
- `backend/src/agora/api/commands.py` (§13.2 dispatch + secondary_events +
  forum resume routing)
- `backend/tests/unit/test_forum_actions.py` (NEW, 555 / 41 tests)
- `backend/tests/integration/test_forum_soc3.py` (§13.2 name reconciliation)

## What exists now (SOC-4 surface)

**Forum action union (schema v2)** — `core/forum_actions.py`:
- 13 types: 9 forum-only (`publish_post`, `reply_thread`, `set_reaction`,
  `create_proposal`, `cast_ballot`, `change_vote`, `close_ballot`,
  `write_note`, `forum_read`) + 4 shared-by-reference from research.
- `ForumActionBatch` (`schema_version=2`, `summary`, `actions` ≤4,
  discriminated union); `parse_forum_batch(raw)` accepts a JSON **string** or
  a **dict**.
- `forum_read` = discriminated union on a `read` `Literal`, per-name
  `*Read` wrappers.
- Reaction enum (SOC-R02): `useful` / `interesting` / `needs_investigation`.
- Bounds reuse the SOC constants (post/note body, title, tags, mentions).

**Model-parameterized salvage** — `core/actions.py`:
`salvage_action_batch(raw)` → `salvage_batch(raw, model)`. Research passes
`ActionBatch`; forum passes `ForumActionBatch`. Research behavior is
byte-identical (regression-pinned). `salvage_batch` returns `object | None`
— callers `isinstance`-narrow.

**§13.2 catalog** — `core/events.py`: 27 room-local event types, each with a
typed extra-forbid payload in `EVENT_PAYLOAD_MODELS`. SOC-3 interim names
reconciled: kept `forum.session_closed` / `forum.archived` /
`forum.unarchived` / `forum.renewal_held` / `forum.renewal_released`;
removed `session_closing` / `session_summary` / `room_archived` /
`room_unarchived` / `session_resumed`. SOC-4 owns the **contract**; each
type's **emission** lands with its owning slice (SOC-5/7/8/9/10).

**`secondary_events`** — `services/mutations.py`: `MutationRequest` carries
an optional `list[dict]`; `execute()` step 6 emits each as a separate
`Event` row with an advancing `room_seq` in the **same transaction** as the
primary mutation.

## Invariants honored

- **Research union unchanged**: 13 members; no forum-only type leaks in. The
  salvage refactor is behavior-preserving for research (gate test pins it).
- **No migration**: pure core layer; dev DB stays at `soc1`. No :8090 — the
  whole slice verifies on the unit/dev-DB layer.
- **Event payloads not validated at write time** — only at SSE read via
  `validate_event_type_payload`. The catalog is the test contract.
- **Salvage does not delete content**: the unescaped-quote repair *escapes*
  content quotes (JSON becomes valid); a repaired value must still satisfy
  the model (enum fields reject non-enum repaired content).
- Trailing commas are **not** a salvage class (consistent with research
  T-ACT-1); the Pydantic model is the arbiter.

## Tests

`tests/unit/test_forum_actions.py` (41): 13 forum types parse (JSON + dict),
`forum_read` discriminated union, salvage unescaped-quote + tail-bracket
(forum model), the model-parameterized case (same broken doc schema-valid
under `ForumActionBatch`, rejected under `ActionBatch`), research union
regression, `forum_action_allowed` policy gate.

`tests/integration/test_forum_soc3.py` (12): all assertions reconciled to
§13.2 names + secondary-event assertions.

**Gate:** 41/41 unit gate; 12/12 integration; full canonical
**2182 passed / 18 deselected** (baseline 2120 + 41 + 21 catalog
parametrize); ruff check + format (182 files) + mypy (100 files) clean. No
:8090. Dev DB (podman) only — packaged docker stack untouched.

## Open questions / next (SOC-5+)

- **SOC-5** (attention/scheduler): wires `commit_failure`'s live caller (the
  failure-path `forum.renewal_held` is catalog-ready but currently has no
  live caller) + the `social_attention` / wake-item demand loop.
- `db/repo/social.py` repository layer is still the SOC-3 open item — Map F
  `db/repo/` remains an empty package until a slice needs it.
- Mode stays `mode_not_enabled` until **SOC-G2** (`AGORA_SOC_FORUM_ENABLED`,
  default off). The §1.5 SDX addendum remains BLOCKED on SOC-G2 acceptance.
