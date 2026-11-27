# SOC-10 — social API/UI: wiring the forum surface + event-catalog completeness

**Owner:** Charles (operator: Lama). **Source contract:** ADR-0061 §15
amendment row 10–11 (line 62): "social API/UI (27 new routes: `/forums`,
proposals, ballots, research-launches) + room-local `forum.*` event families
+ API contract tests + event-catalog completeness."

**Status:** ✅ COMPLETE (closed 2026-11-26 by ADR-0064). Sub-slices — 10a:
forum session reads + scope-report route; 10b: proposals + ballots routes;
10c: research authorization/launch routes; 10d: publication routes +
event-catalog completeness test; 10e: UI (forum console panels) + OpenAPI
regen. 10f: ADR-0064 close.

**Progress:** 10a DONE (`bf1ae4b`, 9/9 integration + 47/47 regression). 10b
DONE (`fb9c22a`, 13 proposal+ballot routes; 8/8 integration + 55/55
regression; ruff/format/mypy clean). 10c DONE (7 research
authorization/launch routes; 5/5 integration + 60/60 regression;
ruff/format/mypy clean). 10d DONE (4 research publication routes +
event-catalog completeness standing gate `test_event_catalog_soc10.py`;
5/5 integration + 97/97 catalog unit; broad integration regression 116/116
green; ruff/format/mypy 107 files clean; the catalog gate was proven to fail
on an injected uncataloged emission). 10e DONE (UI: `client.ts` 24 social
methods + `forum-console/` panels + `RoomDetail` integration + OpenAPI
regen 59 paths/37 schemas; pnpm lint/typecheck clean, `pnpm test` 33 files /
267 tests pass).

## Context — what exists vs what SOC-10 ships

SOC-3→SOC-8 built the ENTIRE social service layer, and all five services are
already constructed on `app.state` (main.py L139–143):

| Service (app.state) | Methods | Wired to anything? |
|---|---|---|
| `forum_sessions` | `create_session`, `close_session`, `can_renew` | `create_session` via POST /runs (rooms.py L715); `close_session` + controls via room commands (stop/resume/archive/unarchive) |
| `forum_controls` (module fns) | `forum_room_summary`, `apply_stop/resume/archive/unarchive` | control applies wired; `forum_room_summary` **orphaned** (its own docstring: "SOC-10 surfaces it") |
| `proposals_ballots` | `create/submit/revise/withdraw_proposal`, `open_ballot`, `cast/withdraw_ballot_vote`, `cancel/close_ballot`, `get_proposal`, `get_ballot_state` | **ORPHANED — no caller** (verified by grep across src/) |
| `research_authorizations` | `create_challenge`, `confirm_challenge`, `revoke_authorization`, `get_authorization` | **ORPHANED** |
| `research_launch` | `launch`, `get_launch`, `launches_for_authorization` | **ORPHANED** |
| `research_publication` | `approve_publication`, `publish_result`, `get_publication`, `publications_for_launch` | **ORPHANED** |
| `budgets.scope_report` (pure fn) | single-row non-additive report (SOC-9) | **ORPHANED** |

So SOC-10 is the **first and only wiring** of this service layer to the
operator-facing API. The 33 social event families (forum.*, proposal.*,
ballot.*, research.*, subscription.*, reaction.*, thread.*, note.*,
budget.scope.*) have ALREADY landed with SOC-3→8 — ADR-0061's "27 event
types, none exist today" was the SOC-0.2 *planning* figure, superseded as the
families landed slice-by-slice. What remains for "event-catalog completeness"
is the **catalog test** (every `EVENT_PAYLOAD_MODELS` key has a payload model
with fields matching its emission, and every emitted type is cataloged) —
SOC-9's note that `budget.scope_*` was missing from the catalog was already
fixed.

**Agent-side action appliers are a SEPARATE slice** (house note since SOC-5:
"Forum agent execution (appliers + dashboard): SEPARATE"). SOC-10 exposes the
operator surface only; the agent action path (`submit_proposal` etc. as model
actions) is NOT part of this slice.

## Route table (the SOC-10 surface)

