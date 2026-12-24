# Native debate launch — operator endpoint design (2026-12-23)

Status: DESIGN ONLY. Implementation after the EXP REQ 02 burn lands;
no live-stack changes while the burn runs.

## Goal

Replace `ops/research/launch_debate.sh` (host shell: `docker cp`,
`docker run`, env plumbing, stop-on-disconnect watchdog) with
`POST /api/operator/debate` so Agora launches its own debates.
Science stays outside: motions, briefs (S + planted F), arms, and
scoring remain operator-authored files; the endpoint only transports
and supervises them.

## What already exists

- `ops/research/debate_session.py` is an **HTTP client** of the API:
  creates agents, room, frames, opens the forum session, nudges,
  archives. It touches SQL only for transcript extraction
  (`_sql_exec` / `_sql_rows`).
- `ops/research/debate_arms.py` resolves arm → seat set and loads
  auditor briefs fail-closed (`load_auditor_brief`, sha256 over the
  `.strip()`-ed text).
- `launch_debate.sh` adds: `docker cp` of driver + brief, env
  passthrough (PVID, SEAT_ENFORCE, ceilings, DETACHED), and the
  ADR-0084 stop-on-disconnect watchdog.
- Native gates now exist: `GET /api/operator/preflight`,
  `GET /api/operator/backlog`, `POST /api/operator/drain`
  (committed + pushed; packaged rebuild pending).

## Endpoint contract

`POST /api/operator/debate` (operator auth, same as other operator
routes):

Request:

| field | type | notes |
|---|---|---|
| `motion` | string | motion id, e.g. `"01"` |
| `motion_text` | string | full motion file contents (operator-supplied) |
| `arm` | enum | `default`, `independent_briefs`, `single_agent`, `deep` |
| `profile_version_id` | uuid | seat model version; required |
| `seat_enforce` | bool | default `true`; `false` requires `prompt_only_ok: true` |
| `auditor_brief` | string \| null | brief text; injected only into the `auditor` enum-role seat; hashed server-side |
| `wall_seconds` / `max_activations` / `max_tokens` | int \| null | ceilings; arm defaults apply when null |
| `detached` | bool | default `false` = ADR-0084 stop-on-disconnect; `true` = marked durable case |
| `out_dir` | string | host-visible output dir for state/transcript/metrics |

Response (202): `{launch_id, motion, arm, profile_version_id,
auditor_brief_sha256, ceilings, state_path}`. The launch is
fire-and-supervise: the HTTP call returns once the driver is spawned;
progress lives in the state file, not the response.

## Server-side gates (fail-closed, in order)

1. PVID exists and its profile is usable.
2. Native preflight (endpoint equality + §21.5 tripwire) is `ok`.
3. Backlog `ready_for_burn` is true (nothing queued/running, no
   pending/claimed wakes, no nonterminal run).
4. `seat_enforce` or `prompt_only_ok` (mirrors launcher fail).
5. If `auditor_brief` present: seat_enforce required; brief non-empty
   and ≤ 8000 chars; sha256 recorded in the launch record.
6. Ceilings within arm bounds (deep arm: 25200 s / 200 act / 8M tok).

Any gate failure → 409 with the failing gate named; no driver spawn.

## Supervision + ADR-0084 watchdog (the actual win)

The API spawns `python /tmp/debate_session.py` (packaged copy baked
into the image, replacing the `docker cp` step) as a child process,
tracked by `launch_id` in an in-process registry persisted to the
out_dir state file. A background supervisor task watches:

- Child exit → record final state, archive room (driver already
  archives on success; supervisor archives on unexpected exit).
- **Disconnect semantics**: if `detached=false` and the supervisor
  detects the launch's owning session is gone (process group
  leader exit / explicit `POST /api/operator/debate/{id}/stop`),
  cancel the run — the ADR-0084 stop-on-disconnect policy moves
  from shell into core. `detached=true` preserves pre-ADR semantics
  and is recorded as the marked durable case.
- Ceiling breach → stop, exactly as the driver's own caps.

`GET /api/operator/debate/{launch_id}` returns live status from the
state file; `POST .../stop` is the operator kill switch.

## What does NOT move

- Motion/brief authoring, arm selection policy, scoring
  (`exp_req_02_score.py` stays operator-side).
- Transcript extraction stays in the driver (SQL) until a read API
  for posts is justified by a second consumer.
- `launch_debate.sh` stays as the host fallback until the endpoint
  has one live smoke + one live burn cell behind it.

## Implementation order (post-burn)

1. `backend/src/agora/services/operator_debate.py` — gate chain +
   spawn/supervise registry (pure gate logic unit-tested).
2. `POST/GET/stop` routes in `backend/src/agora/api/operator.py`.
3. Hermetic integration tests with a stub driver (no :8090).
4. Packaged rebuild + smoke (motion 01, 12 activations) + DB check
   that the brief froze only into the auditor seat.
