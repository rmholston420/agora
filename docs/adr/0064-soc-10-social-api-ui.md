# ADR-0064 — SOC-10: social API/UI — wiring the operator surface + event-catalog completeness

**Status:** Accepted (self-verified against the SOC-10 task-packet acceptance
tests + the gate below, 2026-11-26; operator policy: continue through every
phase gate, record verdict, roll decisions into the next digest).
**Date:** 2026-11-26
**Source contract:** ADR-0061 §15 row 10–11 (line 62): "social API/UI (27 new
routes: `/forums`, proposals, ballots, research-launches) + room-local
`forum.*` event families + API contract tests + event-catalog completeness"
— plus base spec §16.2 (endpoint table), §7.5 (event catalog), §17 (UI).
**Branch:** `main` (SOC-10 was built directly on `main` at the SOC-8/SOC-9
merge `50ea09d`; no separate feature branch — the 10f "merge" step is a
no-op).

## Context

SOC-3 through SOC-8 built the **entire social service layer** (the five
services on `app.state`: `forum_sessions`, `forum_controls`,
`proposals_ballots`, `research_authorizations`, `research_launch`,
`research_publication`) plus SOC-9's scope-ledger accounting. **No HTTP route
exposed it, and no UI consumed it.** The operator surface for a `forum_session`
room did not exist: there was no way to read a forum's status/scope-report,
create a proposal, open a ballot, cast a vote, challenge a recommendation into
a research launch, or approve + publish a research result — over HTTP.

SOC-10 is the wiring: the operator-scoped API surface for all five services,
the room-local `forum.*` event families the console invalidates on, a standing
event-catalog completeness gate, and the frontend forum console. ADR-0061
deliberately keeps this as one task (rows 10–11) so the API, the event
catalog, and the UI cannot drift apart.

## Decisions

### D1 — one `social.py` router module, operator surface only

All 26 routes live in `backend/src/agora/api/social.py`, registered in
`main.py` under the `/api/rooms/{room_id}` + room-scoped research paths.
Auth is the **global middleware guard** (`auth.py`: bearer/cookie on every
`/api` path) — there is no per-route auth. Each service is **self-contained**:
every mutation runs its own `MutationService` transaction internally, so a
route is a thin adapter (auth + idempotency preamble → service call →
`asdict(result)` + receipt store). The agent-side action appliers (the model
calling `submit_proposal`/`cast_ballot`/… actions) are a **separate slice**
(SOC scope-out) and are NOT part of this ADR.

### D2 — the route surface is 26 routes / 25 paths (reconciling the "27")

The actual, verified surface (from the regenerated OpenAPI, all room-scoped,
no top-level `/api/forums`):

| sub-slice | routes | paths |
|---|---|---|
| 10a forum reads | 3 | `GET /forum`, `GET /forum/renewal`, `GET /scope-report` |
| 10b proposals + ballots | 12 | `GET/POST /proposals`, `GET /proposals/{id}`, `POST …/revise`, `…/submit`, `…/withdraw`, `…/ballots`; `GET /ballots/{id}`, `POST /ballots/{id}/votes`, `…/votes/{agent}/withdraw`, `…/close`, `…/cancel` |
| 10c authorization + launch | 7 | `POST /research/challenges`, `GET /research/authorizations/{id}`, `POST …/launch`, `POST …/revoke`, `POST /research/challenges/{id}/confirm`, `GET /research/launches`, `GET /research/launches/{id}` |
| 10d publication | 4 | `POST /research/launches/{id}/publications/approve`, `POST /research/publications/{id}/publish`, `GET /research/launches/{id}/publications`, `GET /research/publications/{id}` |

ADR-0061's "27 new routes" was a planning estimate; the reconciled count is
**26 (path, method) routes across 25 unique paths** (`/proposals` carries both
GET + POST). The reconciliation is recorded here rather than papered over.
The 10a/10b/10c/10d sub-counts sum to 26 (3 + 12 + 7 + 4).

### D3 — idempotency: pre-check + post-hoc CommandReceipt

Every POST calls `require_idempotency_key`, a `canonical_json_hash` of the
body, a `guard_idempotent` replay pre-check, and `store_command_receipt` inside
the service's effect transaction. **API idempotency is the pre-check + a
post-hoc CommandReceipt** — the service-level replay is NOT sufficient on its
own: `create_proposal`'s content-keyed idempotency returns an EMPTY
`proposal_id` on a replayed identical body, so a client replaying would get a
valid 201 with no id. The API receipt (keyed on the idempotency key) is the
single authority: a duplicate identical POST returns the original response; a
changed body under the same key → 409; a missing header → 422.
`_idempotency_preamble` returns a 3-tuple `(JSONResponse | None, str, str)`.

### D4 — `run_id` resolution + the code→status map

