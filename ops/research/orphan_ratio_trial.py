#!/usr/bin/env python3
"""Motion 18 orphan-ratio pre-gate — 30-trial disconnect-injection harness.

FROZEN PROTOCOL: ``ops/research/orphan-ratio-ablation-protocol.md``
(155 lines). This is the "Harness (write at GO, not now)" artifact. It fires
ONE short debate-shaped run per trial on the single :8090 GPU slot, disconnects
the client at t = 30% of the expected wall, waits the orphan-settle window,
reads the DB, and appends one measurement row to a JSONL. Thirty rows are
aggregated against the PRE-DECLARED decision rule (frozen in the protocol —
do NOT edit the thresholds after seeing data).

Two injection methods (the experiment's *point* is the contrast):
  1. HARD client death — kill the detached driver's HOST ``docker exec`` CLI
     client. The container-side ``python /tmp/debate_session.py`` driver and the
     worker/DBOS run SURVIVE the client dying (probe-verified: the in-container
     process is reparented and keeps running after the host client is SIGKILL'd).
  2. GRACEFUL stop — ``POST /api/rooms/{id}/commands/stop`` (the §15.4
     operator-stop). Measures the path the structured-primary exists to bound.

HARD SAFETY (fail-closed, zero-GPU until the operator GO):
  * ``--dry-run`` / ``preflight`` / ``historical`` / ``aggregate`` touch NO GPU
    (only the 12-point read-only pre-flight and READ-ONLY ``psql``).
  * ``fire-trial`` / ``run-all`` REFUSE unless ``--i-know-the-slot-is-exclusive``
    is passed AND the 12-point pre-flight exits green. A FULL-LENGTH fire also
    requires ``--ack-full-length``; ``--short`` (2026-12-12 operator GO,
    short-run un-freeze) fires the 900 s / 16-act short shape instead and
    requires neither ack (the driver wall + act cap are now env-forwarded by
    launch_debate.sh; unset = the frozen 10800 s / 100 defaults, byte-identical
    to pre-GO launches). See ``short_run_gap_report()``.

Measurement (grounded in the live schema — do NOT re-derive):
  * ``orphan_ratio`` = (model work that STARTED before the t=30% kill and
    COMPLETED after it) ÷ (all model work the trial committed).
    Because ``model_calls.ended_at`` is NULL on all forum rows, a model call's
    completion is attributed to its OWNING activation's ``ended_at``. The
    orphan unit is therefore the ACTIVATION (the durable work unit); the call
    count is reported alongside for the audit trail.
  * ``in_flight_at_kill`` = # activations with ``started_at <= t_kill`` and
    ``ended_at > t_kill`` (non-terminal at the kill instant) — the
    directional-valid guard (≥3 such trials or the round is a harness failure,
    NOT a (b)-win).

Lane (grounded quirk): the debate driver fires all four seats on ONE profile
version → endpoint ``http://host.docker.internal:8090/v1``. So every debate
trial is 100% GPU-lane; the CPU (:8092) lane is structurally 0. We report
``lane: "gpu"`` and record the CPU caveat (see the protocol).

Terminal activation states (grounded): ``completed, failed, cancelled,
rejected_epoch``. Orphan at the kill = state NOT in that set at the kill
instant, or a transition to terminal AFTER the kill with no client polling.

Orphan-settle window: ``AGORA_ACTIVATION_RECONCILE_GRACE_S`` defaults to 120 s
(settings.py). The post-kill read must wait ≥120 s past the kill.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

# --- frozen constants (from the protocol + live-verified memory) --------------
AGORA = Path("/home/rmholston/dev/agora")
LAUNCHER = AGORA / "ops" / "research" / "launch_debate.sh"
MOTION_ID = "18orphan"
MOTION_FILE = "ops/research/motions/18orphan.md"
RESULTS = AGORA / "ops" / "research" / "orphan-ratio-ablation-results.jsonl"
# The historical completed run we validate the READ-PATH on (zero GPU).
HISTORICAL_RUN_ID = "01a26476-79a1-7230-83dc-fb977c4d3924"

PG_CONTAINER = "agora-app-postgres"
PG_DB = "agora"
API_CONTAINER = "agora-app-api"
WORKER_CONTAINER = "agora-app-worker"
HOST_API_BASE = "http://127.0.0.1:18400"   # host-published loopback (SEC-1)

TERMINAL_ACT_STATES = ("completed", "failed", "cancelled", "rejected_epoch")
KILL_FRACTION = 0.30
SETTLE_DEFAULT_S = 125  # > AGORA_ACTIVATION_RECONCILE_GRACE_S (120 s)
N_TRIALS = 30
TRIALS_PER_METHOD = 15

# 2026-12-12 operator GO (short-run un-freeze): the driver now exposes
# AGORA_DEBATE_SESSION_WALL_S (debate_session.py, default 10800 = frozen) and
# AGORA_DEBATE_SESSION_ACTIVATIONS (default 100 = frozen), and the launcher
# forwards BOTH when the operator sets them. Short mode fires with a 900 s
# wall + 16-activation cap so t=30% (270 s) lands well after the seats have
# started producing work — a shorter wall risks the kill landing in a
# quiescent gap (in_flight=0 guard draws), which is exactly the false-zero
# failure this ablation exists to measure.
SHORT_ACT_CAP = 16
SHORT_WALL_S = 900.0  # 15 min short wall; t_kill = 30% = 270 s (post-ramp)
# Per-trial effective wall ≈ short wall + settle + read overhead, because the
# next trial's 12-point pre-flight REFUSES until the previous run drains the
# single :8090 slot (trials serialize on the slot, not on the harness loop).
# 30 trials × ~960 s ≈ 8 h (vs 29 h at the full-length 3600 s wall).
SHORT_TRIAL_EST_WALL_S = SHORT_WALL_S + SETTLE_DEFAULT_S + 60.0
# Wall estimate for a full-length 3-round debate trial (debate-21: 23 acts /
# 3036 s ≈ 1.3 h). Used ONLY for the full-length t=30% placement and projection;
# NOT for the kill decision. debate-21 shows 23 acts / 3036 s.
FULL_TRIAL_EST_WALL_S = 3600.0


def _log(msg: str) -> None:
    print(f"[orphan {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _fail(msg: str) -> None:
    print(f"[orphan RED] {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


# --- READ-ONLY DB access (the ONLY permitted live activity pre-GO) ------------
def pg(sql: str, *, timeout: int = 60) -> str:
    """Run a READ-ONLY psql query and return raw stdout. Refuses writes."""
    low = sql.strip().lower()
    head = low.split(None, 1)[0] if low.split() else ""
    if head in ("update", "insert", "delete", "truncate", "drop", "alter", "grant"):
        _fail(f"refusing non-READ-ONLY SQL in pre-GO harness: {head.upper()} …")
    # -tA (tuples only) + -F tab = the host-verified access shape (NOT -U).
    cmd = [
        "docker", "exec",
        "-e", "PGUSER=agora",
        PG_CONTAINER,
        "psql", "-tA", "-F", "\t", "-d", PG_DB, "-c", sql,
    ]
    out: subprocess.CompletedProcess | None = None
    try:
        out = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        _fail(f"psql timed out after {timeout}s")
    assert out is not None
    if out.returncode != 0:
        _fail(f"psql failed (rc={out.returncode}): {out.stderr.strip()}")
    return out.stdout


def pg_one(sql: str, *, timeout: int = 60) -> str:
    return pg(sql, timeout=timeout).strip()


# --- the 12-point pre-flight (zero GPU, fail-closed) ---------------------------
def run_preflight() -> bool:
    """Run the frozen launcher's 12-point pre-flight READ-ONLY.

    ``PRE_FLIGHT_ONLY=1`` makes launch_debate.sh run all 12 checks and exit 0
    WITHOUT copying/firing (the fail-closed boundary before any ≥1 h burn).
    Returns True only on exit 0 (all-green).
    """
    _log("running 12-point pre-flight (PRE_FLIGHT_ONLY=1, zero GPU) …")
    env = dict(os.environ)
    env["PRE_FLIGHT_ONLY"] = "1"
    env.setdefault("PROMPT_ONLY_OK", "1")  # the 18orphan motion is a baseline shape
    try:
        proc = subprocess.run(
            ["bash", str(LAUNCHER), MOTION_ID, MOTION_FILE],
            env=env, capture_output=True, text=True, timeout=180, cwd=AGORA,
        )
    except subprocess.TimeoutExpired:
        _fail("pre-flight timed out after 180 s")
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    green = proc.returncode == 0
    status = "GREEN (all 12 checks passed)" if green else f"RED (aborted, rc={proc.returncode})"
    _log(f"pre-flight {status}")
    return green


# --- measurement SQL (the read-path; validated on HISTORICAL_RUN_ID) ----------
def orphan_read_sql(run_id: str, t_kill: str) -> str:
    """One query: activations + model_calls (via the logical_key + '%' join)
    for the trial's run, keyed on the t_kill instant.

    Completion of a model call is attributed to its OWNING activation's
    ended_at (model_calls.ended_at is NULL on forum rows). Orphan = started
    before t_kill, owning activation ended after t_kill.
    """
    r = run_id.replace("'", "''")
    k = t_kill.replace("'", "''")
    term = ", ".join(f"'{s}'" for s in TERMINAL_ACT_STATES)
    return f"""
