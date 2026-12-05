"""§23.1 forum (open_forum / SDX) benchmark round driver.

The research §23.1 harness (``python -m agora.eval.run benchmark``) is
research-shaped: ``_launch_arm`` posts ``/api/rooms/{id}/runs`` (the retired
ADR-0039 generic run-start -> ``kind=research_protocol``) and forum sessions
have NO HTTP start route (SOC-3: ``create_session`` is operator-command /
in-process only, proven by the 2026-12-02 live SDX verification run). This
driver is the forum analogue of that harness: it creates fresh agents + an
``open_forum`` room per arm, freezes identical non-binding ceilings via the
canonical ``POST /policy-versions`` path (create-and-activate — the frozen
policy is what ``create_session`` reads for BOTH the session budget AND the
day-scoped social ceilings), opens a bounded session in-process
(``ForumSessionService.create_session``), drives the discussion with a fixed
nudge schedule (the §23.1 "discussion" lever), stops the session to a clean
``completed|DONE`` terminal, and records (arm, run) for the read-only
kind-agnostic ``evaluate`` verb (SOC-11e) to score for the §23.3 report.

Arms (§23.1 baselines, forum-flavoured). The research arms vary membership x
discussion rounds; in the forum the membership is floored at 3 by composition
(ADR-0039: 3-6, any role mix, no mandatory roles), so the ONLY lever left is
the structured-discussion phase (the forum analogue of the research
cross_exam/followup phase-caps). Every arm therefore gets the SAME 3-member
panel (investigator + auditor + synthesizer, the research panel shape) and
the SAME ceilings; the arm keys keep the §23.1 names and map to a monotonic
1 -> 2 -> 3 nudge-round ladder (position / +cross-exam / +closing synthesis):
  solo  — 3 members, 1 round (initial positions only, no cross-exam).
  panel — 3 members, 2 rounds (+ stance/contest on the strongest claim).
  full  — 3 members, 3 rounds (+ closing synthesis).

Identical ceilings (§23.1) by construction: every arm freezes the SAME
elevated, non-binding caps (session wall 3600s / 2M tokens / 100 activations;
room-social + agent-social + global-social 2M / 100) so no arm is truncated
by a budget before the round's fixed nudge schedule completes. The shared
per-UTC-day ``global_social`` scope is reset to zero-spend at round start
(otherwise a prior same-day live run would truncate a later arm — the
2026-11-30 lesson; the fresh row then mints at the frozen 2M ceiling).

Runs IN the packaged API container (in-process ``create_session`` +
in-container HTTP on 127.0.0.1:8400 + async SQLAlchemy for the day-scope
reset and quiescence probes — the slim image has no psql client but the full
app venv is importable). Serial on the single :8090 slot by construction (one
run at a time, §23.2 wall split). State -> a JSON file the host-side launcher
feeds to ``python -m agora.eval.run evaluate``.

No credentials are read here: the operator token + DB URL come from the
container's own environment (``AGORA_OPERATOR_TOKEN`` /
``AGORA_DATABASE_URL``), the same the worker uses.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid

# --- §23.1 arms ---------------------------------------------------------------
ARMS: list[tuple[str, list[str], int]] = [
    # (key, member roles, structured-discussion rounds)
    ("solo", ["investigator", "auditor", "synthesizer"], 1),
    ("panel", ["investigator", "auditor", "synthesizer"], 2),
    ("full", ["investigator", "auditor", "synthesizer"], 3),
]

#: The §23.1 topic (forum-flavoured, search-verifiable, multiple defensible
#: positions — the arms differentiate by how much structured discussion they
#: get, exactly as the research round's ``agent-debate-value`` topic did).
OBJECTIVE = (
    "Determine whether structured multi-round debate (cross-examination and "
    "adversarial follow-up) among LLM agents measurably improves the factual "
    "accuracy of their collective conclusions, and state concretely when the "
    "extra token and latency cost is worth it."
)
TOPIC = (
    "Cover: (1) published or documented evidence either way — multi-agent "
    "debate, societies of minds, multi-agent review/fact-checking; (2) the "
    "failure modes a discussion phase is uniquely exposed to (sycophantic "
    "convergence, error amplification across rounds, spurious consensus "
    "confidence, token/latency overhead); (3) the conditions under which "
    "deliberation rounds buy accuracy, if any. Cite real, checkable sources; "
    "no fabricated citations; where evidence is mixed or thin, say so. Flag "
    "any post whose load-bearing claim lacks a citation."
)

#: The fixed nudge schedule (the §23.1 discussion lever). Index = round.
NUDGES: list[dict[str, str]] = [
    {
        "message": (
            "Open the thread: state your best-supported position on the room "
            "topic with the evidence you have (search where you need it), "
            "and name the strongest counter-position you can find."
        )
    },
    {
        "message": (
            "Round 2: contest or support the strongest claim in the thread "
            "so far — declare your stance with your evidence refs, and flag "
            "any post whose load-bearing claim lacks a citation."
        )
    },
    {
        "message": (
            "Round 3 (closing): given the discussion, state your final "
            "position and, in one post, a synthesis of what the panel "
            "agrees on, where it genuinely disagrees, and the concrete "
            "conditions under which the discussion was worth its cost."
        )
    },
]

#: Identical non-binding ceilings for every arm (§23.1). Elevated well above
#: the §4.1 defaults (50k tokens / 12 activations / 100k room-social / 200k
#: global-social) so no arm truncates before the fixed nudge schedule ends.
#:
#: SIZED FROM THE r7 ATTEMPT-2 MEASUREMENT (the 27B forum grammar re-sends the
#: full ~30k-token context each step): panel's 2-round run consumed 1.85M
#: total tokens / 63 calls. The 3-round full arm needs ~2.8M, so 2M ceilings
#: truncated it. Raised to 5M (session/room/agent) + 10M (shared global) so
#: every arm's full nudge schedule completes with headroom.
#: SIZED FROM THE r7 MEASUREMENTS (the 27B forum grammar re-sends the full
#: ~30k-token context each step; quiescence is stochastic — attempt 3's panel
#: round 1 ran the full 45-min cap before cooling). The session wall is the
#: SAFETY cap for the arm's entire nudge schedule: 3 rounds x 45-min cap +
#: margin = 10800s, so a slower-stochastic full arm cannot wall-truncate a
#: scheduled round (attempt 3's panel failed with reasons=['wall'] at 3601s
#: while round 2 was still mid-flight).
SESSION_WALL_S = 10800
SESSION_TOKENS = 5_000_000
#: ADR-SDX-038: the session activation ceiling is env-overridable
#: (AGORA_EVAL_SESSION_ACTIVATIONS) so a round can run the shorter
#: full-arm session that the attempt-11 confound analysis isolated (the
#: invalid-rate climb tracked session length, not the levers). The default
#: stays 100 (byte-identical to pre-038 rounds); the launcher for a
#: length-capped round exports a lower value.
SESSION_ACTIVATIONS = int(os.environ.get("AGORA_EVAL_SESSION_ACTIVATIONS", "100") or 100)
ROOM_SOCIAL_TOKENS = 5_000_000
ROOM_SOCIAL_ACTIVATIONS = 100
AGENT_SOCIAL_TOKENS = 5_000_000
AGENT_SOCIAL_ACTIVATIONS = 100
GLOBAL_SOCIAL_TOKENS = 10_000_000

QUIESCE_POLL_S = 20.0
QUIESCE_CAP_S = 2700.0
#: Per-round activity gate: after a nudge, wait until the run's activation
#: count grows past the pre-nudge baseline before the quiescence probe is
#: allowed to fire. Without this, the outbox->attention->wake->activation
#: chain (claimed on a 0.5s worker tick, but not instant) can race a fast
#: 0-pending read and the driver would stop the arm before round r ran.
ACTIVITY_POLL_S = 5.0
ACTIVITY_CAP_S = 300.0

STATE_PATH = "/tmp/forum_r7_state.json"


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
    print(f"[forum-r7 {time.strftime('%H:%M:%S')}] {msg}", flush=True)


async def _sql_exec(sql: str) -> None:
    """Run one write statement against the packaged DB (NullPool: the slim
    API image has no psql client, but the full app venv is importable)."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.begin() as conn:
            await conn.execute(text(sql))
    finally:
        await eng.dispose()


