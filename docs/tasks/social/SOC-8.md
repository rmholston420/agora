# SOC-8 — research authorization + launch bridge + publication (§11/§12)

**Status:** COMPLETE — (8a) `02dc5e7`, (8b) `5b0ed17`, (8c) `44fa98f`, (8d) committed this slice. SOC-8 §11/§12 fully implemented + gated.
**Branch:** `task/SOC-8-research-bridge` (from `main` at SOC-7 merge `3da0e55`)
**Depends on:** SOC-1 (tables), SOC-4 (event catalog), SOC-6 (scope ceilings), SOC-7 (proposals)

## Scope (SOC 1.0 §11/§12, ADR-0061 §15 row)
- **§11.1** exact, immutable, operator-authorized launch payload — two-step
  approval (challenge → confirm) with SHA-256 drift detection.
- **§11.2** the launch transaction: consume an authorization → create a CHILD
  research/debate room + run + members + exposure rows + budget envelope in ONE
  atomic, replay-safe transaction, preallocating stable child IDs before
  retry-sensitive work. Emits `research.launched` (origin room) +
  `room.created`/`run.started` (child room).
- **§11.3** immutable known-forum exposure per (launch, agent).
- **§11.5** stable machine error codes for launch failure (authorization is
  NOT consumed on failure).
- **§12** publication: operator-approved manifest → server-authored
  `research_result` post (purpose-specific projection, never a raw child
  artifact; provenance: child run/artifact/snapshot, contested findings,
  material objections, evidence gaps, resource uncertainty).

## Design decisions (spec-faithful; ADR row to be written at close)
1. **Two-step challenge (new `research_challenges` table, migration soc8a).**
   The approval UI / API cannot re-resolve a stale proposal, so the server
   resolves the EXACT launch payload from the submitted proposal at CHALLENGE
   time (resolved agent IDs/profile-versions/roles, child mode, run budget,
   brief, publication policy, expiry) and stores it + its SHA-256. CONFIRM
   re-resolves against live rows and only proceeds when the recomputed SHA
   equals the stored one (otherwise a `payload_drift` denial forces a fresh
   challenge). This is the "stale approvals" threat mitigation. Single-use:
   the partial unique index keeps one `pending` challenge per (proposal,
   version); a revision supersedes it.
2. **Authorization row is the exact payload** (`research_authorizations`,
   SOC-2 table, unchanged): created only from a confirmed challenge; the
   launch tx (§11.2) reads `launch_payload` + `payload_sha256` verbatim.
   State `pending → consumed | revoked | expired` (terminal on any of the
   latter). `consumed_launch_id` back-references the launch.
3. **Launch tx is a DEDICATED primitive, not a plain `MutationService.execute`
   call.** `execute()` locks ONE room + emits ONE primary event at that
   room's next `room_seq`. The launch spans TWO rooms (origin
   `research.launched` + child `room.created` at seq 1 + child `run.started`)
   in one atomic transaction. So it is a new method alongside
   `MutationService.execute` that: locks origin+child(+system) in canonical
   order, checks the idempotency receipt (replay returns the stored result —
   §7.2), runs the §11.2 preconditions, PREALLOCATES the child room/run IDs
   (`new_id()` persisted on the launch row before any child write), creates
   the child room/members/run/exposures/envelope, emits the 3 correlated
   events across the 2 rooms, and commits once. On failure it marks the launch
   `failed` + emits `research.launch_failed` and does NOT consume the
   authorization (it stays pending until expiry/revocation).
4. **§11.5 machine codes** are module constants (the event payload is a
   `BoundedText`, not an enum): e.g. `composition_invalid`, `mode_not_enabled`,
   `kill_in_progress`, `child_room_collision`. Launch-failed is a RETURNED
   `DomainError` (uniform surface), NOT a raise.
5. **§12 publication** is a separate service method: `approve_publication`
   (revalidates source visibility/classification at approval; one immutable
   manifest+hash per publication record; emits `research.publication_approved`)
   then `publish_result` (server authors the `research_result` post from the
   committed child synthesis artifact; emits `research.result_published`).
   The projection is deterministic — never the raw artifact, never a model call.

## Sub-slices (committable, gated)
- **(8a) migration + models + pure core** — DONE (`02dc5e7`). soc8a (hybrid
  enum value + `research_challenges` + preallocated child-ID columns), ORM
  `ResearchChallenge` + `ResearchLaunch` prealloc, schema suite re-asserted
  (head `soc8a`, 70 tables). 35/35 schema.
- **(8b) authorization service** — `services/research_authorizations.py`:
  `create_challenge`, `confirm_challenge` (SHA drift gate), `revoke`, `expire`,
  reads. Emits `research.authorization_{created,revoked,expired}`. Unit +
  integration (dev DB, 0 model calls).
- **(8c) launch transaction** — the cross-room atomic primitive in
  `services/mutations.py` (`MutationService.execute_multi_room` +
  `MultiRoomRequest`/`CorrelatedEvent`) + `services/research_launch.py`
  (`ResearchLaunchService.launch`): §11.2 preconditions (PENDING+unexpired auth,
  child-mode gate, global kill hold, §14.2 composition under lock), preallocated
  stable child IDs persisted before child writes, child room/run/3×room+run
  members/3×known-forum exposures/budget envelope + deadlines, 3 correlated
  events (research.launched on origin; room.created seq1 + run.started seq2 on
  child), authorization consumed, ONE commit. §11.5 machine codes; a failure is
  a RETURNED denial + a separate `failed` launch row + `research.launch_failed`
  (auth NOT consumed). Preallocated UUID model fix (soc8a columns are UUID).
  Integration (dev DB :5435, 0 model calls): happy path, §7.2 replay idempotent
  (same ids, no second room), terminal-auth machine-code failure. DONE.
- **(8d) publication** — `services/research_publication.py`
  (`ResearchPublicationService`): `approve_publication` (revalidates the source
  at approval — launch launched, artifact belongs to the child run, frozen
  publication policy ≠ `none` — then freezes ONE immutable manifest + SHA-256,
  state `pending`, emits `research.publication_approved` on the origin room) →
  `publish_result` (server authors the deterministic `research_result` post from
  the FROZEN manifest body — never the live artifact, never a model call — binds
  `origin_post_id`, state `published`, emits `research.result_published`). The
  projection carries the frozen provenance (child run/artifact/origin snapshot
  from the auth), supported + contested findings, material objections (resolved
  from the child-run claims), evidence gaps + open questions, and resource
  uncertainty. `research_result` is a SERVER post kind (`core.social`, an agent
  can never create it) — added to the live `post_kind` enum by migration
  `soc8d`. Integration (dev DB :5435, 0 model calls): happy path (approve →
  publish, catalog-valid events, exact frozen body), §7.2 replay idempotent
  (approve + publish), denials (artifact_wrong_run, publication_policy_forbids).
  DONE.

## Gate (per house rules)
ruff (110) + ruff format + mypy (src) + targeted integration (dev DB :5435,
0 model calls) + a canonical-suite re-run of the schema/mutation suites.
Full ~90-min canonical replay only on release close / explicit request.
Dev worker must be down before any integration run (shared :5435 race).

## §23 note
SOC-8 adds NO benchmark surface (it is the social launch bridge). The v6
round-of-record (`45dea27`) stands; SOC-8 does not touch the research protocol.
