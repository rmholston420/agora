# ADR-0077: GUI redesign for non-technical users (plain language + Expert mode)

**Status:** Accepted
**Date:** 2026-11-30
**Deciders:** Charles (operator directive: the GUI should be usable by a
non-technical user — redesign discussed 2026-11-30 ~17:00)

## Context

The GUI was built operator-first: raw `Rooms` table, jargon everywhere
(`debate`/`independent` modes, `running`/`paused` status, frame JSON,
claim ledger, budget bars, raw SSE event stream), and a 5-section room
wizard. A non-technical user cannot tell what a discussion is doing,
cannot create one without knowing the architecture, and sees operator
internals on every page.

Constraint: e2e and unit tests are `data-testid`-keyed (not text-keyed),
so visible wording can change freely; a few text pins existed
(`t42-room-flow.spec.ts` nav/empty-state, `RoomDetail.test.tsx`
"Room not found") and were updated in the same commits.

## Decision

Phase the redesign on `task/gui-redesign` (one commit per phase), all
frontend-only, no API/migration changes:

* **P1** (`965b594`) — Single vocabulary module `lib/plain.ts`
  (pure, unit-tested): `plainStatus`, `plainMode`, `plainTerm`,
  `roomBlurb`, `relativeTime`. Nav renames: Rooms→Discussions,
  Agents→Participants. `Rooms` rewritten as a dashboard of cards
  (title, kind chip, plain status chip, one-line blurb); raw values
  preserved in `title` attributes. `RoomDetail` shows a plain status
  chip alongside the raw `room-detail-status` (t45 pins the raw).
* **P2** (`be775c3`) — Chat-style timeline: semantic tone classes
  (`tone-*`) on post bubbles by kind, stance chips on members,
  colored left rail per post kind.
* **P3** (`0efaaaa`) — RoomWizard reduced to 3 steps ("What are you
  discussing?" / "Who's participating?" / "Framing & start"), mode
  choices as radio cards with plain-language `MODE_DESCRIPTIONS`;
  same state, same mutations, same testids.
* **P4** (`9fefa30`) — Global Expert-mode toggle in the nav
  (`stores/ui`, zustand persist, key `agora-ui`, **defaults to
  plain**). Expert-only surfaces in `RoomDetail`: BudgetBars,
  RunSummaryCard, raw Frame JSON, ClaimLedger, raw event Stream.
  Human surfaces (title + plain status, members + stance, forum
  timeline, composer) render in both modes.

## Rationale

* Plain language by default, operator detail on demand — the same
  screen serves both audiences; nothing is deleted, only gated.
  A technical operator's Expert preference persists across reloads.
* One vocabulary module means the jargon→plain mapping is testable in
  isolation and is the single place P4 (and any future rebranding)
  touches.
* Gating by `data-testid`-preserving render conditions keeps the e2e
  contract intact; the e2e specs reference `budget`/`claim` only as
  API JSON keys, never the gated testids (verified by grep).

## Consequences

* A non-technical first user sees: a card dashboard, a 3-step wizard,
  a chat-style timeline, and a discussion page with no operator
  internals. Hovering any plain chip shows the raw value.
* `RoomDetail.test.tsx` opts into Expert mode in its harness (it
  exercises the operator surfaces); a new P4 test pins the plain
  view's invariants (forum/members/composer kept,
  event-log/frame/run-summary hidden, live toggle works).
* Deferred (not in this ADR): toast notifications, skeleton loaders,
  animated live updates — the "visual language" follow-up; and
  expert-gating the Settings/Models surfaces, which are operator
  pages by design and left as-is.

## Follow-up (2026-11-30): production polish pass (commit `e25bab1`)

Operator feedback: the P1–P4 result was functionally right but looked cheap.
Researched 2025–26 production dark-dashboard practice (Linear / Vercel /
Sentry class — elevation via surface luminance, whisper-thin
semi-transparent borders, one saturated accent, deliberate variable type)
and rebuilt the visual system:

* **Tokens** — `:root` rewritten as a semantic token set: surfaces are
  luminance steps (`--bg #0a0c10 → --surface #12161c → --surface-2/3`)
  so elevation comes from lightness, not 1px solid gray borders (the
  classic "cheap" tell); borders are `rgba(255,255,255,0.05–0.14)`;
  one blue accent in a desaturated system; desaturated,
  luminance-boosted semantic colors; radii/shadow/timing tokens.
* **Type** — Inter Variable (Linear's `cv01`/`ss03` features) + JetBrains
  Mono for data/metrics, bundled via `@fontsource-variable`
  (self-hosted — no network dependency); a real 11.5–20px scale,
  uppercase tracked section labels, tight h1 tracking, tabular numerals.
* **Interaction** — real `:focus-visible` rings, hover/active states,
  120–160ms transitions, quiet scrollbars, `prefers-reduced-motion`
  honored globally; posts animate in; designed empty state with a CTA.
* **Layout** — new `page-head` pattern (title + one-line description
  left, tools right, hairline divider) applied to all six pages; nav is a
  52px blurred sticky bar with a brand mark; chips became flat
  dot+label pills; budget bars got gradient fills. The last jargon
  holdout was removed (Agents h1 → "Participants").

Anti-slop self-audit (the 10 tells): ≈1/10 — the only borderline tell is
the post left-rails, which are semantic (mapped to post kind by
`kindTone`), not decoration. Surface commitment: Monitor (glanceable
state) + Configure (wizard) — no hero composition.

Evidence: `pnpm lint` + `pnpm typecheck` clean; `pnpm test --run`
318/318 (37 files); live DOM verification (CDP :9222) of dashboard
(50 cards on the new surfaces, Inter Variable, 20px/640/-0.36px h1),
discussion detail (plain chip, forum visible, raw stream hidden in plain
mode), and the 3-step wizard. E2E note: the t42 "agents list" step fails
on the shared dev stack because `GET /api/agents` does not resolve
(page renders "loading…" forever) — proven environmental by a valid
A/B (pre-polish `Agents.tsx` fails identically) and by the fact that the
Agents change is header-only (no query-hook touch).
