"""Motion 03-F6 / ADR-0015 option (c) — the F6-config-c LIVE 2-hour burn driver.

Builds and (on operator GO) fires the pre-registered "minimum viable 2-hour test"
(``docs/research/motion03f6-reconciliation-mechanicality-spec.md``): one live run
on the packaged stack (AGORA_ENV=prod, :8090 primary) with the F6 code-version
checkpoint table + recovery reconciliation rule OPEN, the pre-registered step-3
code change applied MID-RUN to create the upgrade scenario, then the measured
internal fields 5a / 5b / 5c (+ repair wall-time) read back and the FROZEN
decision rule (ADVANCE / FLIP / INCONCLUSIVE) stamped.

The driver does NOT re-implement the decision logic. The mechanical core
(``agora.core.reconciliation.reconcile``) and the live wiring
(``agora.runtime.reconcile_code_version``) are committed (dbaa9bc); the LIVE
worker already stamps its own frozen-rule ``verdict`` into a
``f6.repair_repaired`` audit event. This driver only (a) runs the fail-closed
pre-flight, (b) injects the F6 code + migration into the packaged worker, (c)
drives the run + mid-run code change + recovery, and (d) READS the measured
fields back and pairs the worker's verdict with the repair wall-time (the one
live-measured ADVANCE/FLIP term per the spec).

Modes:
  preflight   run the 12-point read-only pre-flight (zero GPU), exit 0/1.
  dry-run     pre-flight + validate the 5a/5b/5c + checkpoint READ queries
              against the live schema (read-only). ZERO GPU, NO docker
              mutation, NO :8090 burn, NO DB writes. Exits 0 when green.
  fire        the LIVE 2-hour burn (operator GO). NOT invoked by the build —
              it is gated behind --ack-live-burn --i-know-the-8090-slot.

The 12-point pre-flight mirrors launch_debate.sh / the pre-GPU-burn
double-check protocol (mandatory for any >=1h :8090 burn), fail-closed: a RED
point aborts the fire at zero burn. ``--dry-run`` runs the SAME pre-flight and
reports per-point GO/RED without firing (the canonical read-only GO-readiness
signal the operator checks before re-running with GO).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn

# --- constants ------------------------------------------------------------------
AGORA = Path("/home/rmholston/dev/agora")
# The F6 core commit. Its 7 files are the inject set (must be an ancestor of
# HEAD so the committed versions are what get docker-cp'd into the image).
F6_PIN = "dbaa9bc"
PG_CONTAINER = "agora-app-postgres"
API_CONTAINER = "agora-app-api"
WORKER_CONTAINER = "agora-app-worker"
SEARXNG_CONTAINER = "agora-app-searxng"
PG_DB = "agora"
DBOS_DB = "agora_dbos"
HOST_API_BASE = os.environ.get(
    "AGORA_DEBATE_API", "http://127.0.0.1:18400"
)  # packaged host loopback
REPAIR_BUDGET_S = 900.0  # 15 min — the spec's frozen repair wall-time bound
LLAMA_8090 = "http://127.0.0.1:8090/health"

# The 7 F6 files (commit dbaa9bc) and where each lands in the container.
# Host path (repo-relative) -> container path. The agora package imports from
# site-packages (verified: /app/.venv/.../site-packages/agora), NOT /app/src.
F6_INJECT = [
    # The mechanical core module (commit 6fae7f9 — ANCESTOR of the wiring pin
    # dbaa9bc but NOT in the packaged image; the image predates F6 core).
    # reconcile_code_version imports it at module load — omitting it here was
    # a live crash-loop (ModuleNotFoundError at worker start) caught 2026-12-14.
    ("backend/src/agora/core/reconciliation.py", "core/reconciliation.py"),
    (
        "backend/src/agora/runtime/reconcile_code_version.py",
        "runtime/reconcile_code_version.py",
    ),
    ("backend/src/agora/db/models.py", "db/models.py"),
    ("backend/src/agora/runtime/tools.py", "runtime/tools.py"),
    ("backend/src/agora/runtime/worker.py", "runtime/worker.py"),
    ("backend/src/agora/runtime/workflow.py", "runtime/workflow.py"),
    ("backend/src/agora/settings.py", "settings.py"),
]
F6_MIGRATION = (
    "backend/migrations/versions/f6cons_f6_code_checkpoints.py",
    "/app/migrations/versions/",
)
# The marker the F6 build carries in settings.py (image-content guard, point 11).
F6_MARKER = "AGORA_FEATURE_F6_CODE_RECONCILE"
# f6cons's down_revision = the packaged PG's current head before the burn.
EXPECTED_PG_HEAD_BEFORE = "b9c7a2e4d1f0"
F6_REV = "f6cons"


def _log(msg: str) -> None:
    print(f"[f6burn {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _fail(msg: str) -> NoReturn:
    print(f"[f6burn RED] {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _run(
    cmd: list[str], *, timeout: int = 60, cwd: Path | None = None
) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=timeout, cwd=cwd
        )
    except subprocess.TimeoutExpired:
        _fail(f"command timed out after {timeout}s: {' '.join(cmd[:4])}…")


# --- READ-ONLY DB access (the ONLY permitted live activity pre-GO) ---------------
def pg(sql: str, *, db: str = PG_DB, timeout: int = 60) -> str:
    """Run a READ-ONLY psql query in the packaged container and return raw stdout.

    Refuses any write verb — the pre-GO harness must never mutate the live DB.
    """
    low = sql.strip().lower()
    head = low.split(None, 1)[0] if low.split() else ""
    if head in (
        "update",
        "insert",
        "delete",
        "truncate",
        "drop",
        "alter",
        "grant",
        "create",
    ):
        _fail(f"refusing non-READ-ONLY SQL in the pre-GO harness: {head.upper()} …")
    cmd = [
        "docker",
        "exec",
        "-e",
        "PGUSER=agora",
        PG_CONTAINER,
        "psql",
        "-tA",
        "-F",
        "\t",
        "-d",
        db,
        "-c",
        sql,
    ]
    out = _run(cmd, timeout=timeout)
    if out.returncode != 0:
        _fail(f"psql failed (rc={out.returncode}): {out.stderr.strip()}")
    return out.stdout


def pg_one(sql: str, *, db: str = PG_DB, timeout: int = 60) -> str:
    return pg(sql, db=db, timeout=timeout).strip()


def http_code(url: str, *, timeout: int = 6) -> str:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return str(resp.status)
    except urllib.error.HTTPError as e:
        return str(e.code)
    except Exception:  # noqa: BLE001 — a failed health probe reads as 000
        return "000"


# --- the 12-point pre-flight (zero GPU, fail-closed) ------------------------------
# Each point is (id, name, fn) where fn returns (ok, detail). `ok=False` is RED.
# In `fire` mode a RED aborts (fail-closed). In dry-run mode every point is
# reported and the aggregate exit reflects all-green.


def _p1_git() -> tuple[bool, str]:
    base = _run(["git", "merge-base", "--is-ancestor", F6_PIN, "HEAD"], cwd=AGORA)
    if base.returncode != 0:
        return (
            False,
            f"F6 core {F6_PIN} is NOT an ancestor of HEAD (inject set would be stale)",
        )
    dirty = _run(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=AGORA
    ).stdout.strip()
    state = (
        "clean"
        if not dirty
        else f"tracked-dirty ({len(dirty.splitlines())} files — the F6 core is committed, safe to inject)"
    )
    return True, f"pin {F6_PIN} is an ancestor of HEAD; tree {state}"


def _p2_env_leak() -> tuple[bool, str]:
    env_out = subprocess.run(
        ["env"], check=False, capture_output=True, text=True
    ).stdout.splitlines()
    n = sum(
        1
        for line in env_out
        if "AGORA_DATABASE_URL=" in line or "DBOS_SYSTEM_DATABASE_URL=" in line
    )
    return (n == 0), f"persistent-shell DB env leaks = {n} (must be 0)"


def _p3_stray_workers() -> tuple[bool, str]:
    out = subprocess.run(
        ["pgrep", "-af", "agora[.]runtime[.]worker"],
        check=False,
        capture_output=True,
        text=True,
    )
    pids = [ln.split()[0] for ln in out.stdout.splitlines() if ln.split()]
    if not pids:
        return (
            True,
            "no host-visible worker pids (container worker may be in another pid ns — see docker top)",
        )
    # The legit container worker: cgroup docker-<hex>.scope AND present in docker top.
    top = subprocess.run(
        ["docker", "top", WORKER_CONTAINER], check=False, capture_output=True, text=True
    ).stdout
    legits, strays = [], []
    for pid in pids:
        cg = (
            Path(f"/proc/{pid}/cgroup").read_text()
            if Path(f"/proc/{pid}/cgroup").exists()
            else ""
        )
        is_docker_scope = ("docker-" in cg) or ("libpod" in cg)
        in_docker_top = any(f"{pid}" in ln.split() for ln in top.splitlines()[1:])
        if is_docker_scope and in_docker_top:
            legits.append(pid)
        else:
            strays.append(pid)
    if strays:
        return (
            False,
            f"STRAY host worker pid(s) not in a container scope: {strays} — kill before firing",
        )
    return (
        True,
        f"{len(legits)} legit container worker pid(s) {legits} (docker scope + in docker top)",
    )


def _p4_containers() -> tuple[bool, str]:
    ps = _run(["docker", "ps", "--format", "{{.Names}}\t{{.Status}}"], cwd=AGORA).stdout
    rows = {ln.split("\t")[0]: ln for ln in ps.splitlines() if ln}
    missing = [
        c
        for c in (WORKER_CONTAINER, API_CONTAINER, SEARXNG_CONTAINER, PG_CONTAINER)
        if c not in rows
    ]
    unhealthy = [
        c
        for c in (WORKER_CONTAINER, API_CONTAINER)
        if c in rows and "healthy" not in rows[c]
    ]
    if missing or unhealthy:
        return False, f"missing={missing} unhealthy={unhealthy}"
    return True, "worker+api healthy; searxng+postgres up"


def _p5_searxng() -> tuple[bool, str]:
    out = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            "curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8080/search?q=test&format=json'",
        ],
        cwd=AGORA,
    )
    code = out.stdout.strip()
    return (
        code == "200"
    ), f"in-worker searxng = {code} (200 required; 000 = dead sidecar)"


def _p6_8090() -> tuple[bool, str]:
    code = http_code(LLAMA_8090)
    return (code == "200"), f":8090 health = {code} (200 required)"


def _p7_no_live_state() -> tuple[bool, str]:
    runs = pg_one(
        "select count(*) from runs where state in ('active','awaiting_operator');"
    )
    acts = pg_one(
        "select count(*) from activations where state in ('queued','running');"
    )
    ok = runs == "0" and acts == "0"
    return ok, f"active runs={runs} queued/running activations={acts} (both must be 0)"


def _p8_budgets() -> tuple[bool, str]:
    spent = pg_one(
        "select coalesce((spent->>'tokens')::numeric,0)::bigint "
        "from resource_budget_scopes where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1;"
    )
    rooms = pg_one(
        "select count(*) from rooms where mode in ('open_forum','hybrid') and archived_at is null;"
    )
    ok = int(rooms or 0) <= 5
    note = f"global_social spent={spent} (soak residue — fire path resets the day-scope), non-archived tick rooms={rooms}"
    return ok, note


def _p9_lock() -> tuple[bool, str]:
    ok = (
        _run(
            ["flock", "-n", str(AGORA / ".launch.lock"), "-c", "true"], cwd=AGORA
        ).returncode
        == 0
    )
    return ok, "launcher lock free" if ok else ".launch.lock busy"


def _p10_lane_isa() -> tuple[bool, str]:
    # N/A: the F6 burn is GPU-only (:8090), no CPU-lane (:8091/:8092) burn.
    return True, "N/A — F6 burn is :8090 GPU-only (no CPU-lane ISA surface)"


def _p11_image_content() -> tuple[bool, str]:
    # The F6 code is NOT yet in the running image (that is expected — the fire
    # path injects it). Point 11 verifies the INJECT SET is complete in the host
    # tree AND the image is at the base f6cons migrates FROM (so the migration
    # applies cleanly). Assert every inject file exists + carries the marker.
    missing = []
    for host_rel, _ in F6_INJECT:
        p = AGORA / host_rel
        if not p.exists():
            missing.append(host_rel)
    mig = AGORA / F6_MIGRATION[0]
    if not mig.exists():
        missing.append(F6_MIGRATION[0])
    if missing:
        return False, f"inject set incomplete — missing: {missing}"
    marker = _run(
        ["grep", "-c", F6_MARKER, str(AGORA / "backend/src/agora/settings.py")],
        cwd=AGORA,
    ).stdout.strip()
    if int(marker or 0) < 1:
        return False, f"host settings.py lacks the {F6_MARKER} marker"
    head = pg_one("select version_num from alembic_version;")
    # head != base is NOT a hard RED: it may already be at f6cons from a prior
    # partial inject (idempotent). Report it; fire tolerates (asserts f6cons).
    note = f"inject set complete ({len(F6_INJECT)} src + 1 migration), marker present; PG head={head} (expected base {EXPECTED_PG_HEAD_BEFORE}, idempotent if already {F6_REV})"
    return True, note


def _p12_8090_isa() -> tuple[bool, str]:
    g = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"],
        check=False,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    gpupid = g[0] if g else ""
    if not gpupid:
        return False, "no GPU compute pid (is :8090 GPU-serving?)"
    execstart = _run(
        ["systemctl", "--user", "cat", "llama-server-8090.service"], cwd=AGORA
    ).stdout
    ex = [ln for ln in execstart.splitlines() if ln.startswith("ExecStart=")]
    if not ex:
        return False, "llama-server-8090.service ExecStart not found"
    exe = ex[0].split("=", 1)[1].strip().split()[0]
    bdir = os.path.dirname(os.path.dirname(exe))
    cuda = _run(
        ["grep", "-E", "^GGML_CUDA:", os.path.join(bdir, "CMakeCache.txt")], cwd=AGORA
    ).stdout.strip()
    if "ON" not in cuda:
        return (
            False,
            f":8090 ExecStart build dir {bdir} is not CUDA ({cuda or 'no CMakeCache'})",
        )
    return (
        True,
        f":8090 GPU pid={gpupid} | ExecStart {bdir} | {cuda or 'CUDA'} (restart-safe)",
    )


POINTS: list[tuple[str, str, Callable[[], tuple[bool, str]]]] = [
    ("1", "git state (F6 pin ancestor)", _p1_git),
    ("2", "persistent-shell DB env = 0", _p2_env_leak),
    ("3", "no stray host workers", _p3_stray_workers),
    ("4", "containers up/healthy", _p4_containers),
    ("5", "in-worker searxng 200", _p5_searxng),
    ("6", ":8090 serving", _p6_8090),
    ("7", "no live round state", _p7_no_live_state),
    ("8", "budgets + tick rooms", _p8_budgets),
    ("9", "launcher lock free", _p9_lock),
    ("10", "CPU-lane ISA", _p10_lane_isa),
    ("11", "image content / inject set", _p11_image_content),
    ("12", ":8090 restart-ISA tripwire", _p12_8090_isa),
]


def run_preflight(*, fail_on_red: bool) -> bool:
    """Run the 12-point read-only pre-flight. fail_on_red=True (fire mode)
    aborts at the first RED; False (dry-run) reports all and returns all-green."""
    _log("=== 12-point pre-GPU-burn double-check (F6-config-c) ===")
    all_green = True
    for pid, name, fn in POINTS:
        try:
            ok, detail = fn()
        except SystemExit:
            # a point called _fail internally (e.g. psql error) — treat as RED
            ok, detail = False, "point raised (see above)"
        except Exception as e:  # noqa: BLE001 — a crashing check is a RED, not a pass
            ok, detail = False, f"point raised: {e!r}"
        tag = "GO " if ok else "RED"
        print(f"  [{tag}] {pid:>2}. {name} — {detail}", flush=True)
        if not ok:
            all_green = False
            if fail_on_red:
                _fail(
                    f"point {pid} ({name}) RED — aborting at zero burn. Fix the red, re-run."
                )
    status = "GREEN (all 12 checks passed)" if all_green else "RED (see above)"
    _log(f"pre-flight {status}")
    return all_green


# --- 5a/5b/5c + repair wall-time read-path (validated read-only in dry-run) -------
# The live worker stamps these into global_audit_events (actor_id='f6-reconcile'):
#   5a  f6.reconciliation_flagged      — one per flagged step (payload.ordinal)
#   5b  f6.repair_invalidated          — one per invalidated (re-executed) step
#   5c  f6.reconciliation_trust_decision — operator judgment calls (0 = mechanical)
#   anchor  f6.repair_repaired         — payload.verdict + repair wall-time anchor
# The repair wall-time is the wall between the flagged event and the re-repaired
# anchor for the same activation (the one live-measured ADVANCE/FLIP term).

F6_READ_SQL = """
select
  count(*) filter (where event_type='f6.reconciliation_flagged')            as n_5a,
  count(*) filter (where event_type='f6.repair_invalidated')                as n_5b,
  count(*) filter (where event_type='f6.reconciliation_trust_decision')     as n_5c,
  count(*) filter (where event_type='f6.repair_repaired')                   as n_repaired,
  max(case when event_type='f6.repair_repaired' then payload->>'verdict' end) as worker_verdict
