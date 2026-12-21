"""Forum re-smoke after 7d1b894 (ceilings + cooldown deferral + drain guard).

Runs IN the packaged worker container (in-process create_session + HTTP on
127.0.0.1:8400). Freezes the NEW default ceilings (agent 100k / room 200k /
global 200k, cooldown 300) with an elevated session budget so the social
ceilings are the tested constraint. ONE nudge only: round 2 must arrive via
deferred post-derived intents (no second nudge), with no epoch_mismatch /
rejected_epoch and no budget.scope_exhausted at decision 2.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid

PVID = "01a29721-bf95-76a8-8029-20747be084c0"  # mu_d v1, usable json_object
STAMP = "resmoke-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
TOPIC = (
    "Determine whether structured multi-round debate among LLM agents measurably "
    "improves the factual accuracy of their collective conclusions. Cite real, "
    "checkable sources; no fabricated citations."
)
NUDGE = (
    "Open the thread: state your best-supported position on the room topic "
    "with the evidence you have (search where you need it), and name the "
    "strongest counter-position you can find."
)


class Api:
    def __init__(self, base, token):
        self.base, self.token = base, token

    def req(self, method, path, body=None):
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
            except Exception:
                return e.code, {}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


async def scalar(sql):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    eng = create_async_engine(os.environ["AGORA_DATABASE_URL"], pool=None)
    try:
        async with eng.connect() as conn:
            return (await conn.execute(text(sql))).scalar_one()
    finally:
        await eng.dispose()


async def main():
    api = Api("http://127.0.0.1:8400", os.environ["AGORA_OPERATOR_TOKEN"])
    members = []
    for i, role in enumerate(["investigator", "auditor", "synthesizer"]):
        handle = f"resmoke-{role}-{i}-{STAMP}"
        st, body = api.req("POST", "/api/agents", {
            "handle": handle, "display_name": handle, "default_role": role,
            "profile_version_id": PVID})
        assert st == 201, f"agent create {handle}: {st} {body}"
        members.append({"agent_id": body["id"], "role": role})
        log(f"agent {handle} -> {body['id']}")

    st, body = api.req("POST", "/api/rooms", {
        "title": f"forum-resmoke {STAMP}", "topic": TOPIC,
        "mode": "open_forum", "members": members})
    assert st == 201, f"room create: {st} {body}"
    room_id = body.get("id") or body.get("room", {}).get("id")
    assert room_id, body
    log(f"room={room_id}")

    # New-default ceilings (100k agent / 200k room / 200k global, cooldown 300);
    # session budget elevated so social ceilings are the binding constraint.
    st, body = api.req("POST", f"/api/rooms/{room_id}/policy-versions", {
        "session_max_wall_seconds": 1800,
        "session_max_tokens": 300_000,
        "session_max_activations": 12,
        "room_social_tokens_per_utc_day": 200_000,
        "room_social_activations_per_utc_day": 24,
        "agent_social_tokens_per_utc_day": 100_000,
        "agent_social_activations_per_utc_day": 8,
        "global_social_tokens_per_utc_day": 200_000,
        "social_agent_cooldown_seconds": 300,
    })
    assert st == 201, f"policy freeze: {st} {body}"
    log("policy frozen: new-default ceilings, session 300k/12/1800s")

    from agora.db.session import make_engine, make_session_factory
    from agora.services.forum_sessions import ForumSessionService
    from agora.settings import AgoraSettings

    settings = AgoraSettings()
    engine = make_engine(settings)
    sf = make_session_factory(engine)
    try:
        svc = ForumSessionService(sf, settings)
        result = await svc.create_session(room_id=room_id)
        assert isinstance(result, dict), f"create_session: {result!r}"
        run_id = str(result["run_id"])
    finally:
        await engine.dispose()
    log(f"session opened run={run_id}")

    st, body = api.req("POST", f"/api/rooms/{room_id}/commands/nudge",
                       {"message": NUDGE})
    assert st == 200, f"nudge: {st} {body}"
    log("nudge sent (single nudge only)")

    # Poll up to 900s: posts + activations. Round 2 must arrive without a
    # second nudge (cooldown deferral), and no rejected_epoch / budget errors.
    deadline = time.monotonic() + 900
    last_posts = -1
    while time.monotonic() < deadline:
        n_posts = int(await scalar(
            f"select count(*) from posts where room_id='{room_id}' and activation_id is not null"))
        n_act = int(await scalar(f"select count(*) from activations where run_id='{run_id}'"))
        if n_posts != last_posts:
            log(f"posts={n_posts} activations={n_act}")
            last_posts = n_posts
        if n_act >= 12:
            log("activation ceiling (12) reached")
            break
        time.sleep(20)

    st, body = api.req("POST", f"/api/rooms/{room_id}/commands/stop", {})
    log(f"stop: {st} {body}")
    time.sleep(5)

    rows = await scalar(
        f"select string_agg(state::text || ':' || coalesce(count::text,'0'), ',') "
        f"from (select state, count(*) as count from activations where run_id='{run_id}' group by state) s")
    log(f"FINAL activations by state: {rows}")
    rej = int(await scalar(
        f"select count(*) from activations where run_id='{run_id}' and state='rejected_epoch'"))
    err = await scalar(
        f"select coalesce(string_agg(distinct error, ' | '), 'none') from activations "
        f"where run_id='{run_id}' and error is not null")
    log(f"rejected_epoch={rej} errors={err}")
    authors = await scalar(
        f"select count(distinct author) from posts where room_id='{room_id}' and activation_id is not null")
    log(f"distinct agent authors={authors} room={room_id} run={run_id}")
    print(f"RESULT room={room_id} run={run_id} posts={last_posts} rejected_epoch={rej}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
