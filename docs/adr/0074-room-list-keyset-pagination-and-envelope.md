# ADR-0074 — Room-list keyset pagination + house envelope (G4: bare-array list)

**Status:** Accepted (2026-11-28, operator standing goal: full audit → fill
gaps, implemented live-verified).

**Context:**

`GET /api/rooms` (`rooms.py` `list_rooms`) was the **only** list endpoint in
the API that returned a **bare JSON array** instead of the house envelope
`{items, next_cursor, has_more}` (activations/claims/posts all use an
envelope). The audit (Part 1, `01-api-surface.md` **G4**, MED) flagged three
concrete spec deviations:

* **No cursor** — the endpoint exposed `limit` (default **200**, max **1000**)
  but no `cursor`/`next_cursor`, so page 2+ was unreachable. §16.2 (line 1256)
  mandates "Pagination defaults to **50**, maximum **500**; explicit cursor
  fields are **opaque and validated**."
* **Spec-deviant limits** — 200/1000 vs the §16.2 50/500 contract.
* **Python-side sort over the full archive** — `list_rooms` loaded *every*
  matching room (12k+ rows with `include_archived=true`) into Python, sorted in
  memory, then sliced. This materializes the whole archive per request.

**Decision:**

Convert `GET /api/rooms` to the §16.2 house contract:

* **Envelope** — response is `{rooms, limit, next_cursor, has_more}`. The key
  is `rooms` (not `items`) to match the existing room-detail naming the
  frontend already renders against.
* **Spec limits** — `limit` default **50**, max **500** (clamped, not
  rejected — §16.2 "maximum 500" is a cap). `limit < 1` → 422 `validation_error`.
* **Opaque + validated cursor** — `?cursor=<room id>` keyset on the sort key.
  The ordering is `(last_activity DESC, id DESC)` where `last_activity` is
  `COALESCE(max(event.created_at), created_at)` — **computed in SQL** (a
  subquery over `room_events`), so the archive is never materialized in Python.
  Page N resumes strictly *after* the anchor row: `sortkey < anchor
  OR (sortkey = anchor AND id > anchor.id)` (the `>` id half because the id
  tie-break is newest-first by id desc, the reverse of activations'
  `created_at,id` desc). `next_cursor` = last returned room id (`null` on an
  empty page); `has_more` is the authoritative stop signal.
* **Cursor validation** — a cursor that is not a UUID returns a stable **422**
  `validation_error` ("cursor must be a room id"), not FastAPI's generic 422 and
  not a 500. A *valid* cursor naming an absent/filtered row resolves to the
  first page (house pattern).

**Frontend:** `client.ts` `listRooms` gains `cursor`/`limit` opts and returns
the new `RoomsPage` interface; a `RoomRow` interface (list surface with
`created_at`/`last_activity_at`/`archived`) replaces the `RoomDetail`
component-derived type in `Rooms.tsx`, which reads `rooms.data.rooms`. The
envelope shape is regenerated into `openapi.d.ts` via `pnpm typegen`.

**Latent G5 fix found by the typegen:** regenerating the OpenAPI surface
exposed that `AgentPatch.require_permission_approval` was declared
`bool = False` (required) rather than `bool | None = None` (optional). The
generated type made it a required field, breaking `AgentDetail.tsx`'s PATCH
call. It is now `bool | None = None` — optional + nullable like every sibling
field; absent / `None` / `False` are all equivalent (no approval). `apply()`
reads it with a `not body.require_permission_approval` truthiness check, so
`None` and `False` behave identically.

**Consequences:**
* `/api/rooms` is now the *last* list to join the §16.2 envelope+cursor family;
  no bare-array list remains.
* The list no longer loads the 12k-row archive per request — SQL does the
  sort, filter, and keyset pagination.
* **Spec-faithful cursor validation (improvement over the house):** §16.2 says
  cursors are "opaque **and validated**." The house reference endpoints
  (`activations.py`, `claims.py`) do `where(id == cursor)` with **no**
  pre-validation, which 500s on a malformed (non-UUID) cursor — a latent bug.
  This endpoint returns a clean 422 instead. The house 500 is left unfixed
  here (out of scope for G4) and noted for a follow-up hardening pass.
* `last_activity_at` in the row stays `null` for a room with no events (the
  frontend's "Last activity" column relies on that); only the *sort key* falls
  back to `created_at`, and that is a separate column so the row is unaffected.

**Verification (live, against the running dev API on :8400):**
* Default page → `{rooms, limit, next_cursor, has_more}`, 3 rooms in
  `last_activity` desc order.
* `limit=2` over 3 rooms → `has_more: true`, `next_cursor` = 2nd row id;
  following the cursor → page 2 (1 room, `has_more: false`). Zero overlap.
* `limit=9999` → 200 (clamped to 500). `limit=0` → 422.
* Malformed cursor (`not-a-uuid`) → 422 `validation_error` "cursor must be a
  room id". Valid-but-absent UUID → first page.
* Deterministic test `test_rooms_list_pagination_envelope_and_cursor`
  (test_api.py) seeds 4 rooms and asserts page sizes, no overlap, and the
  `has_more`/`next_cursor` sequence. Backend: mypy clean (111 files), ruff
  clean, 49/49 across `test_api`+`test_openapi_contract`+`test_gpu_t72`.
  Frontend: 283/283, typecheck + lint clean.