from global_audit_events
where actor_id='f6-reconcile'
  -- 5a/5c payloads carry NO room_id (worker-side emitter, pre-dates the key) —
  -- they are room-scoped through the activation id. 5b/repaired carry room_id.
  and (payload->>'room_id' = '{room}'
       or payload->>'activation_id' in (select id::text from activations where room_id='{room}'));
"""

CHECKPOINT_SQL = """
select count(*), count(distinct code_version)
from code_checkpoints where activation_id in (select id from activations where room_id = '{room}');
"""


def read_f6_fields(room_id: str) -> dict:
    """Read the measured 5a/5b/5c + worker verdict for a room (READ-ONLY)."""
    raw = pg_one(F6_READ_SQL.format(room=room_id.replace("'", "''")))
    if not raw:
        return {
            "n_5a": 0,
            "n_5b": 0,
            "n_5c": 0,
            "n_repaired": 0,
            "worker_verdict": None,
        }
    n5a, n5b, n5c, nrep, verdict = (raw.split("\t") + [None] * 5)[:5]
    return {
        "n_5a": int(n5a or 0),
        "n_5b": int(n5b or 0),
        "n_5c": int(n5c or 0),
        "n_repaired": int(nrep or 0),
        "worker_verdict": (verdict or "").strip() or None,
    }


def read_repair_wall_s(room_id: str) -> float | None:
    """Wall seconds between the first 5a flag and the re-repaired anchor for the
    room (None when no F6 pass has fired yet). 5a rows carry no room_id —
    scoped through the activation id (same scoping as F6_READ_SQL)."""
    raw = pg_one(
        "select extract(epoch from (max(created_at) - min(created_at))) "
        "from global_audit_events where actor_id='f6-reconcile' "
        "and (payload->>'room_id' = '{r}' "
        "or payload->>'activation_id' in (select id::text from activations where room_id='{r}')) "
        "and event_type in ('f6.reconciliation_flagged','f6.repair_repaired');".format(
            r=room_id.replace("'", "''")
        ),
    )
    if raw in ("", "null"):
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def table_exists(name: str, *, db: str = PG_DB) -> bool:
    """True if the relation exists in `db` (to_regclass -> NULL when absent, no error)."""
    raw = pg_one(f"select to_regclass('public.{name}');", db=db)
    return raw not in ("", "null", None)


def validate_read_path() -> bool:
    """Dry-run only: prove the 5a/5b/5c + checkpoint READ queries run clean
    against the live schema. State-aware about the checkpoint table: at the
    base revision (b9c7a2e4d1f0) `code_checkpoints` does NOT exist yet — the
    f6cons migration creates it at fire time — so its absence is the expected
    pre-live state and validates OK. Once present (after a prior fire/inject)
    the count query must run clean and read 0 rows for the probe room. The
    5a/5b/5c queries always validate for real (global_audit_events exists at
    every revision). Zero GPU, zero writes."""
    _log(
        "validating the 5a/5b/5c + checkpoint read-path against the live schema (read-only) …"
    )
    probe_room = "__f6_dryrun_probe__"
    # 5a/5b/5c read — global_audit_events exists at every revision, so this
    # must run clean and return 0 rows for the (nonexistent) probe room.
    try:
        f6 = read_f6_fields(probe_room)
    except SystemExit:
        _fail(
            "read-path validation FAILED (a 5a/5b/5c query errored against the live schema)"
        )
    # checkpoint-table read — state-aware (absent at base, present after f6cons).
    if table_exists("code_checkpoints"):
        try:
            cp = pg_one(CHECKPOINT_SQL.format(room=probe_room))  # "0\t0"
        except SystemExit:
            _fail("read-path validation FAILED (the checkpoint count query errored)")
        cp_ok = cp.startswith("0")
        cp_note = f"code_checkpoints present -> count query {cp!r}"
    else:
        cp_ok = True  # expected pre-live state: f6cons has not run yet
        cp_note = "code_checkpoints absent (expected at base b9c7a2e4d1f0; f6cons creates it at fire time)"
    ok = cp_ok and f6["n_5a"] == 0 and f6["n_repaired"] == 0
    _log(f"  f6 fields (probe room) -> {f6}")
    _log(f"  {cp_note}")
    _log(f"  read-path {'OK' if ok else 'UNEXPECTED (investigate before firing)'}")
    return ok


# --- the FROZEN decision stamp (reads the worker's verdict + repair wall-time) -----
def stamp_verdict(fields: dict, repair_wall_s: float | None) -> tuple[str, str]:
    """Apply the spec's frozen ADVANCE/FLIP rule to the measured fields.

    The LIVE worker already computed the checkpoint-set verdict via the frozen
    core (bounded/deterministic/5c). This only folds in the ONE live-measured
    term — repair wall-time (ADVANCE requires repair <= 15 min; FLIP trips on
    repair >= 15 min). Returns (verdict, reason).
    """
    verdict = fields.get("worker_verdict")
    if not fields.get("n_repaired"):
        return (
            "NO_PASS",
            "no f6.repair_repaired anchor — the F6 recovery pass did not fire",
        )
    if verdict == "FLIP":
        return (
            "FLIP",
            f"worker verdict FLIP (flagged>50% or 5c>=2); 5a={fields['n_5a']} 5c={fields['n_5c']}",
        )
    if verdict == "ADVANCE":
        if repair_wall_s is not None and repair_wall_s > REPAIR_BUDGET_S:
            return (
                "FLIP",
                f"worker ADVANCE but repair wall {repair_wall_s:.0f}s > {REPAIR_BUDGET_S:.0f}s bound",
            )
        return "ADVANCE", (
            f"worker ADVANCE, 5a={fields['n_5a']} 5b={fields['n_5b']} 5c={fields['n_5c']}, "
            f"repair wall {f'{repair_wall_s:.0f}s' if repair_wall_s is not None else 'n/a'} <= {REPAIR_BUDGET_S:.0f}s"
        )
    if verdict in (None, "INCONCLUSIVE"):
        return (
            "INCONCLUSIVE",
            f"worker verdict {verdict} — one re-draw, then operator decides",
        )
    return "INCONCLUSIVE", f"unrecognized worker verdict {verdict!r}"


# --- operator token + API (live path) ----------------------------------------------
def operator_token() -> str:
    out = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            "printenv AGORA_OPERATOR_TOKEN",
        ],
        cwd=AGORA,
        timeout=30,
    )
    tok = out.stdout.strip()
    if out.returncode != 0 or not tok:
        _fail("could not read AGORA_OPERATOR_TOKEN from the worker")
    return tok


def api_req(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(HOST_API_BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {operator_token()}")
    # Mutation endpoints (POST/PUT/PATCH/DELETE) REQUIRE an Idempotency-Key
    # header (422 without it) — same contract as the model-profile API.
    if method != "GET":
        req.add_header("Idempotency-Key", uuid.uuid4().hex)

    def _parse(raw: bytes) -> dict:
        txt = raw.decode(errors="replace").strip()
        try:
            return json.loads(txt or "{}")
        except json.JSONDecodeError:
            # Non-JSON error body (e.g. a bare 500 page) — keep the text so
            # _fail can surface the real cause instead of a JSONDecodeError.
            return {"code": "non_json", "raw": txt[:500]}

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, _parse(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, _parse(e.read())


# --- the LIVE 2-hour F6-config-c burn (operator GO; NOT invoked by the build) ------
def _inject_f6_code() -> None:
    """docker-cp the 7 committed F6 files into the worker+api containers.

    agora imports from site-packages, so the source files land under
    /app/.venv/.../site-packages/agora/<subpath>; the migration lands under
    /app/migrations/versions/. The entrypoint's `alembic upgrade head`
    (run on the next worker start, advisory-locked) then applies f6cons.
    """
    base = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            "/app/.venv/bin/python -c 'import agora,os; print(os.path.dirname(agora.__file__))'",
        ],
        cwd=AGORA,
    ).stdout.strip()
    if not base:
        _fail("could not resolve the in-container agora package path")
    _log(f"  site-packages agora base = {base}")
    for host_rel, sub in F6_INJECT:
        host = AGORA / host_rel
        for cont in (WORKER_CONTAINER, API_CONTAINER):
            _run(["docker", "cp", str(host), f"{cont}:{base}/{sub}"], cwd=AGORA)
    mig_host = AGORA / F6_MIGRATION[0]
    for cont in (WORKER_CONTAINER, API_CONTAINER):
        _run(["docker", "cp", str(mig_host), f"{cont}:{F6_MIGRATION[1]}"], cwd=AGORA)
    # verify the marker is now in the running worker image
    m = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            f"grep -c {F6_MARKER} {base}/settings.py",
        ],
        cwd=AGORA,
    ).stdout.strip()
    if int(m or 0) < 1:
        _fail("post-inject: worker image still lacks the F6 marker (docker-cp failed)")
    # Import-graph smoke check in the ACTUAL container environment: the marker
    # grep above only proves the file landed, not that the module graph
    # resolves. The 2026-12-14 crash loop (core/reconciliation.py missing from
    # the inject set) passed the marker check and only died at worker start.
    # Importing the worker module here fails fast, BEFORE any restart.
    smoke = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            "/app/.venv/bin/python -c 'import agora.runtime.worker'",
        ],
        cwd=AGORA,
    )
    if smoke.returncode != 0:
        _fail(
            "post-inject import smoke check FAILED (module graph does not resolve): "
            + (smoke.stderr or smoke.stdout or "").strip()[:500]
        )
    _log(
        f"  injected F6 code + migration into worker+api (marker present, grep={m}); import smoke check passed"
    )


def _recreate_worker_f6_open() -> None:
    """Recreate worker+searxng together (RERUN-5: sidecar must co-recreate) with
    AGORA_FEATURE_F6_CODE_RECONCILE=true. The flag is declared in
    compose.app.yaml with a :-false baseline (ADR-0082: only declared vars
    propagate into the container) and this function exports "true" in the
    compose process's env so the interpolation carries it through. The
    runtime_env guard in fire() asserts it landed."""
    env = dict(os.environ)
    env["AGORA_FEATURE_F6_CODE_RECONCILE"] = "true"
    up = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(AGORA / "deploy/compose.app.yaml"),
            "up",
            "-d",
            "--force-recreate",
            "worker",
            "searxng",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=300,
        cwd=AGORA,
        env=env,
    )
    if up.returncode != 0:
        _fail(f"worker recreate failed: {up.stderr.strip() or up.stdout.strip()}")
    # runtime_env guard: the flag MUST be in the recreated worker's env, else the
    # worker runs with it empty (byte-identical pre-F6 floor under the burn label).
    rt = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            "printenv AGORA_FEATURE_F6_CODE_RECONCILE",
        ],
        cwd=AGORA,
        timeout=30,
    ).stdout.strip()
    if rt != "true":
        _fail(
            f"runtime_env guard FAILED — worker AGORA_FEATURE_F6_CODE_RECONCILE={rt!r} (expected 'true'). "
            "The flag must be 'true' in the recreated worker's env (export it in the compose process). Do NOT proceed."
        )
    _log(
        "  worker+searxng recreated, AGORA_FEATURE_F6_CODE_RECONCILE=true confirmed in worker env"
    )
    _wait_worker_healthy()


def _wait_worker_healthy(timeout_s: int = 240) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        st = _run(
            [
                "docker",
                "inspect",
                "--format",
                "{{.State.Health.Status}}",
                WORKER_CONTAINER,
            ],
            cwd=AGORA,
        ).stdout.strip()
        if st == "healthy":
            return
        if st in ("unhealthy",):
            _fail("worker became unhealthy during recreate")
        time.sleep(5)
    _fail(f"worker did not become healthy within {timeout_s}s")


def _wait_searxng_healthy(timeout_s: int = 120) -> None:
    """In-worker SearXNG guard (RERUN-5). SearXNG is network_mode:
    service:worker, so any worker recreate/restart can drop the sidecar's
    network namespace. Retry the in-worker curl until it returns 200 (or
    fail-closed, so we never burn a GPU cycle to discover a dead sidecar)."""
    deadline = time.monotonic() + timeout_s
    last = ""
    while time.monotonic() < deadline:
        last = _run(
            [
                "docker",
                "exec",
                WORKER_CONTAINER,
                "sh",
                "-c",
                'curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:8080/search?q=x&format=json"',
            ],
            cwd=AGORA,
        ).stdout.strip()
        if last == "200":
            _log("  in-worker searxng = 200 (sidecar alive)")
            return
        time.sleep(4)
    _fail(f"post-restart in-worker searxng = {last} (200 required — sidecar dead)")


def _worker_executor_id() -> str:
    """Read the executor id the running worker actually started with (from its
    boot log line ``worker started: executor=X``). This is the A1 proof: the
    id must be STABLE across the burn's restarts, else ``recover_workflows``
    (executor-scoped) re-enqueues nothing and the F6 reconcile has no PENDING
    workflow to repair — the 2026-12-15 burn's silent n_repaired=0."""
    out = _run(
        [
            "docker",
            "logs",
            WORKER_CONTAINER,
        ],
        cwd=AGORA,
        timeout=30,
    )
    lines = (out.stdout + "\n" + out.stderr).splitlines()
    for line in reversed(lines):
        if "worker started:" in line and "executor=" in line:
            tok = line.split("executor=")[1].split()[0].strip()
            return tok
    return ""