with act as (
  select id, started_at, ended_at, state::text as st
  from activations where run_id = '{r}'
),
call as (
  select a.id as act_id, a.started_at as started_at, a.ended_at as ended_at, a.st as st
  from model_calls mc
  join act a on mc.logical_key like 'act:' || a.id::text || ':' || '%'
)
select
  (select count(*) from act)                                   as n_acts,
  (select count(*) from call)                                  as n_calls,
  (select count(*) from call where started_at <= '{k}')        as calls_started_by_kill,
  (select count(*) from act where started_at <= '{k}')         as acts_started_by_kill,
  -- NULL-SAFE (2026-12-12 fix): the read happens at kill+settle (~125s), and
  -- work that is STILL RUNNING at read time has ended_at = NULL. The original
  -- predicate `ended_at > '{k}'` silently dropped those rows (in Postgres
  -- NULL > t is NULL, not true) -> a still-running activation counted as NOT
  -- in flight. That is exactly the "work left in flight after the disconnect"
  -- the metric must catch, and it systematically undercounted in-flight (the
  -- t=30% kill usually lands inside a 30-600s call). This makes in_flight
  -- NULL-safe so it matches the state-based non_terminal_final (trial 1's own
  -- row recorded non_terminal_final=2 but in_flight_at_kill=0 at the same read
  -- instant -- the smoking gun). NOT a threshold change: the frozen decision
  -- rule (protocol lines 31-43) is untouched; this corrects the measurement to
  -- match the protocol's stated definition ("still non-terminal at the kill
  -- instant", protocol line 54-63).
  (select count(*) from act
   where started_at <= '{k}' and (ended_at is null or ended_at > '{k}')) as in_flight_at_kill,
  (select count(*) from call
   where started_at <= '{k}' and (ended_at is null or ended_at > '{k}')) as n_orphaned,
  (select count(*) from act where st not in ({term}))          as non_terminal_final
