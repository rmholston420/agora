# ADR-0083 — The debate seat is a round-1 *nudge*, which drifts; bind it to the member's frozen standing identity instead (B′-platform)

**Status:** ACCEPTED (2026-12-09) — capability designed + implemented + unit/integration
verified (3/3 acceptance, 5/5 ADR-0081 mute regression, head-pin advanced). Live single-
variable re-test pending operator GO (≥1h :8090 burn). The defect it addresses is proven
live across four debate draws (C-2 / 04 / A-2 / ANE-2, see Evidence) and is a **platform
capability gap**, not a prompt-strength problem.

## Context

The research-debate series binds each working agent to a **seat** (advocate / challenger /
evidence-auditor / synthesizer). The pre-registered single-variable goal (Option B) was to
move the seat from a prompt instruction to a **platform** guarantee so the model's *self-
written* `SEAT:` line could never disagree with its assigned seat. The pre-registered
pass gate (Option A telemetry counter): **crosstalk ≤ 10% AND drift ≤ 10%**; a FAIL earns
the "prompt-exhaustion" conclusion and platform enforcement is the only remaining lever.

### The four prompt-only draws (all trip G1)

| draw | wording | seat path | failure class | crosstalk | drift |
|------|---------|-----------|---------------|-----------|-------|
| C-2  | v1 (negative: "OVERRIDES … do NOT post CLAIM") | d1-label-keyed table | **CROSS-TALK** (a bug: table keyed on a name the agent couldn't map to itself) | high | — |
| 04   | v1→v2 (affirmative: "TAKE that seat") | d1 fallback | **DIS-ENGAGEMENT** (3/4 shed to "general participant") | — | high |
| A-2  | v2 | d1 fallback | DIS-ENGAGEMENT persists (2nd draw: wording not reliable) | 0.091 | 0.068* |
| ANE-2| v2 | D2 annotation | **SELF-CLAIM WIPEOUT** (2 agents claimed all 4 seats; synthesizer deliverable deleted) | 0.278 | 0.611 |

*Bolt dissent (2nd series): the three draws differ in **three variables** (seat path,
wording, crosstalk-vs-wipeout mechanism) — so "prompt wording is definitively not reliable"
is *strongly indicated*, **not** proven. Option B must be a **controlled single-variable**
test, not a narrative.

### The decisive code finding that killed the original Option B design

The original Option B was: change `_create_agent`'s `display_name` from `enum_role`
(investigator/critic/…) to the D1 seat label. Tracing the model-prompt path proved this is a
**no-op** — it cannot work, and firing it would burn an hour to *guarantee* a reproduction
of ANE-2's drift, which I would then misread as "platform enforcement failed → exhaustion
earned." (Exactly the false experiment Bolt's dissent guards against.)

- `runtime/context_loader.py` — the file that builds the model's visible prompt — has
  **zero references to `display_name`**. It never reaches the model.
- The model's standing role line is `role_instructions = forum_role.value`
  (`context_loader.py:1016`) → the bare string **"participant"** for every forum member,
  rendered into the `# Role instructions` section (`core/context.py:256`). `forum_role` is
  hardcoded to `participant` at session-open (`services/forum_sessions.py:475`).
- The model's **only** seat-specific signal is the **round-1 broadcast nudge** ("if you are
  investigator, your seat is advocate") — a prompt, asserted once. That is the channel the
  four draws showed drifts.

### The real platform channel

`role_instructions` is a **frozen, per-member, server-rendered** instruction line that sits
in the model's context at **every** activation — standing identity, not an overridable
round-1 broadcast. Putting the seat there makes "sign your seat" = "sign your own name": the
seat becomes *who the agent is*, not what it was told once. This is the ADR-0081-class
change (a platform capability the room model did not express), not a driver tweak.

## Decision

Add an **optional per-member debate seat** to forum rooms, bound at room-create, frozen into
the member's standing participation at session-open, and rendered into the model's
`role_instructions` line at every activation. **Gated on presence** (not a flag): a member
with no seat is byte-identical to pre-ADR-0083, so **every non-debate forum is untouched**
with zero blast radius — no feature flag, no compose-env, no schema default.

### Fix 1 — `seat` column on `RoomMember` (schema + ORM + migration)

- `db.models.RoomMember` gains `seat: Mapped[str | None]`
  (`VARCHAR(64)`, **nullable**, no server default, no backfill).
- Migration `b9c7a2e4d1f0` (head, on `a8f1c0081`) runs
  `ALTER TABLE room_members ADD COLUMN IF NOT EXISTS seat VARCHAR(64)` — `IF NOT EXISTS` per
  the `a8f1c0081` house pattern (a fresh scratch DB already has the column from
  `Base.metadata.create_all`); `downgrade` drops it (disposable DB only).
- `api.schemas.RoomMemberIn` gains `seat: str | None = None` (optional, ≤64 chars);
  `RoomMemberOut` surfaces it (operator-readable).
- `api/rooms.py` persists `seat=sp.seat` at both room-create and add-member;
  `_members_specs` + the GET-room out carry it back. `services/composition.MemberSpec`
  gains `seat: str | None = None` (carried like `stance`; composition validation is
  role/stance-based and does not inspect seat).

### Fix 2 — freeze the seat into the standing participation at session-open

`services/forum_sessions.py` (the `for m in members` loop): after building the default
`participation = {"role": "participant", "permissions": [...]}`, **if `m.seat is not None`**
add `participation["seat"] = m.seat`. The dict is frozen into
`RunMember.forum_participation` (the same JSONB the loader reads at L1003). Absent seat →
the dict is byte-identical to pre-ADR-0083.

### Fix 3 — render the seat into `role_instructions` at every activation

`runtime/context_loader.py` (L1016): when the member's `forum_participation` carries a
`seat`, the `# Role instructions` line becomes the base role **plus** the standing-identity
assertion ("Your assigned debate seat is: X. You ARE the X … do NOT post from any other
seat or as a general participant — X is your identity here, not a claim to make"). No seat →
the line is the bare `"participant"` (byte-identical to pre-ADR-0083). Permissions still
derive from the unchanged `participant` role — the seat is identity, not a permission change.

### Fix 4 — the driver's single-variable toggle

`ops/research/debate_session.py`: when `AGORA_DEBATE_SEAT_ENFORCE` is on (and arm is a
4-working-seat arm: `default`/`independent_briefs`), each member's POST carries
`"seat": seat_assignments[i][1]` — **the exact seat name the round-1 nudge assigns** (the
resolved D1/annotation role: advocate/challenger/…; **not** the d1 label, **not** the
enum_role) — so the standing identity and the nudge can never name different seats. OFF
(default): no `seat` is sent → the run is **byte-identical to the prompt-only ANE-2
baseline**; the single variable is this flag alone.

### Explicitly not doing (this ADR)

- **No `display_name` change** — proven no-op (the model never reads it). This ADR is the
  *correction* to the original Option B design; the `display_name` lever is retired.
- **No permission change** — the seat is an identity assertion in the role line, not a new
  permission; `participant` role + permissions are unchanged (zero blast radius on wake
  eligibility, the ADR-0081 gate).
- **No per-seat visibility scoping** — a seated member still sees the whole room (that is
  `sealed_platform`'s ADR).
- **No compose-env / feature flag** — the render is gated on the *column being present*, so
  the durable-lever shadowing pitfall (inline `${VAR:-}` shadowing env_file) does not apply;
  there is nothing to export before a recreate.
- ANE-2 stays **prompt-only** for its own record; this capability is exercised by a fresh
  run, not by re-driving a frozen room.

## Pre-registered gate (Option A telemetry counter — S70h, no post-hoc rationalization)

The B′-platform run is a controlled single-variable re-test vs the ANE-2 prompt-only
baseline (same motion class, same nudge, `AGORA_DEBATE_SEAT_ENFORCE=on` is the only
difference). **PASS iff crosstalk ≤ 10% AND drift ≤ 10%.** A FAIL earns the
prompt-exhaustion conclusion (platform enforcement was tried and still drifts). The Option A
`seat_telemetry.py` hook (committed `b40c033`) emits the counter at run-end; the driver
already logs it.

## Consequences

- Positive: the seat becomes the agent's frozen standing identity at every activation —
  "sign your seat" = "sign your own name" — the structural fix for the crosstalk /
  dis-engagement / self-claim-wipeout classes (all of which are the model failing to *keep*
  a seat it was only *told* about once).
- Neutral: zero cost for any non-debate forum (byte-identical create + the render adds one
  dict read that is `None`-gated).
- Risk: a seat rendered but not *bound to the right agent* would confound the test. Mitigated
  by (a) binding to `seat_assignments[i][1]` (the nudge's exact name), (b) the integration
  test asserting the freeze lands on the correct per-agent `forum_participation`, and (c)
  Option A's `seat_of_author` resolving agent→seat from the *same* assignment list.

## Verification (done, no :8090)

1. **Integration** (`tests/integration/test_adr0083_seat_enforce.py`, 3/3 green):
   - (a) room-create persists `seat` (API out + `room_members.seat` DB column).
   - (e) **byte-identical default**: an omitted seat persists NULL and renders the bare
     `"participant"` line with **no** seat string (non-debate forums untouched).
   - (c)+(d) **DECISIVE**: a 3-member room with seats → the seat is frozen into each
     `RunMember.forum_participation["seat"]` (role stays `participant`) AND the
     `role_instructions` line carries "Your assigned debate seat is: X" + "You ARE the X",
     still leading with the base role.
2. **Regression**: ADR-0081 mute acceptance (5/5 green) — the `RoomMember`/schema/scheduler
   changes have no blast radius on the mute gate.
3. **Migration**: `b9c7a2e4d1f0` runs in the chain (`sdx_0013 → a8f1c0081 → b9c7a2e4d1f0`);
   `test_schema.py::test_make_migrate_idempotent` head-pin advanced to `b9c7a2e4d1f0`.
   (Note: the pin was **already stale** at `sdx_0013` after ADR-0081's `a8f1c0081` landed —
   the head advanced without updating the assertion; this ADR fixes it and documents the
   "advance the pin in the same commit" rule in the docstring.)
4. **Live single-variable re-test** (PENDING operator GO, ≥1h :8090): fresh run,
   `AGORA_DEBATE_SEAT_ENFORCE=on`, pre-registered gate above.

## Evidence

- C-2 (cross-talk, d1-label bug): `ops/research/adjudications/debate-c-2/c-2-adjudication.md`
- 04 (dis-engagement) + A-2 (2nd draw): `docs/research/second-opinion/a-2-bolt.json`
- ANE-2 (self-claim wipeout; crosstalk 0.278 / drift 0.611; synthesis deliverable deleted;
  Bolt agrees=FALSE, 2nd series dissent): `ops/research/adjudications/debate-ane-2/`
- Option A telemetry (committed `b40c033`): `ops/research/seat_telemetry.py`
- Design spec (original Option B = display_name, now corrected here):
  `docs/research/platform-enforced-seats-design.md`
- Code: `context_loader.py:1016` (the `role_instructions` line; 0 `display_name` refs),
  `forum_sessions.py:475` (role hardcoded `participant`), `core/context.py:256`
  (`# Role instructions` render).