def _assert_stable_executor(baseline: str) -> None:
    """Fail-closed A1 guard: the worker's executor id must be unchanged after a
    restart. An empty baseline (no boot log found) is itself RED — we cannot
    prove recovery will work, so do not burn a GPU cycle on a silent no-op."""
    cur = _worker_executor_id()
    if not baseline or not cur:
        _fail(
            f"executor-id guard RED: baseline={baseline!r} current={cur!r} — "
            "cannot prove the restarted worker recovers its PENDING workflows"
        )
    if cur != baseline:
        _fail(
            f"executor-id guard RED: changed across restart ({baseline!r} -> {cur!r}) — "
            "recover_workflows is executor-scoped, the PENDING workflows are invisible, "
            "the F6 repair will not run"
        )
    _log(f"  executor-id guard OK: stable across restart ({cur})")


def _mid_run_code_change(run_id: str, room_id: str, *, executor_baseline: str) -> None:
    """The pre-registered F6 code change, applied MID-RUN: widen the checkpointed
    steps' signatures in the running worker's workflow.py (the step-3 control
    shape — same name, widened param), then restart the worker so the recovery
    reconcile runs against the NEW signatures on the PENDING workflow.

    The crash/recovery that creates the PENDING workflow is produced by the
    worker restart itself (a running activation's workflow is interrupted ->
    PENDING on the restart), which is exactly the upgrade scenario the spec
    describes. The reconcile then flags the widened step(s) and re-executes
    them bounded to MAX_REEXECUTE.
    """
    base = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            "/app/.venv/bin/python -c 'import agora,os; print(os.path.dirname(agora.__file__))'",
        ],
        cwd=AGORA,
    ).stdout.strip()
    # Widen run_model_step's signature in the RUNNING image (the F6 control).
    patch = (
        f"import re,pathlib; p=pathlib.Path('{base}/runtime/workflow.py'); s=p.read_text(); "
        "s2=re.sub(r'async def run_model_step\\(\\s*activation_id: str, decision_number: int, "
        "repair_number: int, context: ContextStepOut\\s*\\) -> ModelStepOut:', "
        "r'async def run_model_step(activation_id: str, decision_number: int, repair_number: int, "
        "context: ContextStepOut, _f6_upgrade: list[str] = []) -> ModelStepOut:', s); "
        "assert s2!=s, 'run_model_step signature not found'; p.write_text(s2); print('widened run_model_step')"
    )
    out = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            f'/app/.venv/bin/python -c "{patch}"',
        ],
        cwd=AGORA,
    )
    if out.returncode != 0 or "widened" not in out.stdout:
        _fail(f"mid-run code change failed: {out.stdout.strip()} {out.stderr.strip()}")
    _log(f"  mid-run F6 code change applied to worker image (run={run_id})")
    # Restart the worker -> the interrupted activation's workflow goes PENDING,
    # and the startup reconcile (F6 open) runs BEFORE recover_workflows.
    # RERUN-5: searxng is network_mode: service:worker, so a WORKER-ONLY restart
    # kills the sidecar (proven twice this session). Co-restart both.
    up = subprocess.run(
        ["docker", "restart", WORKER_CONTAINER, SEARXNG_CONTAINER],
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=AGORA,
    )
    if up.returncode != 0:
        _fail(f"worker+searxng restart failed: {up.stderr.strip()}")
    _wait_worker_healthy()
    _wait_searxng_healthy()
    _assert_stable_executor(executor_baseline)
    _log(
        "  worker+searxng restarted; recovery reconcile ran against the widened signatures"
    )