All routes go in one new module `api/social.py` (`APIRouter(tags=["social"])`),
registered in main.py next to the other routers. Reads are plain GETs;
mutations require `Idempotency-Key` (§16.2) via `common.require_idempotency_key`
+ `guard_idempotent`/`store_command_receipt` (the commands.py pattern).
`DomainError` returns (house convention for service denials) flow through the
global handler → stable `{code,message,details?}`; missing rows are 404.
`mode_enabled()` checks stay in the services (they raise `mode_not_enabled`).

### 10a — forum session reads (3 routes)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/rooms/{room_id}/forum` | `forum_room_summary` — derived status, archive/renewal-hold state, active/last session run ids, thread count |
| GET | `/api/rooms/{room_id}/forum/renewal` | `forum_sessions.can_renew` — advisory "may this room start the next session" (reasons + blockers) |
| GET | `/api/rooms/{room_id}/scope-report` | `scope_report` projection over the room's scope rows (room + session rows for the active/last session; agent rows per participating agent) — non-additive per SOC-9 |

Session START/STOP/ARCHIVE/UNARCHIVE need NO new routes: start = POST /runs
(existing, L715), stop/resume/archive/unarchive = room commands (existing,
commands.py L684+). Renewal is scheduler-driven (SOC-4) with `renewal_hold`
controls already reachable via stop/archive.

### 10b — proposals + ballots (11 routes)

| Method | Path | Service |
|---|---|---|
| POST | `/api/rooms/{room_id}/proposals` | `create_proposal(run_id=active-session, agent_id, payload)` — operator-submitted proposal (the agent applier is the separate slice) |
| GET | `/api/rooms/{room_id}/proposals` | list (query: state, agent_id) |
| GET | `/api/rooms/{room_id}/proposals/{proposal_id}` | `get_proposal` |
| POST | `/api/rooms/{room_id}/proposals/{proposal_id}/submit` | `submit_proposal` |
| POST | `/api/rooms/{room_id}/proposals/{proposal_id}/revise` | `revise_proposal(payload, rationale, expected_version)` |
| POST | `/api/rooms/{room_id}/proposals/{proposal_id}/withdraw` | `withdraw_proposal(rationale)` |
| POST | `/api/rooms/{room_id}/proposals/{proposal_id}/ballots` | `open_ballot(duration_seconds?)` |
| GET | `/api/rooms/{room_id}/ballots/{ballot_id}` | `get_ballot_state` (tally view) |
| POST | `/api/rooms/{room_id}/ballots/{ballot_id}/votes` | `cast_ballot(agent_id, choice, rationale, expected_vote_revision)` |
| POST | `/api/rooms/{room_id}/ballots/{ballot_id}/votes/{agent_id}/withdraw` | `withdraw_ballot_vote` |
| POST | `/api/rooms/{room_id}/ballots/{ballot_id}/close` (+ `/cancel`) | `close_ballot` / `cancel_ballot(rationale)` |

`run_id` resolves from the room's ACTIVE forum session (`_nonterminal_forum_session`
pattern); a room with no active session gets a clean `room_not_in_state`.
Ballot paths resolve `run_id` the same way the service does internally
(`_room_id_for_ballot` inverse).

### 10c — research authorization + launch (5 routes)

| Method | Path | Service |
|---|---|---|
| POST | `/api/rooms/{room_id}/research/challenges` | `create_challenge(proposal_id, spec)` — §1.5 addendum: authorization = operator confirmation of a submitted proposal's research envelope |
| POST | `/api/rooms/{room_id}/research/challenges/{challenge_id}/confirm` | `confirm_challenge` (returns the authorization) |
| GET | `/api/rooms/{room_id}/research/authorizations/{authorization_id}` | `get_authorization` |
| POST | `/api/rooms/{room_id}/research/authorizations/{authorization_id}/revoke` | `revoke_authorization` |
| POST | `/api/rooms/{room_id}/research/authorizations/{authorization_id}/launch` (+ GET `/launches`, GET `/launches/{launch_id}`) | `launch` / `launches_for_authorization` / `get_launch` |

### 10d — publication (3 routes) + catalog completeness

