"""§23 evaluation CLI (T8.1) — orchestrator.

Two verbs:

``evaluate``   — collect + compute + export for ALREADY-TERMINAL runs (no new
                 inference). This is the operator's reporting path and the live
                 smoke path: point it at runs that already exist (e.g. the T7.4
                 soaks) and it produces the §23.2 metric table without launching
                 anything. Per §24 no automated test uses live inference — this
                 verb is the only one that touches runs, and it only READS them.

``benchmark``  — launch the §23.1 arms for each topic (agents + rooms + runs via
                 the operator API), wait for terminal state, then evaluate all
                 of them into one CSV + Markdown report. Requires a running API
                 server + worker (live mode). Operator-run tool, not a test.

Usage:
  agora-eval evaluate --run <run_id> --topic <topic_id> --arm <arm> [--repeat-index N]
                      [--run <run_id> ...]        # repeatable
                      --out <dir>
  agora-eval benchmark --topics topics.yaml [--repeats N] [--arms solo,panel,full]
                      --out <dir>
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from agora.eval import baselines, export, topics
from agora.eval.collect import collect_run
from agora.eval.metrics import RunSnapshot


def _code_revision() -> str:
    # §23.3: the stamp must be the tree the worker image actually ran, not the
    # host HEAD at collect time (a mid-round commit would corrupt the record —
    # hit in the v6 round: collect saw bbefbc0, image carried 45dea27). The
    # launch script pins the image-verified tree via AGORA_EVAL_CODE_REVISION;
    # host HEAD remains the fallback for interactive/dev runs.
    import os

    pinned = os.environ.get("AGORA_EVAL_CODE_REVISION", "").strip()
    if pinned:
        return pinned
    import subprocess

    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=Path(__file__).resolve().parents[4],
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _default_api() -> str:
    import os

    return os.environ.get("AGORA_EVAL_API", "http://127.0.0.1:8400")


def _workflow_version() -> str:
    from agora.runtime.workflow import WORKFLOW_VERSION

    return WORKFLOW_VERSION


async def _migration_head(eng: AsyncEngine) -> str:
    """The alembic head the runs' DB actually sits at (schema-qualified; the
    app runs in schema ``agora``). A report that does not name its migrations
    is unreadable once the schema moves (§23.3)."""
    from sqlalchemy import text

    async with eng.connect() as conn:
        row = (await conn.execute(text("SELECT version_num FROM agora.alembic_version LIMIT 1"))).fetchone()
        if row is None:
            row = (await conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))).fetchone()
    return row[0] if row else "unknown"


def _repro_envelope(settings: object) -> dict[str, str]:
    """§23.3 nonsecret runtime config the runs were produced under (11e). Only
    NON-SECRET fields (SEC-4): no API keys, no DB passwords, no tokens."""
    return {
        "workflow_version": _workflow_version(),
        "model_fake": str(bool(getattr(settings, "AGORA_MODEL_FAKE", True))),
        "search_provider": str(getattr(settings, "AGORA_SEARCH_PROVIDER", "fake")),
        "global_inference_slots": str(getattr(settings, "AGORA_GLOBAL_INFERENCE_SLOTS", 1)),
        "global_tool_slots": str(getattr(settings, "AGORA_GLOBAL_TOOL_SLOTS", 2)),
        "library_search_mode": str(getattr(settings, "AGORA_LIBRARY_SEARCH_MODE", "fts")),
        "model_base_url": str(getattr(settings, "AGORA_MODEL_BASE_URL", "")),
    }


def _eval_engine(database_url: str | None) -> AsyncEngine:
    """Engine for collection. An explicit operator URL wins (the packaged
    stack's internal-only DB); otherwise the host settings'
    ``AGORA_DATABASE_URL``. Both use NullPool: short-lived connections, no
    pool state to leak (same discipline as ``make_engine``'s default)."""
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from agora.db.session import make_engine
    from agora.settings import load_settings

    if database_url:
        return create_async_engine(database_url, echo=False, future=True, poolclass=NullPool)
    return make_engine(load_settings())


# ---------------------------------------------------------------------------
# evaluate verb — read-only, no new inference
# ---------------------------------------------------------------------------


async def _evaluate_one(
    run_id: str,
    topic_id: str,
    arm: str,
    *,
    topic_version: int,
    repeat_index: int,
    repeated: bool,
    code_revision: str,
    database_url: str | None = None,
) -> RunSnapshot:
    from agora.db.session import make_session_factory

    eng = _eval_engine(database_url)
    try:
        factory: async_sessionmaker[AsyncSession] = make_session_factory(eng)
        snap = await collect_run(factory, run_id, topic_id=topic_id, arm=arm, code_revision=code_revision)
    finally:
        await eng.dispose()
    return snap


def cmd_evaluate(args: argparse.Namespace) -> int:
    if len(args.run) != len(args.topic) or len(args.run) != len(args.arm):
        print("error: --run/--topic/--arm counts must match", file=sys.stderr)
        return 2
    rep_idx = args.repeat_index if args.repeat_index else list(range(len(args.run)))
    if len(rep_idx) != len(args.run):
        print("error: --repeat-index count must match --run count", file=sys.stderr)
        return 2
    runs = [
        {"run_id": rid, "topic_id": tid, "arm": arm, "repeat_index": ri}
        for rid, tid, arm, ri in zip(args.run, args.topic, args.arm, rep_idx, strict=True)
    ]

    async def run() -> tuple[list[RunSnapshot], dict[str, str]]:
        from agora.settings import load_settings

        eng = _eval_engine(getattr(args, "database_url", None))
        try:
            repro = _repro_envelope(load_settings())
            repro["migration_head"] = await _migration_head(eng)
            snaps = [
                await _evaluate_one(
                    r["run_id"],
                    r["topic_id"],
                    r["arm"],
                    topic_version=args.topic_version,
                    repeat_index=r["repeat_index"],
                    repeated=len(runs) > 1,
                    code_revision=_code_revision(),
                    database_url=getattr(args, "database_url", None),
                )
                for r in runs
            ]
            for r, snap in zip(runs, snaps, strict=True):
                print(f"  collected {r['arm']}/{r['run_id']} -> state={snap.state} kind={snap.kind}")
            return snaps, repro
        finally:
            await eng.dispose()

    snaps, repro = asyncio.run(run())
    repeated = len(snaps) > 1
    rows = [
        export.run_row(s, topic_version=args.topic_version, repeated=repeated, repeat_index=snap_ri)
        for s, snap_ri in zip(snaps, [r["repeat_index"] for r in runs], strict=True)
    ]
    csv_p, md_p = export.write_reports(
        args.out,
        topic_version=args.topic_version,
        code_revision=_code_revision(),
        rows=rows,
        base_name=f"eval-{args.run[0][:13]}",
        notes=[
            export.gpu_coverage_note(snaps),
        ],
        repro=repro,
    )
    print(f"wrote {csv_p}")
    print(f"wrote {md_p}")
    return 0


# ---------------------------------------------------------------------------
# benchmark verb — launches the §23.1 arms (live)
# ---------------------------------------------------------------------------


class _Api:
    def __init__(self, base: str, token: str | None = None) -> None:
        self.base = base
        self.token = token

    def _req(
        self, method: str, path: str, body: dict[str, Any] | None = None, idem: bool = True
    ) -> tuple[int, dict[str, Any]]:
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method)
        r.add_header("Content-Type", "application/json")
        if self.token:
            r.add_header("Authorization", f"Bearer {self.token}")
        if idem and method in ("POST", "PATCH", "DELETE"):
            r.add_header("Idempotency-Key", str(uuid.uuid4()))
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                return e.code, json.loads(raw)
            except json.JSONDecodeError:
                return e.code, {"raw": raw}

    def get(self, path: str) -> tuple[int, dict[str, Any]]:
        return self._req("GET", path)

    def post(self, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        return self._req("POST", path, body)


def _default_budget() -> dict[str, float]:
    # Identical ceilings across arms (§23.1) — the topic may override.
    # Keys are the wire format the run-start API persists (same shape the
    # RERUN launchers use): usd / llm_calls / wall_seconds / max_activations.
    return {
        "usd": 100,
        "llm_calls": 3000,
        "wall_seconds": 14400,
        "max_activations": 80,
    }


def _launch_arm(
    api: _Api,
    topic: topics.Topic,
    arm: baselines.Arm,
    profile_version_id: str,
    budget: dict[str, float],
) -> tuple[str, str]:
    """Create fresh agents for the arm's membership shape, a room, frame, and start a run."""
    stamp = time.strftime("%H%M%S")
    members = []
    for i, role in enumerate(arm.members):
        handle = f"t81-{topic.id[:8]}-{arm.key}-{role}-{i}-{stamp}"
        st, body = api.post(
            "/api/agents",
            {
                "handle": handle,
                "display_name": handle,
                "default_role": role,
                "profile_version_id": profile_version_id,
            },
        )
        if st != 201:
            raise SystemExit(f"agent create failed ({handle}): {st} {body}")
        members.append({"agent_id": body["id"], "role": role})

    st, body = api.post(
        "/api/rooms",
        {
            "title": f"T8.1 {topic.id[:8]} {arm.key}",
            "topic": topic.frame.objective,
            "mode": topic.mode,
            "members": members,
        },
    )
    if st != 201:
        raise SystemExit(f"room create failed: {st} {body}")
    room_id = body.get("id") or body.get("room", {}).get("id")
    if not room_id:
        raise SystemExit(f"room create: no id in response {body}")

    frame = {
        "objective": topic.frame.objective,
        "scope": topic.frame.scope,
        "deliverable": topic.frame.deliverable,
        "constraints": topic.frame.constraints,
    }
    st, _ = api.post(f"/api/rooms/{room_id}/frame", {"frame": frame})
    if st != 201:
        raise SystemExit(f"frame failed: {st}")

    payload: dict[str, Any] = {
        "budget": topic.budget or budget,
        "auto_phase_exit": True,
    }
    # Arm phase-caps override the topic defaults (the §23.1 discussion lever).
    caps = dict(topic.phase_caps) if topic.phase_caps else {}
    if arm.phase_caps is not None:
        caps.update(arm.phase_caps)
    if caps:
        payload["phase_caps"] = caps
    st, body = api.post(f"/api/rooms/{room_id}/runs", payload)
    if st != 202:
        raise SystemExit(f"run start failed: {st} {body}")
    run_id = body.get("run_id") or body.get("id")
    if not run_id:
        raise SystemExit(f"run start: no run id in response {body}")
    return room_id, run_id


#: Terminal states for benchmark purposes. ``awaiting_operator`` is
#: nonterminal in the app state machine (§6.2 — it waits for a human
#: operator), but it IS terminal for model work: a ``synthesis_fallback``
#: run (ADR-0049 / §18.3) has finished all phases and produced no valid
#: synthesis, and no unattended benchmark can satisfy the operator
#: interaction. Without this entry the harness polls a finished run until
#: its full deadline and SystemExits with zero reports (v3, run
#: 01a21018-5cad). The run's honest outcome survives: the evaluator reads
#: ``stop_reason``/``partial`` from the DB ledger, never a success label.
_TERMINAL_STATES = frozenset({"completed", "failed", "cancelled", "interrupted", "awaiting_operator"})


def _wait_terminal(
    api: _Api, run_id: str, *, poll_s: float = 15.0, timeout_s: float = 7200.0
) -> tuple[str, str | None]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        st, body = api.get(f"/api/runs/{run_id}")
        if st == 200:
            state = body.get("state", "")
            if state in _TERMINAL_STATES:
                return state, body.get("stop_reason")
        time.sleep(poll_s)
    raise SystemExit(f"run {run_id} did not reach terminal state within {timeout_s}s")


def _resolve_profile_version_id(api: _Api) -> str:
    """Resolve the current usable profile version (dev-default) for agent pinning.

    The backend exposes ``GET /api/model-profiles/{profile_id}`` by UUID only —
    there is no ``/{name}`` alias (``dev-default`` is the profile's *name*, not
    its id; passing it to ``/{profile_id}`` is a UUID parse 500). Resolve by
    name through the list route instead.
    """
    st, body = api.get("/api/model-profiles")
    if st != 200:
        raise SystemExit(f"model-profiles list query failed: {st} {body}")
    profiles = body if isinstance(body, list) else body.get("items", [])
    match = next(
        (p for p in profiles if isinstance(p, dict) and p.get("name") == "dev-default"),
        None,
    )
    if match is None:
        raise SystemExit("no model profile named 'dev-default'")
    pvid = match.get("current_version_id")
    if not isinstance(pvid, str) or not pvid:
        raise SystemExit("dev-default profile has no current_version_id")
    return pvid


def cmd_benchmark(args: argparse.Namespace) -> int:
    import os

    doc = topics.load_topics(args.topics)
    token = args.token or os.environ.get("AGORA_EVAL_TOKEN")
    api = _Api(args.api, token=token)

    # ADR-0057: search preflight — a round whose retrieval input is dead
    # (SearXNG backends CAPTCHA/429-suspended -> every web_search is
    # no_results) cannot measure anything, and the failure is invisible in
    # run state (synthesis_complete, HTTP 200, 0 results; v3 ran 6/9 runs
    # against dead search for 2h and emitted 2-7 min "fast" walls). The
    # operator-supplied probe runs before the first launch and must exit
    # non-zero on no_results. Canonical packaged-stack probe:
    # ops/benchmarks/section23/preflight_search.sh.
    #
    # v5 CORRECTION: the degradation is INTERMITTENT and RECOVERS (bing flips
    # clean<->junk on ~10-30 min windows, proven 2026-11-25: clean window, then
    # junk again, then clean again). v5's launch-time-only gate passed at round
    # start (Eiffel canary, 10/10) yet the agents' research queries degraded
    # minutes later and all 3 solo runs ingested 0 sources. So the gate runs
    # BEFORE EVERY launch (not just round start) and, because the windows
    # recover, WAITS (bounded) for a clean window instead of launching into
    # junk. A contaminated launch must be deferred, not run. _search_gate is
    # a no-op when no preflight is configured.
    def _search_gate(where: str) -> None:
        import subprocess
        import time as _time

        cmd = getattr(args, "search_preflight", None)
        if not cmd:
            return
        # Patient enough to span one full bing degradation window (observed
        # 10-30 min) and reach the next clean window. The wait is "free": it
        # curls SearXNG, it does not touch the :8090 slot. A round that waits
        # the full bound without a clean window is aborting on signal — search
        # genuinely degraded for 45 min straight, so the round should not run.
        deadline = _time.monotonic() + 2700.0  # bounded: up to 45 min
        attempt = 0
        while True:
            attempt += 1
            print(
                f"search preflight ({where}, attempt {attempt}): {cmd}",
                flush=True,
            )
            rc = subprocess.call(cmd, shell=True)
            if rc == 0:
                return
            now = _time.monotonic()
            if now >= deadline:
                raise SystemExit(
                    f"search preflight failed (rc={rc}) at {where} after "
                    f"{attempt} attempts over 45 min — round aborted "
                    "(ADR-0057: a dead-search round must never masquerade "
                    "as a fast one)"
                )
            wait_s = min(60.0, max(15.0, deadline - now))
            print(
                f"  search degraded (rc={rc}); waiting {wait_s:.0f}s for a clean window before launch",
                flush=True,
            )
            _time.sleep(wait_s)

    _search_gate("round start")
    # Profile pin: an explicit --profile-id skips the alias lookup entirely
    # (no network call, no broken-alias mask).
    pvid = args.profile_id or _resolve_profile_version_id(api)
    budget = _default_budget()
    requested = [a.strip() for a in args.arms.split(",")] if args.arms else None

    # Launch each (topic x arm x repeat) SERIALLY and wait for terminal before
    # the next launch. :8090 is a single 192k slot (parallel 1): launching all
    # arms at once would make every arm's activations queue at the global
    # inference gate, so per-arm wall_seconds would include cross-arm queue
    # time — corrupting §23.2's wall/active/paused split. Serial launch means
    # each arm gets the slot unshared; identical ceilings still hold (§23.1).
    launched: list[dict[str, Any]] = []
    for t in doc.topics:
        arms = baselines.arms_for(t.mode)
        if requested:
            arms = tuple(a for a in arms if a.key in requested)
        for arm in arms:
            for rep in range(args.repeats):
                print(f"launching {t.id[:8]} {arm.key} repeat {rep} ...", flush=True)
                # ADR-0057 (v5 correction): re-gate per launch. The bing
                # degradation is intermittent and recovers, so probe the
                # research-shaped canary immediately before each run starts and
                # wait (bounded) for a clean window. v5's launch-time-only gate
                # passed at round start, then all 3 solo runs launched into a
                # junk window and ingested 0 sources. No-op when no preflight.
                _search_gate(f"{arm.key} r{rep}")
                room_id, run_id = _launch_arm(api, t, arm, pvid, budget)
                launched.append(
                    {
                        "topic": t,
                        "arm": arm,
                        "repeat": rep,
                        "room_id": room_id,
                        "run_id": run_id,
                    }
                )
                print(f"  room={room_id} run={run_id}", flush=True)
                state, stop = _wait_terminal(api, run_id)
                print(f"  {arm.key}/{run_id} -> {state} ({stop})", flush=True)

    # Evaluate all.
    code_rev = _code_revision()

    async def collect_all() -> tuple[list[tuple[RunSnapshot, int]], dict[str, str]]:
        from agora.settings import load_settings

        eng = _eval_engine(args.database_url)
        try:
            repro = _repro_envelope(load_settings())
            repro["migration_head"] = await _migration_head(eng)
            out = []
            for item in launched:
                snap = await _evaluate_one(
                    item["run_id"],
                    item["topic"].id,
                    item["arm"].key,
                    topic_version=doc.version,
                    repeat_index=item["repeat"],
                    repeated=item["repeat"] > 0 or args.repeats > 1,
                    code_revision=code_rev,
                    database_url=args.database_url,
                )
                out.append((snap, item["repeat"]))
            return out, repro
        finally:
            await eng.dispose()

    snaps_reps, repro = asyncio.run(collect_all())
    repeated = args.repeats > 1
    rows = [
        export.run_row(s, topic_version=doc.version, repeated=repeated, repeat_index=ri)
        for s, ri in snaps_reps
    ]
    csv_p, md_p = export.write_reports(
        args.out,
        topic_version=doc.version,
        code_revision=code_rev,
        rows=rows,
        # §23 benchmark ROUND label, not the topic YAML's version: the same
        # topics file is re-benchmarked many times (v1..vN rounds), so keying
        # the filename on doc.version collides across rounds. --round N gives
        # benchmark-rN; the default keeps the historical benchmark-v<topic>
        # name for runs launched without the flag.
        base_name=f"benchmark-r{args.round_}" if args.round_ is not None else f"benchmark-v{doc.version}",
        notes=[
            f"Topic version: {doc.version}; code revision: {code_rev}.",
            "A ledger `supported` label is not objective truth (§23.2).",
            "Seeding does not prove deterministic live inference (§23.3).",
            export.gpu_coverage_note([s for s, _ri in snaps_reps]),
        ],
        repro=repro,
    )
    print(f"wrote {csv_p}")
    print(f"wrote {md_p}")
    return 0


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="agora-eval", description="§23 evaluation harness")
    sub = p.add_subparsers(dest="verb", required=True)

    ev = sub.add_parser("evaluate", help="evaluate already-terminal runs (read-only)")
    ev.add_argument("--run", action="append", required=True, help="run id (repeatable)")
    ev.add_argument("--topic", action="append", required=True, help="topic id (repeatable, matches --run)")
    ev.add_argument("--arm", action="append", required=True, help="arm key (repeatable, matches --run)")
    ev.add_argument(
        "--repeat-index",
        type=int,
        action="append",
        default=None,
        help="repeat index per run (repeatable; defaults to 0..n-1)",
    )
    ev.add_argument("--topic-version", type=int, default=1)
    ev.add_argument("--out", required=True, help="output directory")
    ev.add_argument(
        "--database-url",
        default=None,
        help="explicit DB the runs live in (default: the host settings' AGORA_DATABASE_URL)",
    )
    ev.set_defaults(func=cmd_evaluate)

    bm = sub.add_parser("benchmark", help="launch §23.1 arms + wait + evaluate (live)")
    bm.add_argument("--topics", required=True, help="topics YAML file")
    bm.add_argument("--repeats", type=int, default=1)
    bm.add_argument("--arms", default=None, help="comma-separated arm keys (default: all for mode)")
    bm.add_argument("--api", default=_default_api(), help="API base URL")
    bm.add_argument(
        "--search-preflight",
        default=None,
        help="shell command to verify search health BEFORE any launch (ADR-0057); "
        "must exit non-zero when search returns no results. Canonical: "
        "ops/benchmarks/section23/preflight_search.sh",
    )
    bm.add_argument("--token", default=None, help="bearer token (prod API; env fallback AGORA_EVAL_TOKEN)")
    bm.add_argument(
        "--profile-id",
        default=None,
        help="pin a specific model profile id (default: resolve /model-profiles/dev-default)",
    )
    bm.add_argument(
        "--database-url",
        default=None,
        help=(
            "explicit DB for collection (postgresql+asyncpg://...). "
            "Default: the host settings' AGORA_DATABASE_URL — wrong when the "
            "harness runs on the host but the runs live in a packaged stack's "
            "internal-only DB. Name the DB the runs were written to."
        ),
    )
    bm.add_argument("--out", required=True, help="output directory")
    bm.add_argument(
        "--round",
        type=int,
        default=None,
        dest="round_",
        metavar="N",
        help="benchmark round label — output files become benchmark-r<N>.csv/.md "
        "(default: benchmark-v<topic-version>, keyed on the topic YAML's version, "
        "which does NOT advance when the same topics file is re-benchmarked)",
    )
    bm.set_defaults(func=cmd_benchmark)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
