"""Agora research-debate session driver (one motion).

Runs INSIDE the packaged API container (in-process ``create_session`` +
in-container HTTP 127.0.0.1:8400 + in-container DB via its own
AGORA_DATABASE_URL), the same way the §23.1 forum round driver does.

Unlike the §23 round driver (which measures arms x repeats for a benchmark
gate), this driver runs ONE debate session for ONE motion: a fresh 4-seat
open_forum room (defender / challenger / evidence-auditor / synthesizer),
frozen non-binding ceilings, a bounded session driven by the motion's fixed
round protocol (opening -> cross-examination -> closing), stopped to a clean
terminal, then the full visible post transcript pulled out as markdown for
the adjudication artifact.

The motion file (motion text + roles + evidence discipline + round protocol
+ output contract) is copied into the container by the host launcher and
pointed at with ``AGORA_DEBATE_MOTION_PATH``. Its contents become the room
``topic``, so the members' system-visible charter IS the protocol — they
never paraphrase the host dossier, they read the dossier in the room.

No credentials are read here: the operator token + DB URL come from the
container's own environment (``AGORA_OPERATOR_TOKEN`` / ``AGORA_DATABASE_URL``).

Outputs (all under ``AGORA_DEBATE_OUT``):
  - ``<motion>-transcript.md``   the visible post transcript (the adjudication input)
  - ``<motion>-state.json``      the launch record (room/run ids, timings, ceilings)
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid

# EXP-1 ablation arms (debate_arms.py is copied alongside this driver by
# launch_debate.sh). The default run (arm=default) is byte-identical to the
# pre-arms driver; arms differ only in seats + round-1 independence.
import debate_arms
import seat_telemetry

# --- D1 role seats ----------------------------------------------------------
#: The four non-architecture D1 seats, mapped 1:1 onto the 6-value
#: ``ProtocolRole`` enum (the only roles ``normalize_role`` accepts —
#: defender/challenger/etc. would 422). The D1 labels live in the motion
#: file's charter, and the agent HANDLE carries the D1 label so the
#: transcript is readable by seat. (experimental-designer is
#: architecture-debates only, so it is absent here.)
#: (enum role, D1 seat label)
ROLES: list[tuple[str, str]] = [
    ("investigator", "defender"),
    ("critic", "challenger"),
    ("auditor", "evidence-auditor"),
    ("synthesizer", "synthesizer"),
]

#: The fixed 3-round protocol (opening -> cross-examination -> closing). The
#: motion file already carries the full per-role protocol; the nudges are the
#: round transitions that keep the session moving through that protocol.
NUDGES: list[str] = [
    (
        "Round 1 (opening): the room's MOTION, its scope, the four seat "
        "roles, the evidence discipline, and this round protocol are in the "
        "operator FRAMING post above — read it first; it is the authoritative "
        "charter (do not rely on memory). Each seat then states its initial "
        "position on the motion and a confidence level, with independent "
        "research and source-specific claim notes (use live search for the "
        "primary sources and cite them). Each seat also states the strongest "
        "counterargument to its OWN position, and labels its load-bearing "
        "claims as observation / interpretation / speculation."
    ),
    (
        "Round 2 (cross-examination): cross-examine individual claims, not "
        "speeches. The evidence-auditor verifies quotations, chronology, "
        "provenance, and source independence, and flags any post whose "
        "load-bearing claim lacks a checkable citation or conflates "
        "observation with interpretation. Every seat re-states what "
        "evidence would change its conclusion."
    ),
    (
        "Round 3 (closing): the synthesizer posts (a) a layered map "
        "separating the motion's OBSERVATIONS (directly evidenced) from "
        "INTERPRETATIONS (inferences drawn) from SPECULATIONS (untested), "
        "and (b) the split of resolved / unresolved / terminological "
        "disagreements. The defender and challenger post final positions. "
        "Every seat names the strongest surviving alternative and one "
        "concrete next research task. Consensus is NOT required. "
        "Then the synthesizer adds a final section headed "
        "'## Candidate follow-up motions': up to 3 follow-up motions the "
        "series should consider next, EACH as: (i) a single proposed "
        "motion statement (balanced where possible — two testable halves), "
        "(ii) WHY the series needs it, citing which run/post/evidence of "
        "THIS debate triggered it, (iii) the scope boundary the follow-up "
        "must respect (what it must NOT be argued into), and (iv) which "
        "evidence-discipline gate is load-bearing for it. These are "
        "CANDIDATES for the operator to curate — not a request to run "
        "them; do not begin debating any candidate."
    ),
]

#: Non-binding ceilings — identical to the §23.1 forum round (elevated well
#: above the §4.1 defaults so a 4-seat x 3-round session never truncates).
#: 2026-12-12 operator GO (motion-18 short-run un-freeze): the wall is now
#: env-overridable via AGORA_DEBATE_SESSION_WALL_S. UNSET = 10800,
#: byte-identical to the frozen default — the 33/33 seat streak and every
#: prior draw ran with the knob unset. Forwarded by launch_debate.sh only
#: when the operator sets it; orphan_ratio_trial.py short mode sets both it
#: and the activation cap.
SESSION_WALL_S = int(os.environ.get("AGORA_DEBATE_SESSION_WALL_S", "10800") or 10800)
SESSION_TOKENS = int(os.environ.get("AGORA_DEBATE_SESSION_TOKENS", "5000000") or 5000000)
SESSION_ACTIVATIONS = int(os.environ.get("AGORA_DEBATE_SESSION_ACTIVATIONS", "100") or 100)

#: 2026-12-12: the ``deep`` arm (6 seats x 6 rounds) out-runs the 4-seat x
#: 3-round frozen ceilings above, so it carries its own (higher) ceilings.
#: These are read ONLY by the deep arm (see ``_ceilings``) — the default /
#: independent_briefs arms never touch them, so the 33/33 seat streak and
#: every prior draw stay byte-identical. Env-overridable so a run that proves
#: longer can be extended without a code change.
#:
#: 2026-12-12 (Uralic re-fire): 14400s (4h) was set on a 2-3 min/seat
#: assumption. Measured with ``event_wake_recipients_max=6`` at room
#: cap=2: round 1 alone is ~50 min (6 seats serialize 2-at-a-time through
#: the single :8090 slot — room cap=6 buys zero wall time, :8090 is
#: --parallel 1). 6 rounds + final synthesis projects ~5.5-6h with context
#: growth. 25200s (7h) covers worst case; still <8h, so within the
#: no-8h+ GPU-hold rule.
DEEP_WALL_S = int(os.environ.get("AGORA_DEBATE_DEEP_WALL_S", "25200") or 25200)
DEEP_TOKENS = int(os.environ.get("AGORA_DEBATE_DEEP_TOKENS", "8000000") or 8000000)
DEEP_ACTIVATIONS = int(os.environ.get("AGORA_DEBATE_DEEP_ACTIVATIONS", "200") or 200)


def _ceilings(arm: str) -> tuple[int, int, int]:
    """``(wall_s, tokens, activations)`` for ``arm``. Non-deep arms return the
    frozen module constants (byte-identical to every prior launch); the deep
    arm returns its own higher ceilings."""
    if arm == "deep":
        return DEEP_WALL_S, DEEP_TOKENS, DEEP_ACTIVATIONS
    return SESSION_WALL_S, SESSION_TOKENS, SESSION_ACTIVATIONS
# ADR-0080: operator tool grant for every seat in this room. Debate motions
# REQUIRE live web verification (D1 protocol); without a grant every seat's
# web_search is denied and — pre-Fix-2 — the denial was invisible to the model.
GRANT_TOOLS = [t.strip() for t in os.environ.get("AGORA_DEBATE_GRANT_TOOLS", "web_search").split(",") if t.strip()]
ROOM_SOCIAL_TOKENS = 5_000_000
ROOM_SOCIAL_ACTIVATIONS = 100
AGENT_SOCIAL_TOKENS = 5_000_000
AGENT_SOCIAL_ACTIVATIONS = 100
GLOBAL_SOCIAL_TOKENS = 10_000_000

QUIESCE_POLL_S = 20.0
QUIESCE_CAP_S = 2700.0
ACTIVITY_POLL_S = 5.0
ACTIVITY_CAP_S = 300.0


class _Api:
    def __init__(self, base: str, token: str) -> None:
        self.base = base
        self.token = token

    def _req(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method)
        r.add_header("Content-Type", "application/json")
        r.add_header("Authorization", f"Bearer {self.token}")
        if method in ("POST", "PATCH", "DELETE"):
            r.add_header("Idempotency-Key", str(uuid.uuid4()))
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode() or "{}")
            except Exception:  # noqa: BLE001
                return e.code, {}


def _log(msg: str) -> None:
    print(f"[debate {time.strftime('%H:%M:%S')}] {msg}", flush=True)


#: Canonical D1 seat order (matches the D1 charters' "first unclaimed in
#: order: advocate, challenger, evidence-auditor, synthesizer").
D1_SEAT_ORDER: list[str] = [
    "advocate",
    "challenger",
    "evidence-auditor",
    "synthesizer",
]


def _seat_assignment_block(topic: str, seats: list[tuple[str, str]]) -> tuple[str, list[tuple[str, str]]]:
    """C-3 fix (2026-12-08, ANE-1 escalation): deterministic seat assignment.

    Returns (nudge_block, assignments) where assignments is a list of
    (agora_handle, protocol_role) in seat order.

    The open self-claim mechanic ("first post claims the first unclaimed
    seat") races when agents wake near-simultaneously: in ANE-1 one agent
    won all four claim races and held every D2 role; the other agent was
    unseated the whole run (duplicates each time). The driver already knows
    which Agora handle each protocol role belongs to, so it assigns seats
    authoritatively and OVERRIDES any self-claim the charter describes.

    Role resolution: D2 charters annotate each protocol role with its Agora
    seat (``**advocate** (Agora seat: defender)``) — parse those pairs and
    match by the Agora handle. D1 charters (incl. the EXP-1 pilots) use a
    generic "first unclaimed in order" mechanic, so fall back to the
    canonical D1 order matched positionally onto the seat list (the seat
    list's order IS the charter's claim order: defender/challenger/
    evidence-auditor/synthesizer = advocate/challenger/evidence-auditor/
    synthesizer).
    """
    # (protocol role, agora handle) pairs from D2-style annotations.
    ann: dict[str, str] = {}
    handles = [h for _, h in seats]
    for m in re.finditer(r"\*\*([a-z][a-z0-9-]+)\*\*\s*\(Agora seat:\s*([a-z-]+)\)", topic):
        role, handle = m.group(1), m.group(2)
        if handle in handles and role not in ann:
            ann[role] = handle
    lines = []
    assignments: list[tuple[str, str]] = []
    # Deep-arm crosstalk guard (2026-12-12): when the enum_roles are NOT
    # unique (the deep arm has investigator x3, auditor x2), the "if you are
    # {enum_role}" key is ambiguous across seats, so key the row on the UNIQUE
    # seat instead (the model's real identity is its bound seat). When the
    # enum_roles ARE unique (the 4-seat default arm) this is False and the
    # row stays byte-identical to the frozen 33/33 text.
    dup_enum = len({e for e, _ in seats}) != len(seats)
    for i, (enum_role, handle) in enumerate(seats):
        if handle in ann.values():
            role = next(k for k, v in ann.items() if v == handle)
        elif len(seats) == len(D1_SEAT_ORDER):
            role = D1_SEAT_ORDER[i]
        else:
            # Deep arm (2026-12-12): the 6 seats are ALREADY unique and are
            # the seats (advocate-a/b/c, linguistics-auditor,
            # archaeogenetics-auditor, judge). There is no D2 annotation in
            # the charter and no D1 order to match, so the unique seat IS the
            # resolved role. (The pre-deep else would have collapsed the three
            # advocates to enum_role "investigator" — a crosstalk class.)
            role = handle
        assignments.append((handle, role))
        # C-2 fix (2026-12-09, G1 crosstalk): the row must be keyed on the
        # agent's OWN identity — its display_name is the enum_role
        # (investigator/critic/auditor/synthesizer, debate_session._create_agent),
        # NOT the d1 label. The pre-C-2 table was keyed on the d1 label
        # (defender/challenger/…), which no agent could map to itself: in C-2
        # the critic (self="critic") grabbed the first row ("advocate"), the
        # investigator back-filled the challenger brief, and the auditor +
        # synthesizer never opened (G1 trip). Name the agent directly.
        if dup_enum:
            # Deep arm: key on the unique seat (the model's bound identity).
            lines.append(f"- if you are **{role}**: your seat is **{role}**")
        else:
            lines.append(
                f"- if you are **{enum_role}** (D1 label: {handle}): "
                f"your seat is **{role}**"
            )
    # 04 fix (2026-12-09, G1 re-test): the C-2 block's negative framing
    # ("OVERRIDES the open self-claim mechanic; do NOT post a 'CLAIM: …'
    # line") directly contradicted charters that say seats are "claimed
    # openly in first post" (04.md L45). The model resolved the
    # contradiction by shedding seats entirely — 3 of 4 agents posted as
    # "general participant / no seat" for the whole run (seat
    # DIS-engagement, a new failure class distinct from C-2 crosstalk).
    # v2: affirmative instruction only. Identity keying stays (it worked —
    # zero cross-posting in 04). Single variable vs. C-2's block.
    block = (
        "SEAT ASSIGNMENT (authoritative). You are one of the agents created "
        "for this debate, and the driver has assigned you a seat. Find the "
        "line that names YOU and TAKE that seat: act in it from your first "
        "post, and sign every post with that seat name (e.g. "
        "'**SEAT: <your seat>**'). Posting as a 'general participant' or "
        "'fifth voice' instead of your assigned seat is not an option — "
        "your seat's round-1 opening is required of YOU specifically. "
        "\n" + "\n".join(lines) + "\n\n"
    )
    if len(seats) == 4:
        # Frozen default-arm text — byte-identical to the 33/33 streak.
        block += (
            "ALL four seats — including the auditor's and the synthesizer's — "
            "post an initial position with a confidence level in round 1. "
            "\n\n"
        )
    else:
        # Deep arm (2026-12-12): six seats; every one posts in round 1.
        block += (
            f"ALL {len(seats)} seats — including both auditors' and the "
            "judge's — post their round-1 contribution. Each seat signs every "
            "post with its OWN seat name and posts ONLY from its own seat; the "
            "three advocates are DISTINCT seats (advocate-a, advocate-b, "
            "advocate-c), not one shared 'advocate'.\n\n"
        )
    return block, assignments


async def _sql_exec(sql: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.begin() as conn:
            await conn.execute(text(sql))
    finally:
        await eng.dispose()


async def _sql_rows(sql: str) -> list[tuple]:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.connect() as conn:
            return (await conn.execute(text(sql))).fetchall()
    finally:
        await eng.dispose()


async def _sql_scalar(sql: str):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.connect() as conn:
            return (await conn.execute(text(sql))).scalar_one()
    finally:
        await eng.dispose()


def _run_state(api: _Api, run_id: str) -> tuple[str, str | None]:
    st, body = api._req("GET", f"/api/runs/{run_id}")
    if st == 200:
        return body.get("state", ""), body.get("stop_reason")
    return "unknown", None


async def _pending_activations(run_id: str) -> int:
    v = await _sql_scalar(
        "select count(*) from activations where run_id='" + run_id + "' and state in ('running','queued');"
    )
    return -1 if v is None else int(v)


async def _wait_quiescent(run_id: str) -> None:
    deadline = time.monotonic() + QUIESCE_CAP_S
    while time.monotonic() < deadline:
        n = await _pending_activations(run_id)
        if n == 0:
            return
        if n < 0:
            _log("  quiescence probe error; waiting 30s")
            time.sleep(30)
            continue
        time.sleep(QUIESCE_POLL_S)
    _log(f"  quiescence cap hit (run={run_id}); proceeding regardless")


async def _activation_count(run_id: str) -> int:
    v = await _sql_scalar("select count(*) from activations where run_id='" + run_id + "';")
    return -1 if v is None else int(v)


async def _wait_activity(run_id: str, baseline: int) -> int:
    deadline = time.monotonic() + ACTIVITY_CAP_S
    seen = baseline
    while time.monotonic() < deadline:
        c = await _activation_count(run_id)
        if c >= 0:
            seen = c
        if c > baseline:
            _log(f"    activity observed: {baseline} -> {c} activations")
            return c
        time.sleep(ACTIVITY_POLL_S)
    _log(f"  ACTIVITY CAP: no new activations past {baseline}; seen={seen}")
    return seen


def _create_agent(api: _Api, handle: str, role: str, pvid: str) -> str:
    st, body = api._req(
        "POST",
        "/api/agents",
        {"handle": handle, "display_name": role, "default_role": role, "profile_version_id": pvid},
    )
    if st != 201:
        raise SystemExit(f"agent create failed ({handle}): {st} {body}")
    return body["id"]


def _frame(api: _Api, room_id: str, motion_text: str) -> None:
    """Seed the room's FRAMING post (canonical §16.2: POST /rooms/{id}/frame).

    The room's `topic` column is decorative — agents never read it (the
    run frame's `topic` comes from `run.config_snapshot['topic']`, which no
    run populates). The framing POST is stored as a `kind=framing` Post
    (author=operator, visibility=room) that the context loader renders into
    the model-visible posts section — this is how the objective actually
    reaches the seats. Without it, every seat reports 'objective is null'
    and (correctly) refuses to take a position on a motion it cannot see.
    """
    st, body = api._req(
        "POST",
        f"/api/rooms/{room_id}/frame",
        {"frame": {"objective": motion_text}},
    )
    if st != 201:
        raise SystemExit(f"room frame failed (room={room_id}): {st} {body}")
    _log(f"  framed room: {body.get('frame_post_id')} ({len(motion_text)} chars)")


def _create_room(api: _Api, motion: str, topic: str, members: list[dict], stamp: str) -> str:
    # Room.topic is capped at 20,000 chars (schemas RoomCreate.topic) and is
    # DECORATIVE — the full charter reaches the seats via the kind=framing
    # post (see _frame below), never via this column (rooms.py:143 only uses
    # it for the operator search filter; agents never read it). The charter
    # file is read in full for the frame, so oversized charters (the
    # subagent-drafted 08/10/12/20 are 20.6k-21.9k chars) must not be sent
    # verbatim here or room-create 422s. Guard: truncate ONLY the decorative
    # room topic to the cap; the frame path is untouched and carries the full
    # charter, so seats still see the complete motion. Under-20k charters
    # (17/18/19 etc.) are unchanged by this branch.
    if len(topic) > 20_000:
        topic = (
            topic[:19_500]
            + "\n\n[…room.topic truncated to the 20,000-char cap — decorative column; "
            "the full charter is delivered via the framing post, which agents read.]"
        )
    st, body = api._req(
        "POST",
        "/api/rooms",
        {
            "title": f"debate {motion} {stamp}",
            "topic": topic,
            "mode": "open_forum",
            "members": members,
        },
    )
    if st != 201:
        raise SystemExit(f"room create failed ({motion}): {st} {body}")
    rid = body.get("id") or body.get("room", {}).get("id")
    if not rid:
        raise SystemExit(f"room create: no id in {body}")
    return rid


def _freeze_ceilings(
    api: _Api, room_id: str, wall_s: int, tokens: int, activations: int, arm: str
) -> None:
    body = {
        "session_max_wall_seconds": wall_s,
        "session_max_tokens": tokens,
        "session_max_activations": activations,
        "room_social_tokens_per_utc_day": ROOM_SOCIAL_TOKENS,
        "room_social_activations_per_utc_day": ROOM_SOCIAL_ACTIVATIONS,
        "agent_social_tokens_per_utc_day": AGENT_SOCIAL_TOKENS,
        "agent_social_activations_per_utc_day": AGENT_SOCIAL_ACTIVATIONS,
        "global_social_tokens_per_utc_day": GLOBAL_SOCIAL_TOKENS,
        "new_threads_per_agent_per_utc_day": 100,
        "posts_per_agent_per_utc_day": 100,
        "new_proposals_per_agent_per_utc_day": 100,
        "social_agent_cooldown_seconds": 0,
        "thread_activations_per_15_minutes": 12,
    }
    if arm == "deep":
        # Deep arm (2026-12-12, Uralic origin-debate post-mortem): the §4.1
        # default `event_wake_recipients_max=3` lets each nudge create a
        # SCHEDULED INFERENCE wake for only the first 3 eligible recipients —
        # the rest get passive notifications (no inference). With 6 seats that
        # caps round-1 participation at 3 (verified: only 2/6 seats ever
        # activated, 4 got no round-1 wake at all). Freeze the fanout cap at
        # the seat count (6) so every nudge can wake all six seats. Additive:
        # the 4-seat arms never set it (they keep the default 3, which already
        # works for 4 seats via the subscribed-cascade) — the 33/33 streak is
        # untouched.
        body["event_wake_recipients_max"] = 6
    st, body2 = api._req("POST", f"/api/rooms/{room_id}/policy-versions", body)
    if st != 201:
        raise SystemExit(f"policy-version freeze failed (room={room_id}): {st} {body2}")


async def _open_session(room_id: str, session_tokens: int = SESSION_TOKENS) -> str:
    from agora.core.errors import DomainError
    from agora.db.models import Run
    from agora.db.session import make_engine, make_session_factory
    from agora.services.forum_sessions import ForumSessionService
    from agora.settings import AgoraSettings
    from sqlalchemy import select

    settings = AgoraSettings()
    engine = make_engine(settings)
    sf = make_session_factory(engine)
    try:
        svc = ForumSessionService(sf, settings)
        result = await svc.create_session(room_id=room_id, grant_tools=GRANT_TOOLS or None)
        if isinstance(result, DomainError) or result is None:
            raise SystemExit(f"create_session failed: {result!r}")
        run_id = str(result["run_id"])
        async with sf() as s:
            run = (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()
            assert run.kind == "forum_session" and run.state.value == "active", (run.kind, run.state)
            # ADR-0080: the room-level tool grant must be frozen into the run.
            if GRANT_TOOLS:
                assert run.config_snapshot.get("granted_tools") == sorted(GRANT_TOOLS), (
                    "tool grant not frozen",
                    run.config_snapshot.get("granted_tools"),
                )
            budget = run.config_snapshot.get("budget", {})
            assert int(budget.get("max_tokens", 0)) >= session_tokens, f"session budget not frozen: {budget}"
            src = run.forum_policy_snapshot.get("source") if run.forum_policy_snapshot else None
            assert src == "policy_version", f"expected frozen policy_version, got {src}"
        _log(f"    session opened run={run_id} budget={budget}")
        return run_id
    finally:
        await engine.dispose()


def _nudge(api: _Api, room_id: str, message: str) -> None:
    st, body = api._req("POST", f"/api/rooms/{room_id}/commands/nudge", {"message": message})
    if st != 200:
        raise SystemExit(f"nudge failed (room={room_id}): {st} {body}")


def _archive(api: _Api, room_id: str) -> None:
    """Archive the debate room at teardown.

    A debate room is mode=open_forum, so while ``archived_at IS NULL`` it is a
    live dynamics tick room: every subsequent launch's Guard #8 counts it as real
    tick cost, and the operator has manually archived all 41 closes of the series.
    Archiving at teardown removes that manual step. The caller wraps this in
    try/except (fail-open): an archive hiccup must not fail the driver or lose
    the transcript — worst case reverts to the manual-archive behavior.
    """
    st, body = api._req("POST", f"/api/rooms/{room_id}/commands/archive", {})
    if st == 200:
        return
    raise RuntimeError(f"archive failed (room={room_id}): {st} {body}")


def _stop(api: _Api, room_id: str) -> None:
    st, body = api._req("POST", f"/api/rooms/{room_id}/commands/stop", {})
    if st == 200:
        return
    if st == 422 and "archived" in str(body.get("message", "")):
        # Attempt-2 lesson (2026-12-08, run 01a25422): the operator may
        # archive the room mid-run (or a prior stop already landed), in which
        # case the run is terminal and only the extraction below is left.
        # The old code SystemExit'd HERE and lost the transcript/state.
        _log("  stop skipped: room already archived (run terminal) — extracting anyway")
        return
    raise SystemExit(f"stop failed (room={room_id}): {st} {body}")


async def _extract_transcript(
    room_id: str, motion: str, out_dir: str, author_map: dict[str, str]
) -> str:
    """Pull every visible post for the room (chronological) into markdown.
    ``Post.author`` is the agent_id, so the D1 seat label comes from
    ``author_map`` (falling back to the raw id)."""
    rows = await _sql_rows(
        "select author, kind::text, body, created_at from posts "
        "where room_id='" + room_id + "' and visibility='room' and moderation_state='visible' "
        "order by created_at asc, id asc;"
    )
    lines = [f"# Debate transcript — {motion}", "", f"Posts: {len(rows)}", ""]
    for author, kind, body, created in rows:
        seat = author_map.get(author, author)
        ts = created.isoformat(sep=" ") if hasattr(created, "isoformat") else str(created)
        lines.append(f"## {seat} — {kind} ({ts})")
        lines.append("")
        lines.append(str(body))
        lines.append("")
    path = os.path.join(out_dir, f"{motion}-transcript.md")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    _log(f"  transcript: {path} ({len(rows)} posts)")
    return path


async def main() -> int:
    api_base = os.environ.get("AGORA_DEBATE_API", "http://127.0.0.1:8400")
    token = os.environ["AGORA_OPERATOR_TOKEN"]
    pvid = os.environ["AGORA_DEBATE_PROFILE_VERSION_ID"]
    motion = os.environ.get("AGORA_DEBATE_MOTION", "motion")
    motion_path = os.environ["AGORA_DEBATE_MOTION_PATH"]
    out_dir = os.environ.get("AGORA_DEBATE_OUT", "/tmp/debate_out")
    os.makedirs(out_dir, exist_ok=True)

    with open(motion_path) as f:
        topic = f.read()
    api = _Api(api_base, token)
    stamp = time.strftime("%H%M%S")

    # EXP-1 arm (fail-closed: an unknown AGORA_DEBATE_ARM aborts here, never
    # silently runs the default arm of an experiment whose decision rule
    # depends on arm identity).
    arm = debate_arms.resolve_arm()
    seats = debate_arms.seats_for(arm)
    if arm in ("single_agent", "cost_baseline"):
        # cost_baseline (amendment A1) uses the IDENTICAL working procedure to
        # the (platform-blocked) single_agent arm; the two extra seats are
        # non-voting ballast that only keep the room a valid 3-member
        # composition, so the synthesizer's self-rounds are unchanged.
        nudges_base = list(debate_arms.SINGLE_AGENT_NUDGES)
    elif arm == "deep":
        # 2026-12-12 operator "deepest" research-debate arm: six working seats
        # (3 advocates + 2 auditors + judge) across the six-nudge protocol
        # (five rounds + final synthesis). The round-1 nudge gets the driver's
        # authoritative seat-assignment block prepended below (the deep
        # branch of _seat_assignment_block), same as the default arm.
        nudges_base = list(debate_arms.DEEP_NUDGES)
    else:
        nudges_base = [m + (debate_arms.INDEPENDENCE_NUDGE if arm == "independent_briefs" else "")
                       for m in NUDGES]
    # C-3 fix: the round-1 nudge carries an authoritative seat-assignment
    # block (deterministic, driver-side) that overrides the charter's open
    # self-claim mechanic — the self-claim races when agents wake
    # near-simultaneously (ANE-1: one agent won all four claim races).
    # Round 1 only: by round 2 seats are already established, and the
    # block must not re-fire.
    if arm == "cost_baseline":
        # Amendment A1: the D1_SEAT_ORDER positional fallback would
        # mislabel a 3-seat room (advocate/challenger/...); instead pin the
        # ballast seats to a NON-VOTING role so they only exist to satisfy the
        # composition floor. The synthesizer is the sole working seat.
        #
        # Amendment A2 (post attempt-1 F5a failure, run 01a25414): the nudge is
        # a ROOM-LEVEL BROADCAST, and a ballast seat with no task of its own
        # executed the visible synthesizer task. So each round is addressed
        # PER SEAT, and each ballast gets a small AFFIRMATIVE one-line task
        # (standing by) rather than a negative-only "stay silent".
        #
        # Amendment A3 (ADR-0081, 2026-12-08): the ballast seats are now
        # MUTED at the platform level — the universal scheduler gate never
        # activates them, so they never see any nudge. The A2 per-seat
        # standby blocks are dropped (no recipient) and only the synthesizer
        # is addressed; the standby block remains the harmless no-op safety
        # net only if a seat were ever unmuted.
        seat_assignments = [
            (handle, debate_arms.COST_BASELINE_ROLES.get(handle, enum_role))
            for enum_role, handle in seats
        ]
        lines = "\n".join(f"- {h}: **{r}**" for h, r in seat_assignments)
        syn_handle = seats[0][1]

        def _addr(i: int, self_round: str) -> str:
            block = (
                "SEAT ASSIGNMENT (authoritative, driver-assigned — OVERRIDES "
                "the open self-claim mechanic; do NOT post a 'CLAIM: …' line, "
                "and do not take a seat assigned to another agent). Roles for "
                "this session:\n" + lines + "\n\n"
                + "You are the sole working seat; the ballast observers are "
                "muted (platform-level, non-voting) and will not post. "
                "Addressed by handle — ACT ONLY on the block addressed to "
                "YOUR OWN handle.\n\n"
            )
            return block + f"[TO {syn_handle}] (round {i + 1}/3)\n\n{self_round}\n\n"

        nudges = [_addr(r, n) for r, n in enumerate(nudges_base)]
    else:
        seat_block, seat_assignments = _seat_assignment_block(topic, seats)
        nudges = [seat_block + nudges_base[0]] + list(nudges_base[1:])
    _log(f"debate {motion} api={api_base} profile_version={pvid} arm={arm} seats={seats}")
    _log("  seat assignment (C-3 deterministic): " + " ".join(f"{h}={r}" for h, r in seat_assignments))

    # The shared global_social scope reset (the §23 per-run isolation recipe).
    await _sql_exec(
        "update resource_budget_scopes set spent='{}', reserved='{}' "
        "where scope_type='global_social' and window_start::date=current_date;"
    )
    _log("  global_social day scope reset")

    members = []
    agent_ids: list[str] = []
    author_map: dict[str, str] = {}
    # ADR-0081 (pilot v2): the cost_baseline ballast seats are muted at the
    # PLATFORM level at room create — the scheduler never activates a muted
    # seat, so they post 0 / burn 0 tokens (permission-enforced silence).
    muted = debate_arms.muted_for(arm)
    # B′-platform (ADR-0083, 2026-12-09): the single-variable platform
    # re-test of the prompt-exhaustion hypothesis. When AGORA_DEBATE_SEAT_ENFORCE
    # is on, bind each working-seat member's seat into the member's STANDING
    # identity at room-create. The platform (context_loader) then renders that
    # seat into the model's role-instructions line at EVERY activation, so
    # "sign your seat" = "sign your own name" — the seat is who you ARE, not a
    # round-1 broadcast. The bound value is seat_assignments[i][1] — the EXACT
    # seat name the round-1 nudge assigns (the resolved D1/annotation role:
    # advocate/challenger/… — NOT the d1 label, NOT the enum_role) — so the
    # standing identity and the nudge can never name different seats. OFF
    # (default): the driver sends no seat → the run is byte-identical to the
    # prompt-only ANE-2 baseline; the single variable is this flag alone.
    seat_enforce = (
        os.environ.get("AGORA_DEBATE_SEAT_ENFORCE", "").strip().lower() in ("1", "true", "yes", "on")
    )
    # EXP REQ 02: optional per-seat auditor brief (ADR-0083 extension).
    # Loaded + validated HERE — before any agent is created or any GPU
    # minute is spent — so a bad brief file aborts fail-closed.
    auditor_brief_path = os.environ.get("AGORA_DEBATE_AUDITOR_BRIEF_FILE", "").strip()
    auditor_brief: str | None = None
    auditor_brief_sha256: str | None = None
    if auditor_brief_path:
        if not seat_enforce:
            raise SystemExit(
                "AGORA_DEBATE_AUDITOR_BRIEF_FILE requires AGORA_DEBATE_SEAT_ENFORCE=1 "
                "(the brief renders only inside a bound seat's identity)"
            )
        auditor_brief, auditor_brief_sha256 = debate_arms.load_auditor_brief(auditor_brief_path)
        _log(f"  auditor brief: {auditor_brief_path} sha256={auditor_brief_sha256}")
    for i, (enum_role, d1_label) in enumerate(seats):
        # The API agent-handle pattern is lowercase-only
        # ('^[a-z0-9][a-z0-9-_]{1,63}$'). Pilot motion ids are capitalized
        # (B-5/IE-2/A-5), so lowercase ONLY the handle — the state/filename
        # paths keep the original id (the frozen manifest's state_path is
        # literally 'B-5-state.json'). Every pre-pilot motion was lowercase,
        # so this latent bug first fired on the B-5 canary (2026-12-07, 422
        # string_pattern_mismatch, zero GPU burned).
        handle = f"debate-{motion.lower()}-{d1_label.lower()}-{i}-{stamp}"
        aid = _create_agent(api, handle, enum_role, pvid)
        agent_ids.append(aid)
        member = {"agent_id": aid, "role": enum_role, **({"muted": True} if d1_label in muted else {})}
        if seat_enforce and arm in ("default", "independent_briefs", "deep"):
            member["seat"] = seat_assignments[i][1]
            # EXP REQ 02: the minority-evidence item goes to the
            # evidence-auditor seat ONLY (enum_role "auditor") — other
            # seats never receive it.
            if auditor_brief is not None and enum_role == debate_arms.AUDITOR_ROLE:
                member["seat_brief"] = auditor_brief
        members.append(member)
        author_map[aid] = d1_label
    _log(
        f"  agents created: {len(members)} seats={[a for _, a in seats]}"
        + (f" MUTED={[h for h in muted]}" if muted else "")
        + (f" SEAT-ENFORCE={[seat_assignments[i][1] for i in range(len(seats))]}" if seat_enforce else "")
    )

    room_id = _create_room(api, motion, topic, members, stamp)
    _log(f"  room={room_id}")
    _frame(api, room_id, topic)   # canonical §16.2 framing post — the motion reaches the seats via THIS, not the room.topic column
    wall_s, tokens, activations = _ceilings(arm)
    _freeze_ceilings(api, room_id, wall_s, tokens, activations, arm)
    _log(f"  ceilings frozen (session {wall_s}s/{tokens // 1_000_000}M tok/{activations} act)")

    run_id = await _open_session(room_id, tokens)
    t_launch = time.time()
    for r, msg in enumerate(nudges):
        _log(f"  round {r + 1}/{len(nudges)}")
        baseline = await _activation_count(run_id)
        _nudge(api, room_id, msg)
        seen = await _wait_activity(run_id, baseline)
        if seen <= baseline:
            _log(f"    round {r + 1} produced no activations (budget/hold?); proceeding")
        else:
            await _wait_quiescent(run_id)
    _log("  stopping session")
    _stop(api, room_id)

    deadline = time.monotonic() + 180.0
    state = "unknown"
    while time.monotonic() < deadline:
        state, stop = _run_state(api, run_id)
        if state in ("completed", "failed", "cancelled", "closed", "interrupted"):
            _log(f"  session -> {state} ({stop})")
            break
        time.sleep(5.0)
    else:
        _log(f"  terminal wait cap: {state}")

    transcript = await _extract_transcript(room_id, motion, out_dir, author_map)

    # Option A (platform-enforced-seats design, J2: measure) — behavior-neutral
    # seat telemetry. Reads the room's visible posts back and classifies each
    # agent's self-written ``SEAT: …`` line against the seat the driver assigned
    # it. No prompt/nudge/agent change, so it never contaminates another single
    # variable. Fail-open: a DB hiccup at teardown must not lose the transcript
    # (the attempt-2 lesson, 2026-12-08). Only the four-working-seat arms
    # (default, independent_briefs) carry resolvable seat assignments; the
    # single_agent / cost_baseline arms use non-working ballast seats and get
    # an explicit not_applicable marker instead of garbage counts.
    if arm in ("default", "independent_briefs", "deep"):
        try:
            _seat_rows = await seat_telemetry.fetch_post_rows(room_id)
            _seat_of_agent = {
                aid: role for aid, role in zip(agent_ids, (r for _, r in seat_assignments))
            }
            seat_report = seat_telemetry.build_report(_seat_rows, _seat_of_agent)
            _log(
                f"  seat telemetry: in_seat={seat_report['in_seat_rate']} "
                f"crosstalk={seat_report['crosstalk_rate']} drift={seat_report['drift_rate']} "
                f"(n={seat_report['n']})"
            )
        except Exception as e:  # fail-open at teardown
            seat_report = {"error": str(e)}
            _log(f"  seat telemetry skipped (fail-open): {e}")
    else:
        seat_report = {"not_applicable": f"arm={arm} (non-working ballast seats)"}

    state_path = os.path.join(out_dir, f"{motion}-state.json")
    with open(state_path, "w") as f:
        json.dump(
            {
                "motion": motion,
                "arm": arm,
                "role_seats": [{"enum_role": e, "seat": s} for e, s in seats],
                "room_id": room_id,
                "run_id": run_id,
                "profile_version_id": pvid,
                "auditor_brief_sha256": auditor_brief_sha256,
                "final_state": state,
                "t_launch": t_launch,
                "t_end": time.time(),
                "wall_seconds": round(time.time() - t_launch, 1),
                "ceiling_tokens": tokens,
                "ceiling_wall_s": wall_s,
                "ceiling_activations": activations,
                "transcript": transcript,
                "seat_telemetry": seat_report,
            },
            f,
            indent=2,
        )
    _log(f"  state: {state_path}")

    # Close bundle (proposal 2): a single <motion>-metrics.json the close
    # pipeline reads instead of re-querying the DB (which keeps re-discovering
    # schema: runs links via room_id, model_calls join is via
    # logical_key='act:<id>:dN'). Fail-open: a DB hiccup at teardown must not
    # lose the transcript/state (the attempt-2 lesson, 2026-12-08).
    metrics_path = os.path.join(out_dir, f"{motion}-metrics.json")
    try:
        _close_metrics = await seat_telemetry.fetch_close_metrics(run_id, room_id)
        with open(metrics_path, "w") as f:
            json.dump(_close_metrics, f, indent=2)
        _log(
            f"  close metrics: {metrics_path} "
            f"(wall={_close_metrics.get('wall_minutes')}min "
            f"posts={_close_metrics.get('post_count')} "
            f"calls={_close_metrics.get('model_calls', {}).get('count')} "
            f"tok={_close_metrics.get('model_calls', {}).get('total_tokens')})"
        )
    except Exception as e:  # fail-open at teardown
        _log(f"  close-metrics skipped (fail-open): {e}")

    # Archive the debate room (removes the manual close step + the Guard #8
    # live-tick-room residue). Fail-open: an archive hiccup must not fail the
    # driver or lose the transcript/state — worst case reverts to the operator
    # manually archiving, exactly as every close in the 41/41 series did.
    try:
        _archive(api, room_id)
        _log("  room archived (teardown)")
    except Exception as e:  # fail-open at teardown
        _log(f"  archive skipped (fail-open — archive manually): {e}")

    _log("debate done")
    return 0


if __name__ == "__main__":
    import asyncio

    raise SystemExit(asyncio.run(main()))
