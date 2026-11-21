# ADR-0012: Operator notes land in a stable per-room "Operator notes" thread

**Date:** 2026-11-21
**Status:** Accepted (T4.3)

## Context

The §16.2 `message` command is the operator's framing/comment surface. Pre-T4.3
it committed an `operator_note` post with `thread_id = NULL` — a free-floating
post that the forum thread list (`GET /api/rooms/{id}/threads`) could not show,
because §17.3 renders the forum **as a tree of threads → posts** and a
`thread_id IS NULL` post has no place in that tree. The spec-faithful forum view
would silently drop every operator note.

T4.3's live-post acceptance (§20.4: "live fake posts without reload") needs the
`message` command to produce a post that is (a) visible in the thread list and
(b) invalidatable by its own `operator.message` stream event.

## Decision

A `message` command creates the room's stable **"Operator notes"** thread on
demand — a deterministic `uuid5(NAMESPACE_URL, "agora:operator-notes:" + room_id)`
— and files the `operator_note` post under it. The thread is created lazily
inside the command transaction (idempotent: reused if it already exists), so
there is no new REST route and no seeding requirement.

- The thread title is the fixed string `Operator notes`; its identity is
  deterministic per room, so repeated `message` commands append to one thread
  rather than creating one thread per note.
- `operator.message` (room_seq) still fires in the same transaction as before;
  the forum now invalidates on it (§17.3) and REST-refetches, so the note appears
  live without a reload.

## Consequences

- Operator notes are forum-visible (thread list + post view) instead of
  orphaned. No data model change — `Post.thread_id` was already a nullable
  foreign key; the change is in the `message` command applier only.
- A room has at most one "Operator notes" thread (deterministic id), regardless
  of how many `message` commands run.
- `nudge` (the other content command) keeps `thread_id = NULL`: nudges are
  scheduling signals, not forum content, and the spec does not require them to
  appear in the tree.

## Alternatives considered

- **New `POST /api/threads` route** for operator notes — rejected: §16.2 has no
  such route, and a new public surface widens the API contract for what is an
  operator-internal action.
- **Leave `thread_id = NULL` and render a "Loose notes" pseudo-thread in the
  frontend** — rejected: it would make the forum's REST/authoritative view and
  the tree view disagree; §17.3 treats REST as the single source of truth.