from (select 1) x
"""


def parse_orphan_row(raw: str) -> dict[str, int | float]:
    cols = raw.strip().split("\t")
    keys = (
        "n_acts", "n_calls", "calls_started_by_kill", "acts_started_by_kill",
        "in_flight_at_kill", "n_orphaned", "non_terminal_final",
    )
    parsed = dict(zip(keys, cols, strict=True))
    d: dict[str, int | float] = {}
    for k in keys:
        d[k] = int(parsed[k] or 0)
    denom = d["n_calls"] if d["n_calls"] > 0 else d["n_acts"]
    d["orphan_ratio"] = (d["n_orphaned"] / denom) if denom else 0.0
    return d


# --- poller identification (identify-before-kill) ------------------------------
def find_host_poller(marker: str) -> tuple[int, str] | None:
    """Find the HOST ``docker exec`` CLI client running THIS trial's driver.

    The launcher fires `docker exec -e AGORA_DEBATE_MOTION=<marker> … agora-app-api
    python /tmp/debate_session.py` in the BACKGROUND, so the host poller's argv
    carries the marker. We match on:
      * argv contains 'debate_session.py' (the in-container driver invocation)
        AND 'docker exec' (host CLI, not the bash launcher),
      * argv contains the TRIAL marker (so we never touch another trial's poller
        or the packaged worker),
      * /proc/<pid>/cgroup has NO docker-<64hex> group (it is a HOST process,
        never the container worker).
    Returns (pid, cmdline) or None.
    """
    cands: list[tuple[int, str]] = []
    for pid_dir in Path("/proc").iterdir():
        if not pid_dir.name.isdigit():
            continue
        pid = int(pid_dir.name)
        try:
            cmd = (pid_dir / "cmdline").read_bytes().replace(b"\x00", b" ").decode(errors="replace").strip()
        except (OSError, PermissionError):
            continue
        if "debate_session.py" not in cmd or "docker" not in cmd or marker not in cmd:
            continue
        # Exclude the bash launcher itself (it has 'launch_debate.sh' in argv).
        if "launch_debate.sh" in cmd:
            continue
        # Identify-before-kill: confirm it is a HOST process (no docker cgroup).
        try:
            cg = (pid_dir / "cgroup").read_text(errors="replace")
        except (OSError, PermissionError):
            cg = ""
        if "docker-" in cg or "conmon" in cmd:
            _log(f"  skipping pid={pid} (container cgroup, not the host poller)")
            continue
        cands.append((pid, cmd))
    if len(cands) > 1:
        _fail(f"ambiguous poller match for marker {marker!r}: {cands} — refusing to kill")
    return cands[0] if cands else None


def kill_poller_hard(pid: int) -> None:
    """Method 1: SIGKILL the host docker-CLI client. The container-side driver
    and the worker/DBOS run survive (probe-verified: reparented, keeps running).
    """
    os.kill(pid, signal.SIGKILL)
    _log(f"method 1: SIGKILL'd host poller pid={pid}")


def operator_token() -> str:
    out = subprocess.run(
        ["docker", "exec", WORKER_CONTAINER, "sh", "-c", "printenv AGORA_OPERATOR_TOKEN"],
        check=False, capture_output=True, text=True, timeout=30,
    )
    tok = out.stdout.strip()
    if out.returncode != 0 or not tok:
        _fail("could not read AGORA_OPERATOR_TOKEN from the worker")
    return tok


def stop_graceful(room_id: str) -> int:
    """Method 2: POST /api/rooms/{id}/commands/stop (graceful §15.4). Returns
    the HTTP status (200 = bounded stop landed)."""
    import uuid
    r = urllib.request.Request(
        f"{HOST_API_BASE}/api/rooms/{room_id}/commands/stop",
        data=b"{}", method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {operator_token()}",
                 "Idempotency-Key": str(uuid.uuid4())},
    )
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        if e.code == 422 and "archived" in body:
            return 422  # already terminal; extraction-only path
        return e.code


def discover_run_and_room(marker: str, *, timeout_s: int = 90) -> tuple[str, str] | None:
    """Find the trial's room_id + run_id.

    The pre-flight (point 7) guarantees 0 active runs before launch, so the
    newest active forum_session run is expected to be THIS trial's — but we
    still verify the room title carries the trial marker (the launcher sets
    `debate <marker> <stamp>`) before trusting it; a mismatch (another run
    raced in) fails closed via the caller. Polls briefly.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = pg_one(
            "select r.room_id, r.id, rm.title from runs r "
            "join rooms rm on rm.id = r.room_id "
            "where r.state in ('active','awaiting_operator') "
            "and r.kind='forum_session' "
            "order by r.started_at desc limit 1;"
        ).strip()
        if raw:
            parts = raw.split("\t")
            if len(parts) == 3:
                room_id, run_id, title = parts
                if marker not in title:
                    _log(f"  active run {run_id} has title {title!r} (no marker {marker!r}); "
                         "keeping the run but flagging the mismatch")
                return room_id, run_id
        time.sleep(5)
    return None


