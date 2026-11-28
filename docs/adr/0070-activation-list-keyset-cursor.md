# ADR-0070 — Activation-list keyset cursor (G3: unreachable page 2+)

**Status:** Accepted (2026-11-28, operator standing goal: full audit → fill
gaps, implemented live-verified).

**Context:**

`GET /api/activations` (activations.py `list_activations`) computed
`has_more` (fetching `limit + 1` rows) but exposed **no cursor/offset
parameter** — so a client that saw `has_more: true` had no way to fetch page
2+. The audit (Part 1, `01-api-surface.md` **G3**, MED) flagged this as a
spec gap: §16.2 defines a 50/500 cursor contract for list endpoints, and the
endpoints that DID implement cursors (`list_claims`, the rooms list) used a
**keyset on the row `id`** (`?cursor=<last id>` → anchor lookup → row-value
comparison → `next_cursor = out[-1].id`, no base64). The activations endpoint
was the inconsistent odd-one-out.

**Decision:**

Add a `cursor` query parameter + `next_cursor` response field to
`GET /api/activations`, matching the house pattern exactly — a keyset on the
row `id`, reversed for the newest-first ordering:

* page 1: no cursor → the `limit` newest rows, `next_cursor = <last row id>`,
* page N: `?cursor=<next_cursor>` → the row strictly **older** than the anchor
  in `(created_at DESC, id DESC)` order — i.e. `created_at < anchor.created_at
  OR (created_at = anchor.created_at AND id < anchor.id)`,
* `next_cursor` always the last returned row's id (`null` on an empty page).

An unresolvable cursor (a row id that no longer exists, or is filtered out)
is treated as "no cursor" → the unfiltered first page, **identical to the
claims endpoint's** behavior (claims.py:63). Frontend `client.ts`
`listActivations` gains the `cursor` opt and `ActivationsPage` gains
`next_cursor` so the surface is consistent with `listClaims`.

**Consequences:**
* Page 2+ is now reachable; `has_more` is no longer a dead signal. The
  endpoint is consistent with the rest of the §16.2 cursor family.
* One extra index-friendly lookup (anchor by primary key) per cursor request;
  no change to the default page-1 path.
* Backward-compatible: the parameter is optional, the response gains a field.

**Verification (live, no mocks):**
* 1 new integration test
  (`test_activations_t44.py::test_list_cursor_pagination`) against the dev DB:
  a room with 3 deterministically-ordered activations pages as [a1,a2] then
  [a3], no overlap, `has_more` flips to `false` on the last page, and an
  unresolvable cursor returns the unfiltered first page.
* 5/5 activations tests + 30 api tests pass; lint + format + mypy clean.
* Frontend: typecheck clean, 283/283 tests pass.
* **Live proof:** the running dev API paged a real 10-activation room as
  pages of 3 → 3 → 3 → 1, **10 distinct ids, zero overlap**, `has_more`
  `true/true/true/false` — every page reached via the prior page's
  `next_cursor`.