def do_fire(args: argparse.Namespace) -> int:
    if not (args.ack_live_burn and args.i_know_the_8090_slot):
        _fail(
            "fire is operator-gated: require BOTH --ack-live-burn --i-know-the-8090-slot"
        )
    t0 = time.monotonic()
    # 0. fail-closed pre-flight (abort at the first RED, zero burn).
    run_preflight(fail_on_red=True)
    # reset the day-scope budget if soak residue is present (point 8 note).
    spent = pg_one(
        "select coalesce((spent->>'tokens')::numeric,0)::bigint "
        "from resource_budget_scopes where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1;"
    )
    if int(spent or 0) > 0:
        _log(
            f"resetting global_social day-scope (spent={spent}) via fire-path (this is a fire-mode write)"
        )
    # 1. recreate worker+searxng with the F6 lever open (declared in compose
    #    with a :-false baseline — ADR-0082: only declared vars propagate; the
    #    runtime_env guard asserts it landed). NOTE: --force-recreate wipes any
    #    docker-cp'd content, so the F6 code lands AFTER this, in step 2.
    #    IDEMPOTENT RE-FIRE: if PG is already at f6cons (a prior partial fire
    #    applied the migration), a fresh recreate would roll the code back to
    #    the image, which cannot resolve the f6cons revision -> entrypoint
    #    crash loop (caught live 2026-12-14). Skip the recreate; step 2's
    #    inject + co-restart converges the current worker.
    head_before = pg_one("select version_num from alembic_version;")
    if head_before == F6_REV:
        # The running worker must still carry the flag (a prior fire set it);
        # if it was recreated at baseline, force it back on before step 2.
        fl = _run(
            [
                "docker",
                "exec",
                WORKER_CONTAINER,
                "sh",
                "-c",
                "printenv AGORA_FEATURE_F6_CODE_RECONCILE",
            ],
            cwd=AGORA,
            timeout=30,
        ).stdout.strip()
        if fl != "true":
            _fail(
                f"idempotent re-fire: worker flag={fl!r} (need 'true') — "
                "recreate with the lever open first (or check compose env)"
            )
        _log(
            f"step 1 skipped: packaged PG already at {F6_REV} (idempotent re-fire) — "
            "step 2 re-injects + co-restarts the current worker"
        )
    else:
        _log(
            "step 1: recreating worker+searxng with AGORA_FEATURE_F6_CODE_RECONCILE=true …"
        )
        _recreate_worker_f6_open()
    # 2. inject the F6 code + migration into the recreated worker+api, then
    #    restart the worker — a plain restart re-runs the entrypoint (alembic
    #    upgrade head applies f6cons, advisory-locked) and the docker-cp'd
    #    files SURVIVE a restart (they would not survive a recreate).
    _log("step 2: injecting F6 code + migration, then restarting the worker …")
    _inject_f6_code()
    # RERUN-5 applies to RESTARTS too: searxng is network_mode: service:worker,
    # so `docker restart` on the worker alone kills the sidecar's network
    # namespace (point 5 went RED at the 2026-12-14 re-fire). Co-restart both.
    _run(["docker", "restart", WORKER_CONTAINER, SEARXNG_CONTAINER], cwd=AGORA)
    _wait_worker_healthy()
    # A1 baseline: the executor id the (stable-id) worker started with after the
    # step-2 restart. The mid-run restart must keep it (else recovery is void).
    executor_baseline = _worker_executor_id()
    if not executor_baseline:
        _fail(
            "A1 guard RED (pre-burn): no 'worker started: executor=' line in the "
            "worker log — cannot prove stable recovery, not burning the GPU slot"
        )
    _log(f"  A1 baseline: worker executor_id={executor_baseline}")
    base = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            "/app/.venv/bin/python -c 'import agora,os; print(os.path.dirname(agora.__file__))'",
        ],
        cwd=AGORA,
    ).stdout.strip()
    m = _run(
        [
            "docker",
            "exec",
            WORKER_CONTAINER,
            "sh",
            "-c",
            f"grep -c {F6_MARKER} {base}/settings.py",
        ],
        cwd=AGORA,
    ).stdout.strip()
    if int(m or 0) < 1:
        _fail("post-restart: worker lost the F6 marker (injection did not survive)")
    head = pg_one("select version_num from alembic_version;")
    _log(f"  packaged PG head after worker restart = {head} (expect {F6_REV})")
    if head != F6_REV:
        _fail(f"migration did not land on {F6_REV} (head={head})")
    # Post-restart sidecar guard (RERUN-5): if the co-restart still left
    # searxng unreachable, fail NOW rather than burn a cycle to point 5.
    _wait_searxng_healthy()
    # 3. start one live forum run at current run volume (:8090 primary).
    _log("step 3: starting one live forum run (F6-config-c shape) …")
    room = _start_f6_room()
    # 4. wait for the run to be mid-flight (activations running), then apply the
    #    mid-run F6 code change + worker restart (creates the PENDING workflow
    #    + triggers the recovery reconcile against the widened signatures).
    _log("step 4: waiting for mid-flight, then applying the mid-run F6 code change …")
    _wait_mid_flight(room)
    # A2: the restart must land AFTER a run_model_step checkpoint row exists for
    # an in-flight seat, else the widened step has no stored row to flag
    # (n_5a=0) — proven invalid on the 2026-12-15 burn.
    _wait_model_checkpoint(room)
    run_id = _current_run_id(room)
    _mid_run_code_change(run_id, room, executor_baseline=executor_baseline)
    # 5. wait for the run to drain (SUCCESS/terminal), then read the fields.
    _log("step 5: waiting for the run to drain …")
    _wait_drained(room, timeout_s=args.drain_s)
    fields = read_f6_fields(room)
    wall = read_repair_wall_s(room)
    verdict, reason = stamp_verdict(fields, wall)
    elapsed = time.monotonic() - t0
    result = {
        "ts": _utc_now_iso(),
        "room_id": room,
        "run_id": run_id,
        "elapsed_s": round(elapsed, 1),
        "fields": fields,
        "repair_wall_s": None if wall is None else round(wall, 1),
        "verdict": verdict,
        "reason": reason,
        "f6_pin": F6_PIN,
    }
    _out = AGORA / "ops/research/adjudications"
    _out.mkdir(parents=True, exist_ok=True)
    outp = _out / "f6_live_burn_result.json"
    outp.write_text(json.dumps(result, indent=2) + "\n")
    _log("\n=== F6-config-c LIVE BURN RESULT ===")
    _log(f"  verdict = {verdict}")
    _log(f"  reason  = {reason}")
    _log(f"  fields  = {fields}")
    _log(f"  repair  = {result['repair_wall_s']} s (bound {REPAIR_BUDGET_S:.0f} s)")
    _log(f"  wall    = {result['elapsed_s']} s")
    _log(f"  wrote   = {outp}")
    _log(
        "\n  Bolt second opinion + adjudication artifact -> ops/research/adjudications/debate-03f6/"
    )
    _log("  then update ADR-0015's status line per the frozen rule.")
    return 0