async def _sql_scalar(sql: str) -> int | None:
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
    """running + queued activations for a run (0 = quiescent)."""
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
            _log(f"  quiescence probe error (run={run_id}); waiting 30s")
            time.sleep(30)
            continue
        time.sleep(QUIESCE_POLL_S)
    _log(f"  quiescence cap hit (run={run_id}); proceeding regardless")


async def _activation_count(run_id: str) -> int:
    """Total activations ever created for a run (any state). Grows only."""
    v = await _sql_scalar("select count(*) from activations where run_id='" + run_id + "';")
    return -1 if v is None else int(v)


async def _wait_activity(run_id: str, baseline: int) -> int:
    """Block until the run's total activation count grows past ``baseline``
    (i.e. the nudge actually produced at least one new activation), or the
    activity cap is hit. Returns the observed count. This is the anti-race
    gate: the quiescence probe must never be allowed to fire before the
    round's activations have appeared."""
    deadline = time.monotonic() + ACTIVITY_CAP_S
    seen = baseline
    while time.monotonic() < deadline:
        c = await _activation_count(run_id)
        if c >= 0:
            seen = c
        if c > baseline:
            _log(f"    activity observed: {baseline} -> {c} activations (run={run_id})")
            return c
        time.sleep(ACTIVITY_POLL_S)
    _log(f"  ACTIVITY CAP: no new activations past {baseline} (run={run_id}); seen={seen}")
    return seen