| Method | Path | Service |
|---|---|---|
| POST | `/api/rooms/{room_id}/research/launches/{launch_id}/publications/approve` | `approve_publication(artifact_id)` |
| POST | `/api/rooms/{room_id}/research/publications/{publication_id}/publish` | `publish_result` |
| GET | `/api/rooms/{room_id}/research/launches/{launch_id}/publications` (+ `/publications/{id}`) | `publications_for_launch` / `get_publication` |

Plus the **event-catalog completeness test** (unit): every key in
`EVENT_PAYLOAD_MODELS` instantiates its payload model from a fixture dict;
every event type emitted anywhere in `src/` (grep the `event_type=` literals)
is a catalog key. This makes "event-catalog completeness" a standing gate, not
a one-time audit.

### 10e — UI + OpenAPI ✅ DONE

Frontend: `client.ts` gains the social namespaces (forum/proposals/ballots/
research); the forum console gains panels for proposals, ballots (tally),
research lifecycle, and the scope report. pnpm lint/typecheck/test. OpenAPI
types regenerated (`generated/openapi.d.ts`).

**Built (10e):**
- `frontend/openapi.json` + `frontend/src/api/generated/openapi.d.ts` —
  regenerated via `scripts/export-openapi.py` + `pnpm typegen`: **59 paths /
  37 schemas** (was 34/34, stale from Nov 22). All 25 social paths present.
- `frontend/src/api/client.ts` — 24 social wire methods + `export interface`
  wire shapes (flat `api` object, house pattern; social routes return
  untyped `dict` so shapes live here): forum `summary/renewal/scopeReport`;
  proposals `list/create/get/revise/submit/withdraw`; ballots
  `open/get/castVote/close/cancel`; research `createChallenge/getAuth/confirm/
  revokeAuth/listLaunches/getLaunch/approvePublication/listPublications/
  getPublication/publishResult`.
- `frontend/src/api/events.ts` — the 24 SOC-10 social event families added to
  `EVENT_TYPES` (the catalog must name every emitted type, per its docstring).
- `frontend/src/components/forum-console/{forum-console-model.ts,ForumConsole.tsx,
  ForumConsole.test.tsx}` — NEW. Model file holds query keys (all extend the
  `["social", roomId]` prefix so one invalidation reaches every panel) + the
  `SOCIAL_INVALIDATING_EVENTS` set + state-label maps. Console renders four
  panels: **status** (forum status + renewal eligibility), **scope report**
  (non-additive per-scope rows, room headline), **proposals** (list → detail
  card → submit/withdraw/open-ballot + live ballot tally), **research**
  (challenge→confirm→launch + per-launch publications approve/publish). Wired
  into `RoomDetail.tsx`, rendered only for `mode === "open_forum"`.
- `RoomDetail.tsx` — imports + conditionally renders `<ForumConsole/>` after
  `<Forum/>` for open-forum rooms (members mapped from room data).

**Gate (10e):** pnpm lint clean; typecheck (`tsc -b`) clean; `pnpm test`
**33 files / 267 tests pass** (was 259 before the console + test file).
Console test: status, scope rows, proposal list→card, launch→publications,
live-invalidation refetch (social event → refetch; identical id → no
double-pass; non-invalidating → no refetch).

### 10f — ADR-0064 close ✅ DONE

ADR-0064 (`docs/adr/0064-soc-10-social-api-ui.md`) records the close: the
26-route / 25-path surface (reconciling ADR-0061's "27" estimate), idempotency
(pre-check + post-hoc CommandReceipt), run_id resolution + the code→status map,
research composition + the content-keyed launch replay, the standing
event-catalog completeness gate, the UI (console + client + event catalog),
and the D8 note that the "moderation" family is NOT a SOC-10 deliverable.
Everything was built directly on `main` (no feature branch), so the 10f
"merge" step is a no-op. SOC-10 CLOSED; SOC-11 (capability suite + fault
tests) is next in the ladder.

## Decisions (recorded as made)

### D1 — one `social.py` router module, operator surface only

The agent-side appliers (model actions calling the same services) stay a
separate slice per the house note. Routes are operator-scoped (the auth+CSRF
middleware already authenticates; `Principal(role="operator")` for reads).

### D2 — mutations ride the house idempotency machinery

Every POST calls `require_idempotency_key`, `canonical_json_hash` of the body,
`guard_idempotent` replay check, and `store_command_receipt` inside the
service's effect transaction (the service returns the effect receipt so the
route can store it — if a service does not yet return its receipt, the route
stores an effect-only receipt keyed `social:<kind>:<idempotency_key>`; the
`command_receipts` table is the single uniqueness authority).

