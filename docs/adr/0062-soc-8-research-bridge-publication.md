# ADR-0062 — SOC-8: research authorization + launch bridge + publication (§11/§12)

**Status:** Accepted (self-verified against the SOC-8 task-packet acceptance
tests + `make check` gate, 2026-11-26; operator policy: continue through every
phase gate, record verdict, roll decisions into the next digest).
**Date:** 2026-11-26
**Source contract:** SOC 1.0 §11 (exact operator-authorized research launch)
and §12 (publication), per ADR-0061 §15 row 9 (the research bridge is the
`hybrid` feature of base spec §1.4 row 143).
**Branch:** `task/SOC-8-research-bridge` (from `main` at SOC-7 merge `3da0e55`).

## Context

SOC-7 landed the proposal/ballot machinery (a RECOMMENDED proposal is the only
launchable input). SOC-8 adds the bridge that turns a RECOMMENDED proposal into
a CHILD research/debate room, and the path that publishes a committed child
synthesis back into the origin forum. The bridge is the `hybrid` room mode,
gated on `AGORA_SOC_HYBRID_ENABLED` (SOC-G4) — NOT the SOC-G2 forum flag, which
gates `open_forum`.

The governing anti-stale-approval threat (SOC-11 fixture 12) drives the whole
design: an approval UI cannot re-resolve a proposal at confirmation time
without trusting whatever the client re-sends, so the server must freeze the
EXACT launch payload at challenge time and refuse any drift at confirmation.

## Decisions

### D1 — two-step exact authorization (sub-slice 8b, `5b0ed17`)

`ResearchAuthorizationService` (services/research_authorizations.py):

- **Challenge** (draft): resolves the exact payload from live rows (agent ids
  + pinned profile versions, child mode, roles, brief, budget, grants,
  publication policy, origin snapshot seq, expiry) and stores it + its
  SHA-256 (`canonical_payload_sha256`) on a `research_challenges` row. No
  room-local event — a pending draft is not protocol history; idempotency is
  the `effect_receipts` row + the partial unique index (one `pending`
  challenge per (proposal, version)).
- **Confirm**: RE-resolves the exact payload against live rows and compares the
  SUBSTANTIVE fields (`launch_payload_drift`, excluding wall-clock `expires_at`
  and provenance `origin_snapshot_seq`). Drift or a proposal-version change
  transitions the challenge out of `pending` (as a SEPARATE committed fact —
  the authorization transaction rolls back, the challenge's expiry must
  survive) and denies with `launch_payload_drift`. Only a byte-identical
  re-resolution creates the `research_authorizations` row (state `pending`).
- Revoke + calendar-time expiry are the terminal authorization states
  (deterministic, no model call).

### D2 — the launch is a dedicated multi-room primitive (8c, `44fa98f`)

`MutationService.execute` locks ONE room and emits ONE primary event at that
room's next seq; the §11.2 launch spans TWO rooms (origin `research.launched` +
child `room.created`/`run.started`) in one atomic, replay-safe commit. So
`execute_multi_room` (MultiRoomRequest/CorrelatedEvent) is the new primitive:
canonical locks (system_state → rooms in stable id order), one receipt, an
ordered list of room-local events each advancing its own room's sequence, one
commit.

`ResearchLaunchService.launch` consumes a PENDING authorization:

- §11.2 preconditions under lock: PENDING + unexpired auth, child mode ∈
  {research, debate}, global kill hold, §14.2 composition re-validation
  (agents enabled, roles valid, role mix legal for the child mode).
- **Preallocated stable child ids** (`new_id()` persisted on the launch row
  BEFORE any child write): a replay (same effect key + input) recreates the
  SAME child room/run ids — no orphaned room on retry. The launch row's FK
  columns bind at step 10, after the Room/Run rows exist; the replay result
  carries the stored receipt's original ids (fresh `new_id()` values are
  discarded).
- Child: Room (running) + Run (FRAMING, budget envelope + §11.6 deadlines +
  config snapshot carrying launch_id/publication_policy) + room/run members +
  §11.3 known-forum exposure per (launch, agent) + operator framing post. The
  authorization is consumed in the same commit.