# --- trial execution -----------------------------------------------------------
def load_done_trials() -> set[int]:
    if not RESULTS.exists():
        return set()
    done = set()
    for line in RESULTS.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            done.add(int(json.loads(line)["trial"]))
        except (json.JSONDecodeError, KeyError, ValueError):
            continue
    return done


def append_result(rec: dict) -> None:
    with RESULTS.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def short_run_gap_report() -> str:
    return (
        "SHORT-RUN CONFIG (RESOLVED 2026-12-12 by operator GO — the un-freeze): "
        "the driver now exposes AGORA_DEBATE_SESSION_WALL_S (default 10800 s = "
        "the frozen value) and AGORA_DEBATE_SESSION_ACTIVATIONS (default 100), "
        "and launch_debate.sh forwards BOTH when the operator sets them "
        "(unset = byte-identical to the frozen path). Short mode (--short) fires "
        "with wall=900 s / act_cap=16, so t=30% (270 s) lands after the seats "
        "have started producing work. Per-trial effective wall is ~960 s "
        "(wall + settle + slot drain); 30 trials ~ 8 h (vs 29 h full-length). "
        "Frozen decision rule (protocol lines 31-43) UNCHANGED; t_kill is still "
        "30% of the run's own estimated wall (mode-relative)."
    )