### D3 — `run_id` resolution is the room's active forum session

Routes that need `run_id` resolve it from `_nonterminal_forum_session` (the
same helper `forum_controls` uses) and 409 `room_not_in_state` when absent.
The route never trusts a client-supplied `run_id` for forum-scoped mutations
(the room's session IS the run).

### D4 — scope-report is a read-only projection, non-additive

`GET /scope-report` reads the scope rows via `scope_report(row)` (SOC-9's
single-row helper) over the room's room-scope row + each participating
session/agent scope row, and returns them as a list of entries + the room row
as the headline. No summation across nested scopes (SOC-6 invariant).

### D5 — the "moderation" event family is NOT a SOC-10 deliverable

The ADR-0061 catalog comment says "moderation (SOC-10)", but the base spec's
§7.5 catalog has no `moderation.*` row and the amendment package defines no
moderation events (ADR-0061 §16–17 covers API/UI only). The 33 social event
families are already complete. If moderation surfaces later it gets its own
ADR; SOC-10 records this in ADR-0064 rather than inventing event types.

## Scope (out)

- **Agent-side action appliers** (model `submit_proposal`/`cast_ballot`/…
  actions) — separate slice.
- **Moderation event family** (D5 — no spec row to implement).
- **The `soc6s` migration** (still DEFERRED).
- **Any new migration** — all tables already exist (SOC-1 DDL); this is pure
  routing + tests + UI.

## Acceptance

- **Every route returns the service's real output** on the dev DB :5435 (no
  mocks): a forum room can create→submit→open-ballot→vote→close a proposal
  end-to-end over HTTP; a proposal can be challenged→confirmed→launched→
  publication-approved→published over HTTP.
- **Idempotency:** duplicate identical POST → original response (200/201);
  changed body same key → 409; missing header → 422.
- **Denials map to stable codes:** no active session → 409 `room_not_in_state`;
  version conflict on revise/cast → 409; unknown id → 404; mode off →
  422 `mode_not_enabled`.
- **scope-report is non-additive:** a session that spent N tokens shows the
  room row with `spent.tokens == N` (not 4N).
- **Catalog completeness test** passes and would fail if a new emission type
  were added without a catalog entry.
- **UI:** forum console renders proposals + ballot tallies + research
  lifecycle + scope report; pnpm lint/typecheck/test green.
- **Gate:** ruff (110) + format + mypy (package `agora`) clean; integration on
  :5435; base-protocol integration stays green (no behavior change to
  research-protocol runs).

## Files touched

- `backend/src/agora/api/social.py` — NEW: the 22 routes (10a–10d).
- `backend/src/agora/main.py` — register `social_router`.
- `backend/tests/integration/test_social_api_soc10.py` — NEW: HTTP-level
  contract tests (ASGI transport against the real app + dev DB).
- `backend/tests/unit/test_event_catalog_soc10.py` — NEW: catalog completeness.
- `frontend/src/api/client.ts` + `frontend/src/api/events.ts` +
  `frontend/src/components/forum-console/` (NEW: model + console + test) +
  `frontend/src/routes/RoomDetail.tsx` — 10e. `frontend/openapi.json` +
  `frontend/src/api/generated/openapi.d.ts` regenerated.
- `docs/adr/0064-soc-10-social-api-ui.md` — the ADR (at close).

## Sub-slice order

10a (forum reads — smallest, establishes the module + house pattern) → 10b
(proposals+ballots, largest) → 10c (authorization+launch) → 10d (publication
+ catalog test) → 10e (UI + OpenAPI) → 10f (ADR-0064 + status + merge).