- **§11.5 machine codes** (`composition_invalid`, `mode_not_enabled`,
  `kill_in_progress`, `authorization_terminal`, …) are module constants on the
  returned `DomainError.details`; a launch failure is a RETURNED denial + a
  SEPARATE committed `failed` launch row + `research.launch_failed` on the
  origin room; the authorization is NOT consumed (stays pending until
  expiry/revocation).
- Post-commit FRAMING seed + frame-accepted transition: best-effort protocol
  runtime (mirrors `start_run`); a failure must not fail the committed launch.

Model fix: the soc8a preallocated columns are `UUID` in the DB — the ORM
mapped them as `str` (VARCHAR), which asyncpg rejects; mapped as
`UUID(as_uuid=False)` to match.

### D3 — publication is a frozen-manifest projection (8d, this commit)

`ResearchPublicationService` (services/research_publication.py), two
operator effects, both replay-safe through `MutationService.execute`:

- **`approve_publication(launch_id, artifact_id)`**: revalidates the SOURCE at
  approval — launch `launched`, the artifact belongs to the child run and is a
  committed synthesis (`complete`/`partial`), the frozen publication policy ≠
  `none` — then freezes ONE immutable `research_publications` record: a
  deterministic manifest (the projection) + its SHA-256, state `pending`, +
  `research.publication_approved` on the ORIGIN room (where the result is
  published back into). One record per (launch, artifact) — the partial unique
  is the authority.
- **`publish_result(publication_id)`**: the server authors the `research_result`
  post from the FROZEN `manifest["body"]` (NOT by re-deriving from the live
  artifact — a post-approval artifact change must not slip past the approval),
  binds it as `origin_post_id`, flips the record to `published`, +
  `research.result_published` on the origin room.

The manifest projection (never the raw child artifact, never a model call):
question, supported + contested findings (statement + provenance refs),
material objections (the synthesis's engaged objection ids resolved against the
child-run claims, with disposition + rationale), evidence gaps + open
questions, resource uncertainty (`runs.uncertain`), and frozen provenance
(child room/run, artifact id/state/referenced seq, origin snapshot seq read
from the immutable authorization's launch payload). The post body is a pure
function of the manifest, so approve → publish is deterministic and the
§7.2 replay is exact.

`research_result` is a SERVER post kind (`core.social.SERVER_POST_KINDS` — an
agent action can never create it) but was missing from the live `post_kind`
enum (the shared `posts` table is written by both the research protocol's eight
kinds and the forum's server-origin kinds). Migration `soc8d` adds the value
(`ALTER TYPE … ADD VALUE IF NOT EXISTS`, transaction-safe since PG 12, guarded
idempotent per the soc1/soc8a convention); the ORM enum gains the matching
member.

## Consequences

- The bridge is fully fail-closed until SOC-G4: `AGORA_SOC_HYBRID_ENABLED`
  defaults to False and the mode gate RAISES (house SOC-7 convention) before
  any DB lookup; every other pre-transaction denial is RETURNED.
- SOC-8 adds NO benchmark surface (§23: it is the social launch bridge; the
  v6 round-of-record `45dea27` stands). Dev-DB-testable without :8090
  (system-side + pure accounting + deterministic projection, 0 model calls).
- Gates (per house rules): ruff (110) + ruff format + mypy (package `agora`,
  106 files) clean; targeted integration on dev DB :5435 — 8b 10/10, 8c 4/4,
  8d 5/5, plus mutations + schema + social-core + event contracts re-green
  (121 in the combined run, 117 contracts). Full ~90-min canonical replay only
  on release close / explicit request.
- Migration head is now `soc8d` (dev DB applied + verified: `research_result`
  present in `agora.post_kind`).
- ADR-0061 §15 row 9 (SOC-8) is closed by this ADR; SOC-9 (accounting
  consumers cutover) is next in the SOC ladder.

## Related

ADR-0061 (SOC-0.2 amendment package — Option A supersedes ADR-0039),
ADR-0059 (run-start frame-accepted race — the child FRAMING seed path),
base spec §7.1-7.3 (canonical locks + replay), §11 (launch), §12 (publication),
§13.2 (event catalog: `research.publication_approved`,
`research.result_published`), §14.2 (composition), §23 (reproducibility).