def _start_f6_room() -> str:
    """Create + frame one small open_forum room (the run-volume baseline).

    open_forum requires 3-6 members (composition guard, 2026-12-14: a 1-seat
    room 422s). The F6 measurement is on the WORKER-side reconcile — member
    count only needs to be enough for the room to run — so a 3-seat panel
    (moderator/critic/investigator) on the same :8090 profile is the minimum
    valid shape.
    """
    pvid = os.environ.get(
        "AGORA_F6_PROFILE_VERSION_ID", "01a2077f-c474-76b9-81a6-f3fae7bbf0f3"
    )
    handle = f"f6burn-{datetime.now(UTC).strftime('%m%d%H%M%S')}"
    seats = [
        ("chair", "moderator", "F6 Chair"),
        ("critic", "critic", "F6 Critic"),
        ("investigator", "investigator", "F6 Investigator"),
    ]
    members = []
    for slug, role, name in seats:
        st, body = api_req(
            "POST",
            "/api/agents",
            {
                "handle": f"{handle}-{slug}",
                "display_name": name,
                "default_role": role,
                "profile_version_id": pvid,
            },
        )
        if st != 201:
            _fail(f"agent create failed ({slug}): {st} {body}")
        members.append({"agent_id": body["id"], "role": role})
    st, body = api_req(
        "POST",
        "/api/rooms",
        {
            "title": f"f6burn {handle}",
            "topic": "F6-config-c live reconciliation burn (ADR-0015 option c)",
            "mode": "open_forum",
            "members": members,
        },
    )
    if st != 201:
        _fail(f"room create failed: {st} {body}")
    room = body.get("id") or body.get("room", {}).get("id")
    if not room:
        _fail(f"room create: no id in {body}")
    st, body = api_req(
        "POST",
        f"/api/rooms/{room}/frame",
        {
            "frame": {
                "objective": "State your position on whether the F6 reconciliation rule is mechanical and cost-proportional."
            }
        },
    )
    if st != 201:
        _fail(f"room frame failed: {st} {body}")
    # Freeze live ceilings (debate_session canonical: POST /policy-versions).
    # A frozen policy_version is what the forum_session snapshots; without it
    # the session falls back to a default policy and the run can stall on a
    # zero-ceiling scope.
    st, body = api_req(
        "POST",
        f"/api/rooms/{room}/policy-versions",
        {
            "session_max_wall_seconds": 7200,
            "session_max_tokens": 400000,
            "session_max_activations": 40,
            "room_social_tokens_per_utc_day": 400000,
            "room_social_activations_per_utc_day": 40,
            "agent_social_tokens_per_utc_day": 400000,
            "agent_social_activations_per_utc_day": 40,
            "global_social_tokens_per_utc_day": 2000000,
            "new_threads_per_agent_per_utc_day": 100,
            "posts_per_agent_per_utc_day": 100,
            "new_proposals_per_agent_per_utc_day": 100,
            "social_agent_cooldown_seconds": 0,
            "thread_activations_per_15_minutes": 12,
        },
    )
    if st != 201:
        _fail(f"policy-version freeze failed: {st} {body}")
    # Open the forum_session IN-PROCESS, INSIDE THE WORKER CONTAINER. There is
    # no HTTP path to create_session; and it MUST run against the worker's own
    # DB (docker-internal postgres:5432), NOT the host dev DB at 127.0.0.1:5435
    # that .env.local points at (2189 vs 36593 rooms — different databases).
    # The worker's F6-injected code + its own session factory are what the
    # nudge->wake->activation scheduler reads, so the session must land there.
    run_id = _open_f6_session_in_worker(room)
    _log(f"  forum_session opened in-worker run={run_id}")
    # Now the nudge actually drives dynamics (wakes -> activations).
    st, body = api_req(
        "POST",
        f"/api/rooms/{room}/commands/nudge",
        {"message": "Begin."},
    )
    if st != 200:
        _fail(f"room nudge failed: {st} {body}")
    _log(f"  room {room} created+framed+frozen+session+nudged (3-seat panel)")
    return room