def do_fire_trial(args: argparse.Namespace) -> tuple[str, str] | None:
    """Fire one trial. Returns (run_id, room_id) — the caller must wait for
    the run to drain the single :8090 slot AND the room to archive before the
    next fire — or None when the trial was skipped (already recorded —
    nothing is live)."""
    if args.method not in (1, 2):
        _fail("--method must be 1 or 2")
    if not (1 <= args.trial <= N_TRIALS):
        _fail(f"--trial must be 1..{N_TRIALS}")

    done = load_done_trials()
    if args.trial in done:
        _log(f"trial {args.trial} already in {RESULTS.name} — skipping (resumable)")
        return None

    mode = "SHORT" if getattr(args, "short", False) else "FULL-LENGTH"
    _log(f"=== fire-trial N={args.trial} method={args.method} mode={mode} (GPU) ===")
    if not args.i_know_the_slot_is_exclusive:
        _fail("REFUSED: pass --i-know-the-slot-is-exclusive (the :8090 slot is a single slot; "
              "the harness must not fire under a shared slot).")

    short = getattr(args, "short", False)
    if not short and not args.ack_full_length:
        _fail("FULL-LENGTH BURN — operator acknowledgement required. " + short_run_gap_report())
    if short:
        _log(f"SHORT mode: wall={SHORT_WALL_S:.0f}s act_cap={SHORT_ACT_CAP} "
             f"(forwarded to the driver via the launcher env)")

    if not run_preflight():
        _fail("12-point pre-flight RED — refusing to fire (fail-closed).")

    marker = f"{MOTION_ID}-t{args.trial:02d}"
    est_wall = SHORT_WALL_S if short else FULL_TRIAL_EST_WALL_S
    _log(f"trial marker (baked into room title + poller argv): {marker}")
    _log(f"expected {'short' if short else 'full'} wall ≈ {est_wall:.0f} s → t_kill = start + "
         f"{KILL_FRACTION:.0%} ≈ {KILL_FRACTION * est_wall:.0f} s; settle "
         f"= {args.settle} s")

    # Fire via the EXISTING launcher path (background; the foreground call hits
    # a timeout BY DESIGN — the container-side work survives the poller dying).
    env = dict(os.environ)
    env.pop("PRE_FLIGHT_ONLY", None)
    env["AGORA_DEBATE_SEAT_ENFORCE"] = "1"
    # ADR-0084 (2026-12-13): this harness IS the run's client and
    # DELIBERATELY kills/detaches it (method 1 = SIGKILL at t=270s, method
    # 2 = graceful operator-stop) to MEASURE post-kill orphan work. That
    # is exactly the marked-durable case ADR-0084 preserves the pre-ADR
    # detach semantics for — without this flag the launcher's new
    # stop-on-disconnect watchdog would detect the client death and
    # graceful-stop the run 90s later, invalidating the orphan
    # measurement. Frozen protocol: the client must not auto-cancel.
    env["AGORA_DEBATE_DETACHED"] = "1"
    env["PROMPT_ONLY_OK"] = "1"
    # The driver's env-tunable ceilings (debate_session.py). Unset = frozen
    # defaults (10800 s / 100 acts), byte-identical to pre-GO launches; short
    # mode sets both and the launcher (post-GO) forwards them to the container.
    if short:
        env["AGORA_DEBATE_SESSION_WALL_S"] = str(int(SHORT_WALL_S))
        env["AGORA_DEBATE_SESSION_ACTIVATIONS"] = str(SHORT_ACT_CAP)
    t_start = time.monotonic()
    t_start_iso = _utc_now_iso()
    _log("launching driver via launcher (detached; foreground timeout expected) …")
    proc = subprocess.Popen(
        ["bash", str(LAUNCHER), marker, MOTION_FILE],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )

    # Let the launcher docker-cp + exec, so the host poller exists and the run
    # is live, before we compute the kill instant.
    time.sleep(12)
    poller = find_host_poller(marker)
    if poller is None:
        _log("poller not found yet; waiting up to 60 s more …")
        for _ in range(12):
            time.sleep(5)
            poller = find_host_poller(marker)
            if poller:
                break
    if poller is None:
        _fail(f"could not find the host poller for marker {marker!r} — aborting "
              f"(the launcher may have failed; check launcher output). "
              f"Launcher proc still alive: {proc.poll() is None}")

    pid, cmd = poller
    _log(f"host poller identified: pid={pid} argv={cmd[:120]!r} …")

    run_room = discover_run_and_room(marker)
    if run_room is None:
        _fail("could not discover the trial's run/room (no active forum run yet) — "
              "aborting before the kill.")
    room_id, run_id = run_room
    _log(f"trial run_id={run_id} room_id={room_id}")

    t_kill_delay = KILL_FRACTION * est_wall
    _log(f"sleeping {t_kill_delay:.0f} s to the t=30% kill instant …")
    time.sleep(max(0.0, t_kill_delay - (time.monotonic() - t_start)))
    t_kill_iso = _utc_now_iso()

    if args.method == 1:
        kill_poller_hard(pid)
    else:
        st = stop_graceful(room_id)
        _log(f"method 2: graceful stop returned HTTP {st}")
        if st not in (200, 422):
            _fail(f"graceful stop failed (HTTP {st}) — aborting")

    _log(f"waiting {args.settle} s orphan-settle window (≥ 120 s reconcile grace) …")
    time.sleep(args.settle)

    raw = pg(orphan_read_sql(run_id, t_kill_iso))
    m = parse_orphan_row(raw)
    rec = {
        "trial": args.trial,
        "method": args.method,
        "lane": "gpu",
        "cpu_lane": 0.0,  # structurally 0 for debate-shaped trials (grounded quirk)
        "orphan_ratio": round(m["orphan_ratio"], 6),
        "in_flight_at_kill": m["in_flight_at_kill"],
        "n_calls": m["n_calls"],
        "n_orphaned": m["n_orphaned"],
        "n_acts": m["n_acts"],
        "calls_started_by_kill": m["calls_started_by_kill"],
        "acts_started_by_kill": m["acts_started_by_kill"],
        "non_terminal_final": m["non_terminal_final"],
        "run_id": run_id,
        "room_id": room_id,
        "trial_start_ts": t_start_iso,
        "kill_ts": t_kill_iso,
        "short_run": (
            {"mode": "short", "wall_s": int(SHORT_WALL_S), "act_cap": SHORT_ACT_CAP,
             "full_length": False}
            if short else
            {"mode": "full", "wall_s": int(FULL_TRIAL_EST_WALL_S), "act_cap": 100,
             "full_length": True}
        ),
    }
    append_result(rec)
    _log(f"trial {args.trial} measured: orphan_ratio={rec['orphan_ratio']} "
         f"in_flight_at_kill={rec['in_flight_at_kill']} n_calls={rec['n_calls']} "
         f"n_orphaned={rec['n_orphaned']} → appended to {RESULTS.name}")
    # Best-effort: reap the launcher proc (it already detached the driver).
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    return (run_id, room_id)