def _create_agent(api: _Api, handle: str, role: str, pvid: str) -> str:
    st, body = api._req(
        "POST",
        "/api/agents",
        {"handle": handle, "display_name": handle, "default_role": role, "profile_version_id": pvid},
    )
    if st != 201:
        raise SystemExit(f"agent create failed ({handle}): {st} {body}")
    return body["id"]


def _create_room(api: _Api, arm: str, topic_id: str, members: list[dict], stamp: str, rep: int) -> str:
    st, body = api._req(
        "POST",
        "/api/rooms",
        {
            # r{rep} keeps each repeat's room distinct (the boundary archives
            # every unarchived S23-r7% room at the NEXT round's start, and the
            # repeat makes the round's provenance legible in the DB).
            "title": f"S23-r7 {topic_id[:8]} {arm} {stamp} r{rep}",
            "topic": OBJECTIVE + "\n\n" + TOPIC,
            "mode": "open_forum",
            "members": members,
        },
    )
    if st != 201:
        raise SystemExit(f"room create failed ({arm}): {st} {body}")
    rid = body.get("id") or body.get("room", {}).get("id")
    if not rid:
        raise SystemExit(f"room create: no id in {body}")
    return rid


def _freeze_ceilings(api: _Api, room_id: str) -> None:
    # Field names mirror soc.ForumPolicyDefaults exactly (the edge schema is
    # extra="forbid"). No global_social_activations_per_utc_day exists — the
    # global scope is token-only. The per-agent daily caps + cooldown are
    # raised too: the §4.1 defaults (8 agent-social activations/day,
    # 12 posts/day, 300s cooldown, 6 thread activations/15min) would throttle
    # a multi-round discussion mid-round. All caps here are non-binding for
    # a 3-agent x 3-round session.
    st, body = api._req(
        "POST",
        f"/api/rooms/{room_id}/policy-versions",
        {
            "session_max_wall_seconds": SESSION_WALL_S,
            "session_max_tokens": SESSION_TOKENS,
            "session_max_activations": SESSION_ACTIVATIONS,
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
        },
    )
    if st != 201:
        raise SystemExit(f"policy-version freeze failed (room={room_id}): {st} {body}")