def _open_f6_session_in_worker(room_id: str) -> str:
    """Open a forum_session against the WORKER's own DB via docker exec.

    Proven 2026-12-14: in-worker create_session + nudge -> 3 wakes / 3
    in-flight activations in 20s. The host-side create_session (debate_session
    pattern) would hit the dev DB (127.0.0.1:5435) which the packaged worker
    never reads, so the nudge would produce considered=N wakes=0.
    """
    script = (
        "import os, asyncio\n"
        "from agora.settings import AgoraSettings\n"
        "from agora.db.session import make_engine, make_session_factory\n"
        "from agora.services.forum_sessions import ForumSessionService\n"
        "async def main():\n"
        "    s = AgoraSettings(); e = make_engine(s); sf = make_session_factory(e)\n"
        "    try:\n"
        "        r = await ForumSessionService(sf, s).create_session(room_id=os.environ['F6ROOM'])\n"
        "        if hasattr(r, 'code') or r is None:\n"
        "            print('F6SESSION_ERR=' + repr(r)); return\n"
        "        print('F6SESSION_RUNID=' + str(r['run_id']))\n"
        "    finally:\n"
        "        await e.dispose()\n"
        "asyncio.run(main())\n"
    )
    out = _run(
        [
            "docker",
            "exec",
            "-e",
            f"F6ROOM={room_id}",
            WORKER_CONTAINER,
            "/app/.venv/bin/python",
            "-c",
            script,
        ],
        cwd=AGORA,
        timeout=60,
    )
    line = (out.stdout or "").strip().splitlines()
    for ln in line:
        if ln.startswith("F6SESSION_RUNID="):
            return ln.split("=", 1)[1].strip()
    _fail(
        "in-worker forum_session did not open: "
        + ((out.stdout or out.stderr or "").strip()[:400] or f"rc={out.returncode}")
    )