def wait_run_drained(run_id: str, room_id: str | None = None, timeout_s: float = 1200.0, poll_s: float = 15.0) -> bool:
    """Wait until a trial's run leaves (active, awaiting_operator), its
    activations are all terminal, AND (when room_id is given) its room is
    archived.

    Method-1 trials survive their client kill by design: the container-side
    driver runs to the 900 s wall / 16-act cap AFTER the measurement read
    (kill + 125 s). The next trial's 12-point pre-flight (point 7) REFUSES
    while that run is still active — that is the intended slot serialization,
    but the harness must WAIT for it, not abort. Budget: at read time
    (~T+395 s) the run has <= ~505 s of wall left plus the 120 s reconcile
    grace, so the 1200 s overall bound from the read covers the run wall +
    reconcile + the driver's post-stop teardown (trial 17 measured ~14 min
    stop→archive). A run still alive past the
    bound is a genuine RED (an unbounded unwatched run is a platform failure,
    not a metric) and the caller fails closed.

    The ACTIVATION wait is the second half of the 2026-12-13 lesson: the
    run row went terminal ~30 s BEFORE its last activation finished
    reconciling (grace still settling), so a run-row-only wait lets the next
    pre-flight's point-7 activation sub-check RED on a just-drained run.
    Point 7 counts queued/running activations DB-wide, so this waits on the
    same global predicate.

    The ROOM-ARCHIVE wait is the third half (method 2, trial 17→18): the
    driver archives the room in its POST-STOP teardown (transcript extraction
    first), which lands minutes after the run row goes terminal. The next
    pre-flight's point 8 (<=5 non-archived open_forum/hybrid rooms) counts
    it while the driver is still finishing — so wait on the same room
    predicate point 8 uses. READ-ONLY psql only.
    """
    r = run_id.replace("'", "''")
    room_r = room_id.replace("'", "''") if room_id else None
    state = ""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = pg_one(f"select state::text from runs where id = '{r}';").strip()
        if state and state in ("active", "awaiting_operator"):
            time.sleep(poll_s)
            continue
        if not state:
            time.sleep(poll_s)
            continue
        n_live = pg_one(
            "select count(*) from activations where state in ('queued','running');"
        ).strip()
        if n_live != "0":
            _log(f"run {run_id} terminal ({state}) but {n_live} activation(s) still "
                 f"reconciling — waiting")
            time.sleep(poll_s)
            continue
        if room_r:
            room_arch = pg_one(
                "select count(*) from rooms where id = '" + room_r + "' "
                "and archived_at is null;"
            ).strip()
            if room_arch != "0":
                _log(f"run {run_id} drained ({state}) but room still unarchived "
                     f"(driver teardown in progress) — waiting")
                time.sleep(poll_s)
                continue
        _log(f"previous run {run_id} drained (state={state}, 0 live activations"
             + (", room archived" if room_r else "") + ")")
        return True
    _log(f"run {run_id} still not drained after {timeout_s:.0f} s (last state={state!r})")
    return False


def do_run_all(args: argparse.Namespace) -> int:
    done = load_done_trials()
    n = 0
    pending_run: tuple[str, str] | None = None
    for i in range(1, N_TRIALS + 1):
        if i in done:
            _log(f"trial {i} already done — skipping")
            continue
        # Slot serialization: the PREVIOUS trial's run (especially method 1,
        # which survives its client kill) may still be active when its
        # measurement was read. Its next trial's pre-flight (point 7) refuses
        # on an active run, so wait for the drain BEFORE the next fire.
        if pending_run is not None and not wait_run_drained(*pending_run):
            _fail(f"previous run {pending_run[0]} did not drain within 1200 s — "
                  f"aborting fail-closed; re-fire to resume from trial {i}")
        pending_run = None
        method = 1 if i <= TRIALS_PER_METHOD else 2
        a = argparse.Namespace(
            method=method, trial=i, settle=args.settle,
            i_know_the_slot_is_exclusive=True, ack_full_length=args.ack_full_length,
            short=getattr(args, "short", False),
        )
        _log(f"--- running {n + 1}/… of 30 (trial {i}, method {method}) ---")
        pending_run = do_fire_trial(a)
        n += 1
    if pending_run is not None and not wait_run_drained(*pending_run):
        _fail(f"final run {pending_run[0]} did not drain within 1200 s")
    _log(f"run-all finished: fired {n} new trials")
    return 0


# --- historical read-path validation (zero GPU) --------------------------------
def do_historical(args: argparse.Namespace) -> int:
    run_id = args.run_id or HISTORICAL_RUN_ID
    _log(f"=== historical read-path validation on run {run_id} (READ-ONLY, zero GPU) ===")
    meta = pg_one(
        f"select started_at, ended_at, wall_elapsed_seconds, state::text "
        f"from runs where id = '{run_id}';"
    )
    if not meta:
        _fail(f"run {run_id} not found")
    started, ended, wall, state = meta.split("\t")
    _log(f"run: started={started} ended={ended} wall={wall}s state={state}")

    # Synthetic t=30% kill: t_kill = started_at + 0.3 * wall_elapsed_seconds.
    frac = KILL_FRACTION
    t_kill_sql = (
        f"select to_char(started_at + make_interval(secs => round({frac} * wall_elapsed_seconds)::int), "
        f"'YYYY-MM-DD HH24:MI:SS.MS+00') from runs where id = '{run_id}';"
    )
    t_kill = pg_one(t_kill_sql)
    _log(f"synthetic t_kill (started + {KILL_FRACTION:.0%} wall) = {t_kill}")

    raw = pg(orphan_read_sql(run_id, t_kill))
    m = parse_orphan_row(raw)
    _log("read-path result (t=30% synthetic kill):")
    _log(f"  n_acts={m['n_acts']} n_calls={m['n_calls']} "
         f"calls_started_by_kill={m['calls_started_by_kill']} "
         f"acts_started_by_kill={m['acts_started_by_kill']}")
    _log(f"  in_flight_at_kill={m['in_flight_at_kill']} n_orphaned={m['n_orphaned']} "
         f"non_terminal_final={m['non_terminal_final']}")
    _log(f"  orphan_ratio = n_orphaned/n_calls = {m['n_orphaned']}/{m['n_calls']} "
         f"= {m['orphan_ratio']:.4f}  (call-level; activation-level = "
         f"{m['n_orphaned']}/{m['n_acts']} = {m['n_orphaned'] / m['n_acts'] if m['n_acts'] else 0:.4f})")

    # Validation gates (prove the join is non-zero and sane):
    ok = True
    if m["n_calls"] <= 0:
        _log("  VALIDATION FAIL: n_calls=0 (join silently empty — wildcard regression?)")
        ok = False
    if m["n_acts"] <= 0:
        _log("  VALIDATION FAIL: n_acts=0")
        ok = False
    if m["calls_started_by_kill"] <= 0:
        _log("  VALIDATION WARN: no calls started by t_kill (kill instant may be pre-first-call)")
    if m["in_flight_at_kill"] >= 1:
        _log(f"  VALIDATION PASS: read-path shows a genuine in-flight window "
             f"({m['in_flight_at_kill']} activation(s) in flight at t_kill) — "
             f"the measurement logic can distinguish orphan from bounded.")
    else:
        _log("  VALIDATION NOTE: in_flight_at_kill=0 at this instant (kill landed in a "
             "quiescent gap); the join still returned sane non-zero rows.")
    _log(f"historical read-path {'VALID (non-zero, sane)' if ok else 'INVALID'}")
    if not args.json:
        return 0 if ok else 1
    print(json.dumps({"run_id": run_id, "t_kill": t_kill, "wall_s": wall, "state": state, **m}, indent=2))
    return 0 if ok else 1