async def _open_session(room_id: str) -> str:
    """In-process bounded FORUM session (SOC-3: no HTTP route). The canonical
    service is the source of truth for the session (frozen policy + sdx
    snapshot, RunMember rows, room wiring); the room's current policy must
    already be the elevated ceiling (set via /policy-versions above)."""
    from sqlalchemy import select

    from agora.core.errors import DomainError
    from agora.db.models import Run
    from agora.db.session import make_engine, make_session_factory
    from agora.services.forum_sessions import ForumSessionService
    from agora.settings import AgoraSettings

    settings = AgoraSettings()
    engine = make_engine(settings)
    sf = make_session_factory(engine)
    try:
        svc = ForumSessionService(sf, settings)
        result = await svc.create_session(room_id=room_id)
        if isinstance(result, DomainError) or result is None:
            raise SystemExit(f"create_session failed: {result!r}")
        run_id = str(result["run_id"])
        # sanity: the run is the bounded forum_session with the FROZEN budget
        # (the #2 trap was an empty config budget -> zero session ceilings).
        async with sf() as s:
            run = (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()
            assert run.kind == "forum_session" and run.state.value == "active", (run.kind, run.state)
            budget = run.config_snapshot.get("budget", {})
            assert int(budget.get("max_tokens", 0)) >= SESSION_TOKENS, f"session budget not frozen: {budget}"
            src = run.forum_policy_snapshot.get("source") if run.forum_policy_snapshot else None
            _log(f"    session opened run={run_id} budget={budget} policy_src={src}")
            assert src == "policy_version", f"expected frozen policy_version, got {src}"
        return run_id
    finally:
        await engine.dispose()


def _nudge(api: _Api, room_id: str, message: str) -> None:
    st, body = api._req(
        "POST",
        f"/api/rooms/{room_id}/commands/nudge",
        {"message": message},
    )
    if st != 200:
        raise SystemExit(f"nudge failed (room={room_id}): {st} {body}")


def _stop(api: _Api, room_id: str) -> None:
    st, body = api._req("POST", f"/api/rooms/{room_id}/commands/stop", {})
    if st != 200:
        raise SystemExit(f"stop failed (room={room_id}): {st} {body}")


def _reps_per_arm(default: int, spec: str) -> dict[str, int]:
    """Per-arm repeat counts. ``spec`` is an optional comma-separated
    ``arm:N`` list (e.g. ``full:3,panel:1,solo:1`` — ADR-SDX-037's asymmetric
    design, where the n=3 lives on the full decision arm and panel+solo are
    single no-regression checks). Any arm NOT named in the spec falls back to
    the uniform ``default`` (so ``spec=""`` is byte-identical to r10's
    uniform N). A malformed token (no ``arm:N`` or a non-positive N) raises
    SystemExit — a launch that silently mis-counts repeats would measure the
    wrong thing."""
    out = {arm: default for arm, _, _ in ARMS}
    if not spec:
        return out
    known = {arm for arm, _, _ in ARMS}
    for tok in spec.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if ":" not in tok:
            raise SystemExit(f"reps-per-arm token {tok!r} is not arm:N")
        arm, _, n = tok.partition(":")
        arm = arm.strip()
        if arm not in known:
            raise SystemExit(f"reps-per-arm names unknown arm {arm!r} (known: {sorted(known)})")
        try:
            count = int(n.strip())
        except ValueError:
            raise SystemExit(f"reps-per-arm count for {arm!r} is not an int: {n!r}") from None
        if count < 1:
            raise SystemExit(f"reps-per-arm count for {arm!r} must be >= 1, got {count}")
        out[arm] = count
    return out


async def _run_arm(
    api: _Api,
    arm: str,
    members_roles: list[str],
    n_nudges: int,
    rep: int,
    stamp: str,
    pvid: str,
) -> dict | None:
    """One (arm, repeat) run: fresh agents + a distinct room, frozen identical
    ceilings, a bounded session driven by the fixed nudge schedule, stopped to
    a clean terminal. Returns the launched record (with ``repeat_index=rep``)
    or None if the arm failed transiently — one arm's blip must not sink a
    ~15h round, so a failed arm is logged and the loop continues to the next
    arm/repeat (the §23.3 integrity section then lists it as non-clean)."""
    try:
        # §23.1 identical ceilings + per-arm isolation: ``global_social`` is
        # ONE shared per-UTC-day scope row (scope_key='global') — the arms
        # share it serially. r7 attempt 2 proved the failure mode: a
        # once-at-round-start reset let solo+panel consume the whole 2M
        # ceiling, so the 3rd arm's reservations all hit budget_exhausted at
        # 0s (11/11 activations dispatch-denied). Reset the shared scope's
        # spend to zero BEFORE each arm so every arm starts from an identical,
        # full ceiling (per-arm, per-repeat — the repeats are serial too).
        await _sql_exec(
            "update resource_budget_scopes set spent='{}', reserved='{}' "
            "where scope_type='global_social' and window_start::date=current_date;"
        )
        _log("  global_social day scope reset (per-arm)")
        _log(f"=== repeat {rep + 1} | arm {arm} ({len(members_roles)} members, {n_nudges} rounds) ===")
        members = []
        for i, role in enumerate(members_roles):
            # -r{rep}: the stamp is round-level (one for the whole n=3), so the
            # repeat suffix is what makes each repeat's agents UNIQUE — reusing
            # repeat 0's handles would 409 and silently skip the repeat.
            handle = f"s23r7-{arm}-{role}-{i}-{stamp}-r{rep}"
            aid = _create_agent(api, handle, role, pvid)
            members.append({"agent_id": aid, "role": role})
        room_id = _create_room(api, arm, "forum-debate-value", members, stamp, rep)
        _log(f"  room={room_id} members={len(members)}")
        _freeze_ceilings(api, room_id)
        _log(
            f"  ceilings frozen (session {SESSION_WALL_S}s/{SESSION_TOKENS // 1_000_000}M tok/"
            f"100 act; social {GLOBAL_SOCIAL_TOKENS // 1_000_000}M global)"
        )
        run_id = await _open_session(room_id)
        launched = {
            "arm": arm,
            "room_id": room_id,
            "run_id": run_id,
            "nudges": n_nudges,
            "repeat_index": rep,
            "t_launch": time.time(),
        }
        for r in range(n_nudges):
            _log(f"  round {r + 1}/{n_nudges} nudge")
            baseline = await _activation_count(run_id)
            _nudge(api, room_id, NUDGES[r]["message"])
            # Anti-race gate: the outbox->attention->wake->activation chain is
            # claimed on a 0.5s worker tick but is not instant. Wait for at
            # least one NEW activation to appear before the quiescence probe
            # may fire, or it would read 0-pending and stop the arm early.
            seen = await _wait_activity(run_id, baseline)
            if seen <= baseline:
                _log(f"    round {r + 1} produced no activations (budget/hold?); proceeding")
            else:
                await _wait_quiescent(run_id)
        _log(f"  stopping arm {arm}")
        _stop(api, room_id)
        # wait for the run to hit a clean terminal (completed|DONE).
        deadline = time.monotonic() + 120.0
        while time.monotonic() < deadline:
            state, stop = _run_state(api, run_id)
            if state in ("completed", "failed", "cancelled", "closed", "interrupted"):
                _log(f"  arm {arm} -> {state} ({stop})")
                break
            time.sleep(5.0)
        else:
            state, stop = _run_state(api, run_id)
            _log(f"  arm {arm} terminal wait cap: {state} ({stop})")
        return launched
    except Exception as e:  # noqa: BLE001 — one arm's blip must not sink the round
        _log(f"  ARM {arm} rep {rep} FAILED ({type(e).__name__}: {e}); continuing to next arm")
        return None


async def main() -> int:
    api_base = os.environ.get("AGORA_EVAL_API", "http://127.0.0.1:8400")
    token = os.environ["AGORA_OPERATOR_TOKEN"]
    pvid = os.environ["AGORA_EVAL_PROFILE_VERSION_ID"]
    api = _Api(api_base, token)

    _log(f"round start api={api_base} profile_version={pvid}")
    _log("arms: " + ", ".join(f"{k}({len(m)}m,{n}rounds)" for k, m, n in ARMS))

    launched: list[dict] = []
    stamp = time.strftime("%H%M%S")
    # n repeats per arm (default 1 = the exact r7/r9 behaviour; N>=2 makes the
    # §23.3 claim statistical — the analyzer reports per-arm mean + min–max
    # spread and only calls a cross-arm delta "separable" when the repeat
    # ranges do not overlap). Repeats are SERIAL: fresh agents + a distinct
    # room per (arm, repeat), the shared global_social scope reset before
    # every run, all on the single :8090 slot.
    repeats = max(1, int(os.environ.get("AGORA_EVAL_REPETITIONS", "1") or 1))
    per_arm_spec = os.environ.get("AGORA_EVAL_REPS_PER_ARM", "").strip()
    reps_map = _reps_per_arm(repeats, per_arm_spec)
    _log(
        f"repeats per arm: {reps_map}"
        + (f" (spec: {per_arm_spec})" if per_arm_spec else " (uniform default)")
    )
    # Arm-major: each arm runs its OWN repeat count, in ARMS order. The shared
    # global_social scope is reset inside _run_arm before every run, and the
    # runs are serial on the single :8090 slot, so arm-major vs rep-major order
    # does not change per-run correctness — only the wall-clock sequence.
    # (ADR-SDX-037 / attempt-11: full:3, panel:1, solo:1 — the n=3 lives on the
    # full decision arm; panel+solo are single no-regression checks.)
    for arm, members_roles, n_nudges in ARMS:
        for rep in range(reps_map[arm]):
            rec = await _run_arm(api, arm, members_roles, n_nudges, rep, stamp, pvid)
            if rec is not None:
                launched.append(rec)

    with open(STATE_PATH, "w") as f:
        json.dump(
            {
                "topic_id": "forum-debate-value",
                "topic_version": 1,
                "code_revision": os.environ.get("AGORA_EVAL_CODE_REVISION", ""),
                "repetitions": repeats,
                "reps_per_arm": reps_map,
                "arms": launched,
            },
            f,
            indent=2,
        )
    _log(f"wrote {STATE_PATH} ({len(launched)} runs)")
    _log("round done")
    return 0


if __name__ == "__main__":
    import asyncio

    raise SystemExit(asyncio.run(main()))
