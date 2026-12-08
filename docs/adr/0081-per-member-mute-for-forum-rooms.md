# ADR-0081 — Forum rooms are open/symmetric: no per-member mute, so a "cost baseline" ballast seat hijacks the working role

**Status:** ACCEPTED (2026-12-08) — capability designed; implementation + unit
test + surgical deploy + EXP-1 manifest v2 re-pre-registration follow in the
same wave. The defect is proven live (two independent canary runs, see
Evidence) and is a **product capability gap**, not a prompt or config issue.

## Context

EXP-1 (the "Experiment Required" arm study behind motion 02) needs a
**cost baseline**: the minimal room whose token cost bounds the
`default`/`independent_briefs` arms, so the frozen decision rule's
compute clause can fire (`adopt if … AND CR < 1.5`, CR = arm tokens /
baseline tokens). The pre-registered baseline was `single_agent` (1 seat).

**`single_agent` is platform-impossible.** `open_forum` (the mode the driver
uses) requires 3–6 members (`services/composition.py:72`), and *every* valid
room mode requires ≥3 members (research 3–6, open_forum 3–6, debate 5–6;
`independent` is not a valid mode at all, `composition.py:43`). A 1-seat room
cannot exist. Zero GPU burned — the 422 fires at room create, before framing.

**The 3-seat substitute (`cost_baseline`) fails for a second, deeper reason.**
Amendment A1 replaced the baseline with a 3-seat room: 1 working seat
(synthesizer) + 2 "silent ballast" seats, to satisfy the ≥3 floor while
keeping the working procedure single-seated. Two independent canary runs both
failed the pre-committed **F5** gate the same way:

- **Attempt 1** (run `01a25414`, A1 role-block design, 8.4 min / 14 calls):
  `observer-1` posted "Sole working seat (synthesizer) — Round 1 position"
  and "SYNTHESIZER — ROUND 2: VERIFICATION REPORT" — it adopted the visible
  working role.
- **Attempt 2** (run `01a25422`, A2 per-seat addressing, 11 min / 17 calls):
  the per-seat `[TO observer-1]` affirmative one-line task was confirmed on
  the wire in the nudge log, yet `observer-1` still posted a 6,719-char
  "Synthesizer — Round 1 Position", ignoring both the seat block and its own
  addressed instruction.

**Root cause — open/symmetric forum, no per-member mute.** Agora rooms are
open participation forums. `RoomMember` carries only
`protocol_role` + `initial_stance`; there is **no mute / non-acting flag**
(`db/models.py:442`). `RoomMemberIn` is `extra="forbid"` (no `can_post`). A
nudge is a **room-wide attention intent** (`author_agent_id=None`,
`api/commands.py`). When a seat is woken it has no way to be *told it is not
the actor*, so it defaults to grabbing the visible role/task. A negative
instruction ("stay silent") and an affirmative per-seat task
("post exactly one line") both lose to the more specific round task.

**This is the same failure class as C-3** (an instruction cannot override
role identity), **but not fixable the way C-3 was.** C-3's defect was a
driver-known seat→role mapping (fixed by deterministic assignment). Silencing
a woken member is a **platform capability** the room model does not express —
the same class as `sealed_platform`'s per-seat visibility scoping (its own
ADR territory). Two canary failures with two *independent* suppression
mechanisms settle that this is not a prompt-strength problem.

## Decision

Add a **per-member mute** to forum rooms: a boolean on `RoomMember` that
excludes the member from social wake eligibility. Minimal, additive,
fail-closed; a room created without mutes is byte-identical to today.

### Fix 1 — `muted` flag on `RoomMember` (schema + ORM + migration)

- `db.models.RoomMember` gains `muted: Mapped[bool]`
  (`Boolean, NOT NULL, server_default=FALSE`).
- Alembic migration adds `room_members.muted BOOLEAN NOT NULL DEFAULT
  FALSE` (plain column add — transaction-safe; `downgrade` drops the column
  only on a disposable DB, matching the enum-add precedent ADR-0003).
- `api.schemas.RoomMemberIn` gains `muted: bool = False`. This is an
  **opt-in** flag: every existing room-creation call that omits it behaves
  exactly as before. `RoomMemberOut` surfaces it (operator-readable).
- `api/rooms.py` room-create persists `muted=sp.muted` (the same loop that
  writes `protocol_role`).

### Fix 2 — gate the flag at the wake-eligibility point (the single chokepoint)

`runtime/social_scheduler.py::_agent_eligible` is the per-agent, NO-model
eligibility gate that decides whether a woken seat may be activated
(§7.2/§7.3; already enforces `agent_disabled`, `independent_run_exclusion`,
cooldowns, causal breakers). It receives `room` + `run` but not the
`RoomMember` row. Add one lookup: `select(RoomMember.muted).where(
room_id, agent_id)` → if `muted` is true, `return False, "member_muted"`.

- Placement: after the `agent is None / not enabled` check (a disabled agent
  is rejected first — the mute is the *room-level* analog), before the
  cooldown/circuit-breaker block (a muted seat should not consume or be
  affected by cooldown accounting).
- The reason string `member_muted` is machine-readable and auditable, same
  shape as the existing reasons. A muted member is still *present* in the
  room (member count, role composition, and the ≥3 floor all hold) — it is
  simply never woken, so it never posts, never consumes tokens, and never
  grabs a role.