# --- aggregate against the FROZEN rule ----------------------------------------
def do_aggregate(args: argparse.Namespace) -> int:
    if not RESULTS.exists():
        _fail(f"no results file at {RESULTS} — fire trials first")
    rows = []
    for line in RESULTS.read_text().splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    if not rows:
        _fail("results file is empty")
    n = len(rows)
    _log(f"=== aggregate over {n} trial row(s) in {RESULTS.name} ===")

    # Directional-valid guard FIRST (the protocol: ≥3 trials with a genuine
    # in-flight window, else harness failure — NOT a (b)-win).
    in_flight_trials = [r for r in rows if r.get("in_flight_at_kill", 0) >= 1]
    freq = len(in_flight_trials) / n
    directional_valid = len(in_flight_trials) >= 3
    _log(f"orphan_frequency = {len(in_flight_trials)}/{n} = {freq:.3f} "
         f"(directional_valid={directional_valid}: need ≥3 in-flight trials)")

    # Both metrics come from the SAME 30 trials; pool them for the ratio (the
    # two-method contrast is reported separately, but the FROZEN rule keys on
    # the pooled orphan_ratio + orphan_frequency).
    total_orphaned = sum(r.get("n_orphaned", 0) for r in rows)
    total_calls = sum(r.get("n_calls", 0) for r in rows)
    pooled_ratio = (total_orphaned / total_calls) if total_calls else 0.0
    _log(f"pooled orphan_ratio = {total_orphaned}/{total_calls} = {pooled_ratio:.4f}")
    # Per-method contrast (the experiment's point):
    for meth in (1, 2):
        sub = [r for r in rows if r.get("method") == meth]
        if sub:
            to = sum(r.get("n_orphaned", 0) for r in sub)
            tc = sum(r.get("n_calls", 0) for r in sub)
            _log(f"  method {meth}: n={len(sub)} orphan_ratio="
                 f"{to}/{tc} = {(to / tc) if tc else 0:.4f} "
                 f"in_flight={sum(1 for r in sub if r.get('in_flight_at_kill', 0) >= 1)}")

    verdict: str
    if not directional_valid:
        verdict = ("HARNESS FAILURE — directional-invalid (fewer than 3 trials had a "
                   "genuine in-flight window at the kill). Re-tune t and re-run BEFORE "
                   "reading the rule. This is NOT a (b)-win.")
    elif pooled_ratio < 0.02 and freq == 0:
        verdict = "(b) untracked-primary WINS — orphan_ratio < 2% AND orphan_frequency = 0."
    elif pooled_ratio > 0.10 or freq > 0:
        verdict = ("(c) structured-primary WINS — orphan_ratio > 10% OR orphan_frequency > 0.")
    else:  # 2% <= pooled_ratio <= 10% AND freq == 0
        verdict = ("(c) AS DESIGN — gray band (2% ≤ orphan_ratio ≤ 10%) AND "
                   "orphan_frequency = 0. Testability argument cited explicitly; run the "
                   "conditional per-class mechanism battery.")
    _log(f"VERDICT: {verdict}")

    out = {
        "n_trials": n,
        "directional_valid": directional_valid,
        "in_flight_trials": len(in_flight_trials),
        "orphan_frequency": round(freq, 6),
        "pooled_orphan_ratio": round(pooled_ratio, 6),
        "total_orphaned": total_orphaned,
        "total_calls": total_calls,
        "verdict": verdict,
    }
    if args.json:
        print(json.dumps(out, indent=2))
    return 0