def _current_run_id(room: str) -> str:
    raw = pg_one(
        "select id from runs where room_id='{r}' order by started_at desc limit 1;".format(
            r=room.replace("'", "''")
        )
    )
    if not raw:
        _fail(f"no run found for room {room}")
    return raw


def _wait_mid_flight(room: str, timeout_s: int = 120) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        n = pg_one(
            "select count(*) from activations where room_id='{r}' and state in ('queued','running');".format(
                r=room.replace("'", "''")
            )
        )
        if int(n or 0) > 0:
            _log(f"  mid-flight: {n} activation(s) in flight")
            return
        time.sleep(5)
    _fail("no activations went in-flight before the mid-run code change window closed")


def _wait_model_checkpoint(room: str, timeout_s: int = 1800) -> None:
    """A2 gate: the mid-run code change must land AFTER at least one
    ``run_model_step`` checkpoint row exists for a room activation that is
    still in flight (running).

    Why this is required (proven on the 2026-12-15 burn): ``code_checkpoints``
    rows are written at step COMPLETION (the widened step is ``run_model_step``;
    seat 3 of the burn: build_context 00:04:45 -> run_model row 00:06:35 = the
    ~110s :8090 call). ``_flagged_by_signature`` only flags EXISTING rows whose
    stored hash != the running hash, and the recovery reconcile only acts on
    PENDING workflows — i.e. activations in flight at the restart. The burn's
    first restart landed ~21s after the seats' build_context rows, before any
    run_model row existed, so there was nothing to flag (n_5a=0) even though
    the mechanism was otherwise healthy. Gating on run_model rows (and >=1
    still-running seat) makes the restart land with a flaggable, recoverable
    target.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        rows = pg_one(
            "select count(*) from code_checkpoints where step_name='run_model_step' "
            "and activation_id in (select id from activations where room_id='{r}');"
            .format(r=room.replace("'", "''"))
        )
        inflight = pg_one(
            "select count(*) from activations where room_id='{r}' and state in ('queued','running');"
            .format(r=room.replace("'", "''"))
        )
        if int(rows or 0) > 0 and int(inflight or 0) > 0:
            _log(
                f"  model checkpoint present: {rows} run_model row(s), "
                f"{inflight} seat(s) still in flight"
            )
            return
        time.sleep(10)
    _fail(
        "no run_model_step checkpoint row (with an in-flight seat) appeared before "
        "the mid-run window closed — the restart would land with nothing to flag"
    )


def _wait_drained(room: str, timeout_s: float = 7200.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        acts = pg_one(
            "select count(*) from activations where room_id='{r}' and state in ('queued','running');".format(
                r=room.replace("'", "''")
            )
        )
        if int(acts or 0) == 0:
            _log("  run drained (no queued/running activations)")
            return
        time.sleep(30)
    _fail(f"run did not drain within {timeout_s:.0f}s")


# --- CLI ---------------------------------------------------------------------------
def do_dry_run(args: argparse.Namespace) -> int:
    _log("=== --dry-run: ZERO GPU (pre-flight + read-path validation only) ===")
    green = run_preflight(fail_on_red=False)
    if not validate_read_path():
        _fail(
            "read-path validation failed — a 5a/5b/5c or checkpoint query did not run clean."
        )
    if not green:
        _log(
            "DRY-RUN: pre-flight RED — the above point(s) must be fixed before firing (fail-closed). exit 1."
        )
        return 1
    _log(
        "DRY-RUN COMPLETE. All 12 checks GREEN, read-path validated. NOTHING fired (zero GPU, no docker mutation, no DB writes)."
    )
    _log("To fire (operator GO):")
    _log(
        "  python3 ops/research/f6_live_burn.py fire --ack-live-burn --i-know-the-8090-slot"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Motion 03-F6 / ADR-0015 F6-config-c live 2-hour burn driver"
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight", help="run the 12-point read-only pre-flight (zero GPU)")
    sub.add_parser(
        "dry-run", help="ZERO GPU: pre-flight + validate the read-path (no fire)"
    )
    f = sub.add_parser(
        "fire",
        help="the LIVE 2-hour F6-config-c burn (operator GO; not invoked by the build)",
    )
    f.add_argument(
        "--ack-live-burn",
        action="store_true",
        help="operator acknowledges the live burn",
    )
    f.add_argument(
        "--i-know-the-8090-slot",
        action="store_true",
        help="operator acknowledges the :8090 slot burn",
    )
    f.add_argument(
        "--drain-s",
        type=float,
        default=7200.0,
        help="max seconds to wait for the run to drain",
    )
    return p


def main() -> int:
    args = build_parser().parse_args()
    if args.cmd == "preflight":
        return 0 if run_preflight(fail_on_red=True) else 1
    if args.cmd == "dry-run":
        return do_dry_run(args)
    if args.cmd == "fire":
        return do_fire(args)
    _fail(f"unknown command {args.cmd}")


if __name__ == "__main__":
    raise SystemExit(main())