Routes that need `run_id` resolve it as the room's **active forum-session run**
(`_resolve_launch_payload` / `_nonterminal_forum_session`) and 409
`room_not_in_state` when absent — a route never trusts a client-supplied
`run_id` for forum-scoped mutations (the room's session IS the run). The
service `DomainError` codes map to stable HTTP statuses: `permission_denied`→403,
`mode_not_enabled`→422, `room_not_in_state`→409, `not_found`→404,
`validation_error`→422, `idempotency_conflict`→409. (House convention: the
mode gate RAISES the `DomainError`; all other pre-transaction denials RETURN
it.)

### D5 — research composition + the content-keyed launch replay

Research composition is **1 investigator + 1 auditor + 1 synthesizer** (NO
critic, NO chair) — `validate_launch_payload` (structure only, at challenge
time) + `validate_composition` (role mix, at launch time). A **second launch of
an already-consumed authorization is a content-keyed REPLAY** (201,
`replayed: true`, same child) — NOT a 403. This mirrors the house idempotency
machinery: the authorization is a one-shot capability, and re-presenting the
identical launch is a replay, not a re-dispatch.

### D6 — the event-catalog completeness gate is a standing test, not an audit

`tests/unit/test_event_catalog_soc10.py` (97 tests) is two-directional:
(1) every `EVENT_PAYLOAD_MODELS` key instantiates from a fixture (no dangling
catalog entry); (2) every `event_type=` literal emitted anywhere in `src/` is a
catalog key ∪ a frozen allowlist. The 51 distinct emitted literals are 40
cataloged + 11 non-room-catalog (5 `config.*`, 3 `phase.*/run.closure`, 2
`room.member_*`, and 1 `''` config-scope sentinel that is EXCLUDED from the
scan — it is the "no room event" placeholder at `research_authorizations.py:279`,
not an emission). The gate was **proven** to fail: injecting a synthetic
`forum.new_thing` emission made the test fail with the correct diagnostic;
removing the probe restored 97/97. This is a guardrail, not a one-time audit.

### D7 — the UI: forum console + client social methods + event catalog

`client.ts` gains the 24 social wire methods + `export interface` wire shapes
(flat `api` object, house pattern; the social routes return untyped `dict` so
the shapes live in `client.ts`). `events.ts` gains the 24 SOC-10 social event
families (the catalog must name every emitted type, per its own docstring).
The NEW `forum-console/` renders four panels — status + renewal, the
**non-additive** scope report (SOC-6 invariant: the room row is the headline;
nested scopes are never summed), proposals → detail card → live ballot tally,
and the research lifecycle (challenge → confirm → launch → per-launch
publications approve/publish) — wired into `RoomDetail.tsx`, rendered only for
`mode === "open_forum"`. The room stream's social events are the
live-invalidation signal (REST stays authoritative; a replayed event can never
double-insert) — the house `Forum` pattern. OpenAPI was regenerated
(59 paths / 37 schemas, was 34/34 stale) + `openapi.d.ts` typegen.

### D8 — the "moderation" event family is NOT a SOC-10 deliverable

ADR-0061's catalog comment says "moderation (SOC-10)", but the base spec's §7.5
catalog has no `moderation.*` row and the amendment package defines no
moderation events (rows 10–11 cover API/UI only). The 33 social event families
are already complete. If moderation surfaces later it gets its own ADR; SOC-10
records this here rather than inventing event types.

## Consequences

- The operator surface for a `forum_session` room exists end-to-end over HTTP
  on the dev DB :5435 (no mocks): create → submit → open-ballot → vote → close
  a proposal; challenge → confirm → launch → approve → publish a research
  result. The base protocol is untouched — a `research_protocol` run behaves
  exactly as before (no behavior change).
- **No new migration** — all tables already exist (SOC-1 DDL); this is pure
  routing + tests + UI.
- SOC-10 adds **no benchmark surface** (§23: it is the operator API/UI wiring;
  the v6 round-of-record `45dea27` stands). Dev-DB-testable without :8090
  (system-side HTTP + pure accounting, 0 model calls).
- The mode gate is still **fail-closed**: 10c/10d mutation routes return 422
  `mode_not_enabled` by default (SOC-G4 `AGORA_SOC_HYBRID_ENABLED` off); 10f's
  G2 gate (`open_forum` → `mode_not_enabled`) stays until G2 is accepted.
- Gates (per house rules): ruff (110) + ruff format + mypy (package `agora`)
  clean; integration on dev DB :5435 — 27/27 SOC-10 HTTP-level (10a 9, 10b 8,
  10c 5, 10d 5); the catalog-completeness standing gate 97/97 (proven to fail
  on an injected uncataloged emission); broad integration regression 116/116
  green (10a–10d + SOC-9 + base API + superset). Frontend (10e): pnpm lint
  clean, `tsc -b` clean, `pnpm test` 33 files / 267 tests pass. Full ~90-min
  canonical replay only on release close / explicit request (house MCL-friction
  rule).
- ADR-0061 §15 rows 10–11 (SOC-10) are closed by this ADR. The SOC ladder
  next: SOC-11 (capability suite + fault tests). SOC commits on `main`:
  `bf1ae4b` (10a), `fb9c22a` (10b), `fb8f36d` (10c), `e5d5af8` (10d), `6a939c4`
  (10e), and this ADR (10f).

## Related

ADR-0061 (SOC-0.2 amendment package — rows 10–11 = SOC-10; the "27 routes" the
surface reconciles to 26), ADR-0062 (SOC-8 research bridge — the publication
10d wires over), ADR-0063 (SOC-9 scope-ledger cutover — the source of the
non-additive `scope_report` the 10a scope-report route reads), base spec §7.5
(event catalog), §16.2 (endpoint table), §17 (UI), §23 (reproducibility).