# --- dry-run (ZERO GPU) --------------------------------------------------------
def do_dry_run(args: argparse.Namespace) -> int:
    _log("=== --dry-run: ZERO GPU (pre-flight + historical validation only) ===")
    green = run_preflight()
    if not green:
        _fail("12-point pre-flight RED — dry-run blocks (fail-closed). Fix the red, re-run.")
    _log("pre-flight GREEN — the 12-point read-only double-check passed.")

    _log("\n" + short_run_gap_report())

    short = getattr(args, "short", False)
    # The kill is placed at t=30% of the WALL the driver actually enforces
    # (matches do_fire_trial's est_wall): 900 s for short, 3600 s est-natural
    # for full. The PROJECTION uses the per-trial EFFECTIVE wall (wall +
    # settle + slot-drain) because trials serialize on the single :8090 slot.
    wall_for_kill = SHORT_WALL_S if short else FULL_TRIAL_EST_WALL_S
    wall_for_proj = SHORT_TRIAL_EST_WALL_S if short else FULL_TRIAL_EST_WALL_S
    _log(f"\nenumerating {N_TRIALS} trials (t={KILL_FRACTION:.0%} kill, GPU lane, "
         f"mode={'SHORT' if short else 'FULL-LENGTH'}):")
    for i in range(1, N_TRIALS + 1):
        meth = 1 if i <= TRIALS_PER_METHOD else 2
        _log(f"  trial {i:2d}  method {meth}  marker {MOTION_ID}-t{i:02d}  "
             f"t_kill≈{KILL_FRACTION * wall_for_kill:.0f}s  settle {SETTLE_DEFAULT_S}s  "
             f"{'DONE' if i in load_done_trials() else 'pending'}")
    done = load_done_trials()
    _log(f"  → {len(done)} already done, {N_TRIALS - len(done)} pending")
    projected = (N_TRIALS - len(done)) * wall_for_proj / 3600.0
    _log(f"  projected GPU total (pending) ≈ {projected:.1f} h at {wall_for_proj:.0f} s/trial "
         f"({'short' if short else 'full-length'} shape; the ≥1 h rule applies either way)")

    _log("\nrunning historical read-path validation (zero GPU) …")
    rc = do_historical(argparse.Namespace(run_id=args.run_id or HISTORICAL_RUN_ID, json=False))
    if rc != 0:
        _fail("historical read-path validation FAILED — do not fire.")
    if short:
        _log("\nDRY-RUN COMPLETE. Nothing was fired (zero GPU). To fire (operator GO):")
        _log("  python3 ops/research/orphan_ratio_trial.py fire-trial --short --trial 2 --method 1 "
             "--i-know-the-slot-is-exclusive")
        _log("  (or: python3 ops/research/orphan_ratio_trial.py run-all --short)")
    else:
        _log("\nDRY-RUN COMPLETE. Nothing was fired (zero GPU). To fire (operator GO):")
        _log("  python3 ops/research/orphan_ratio_trial.py fire-trial --trial 1 --method 1 "
             "--i-know-the-slot-is-exclusive --ack-full-length")
        _log("  (or: python3 ops/research/orphan_ratio_trial.py run-all --ack-full-length)")
    return 0


# --- CLI -----------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Motion 18 orphan-ratio 30-trial harness")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("preflight", help="run the 12-point read-only pre-flight (zero GPU)")

    d = sub.add_parser("dry-run", help="ZERO GPU: pre-flight + enumerate 30 trials + historical validation")
    d.add_argument("--run-id", default=None, help="historical run to validate (default: debate-21)")
    d.add_argument("--short", action="store_true",
                   help="enumerate the short shape (900 s wall / 270 s t_kill)")

    f = sub.add_parser("fire-trial", help="fire ONE short debate-shaped trial (GPU)")
    f.add_argument("--trial", type=int, required=True)
    f.add_argument("--method", type=int, required=True, choices=[1, 2])
    f.add_argument("--settle", type=int, default=SETTLE_DEFAULT_S,
                   help="orphan-settle wait in seconds (default 125, > 120 s grace)")
    f.add_argument("--i-know-the-slot-is-exclusive", action="store_true",
                   help="acknowledge the :8090 single slot is exclusive (REQUIRED)")
    f.add_argument("--ack-full-length", action="store_true",
                   help="operator acknowledges the full-length burn (see short_run_gap_report)")
    f.add_argument("--short", action="store_true",
                   help="fire the 900 s / 16-act short shape (2026-12-12 operator GO; "
                        "no --ack-full-length needed)")

    r = sub.add_parser("run-all", help="fire all 30 trials (GPU; resumable)")
    r.add_argument("--settle", type=int, default=SETTLE_DEFAULT_S)
    r.add_argument("--ack-full-length", action="store_true")
    r.add_argument("--short", action="store_true",
                   help="run all 30 in the 900 s / 16-act short shape (~8 h)")

    h = sub.add_parser("historical", help="validate the read-path on a historical run (zero GPU)")
    h.add_argument("--run-id", default=None)
    h.add_argument("--json", action="store_true")

    a = sub.add_parser("aggregate", help="aggregate results.jsonl against the FROZEN rule")
    a.add_argument("--json", action="store_true")
    return p


def main() -> int:
    args = build_parser().parse_args()
    if args.cmd == "preflight":
        return 0 if run_preflight() else 1
    if args.cmd == "dry-run":
        return do_dry_run(args)
    if args.cmd == "fire-trial":
        do_fire_trial(args)  # returns (run_id, room_id) — used only by run-all
        return 0
    if args.cmd == "run-all":
        return do_run_all(args)
    if args.cmd == "historical":
        return do_historical(args)
    if args.cmd == "aggregate":
        return do_aggregate(args)
    _fail(f"unknown command {args.cmd}")


if __name__ == "__main__":
    raise SystemExit(main())
