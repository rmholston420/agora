# ADR-0055 — Model-profile routes resolve by id OR unique name

**Date:** 2026-11-25
**Status:** Accepted

## Context

`GET/PATCH /api/model-profiles/{profile_id}` and
`POST /api/model-profiles/{profile_id}/capability-test` took the profile
reference **straight** into a `ModelProfile.id` lookup. The `id` column is
Postgres **UUID-typed**, so any non-UUID reference — an operator (or the
benchmark harness) using the human name `dev-default` — was passed to the
column as a bind parameter and Postgres raised
`operator does not exist: uuid = character varying`. The API returned **500**
for what is semantically a "not found" input.

The benchmark harness hit this on every run and had to work around it by
round-tripping through the list route to resolve the name → id first
(`30cdfcc`). That workaround is correct but pushes the resolution logic out to
the sole client instead of the API that owns the data.

## Decision

Add `_resolve_profile_ref(session, ref)` used by **all three** profile routes
before any lookup or receipt state:

- `ref` parses as a UUID → used as-is (back-compat, zero behavior change for
  id callers).
- otherwise → matched against `ModelProfile.name` (unique by construction —
  create rejects name clashes). A name that matches no profile is a **stable
  404**, not a 500.

Resolution to the canonical UUID happens **before** the idempotency
`effect_key` and `CommandReceipt`, so an id-form and a name-form of the same
profile share one key: a replay of either form returns the byte-identical
original response (§16.2).

## Consequences

- `GET /api/model-profiles/dev-default` now works for operators; the 500 →
  404 on unresolvable refs is the stable machine contract.
- The harness list-route workaround (`30cdfcc`) remains valid and is left in
  place (it is defensive and does not depend on this route's semantics); the
  backend route is now the canonical path for name ergonomics.
- **Live verification:** integration suite
  `test_model_profiles_t86.py` (real `create_app` + real compose Postgres on
  127.0.0.1:5435, TestClient over real HTTP) covers: id back-compat, name →
  same profile, unknown name → 404, unparseable ref → 404, and
  name/id shared idempotency replay. 5/5 green; the adjacent capability + API
  suites (42 tests) show no regression.
- **Packaged-stack deploy is deferred** until the in-flight §23 v3 benchmark
  completes — rebuilding the worker image mid-benchmark would sever the
  live worker the in-progress runs are calling. The route is host-side API
  code (no schema change), so it ships in the next normal rebuild.