### Fix 3 — EXP-1 `cost_baseline` arm re-pre-registered against the capability

The `cost_baseline` arm now creates the 3-seat `open_forum` with
`muted=True` on the 2 ballast seats (synthesizer + 2 muted observers). The
working seat runs the identical single-seating procedure as before
(`COST_BASELINE_NUDGES` unchanged). The A1/A2 prompt-based suppression
directives are **retired** — the mute is the platform guarantee, so the
F5 "ballast may post ≤1 line/round" relaxation reverts to **ballast posts
0** (structurally impossible while muted). This is **amendment A3**,
pre-registered before any re-run (not post-hoc tuning): the pilot's scientific
payload is unchanged; only the *mechanism* of the baseline's silence is
replaced by the capability this ADR adds.

### Explicitly not doing (this ADR)

- No per-seat *visibility* scoping (a muted member still *sees* the room —
  it just is not woken). Visibility isolation is `sealed_platform`'s ADR.
- No mute of the framing actor / synthesizer — mutes are only meaningful on
  non-actor ballast; the driver only mutes the ballast seats.
- No runtime un-mute endpoint in this wave (the flag is set at room create;
  a live toggle is additive later if needed). Fail-closed: default is
  `muted=False`.

## Consequences

- Positive: `cost_baseline` (and any future minimal-cost arm, e.g. a
  3-seat `single_agent`-equivalent) becomes achievable; the F5 role-grab
  class is eliminated structurally rather than by prompt strength; muted
  seats are auditable (a `member_muted` eligibility rejection, not a silent
  absence).
- Neutral: zero cost for any room that does not set `muted` (byte-identical
  create + the one extra `RoomMember` lookup is only reached in the wake
  path, where the membership is already in scope).
- Risk: a mute that is set but not honored would silently inflate the
  baseline. The gate sits in the single chokepoint that *all* social wakes
  pass through, and a unit test asserts a muted seat is ineligible while an
  unmuted one is not (below), so the risk is caught at test time, not in the
  pilot.

## Re-pre-registration (amendment A3)

`ops/research/exp1/manifest-pilot.json` v2:
- `baseline_arm` remains `cost_baseline`, but the arm's contract is now
  "1 active seat + 2 **muted** ballast seats" (was "prompt-suppressed
  ballast"). The 3 baseline cells (B-5 / IE-2 / A-5 × `cost_baseline`) are
  re-frozen with the new contract.
- Amendment A3 block records timestamp + rationale + the two F5 evidence
  runs (`01a25414`, `01a25422`) + the capability this ADR adds.
- New `sha` over the re-frozen manifest. `frozen: true` restored.
- The 5 non-baseline content cells (B-5 / IE-2 / A-5 ×
  `default` + `independent_briefs`) are unchanged — their MES/SC contract
  never depended on the baseline; the baseline only supplies the CR
  compute clause, which is now computable again.
- `PILOT-CRITERIA.md`: F5 reverts to "ballast posts **0**" (structurally
  enforced by the mute, not by prompt); F1–F4 unchanged.

## Verification plan

1. **Unit:** `_agent_eligible` returns `(False, "member_muted")` for a
   `muted=True` `RoomMember` and `(True, None)` for `muted=False`, with all
   other gates cleared (disabled-agent, independent-run, cooldown, breaker
   stubbed). Asserts the mute is a *room-level* gate, independent of the
   agent-level `enabled` flag.
2. **Unit:** room-create with `RoomMemberIn(muted=True)` persists
   `RoomMember.muted=True`; omitted `muted` persists `False` (byte-identical
   to pre-ADR-0081 for existing callers).
3. **Migration:** `alembic upgrade head` adds the column; a fresh
   `room_members` row defaults `muted=False`.
4. **Live canary (the re-registered B-5 `cost_baseline` cell, the cheapest
   insurance):** 3-seat `open_forum`, 2 seats muted. Gate: **ballast posts
   0** across all 3 rounds (F5 now structural); working seat produces the
   round positions; run completes with a token count that becomes the CR
   denominator. If a muted seat posts even once, the gate is not honored and
   the pilot stops (fail-closed) — this is the exact F5 assertion, now
   enforced by the platform instead of by prompt.

## Evidence

- Attempt 1 transcript: `ops/research/adjudications/exp1/B-5-arm-cost_baseline/attempt-1-f5a-fail/`
  (run `01a25414`; observer-1 role grab).
- Attempt 2 transcript: `ops/research/adjudications/exp1/B-5-arm-cost_baseline/attempt-2-f5a-fail/`
  (run `01a25422`; A2 on the wire, observer-1 6,719-char role grab).
- `single_agent` 422: `open_forum requires 3-6 members (got 1)` at room
  create (zero GPU — framing never reached).
- Code: `db/models.py:442` (no `muted`), `api/schemas.py:230`
  (`extra="forbid"`), `api/commands.py` (nudge `author_agent_id=None`),
  `runtime/social_scheduler.py::_agent_eligible` (the wake chokepoint),
  `services/composition.py:72` (≥3 floor).
- F5 gate definition + attempt record: `ops/research/exp1/PILOT-CRITERIA.md`.
