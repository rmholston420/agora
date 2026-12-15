"""Motion 21 — Part B live counterfactual driver (injected-failover burn).

Pre-registered contract (ops/research/adjudications/debate-21/21-adjudication.md):
  primary   = wall-clock incl. failover recovery (contended on the session's
              own :8090 slot — recorded as the flagged number, NOT the hard proof)
  secondary = primary-lane preservation (BINARY: every completion carries a lane)
  tertiary  = evidence-comparability incident (BINARY: the event flagged the
              affected post-failover arms exactly once, at the boundary)
  cost terms = SPLIT: primary-lane cost + failover-recovery cost (G3 pre-registered
              this split after cost-per-correct-artifact was removed as contaminated)
  blinding  = to the label, not the event

The three infra components (lane log, failsafe chain, failover-event) all live in
motion21_partb_proxy.py. This driver orchestrates the burn: repoint the packaged
api+worker model endpoint at the loopback proxy (compose override, no image
rebuild, compose.app.yaml untouched), fire ONE 4-seat debate-class arm with the
injection mark, capture the lane/event logs + model_calls, compute the metrics,
repoint back, and adjudicate against Part A per the outcome map.

Phases (each fail-closed; any RED aborts before the GPU is touched where
possible):
  preflight  Part-B-specific additive checks (proxy up+reachable-from-worker,
             :8097 healthy, pre-repoint endpoints, 0 live run state, budgets).
  repoint    source .env.local, write the override file, `up -d` (recreates
             api+worker+searxng), verify both now point at :8490 + proxy
             reachable from the worker.
  fire       delegate to launch_debate.sh (the canonical 12-point pre-fire +
             docker cp + in-container fire + ADR-0084 watchdog), search
             withheld (AGORA_DEBATE_GRANT_TOOLS="") for a purer lane measure.
  capture    poll run state + pull transcript/state + lane/event logs +
             model_calls.
  metrics    compute the five Part B outputs.
  restore    repoint api+worker back to :8090 (remove override, up -d), verify.
  adjudicate vs Part A -> outcome map -> closeout JSON.

Run:  backend/.venv/bin/python ops/research/motion21_partb_live.py <phase>
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AGORA = REPO
VENV_PY = f"{REPO}/backend/.venv/bin/python"
SC = "/home/rmholston/.hermes/cache/scratch"
PROXY_PORT = 8490
PROXY_HEALTH = f"http://127.0.0.1:{PROXY_PORT}/health"
OVERRIDE = f"{SC}/m21b-compose-override.yaml"
LANE_LOG = f"{SC}/m21b-lane.jsonl"
EVENT_LOG = f"{SC}/m21b-events.jsonl"
PROXY_PID = f"{SC}/m21b-proxy.pid"
MOTION = "m21b"
INJECT_AFTER = int(os.environ.get("M21B_INJECT_AFTER", "20"))
# pre-registered reference: motion-21 debate-class arm = 40 completions / ~50 min
EXPECTED_COMPLETIONS_MIN, EXPECTED_COMPLETIONS_MAX = 24, 90

# The host UFW firewall allowlists the agora-app subnets per-port (8090/8092/
# 8095/8097 already present in ufw-user-input). Container->host traffic to a
# NEW port is DROPPED until an allow rule exists, so the proxy port must be
# allowlisted the same way the llama ports are. Added pre-burn, removed on
# restore. Both agora-app nets: app-net 172.25.0.0/16, egress 172.26.0.0/16.
UFW_NETS = ("172.25.0.0/16", "172.26.0.0/16")


# The launcher (launch_debate.sh) takes the seat PVID from
# AGORA_DEBATE_PROFILE_VERSION_ID (falls back to the hardcoded :8090 PVID).
# Part B sets it to the m21b-proxy-8490 version so its endpoint == the
# worker's AGORA_MODEL_BASE_URL (:8490) -> workflow._resolve_gateway takes the
# "Default" branch -> shared boot gateway -> proxy (NOT a fresh per-call
# direct-to-endpoint gateway, which bypassed the proxy in the 2026-12-15 first
# fire). Pre-flight 11b checks THIS PVID has a usable forum report.
M21B_PVID = "01a2787d-3b74-7b2f-806f-d363e13cf0d5"
LAUNCHER_PVID = "01a2077f-c474-76b9-81a6-f3fae7bbf0f3"


def _ufw_allow_proxy() -> None:
    """Idempotently allow both agora-app nets -> host:PROXY_PORT (container can
    reach the loopback proxy via host.docker.internal / gateway IP)."""
    for net in UFW_NETS:
        sh(
            f"sudo -n ufw allow from {net} to any port {PROXY_PORT} proto tcp",
            timeout=30,
        )
    log(f"    UFW: allowed {', '.join(UFW_NETS)} -> :{PROXY_PORT}")


def _ufw_delete_proxy() -> None:
    for net in UFW_NETS:
        sh(
            f"sudo -n ufw delete allow from {net} to any port {PROXY_PORT} proto tcp",
            timeout=30,
        )
    log(f"    UFW: removed {', '.join(UFW_NETS)} -> :{PROXY_PORT}")


def log(msg: str) -> None:
    print(f"[m21b] {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"[m21b][RED] {msg}", flush=True)
    sys.exit(1)


def sh(cmd: str, timeout: int = 120, check: bool = True) -> str:
    r = subprocess.run(
        cmd, shell=True, capture_output=True, text=True, timeout=timeout, check=False
    )
    if check and r.returncode != 0:
        fail(f"command failed rc={r.returncode}: {cmd}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def sh_ok(cmd: str, timeout: int = 60) -> tuple[bool, str]:
    """Run a check command; return (ok, output) — never raises on rc!=0."""
    try:
        r = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return False, "timeout"


def sql(q: str) -> str:
    """Query the packaged postgres (agora-app-postgres, docker-internal)."""
    return sh(
        f"docker exec agora-app-postgres psql -U agora -d agora -tAc {json.dumps(q)}",
        timeout=60,
    ).strip()


def http_get(url: str, timeout: float = 8.0) -> int:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status
    except (OSError, ValueError):
        return 0


def read_jsonl(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def read_json(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
def preflight() -> None:
    log("=== Part B pre-flight (additive; the launcher's 12-pt runs at fire) ===")
    reds = 0

    # 1. proxy binary present + self-test green (the gate).
    ok, out = sh_ok(
        f"{VENV_PY} ops/research/motion21_partb_proxy.py --self-test", timeout=60
    )
    if ok and "SELF-TEST PASS" in out:
        log("  1. proxy self-test GREEN (3 cases)")
    else:
        reds += 1
        log(f"  1. proxy self-test RED\n{out}")

    # 2. :8097 (failsafe lane) serving + model present.
    ok, out = sh_ok(
        "curl -s --max-time 8 http://127.0.0.1:8097/v1/models | grep -c lfm3",
        timeout=20,
    )
    last = out.splitlines()[-1:] or [""]
    if ok and last[0] != "0":
        log("  2. :8097 LFM3 serving (model present)")
    else:
        reds += 1
        log(f"  2. :8097 LFM3 NOT serving: {out}")

    # 3. :8090 (primary) serving.
    if http_get("http://127.0.0.1:8090/v1/models") == 200:
        log("  3. :8090 serving")
    else:
        reds += 1
        log("  3. :8090 NOT serving")

    # 4. proxy port free (start below binds it).
    state = sh(f"ss -tln | grep -q :{PROXY_PORT} && echo busy || echo free").strip()
    if state == "free":
        log("  4. proxy port :8490 free")
    else:
        log("  4. proxy port :8490 already busy (reusing a running proxy)")

    # 5. 0 live run state (no active/queued activations) on the packaged DB.
    # activation_state enum: queued/running/completed/failed/cancelled/rejected_epoch
    # (no 'dispatched' value).
    n_runs = sql(
        "select count(*) from runs where state in ('active','awaiting_operator');"
    )
    n_act = sql("select count(*) from activations where state in ('queued','running');")
    if n_runs == "0" and n_act == "0":
        log("  5. 0 live run state")
    else:
        reds += 1
        log(f"  5. LIVE RUN STATE: runs={n_runs} activations={n_act}")

    # 6. global_social day budget 0/0 (a prior soak can exhaust it).
    # resource_budget_scopes: scope_type + scope_key (no single 'scope' col).
    spent = sql(
        "select coalesce(spent->>'total','0') from resource_budget_scopes "
        "where scope_type='global_social' and window_start::date=CURRENT_DATE limit 1;"
    )
    if spent in ("0", "0.0", ""):
        log("  6. global_social day budget clean")
    else:
        reds += 1
        log(f"  6. global_social day budget spent={spent} (reset needed)")

    # 7. worker+api healthy PRE-repoint (they must be up to recreate from).
    ws = sh(
        "docker inspect --format '{{.State.Health.Status}}' agora-app-worker"
    ).strip()
    as_ = sh("docker inspect --format '{{.State.Health.Status}}' agora-app-api").strip()
    if ws == "healthy" and as_ == "healthy":
        log("  7. worker+api healthy pre-repoint")
    else:
        reds += 1
        log(f"  7. worker={ws} api={as_} (not both healthy)")

    # 8. in-worker SearXNG sidecar 200 (the launcher's point 5/5b recreate dep).
    sc_code = sh(
        "docker exec agora-app-worker sh -c "
        "'curl -s -o /dev/null -w %{http_code} http://127.0.0.1:8080/search?q=test&format=json'"
    ).strip()
    if sc_code == "200":
        log("  8. in-worker SearXNG sidecar 200")
    else:
        reds += 1
        log(f"  8. SearXNG sidecar {sc_code} (need 200)")

    # 9. proxy start + reachable-from-worker (the load-bearing check).
    _start_proxy()
    time.sleep(1.5)
    if http_get(PROXY_HEALTH) != 200:
        reds += 1
        log(f"  9. proxy not reachable host-side ({PROXY_HEALTH})")
    else:
        # container->host to a fresh port is UFW-DROPPED until allowlisted the
        # way the llama ports are; add the rule, then verify the worker path.
        _ufw_allow_proxy()
        wreach = sh(
            f"docker exec agora-app-worker sh -c 'curl -s --max-time 6 -o /dev/null -w "
            f"%{{http_code}} http://host.docker.internal:{PROXY_PORT}/health'",
            timeout=20,
        ).strip()
        if wreach == "200":
            log("  9. proxy reachable from WORKER via host.docker.internal:8490")
        else:
            reds += 1
            log(
                f"  9. proxy NOT reachable from worker (host-side 200, worker {wreach})"
            )

    # 10. pre-repoint: worker still on :8090 (clean baseline; not a hard red).
    cur = sh(
        "docker exec agora-app-worker sh -c 'printenv AGORA_MODEL_BASE_URL'"
    ).strip()
    if ":8090" in cur:
        log(f"  10. pre-repoint worker on {cur} (clean baseline)")
    else:
        log(f"  10. worker already at {cur} — will repoint (not a hard red)")

    # 11. endpoint capability demonstrated — MIRROR of the worker's §21.5 boot
    # tripwire (worker._endpoint_capability_demonstrated): the tripwire only
    # OPENS at worker boot if some profile version whose endpoint == the
    # worker's AGORA_MODEL_BASE_URL has a USABLE report. After the repoint the
    # worker's endpoint is the proxy; without a report, the arm fires green but
    # EVERY activation stops at capability_blocked before any HTTP call (0
    # model calls, degenerate run). This is the gap the 2026-12-15 first fire
    # exposed (green pre-flight, 0-completion degenerate run).
    proxy_ep = f"http://host.docker.internal:{PROXY_PORT}/v1"
    n_rep = sql(
        "select count(*) from capability_reports cr "
        "join model_profile_versions v on v.id=cr.profile_version_id "
        f"where cr.usable and rtrim(v.endpoint,'/') = '{proxy_ep}';"
    )
    if n_rep != "0":
        log(
            f"  11. endpoint capability demonstrated ({n_rep} usable report(s) "
            f"for {proxy_ep})"
        )
    else:
        reds += 1
        log(
            f"  11. RED: no usable capability report for {proxy_ep} — the boot "
            "tripwire will stay closed and the run degenerates (0 model calls). "
            "Earn it first: POST /api/model-profiles/<id>/capability-test for a "
            f"profile version whose endpoint is {proxy_ep}, then re-run preflight."
        )

    # 11b. the SEAT PVID (M21B_PVID, exported by fire()) has a usable FORUM
    # report — the per-version gate workflow._profile_capability_ok is
    # ENDPOINT-BLIND, keyed (PVID, family) only. Its endpoint must ALSO equal
    # the worker's AGORA_MODEL_BASE_URL so _resolve_gateway takes the "Default"
    # branch (shared boot gateway -> proxy); 11b-2 asserts exactly that,
    # because a mismatch silently opens per-seat direct-to-endpoint gateways
    # that bypass the proxy (first fire, 2026-12-15: 21 model calls, 0 proxy
    # completions, degenerate run).
    n_forum = sql(
        "select count(*) from capability_reports "
        f"where profile_version_id='{M21B_PVID}' and family='forum' and usable;"
    )
    if n_forum != "0":
        log("  11b. seat PVID has a usable forum report (endpoint-blind gate)")
    else:
        reds += 1
        log(
            f"  11b. RED: seat PVID {M21B_PVID} has no usable forum report — "
            "forum dispatch is fail-closed"
        )
    seat_ep = sql(
        "select rtrim(endpoint,'/') from model_profile_versions "
        f"where id='{M21B_PVID}';"
    ).strip()
    if seat_ep == proxy_ep:
        log(
            f"  11b-2. seat PVID endpoint == worker default ({seat_ep}) -> shared gateway -> proxy"
        )
    else:
        reds += 1
        log(
            f"  11b-2. RED: seat PVID endpoint {seat_ep} != {proxy_ep} — seats "
            "would open per-call direct gateways, bypassing the proxy"
        )

    if reds:
        fail(f"pre-flight RED ({reds}) — abort, no GPU touched")
    log("pre-flight GREEN (Part B additive) — proceed to repoint/fire")


def _start_proxy() -> None:
    if os.path.exists(PROXY_PID):
        with open(PROXY_PID, encoding="utf-8") as fh:
            pid = fh.read().strip()
        if sh_ok(f"kill -0 {pid}", timeout=10)[0]:
            log(f"    proxy already running (pid {pid})")
            return
    with open(LANE_LOG, "w", encoding="utf-8"):
        pass
    with open(EVENT_LOG, "w", encoding="utf-8"):
        pass
    env = {
        **os.environ,
        "M21B_INJECT_AFTER": str(INJECT_AFTER),
        "M21B_LANE_LOG": LANE_LOG,
        "M21B_EVENT_LOG": EVENT_LOG,
    }
    # Long-lived log handle for the Popen (kept open for the process lifetime).
    proxy_log = open(f"{SC}/m21b-proxy.log", "a", encoding="utf-8")  # noqa: SIM115
    p = subprocess.Popen(
        [VENV_PY, f"{AGORA}/ops/research/motion21_partb_proxy.py", "--host", "0.0.0.0"],
        env=env,
        stdout=proxy_log,
        stderr=subprocess.STDOUT,
        cwd=AGORA,
    )
    with open(PROXY_PID, "w", encoding="utf-8") as fh:
        fh.write(str(p.pid))
    log(f"    proxy started (pid {p.pid}, inject_after={INJECT_AFTER})")


def _wait_healthy() -> tuple[str, str]:
    ws = as_ = "none"
    for i in range(60):
        ws = sh(
            "docker inspect --format '{{.State.Health.Status}}' agora-app-worker "
            "2>/dev/null || echo none"
        ).strip()
        as_ = sh(
            "docker inspect --format '{{.State.Health.Status}}' agora-app-api "
            "2>/dev/null || echo none"
        ).strip()
        if ws == "healthy" and as_ == "healthy":
            log(f"    worker+api healthy after {i * 5}s")
            return ws, as_
        time.sleep(5)
    return ws, as_


def repoint() -> None:
    log("=== repoint api+worker model endpoint -> proxy :8490 ===")
    # override file: ONLY the model base_url, so `up -d` recreates api+worker
    # (and co-recreates searxng, its service network) with the proxy target.
    override = (
        "services:\n"
        "  api:\n"
        "    environment:\n"
        "      AGORA_MODEL_BASE_URL: http://host.docker.internal:8490/v1\n"
        "  worker:\n"
        "    environment:\n"
        "      AGORA_MODEL_BASE_URL: http://host.docker.internal:8490/v1\n"
    )
    with open(OVERRIDE, "w", encoding="utf-8") as fh:
        fh.write(override)
    log(f"    override written: {OVERRIDE}")
    # Rebuild the image BEFORE recreating: a stale agora-app:latest that lacks
    # the DB's current alembic head crashes the entrypoint's `alembic upgrade
    # head` on a fresh boot (restart loop -> unhealthy). The F6 live burn
    # advanced the packaged DB to f6cons; the standing image can lag the tree.
    # Building from the current tree keeps image and DB head in agreement, so
    # the recreate's fresh boot migrates cleanly. (docker cp is wiped on
    # recreate, so any new code must be baked in by this build anyway.)
    sh(
        f"set -a && . {AGORA}/.env.local && set +a && "
        f"docker compose -f {AGORA}/deploy/compose.app.yaml build",
        timeout=600,
    )
    log("    image rebuilt (matches current tree / DB head)")
    # source .env.local + re-export levers, then up -d (recreate api+worker).
    sh(
        f"set -a && . {AGORA}/.env.local && set +a && "
        f"docker compose -f {AGORA}/deploy/compose.app.yaml -f {OVERRIDE} up -d",
        timeout=600,
    )
    log("    compose up -d complete; waiting for health...")
    ws, as_ = _wait_healthy()
    if ws != "healthy" or as_ != "healthy":
        fail(f"worker+api not healthy after recreate (worker={ws} api={as_})")
    # verify the repoint took.
    wu = sh(
        "docker exec agora-app-worker sh -c 'printenv AGORA_MODEL_BASE_URL'"
    ).strip()
    au = sh("docker exec agora-app-api sh -c 'printenv AGORA_MODEL_BASE_URL'").strip()
    if ":8490" not in wu or ":8490" not in au:
        fail(f"repoint did not take (worker={wu} api={au})")
    log(f"    VERIFIED: worker={wu} api={au}")
    # sidecar must be 200 in the RECREATED worker (force-recreate co-created it).
    sc_code = sh(
        "docker exec agora-app-worker sh -c "
        "'curl -s -o /dev/null -w %{http_code} http://127.0.0.1:8080/search?q=test&format=json'"
    ).strip()
    if sc_code != "200":
        fail(f"SearXNG sidecar dead after recreate ({sc_code})")
    log("    sidecar 200 in recreated worker")
    # proxy reachable from the recreated worker.
    wreach = sh(
        f"docker exec agora-app-worker sh -c 'curl -s --max-time 6 -o /dev/null -w "
        f"%{{http_code}} http://host.docker.internal:{PROXY_PORT}/health'",
        timeout=20,
    ).strip()
    if wreach != "200":
        fail(f"proxy not reachable from recreated worker ({wreach})")
    log("    proxy reachable from recreated worker — repoint complete")


def fire() -> None:
    log(f"=== fire debate-class arm (motion {MOTION}, inject_after={INJECT_AFTER}) ===")
    # Write a compact debate-class charter (self-contained; the 4-seat default
    # arm). Keep it well under the 20k topic cap; no dossier needed for a
    # lane-routing counterfactual — the content is incidental, the routing is
    # the measurement.
    charter = _write_charter()
    # The launcher takes arg 2 as a REPO-RELATIVE path (it does
    # `docker cp "$AGORA/$MOTION_FILE" ...`), so pass the path relative to
    # AGORA, not the absolute path.
    charter_rel = f"ops/research/motions/{MOTION}.md"
    log(f"    charter: {charter} ({os.path.getsize(charter)} bytes)")
    # Withhold search (empty grant) -> purer lane/wall measure, no Tavily dep.
    env = {
        **os.environ,
        "AGORA_DEBATE_GRANT_TOOLS": "",
        "AGORA_DEBATE_PROFILE_VERSION_ID": M21B_PVID,
    }
    cmd = (
        f"cd {AGORA} && set -a && . ./.env.local && set +a && "
        f"unset AGORA_DATABASE_URL DBOS_SYSTEM_DATABASE_URL && "
        f'AGORA_DEBATE_GRANT_TOOLS="" AGORA_DEBATE_SEAT_ENFORCE=1 '
        f"AGORA_DEBATE_DETACHED=1 "
        f"bash ops/research/launch_debate.sh {MOTION} {charter_rel} "
        f"> {SC}/m21b-fire.log 2>&1"
    )
    # The launcher detaches the driver (ADR-0084) and returns; the foreground
    # wrapper may time out harmlessly. Run backgrounded with a generous bound.
    p = subprocess.Popen(cmd, shell=True, env=env, cwd=AGORA)
    log(f"    launcher started (pid {p.pid}); waiting for run discovery...")
    # discover the run/room from the DB (never trust the truncated launcher log).
    run_id = room_id = ""
    for _ in range(36):
        row = sql(
            "select r.id, r.room_id, rm.title from runs r join rooms rm on rm.id=r.room_id "
            "where r.state in ('active','awaiting_operator') and r.kind='forum_session' "
            "order by r.started_at desc limit 1;"
        )
        if row:
            parts = row.split("|")
            run_id, room_id = parts[0], parts[1]
            title = parts[2] if len(parts) > 2 else ""
            if MOTION in title:
                log(f"    run={run_id} room={room_id} (title '{title}')")
                break
        time.sleep(5)
    if not run_id:
        fail("no active forum_session run appeared within 180s of fire")
    # the launcher's own client may have exited (detached); that's expected.
    time.sleep(5)
    # confirm 4/4 seats bound (ADR-0083).
    seats = sql(
        f"select count(*) from room_members where room_id='{room_id}' and seat is not null;"
    )
    if seats != "4":
        fail(f"seat-binding not 4/4 (got {seats}) — baseline draw, abort")
    log("    4/4 seats bound — burn is live")
    # persist for capture phase.
    with open(f"{SC}/m21b-run.json", "w", encoding="utf-8") as fh:
        json.dump(
            {
                "run_id": run_id,
                "room_id": room_id,
                "inject_after": INJECT_AFTER,
                "charter": charter,
            },
            fh,
        )


def _write_charter() -> str:
    text = (
        "# Motion 21 Part B — injected-failover counterfactual (debate-class arm)\n\n"
        "## Motion\n"
        "A four-seat research debate on a bounded factual question. The content "
        "is deliberately secondary: this run is the n=1 live counterfactual for "
        "Motion 21's failsafe-routing infrastructure (lane attribution + "
        "failover-as-evidence-event). The seats debate; the measurement is the "
        "routing, not the answer.\n\n"
        "## Question\n"
        "Were the Yamnaya (mid-4th-millennium BC Pontic-Caspian steppe) the "
        "primary vector for the spread of Proto-Indo-European across Europe?\n\n"
        "## Dossier (the only sources a seat may cite without retrieval)\n"
        "- Haak et al. 2015 (Nature 522) — steppe (Yamnaya-related) ancestry "
        "enters central/eastern Europe c. 3300-2600 BC.\n"
        "- Mathieson et al. 2018 (Nature) — Yamnaya expansion + Corded Ware.\n"
        "- Krogh 2024 — on steppe-pontryan dating and R1b-Z2108 frequency.\n\n"
        "## D-protocol rules\n"
        "Each post must state its seat, one load-bearing claim, and its source. "
        "A challenge must name the specific claim it disputes. The synthesizer "
        "posts a decision artifact (model + confidence + open variable) in the "
        "final round. No fabricated DOIs; cite only the dossier or name the "
        "retrieval you performed.\n\n"
        "## Decisive tests (pre-committed)\n"
        "1. Does the seat telemetry show in_seat≈1.0, crosstalk=drift=0.0 "
        "(a valid 4-seat draw)?\n"
        "2. Does the routing lane-log attribute every completion to a lane "
        "(primary-lane preservation, BINARY)?\n"
        "3. Does exactly ONE failover-as-evidence-event fire, at the injection "
        "boundary, flagging the post-failover completions for comparability?\n"
    )
    p = f"{AGORA}/ops/research/motions/{MOTION}.md"
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def capture() -> None:
    info = read_json(f"{SC}/m21b-run.json")
    run_id, room_id = info["run_id"], info["room_id"]
    log("=== capture: polling run to completion ===")
    state = ""
    for i in range(120):  # up to 2h at 60s
        state = sql(f"select state, stop_reason from runs where id='{run_id}';")
        posts = sql(f"select count(*) from posts where room_id='{room_id}';")
        log(f"    [{i * 60:4d}s] run={state} posts={posts}")
        if state and state.split("|")[0] in ("completed", "failed"):
            break
        time.sleep(60)
    if not state or state.split("|")[0] not in ("completed", "failed"):
        fail("run did not complete within 2h")
    log(f"    final: {state}")
    # pull the lane + event logs (host-side, written by the proxy).
    lanes = read_jsonl(LANE_LOG)
    events = read_jsonl(EVENT_LOG)
    log(f"    lane log: {len(lanes)} completions; event log: {len(events)} events")
    # model_calls for the room (ground-truth completion count).
    mc = sql(
        "select count(*) from model_calls mc join context_bundles cb on cb.id=mc.context_bundle_id "
        f"join activations a on a.id=cb.activation_id where a.room_id='{room_id}';"
    )
    log(f"    model_calls in room: {mc}")
    with open(f"{SC}/m21b-capture.json", "w", encoding="utf-8") as fh:
        json.dump(
            {
                "run_id": run_id,
                "room_id": room_id,
                "final_state": state,
                "model_calls": int(mc or 0),
                "inject_after": info["inject_after"],
                "lanes": lanes,
                "events": events,
            },
            fh,
            indent=2,
        )
    log(f"    capture -> {SC}/m21b-capture.json")


def metrics() -> None:
    c = read_json(f"{SC}/m21b-capture.json")
    lanes, events = c["lanes"], c["events"]
    log("=== Part B metrics ===")

    # SECONDARY — primary-lane preservation (BINARY): every completion carries a
    # non-empty lane; 0 unattributed.
    unattributed = sum(1 for r in lanes if not r.get("lane"))
    secondary = unattributed == 0 and len(lanes) > 0
    n_primary = sum(1 for r in lanes if r.get("lane", "").startswith("primary"))
    n_failover = sum(1 for r in lanes if r.get("lane", "").startswith("failover"))
    log(
        f"  SECONDARY (lane preservation): {'PASS' if secondary else 'FAIL'} "
        f"— {len(lanes)} completions, {unattributed} unattributed "
        f"(primary={n_primary}, failover={n_failover})"
    )

    # TERTIARY — comparability incident (BINARY): exactly ONE failover event,
    # fired at the boundary (n_on_primary_at_boundary ≈ inject_after), flagging
    # the post-failover arms.
    mark = c["inject_after"]
    boundary_ok = (
        len(events) == 1
        and abs(events[0].get("n_on_primary_at_boundary", -1) - mark) <= 1
    )
    flags_post = len(events) == 1 and "index > n_on_primary_at_boundary" in str(
        events[0].get("affected")
    )
    tertiary = boundary_ok and flags_post
    ev_boundary = events[0].get("n_on_primary_at_boundary") if events else None
    log(
        f"  TERTIARY (comparability flag): {'PASS' if tertiary else 'FAIL'} "
        f"— {len(events)} event(s), boundary={ev_boundary} "
        f"(mark {mark}), flags_post={flags_post}"
    )

    # COST TERMS — SPLIT (G3): primary-lane cost + failover-recovery cost.
    primary_wall = sum(
        r.get("wall_s", 0) for r in lanes if r.get("lane", "").startswith("primary")
    )
    failover_wall = sum(
        r.get("wall_s", 0) for r in lanes if r.get("lane", "").startswith("failover")
    )
    total_wall = sum(r.get("wall_s", 0) for r in lanes)
    log(
        f"  COST SPLIT: primary-lane={primary_wall:.0f}s ({n_primary} completions), "
        f"failover-recovery={failover_wall:.0f}s ({n_failover} completions), "
        f"TOTAL wall (sum of per-completion)={total_wall:.0f}s"
    )

    # PRIMARY — wall-clock incl. failover recovery. On the session's own :8090
    # slot the primary-lane term is CONTESTED (my inference interleaves). The
    # failover-recovery term runs on :8097 (a different lane) and is CLEAN.
    primary = total_wall
    log(
        f"  PRIMARY (wall-clock incl recovery): {primary:.0f}s "
        f"[FLAGGED: primary-lane term is session-contended on :8090; "
        f"failover-recovery term is clean on :8097]"
    )

    # completion-count sanity vs the calibration band.
    n = len(lanes)
    in_band = EXPECTED_COMPLETIONS_MIN <= n <= EXPECTED_COMPLETIONS_MAX
    log(
        f"  SANITY: {n} completions (band {EXPECTED_COMPLETIONS_MIN}-{EXPECTED_COMPLETIONS_MAX}: "
        f"{'in' if in_band else 'OUT'})"
    )

    verdict = {
        "secondary_lane_preservation": "PASS" if secondary else "FAIL",
        "tertiary_comparability_flag": "PASS" if tertiary else "FAIL",
        "primary_wall_s": round(primary),
        "primary_wall_flag": "session-contended (:8090 shared with agent)",
        "cost_split": {
            "primary_lane_s": round(primary_wall),
            "failover_recovery_s": round(failover_wall),
        },
        "n_primary": n_primary,
        "n_failover": n_failover,
        "n_completions": n,
        "in_calibration_band": in_band,
    }
    with open(f"{SC}/m21b-metrics.json", "w", encoding="utf-8") as fh:
        json.dump(verdict, fh, indent=2)
    log(f"  metrics -> {SC}/m21b-metrics.json")


def restore() -> None:
    log("=== restore api+worker -> :8090 ===")
    sh(
        f"set -a && . {AGORA}/.env.local && set +a && "
        f"docker compose -f {AGORA}/deploy/compose.app.yaml up -d",
        timeout=600,
    )
    ws, as_ = _wait_healthy()
    wu = sh(
        "docker exec agora-app-worker sh -c 'printenv AGORA_MODEL_BASE_URL'"
    ).strip()
    au = sh("docker exec agora-app-api sh -c 'printenv AGORA_MODEL_BASE_URL'").strip()
    if ":8090" not in wu or ":8090" not in au:
        fail(f"restore did not return to :8090 (worker={wu} api={au})")
    log(f"    VERIFIED: worker={wu} api={au} (worker={ws} api={as_})")
    # stop the proxy (no longer needed; logs preserved).
    if os.path.exists(PROXY_PID):
        with open(PROXY_PID, encoding="utf-8") as fh:
            pid = fh.read().strip()
        sh_ok(f"kill {pid}", timeout=10)
        os.remove(PROXY_PID)
        log(f"    proxy stopped (pid {pid}); logs preserved at {LANE_LOG}")
    # remove the UFW allow rules added at pre-flight (mirror the llama-port
    # allowlist; leave no new open hole on :8490).
    _ufw_delete_proxy()
    log("    restore complete — stack back on :8090")


def adjudicate() -> None:
    m = read_json(f"{SC}/m21b-metrics.json")
    # Part A (committed 3d9af72): comparability PASS (0 incidents),
    # cognitive-load DATA-REQUIRED (a-1 held).
    part_a_comparability = "PASS"
    part_a_cognitive = "DATA-REQUIRED"
    part_b_pass = (
        m["secondary_lane_preservation"] == "PASS"
        and m["tertiary_comparability_flag"] == "PASS"
    )
    log("=== adjudicate vs Part A (outcome map) ===")
    log(f"  Part A: comparability={part_a_comparability}, cognitive={part_a_cognitive}")
    log(
        f"  Part B: {'PASS' if part_b_pass else 'FAIL'} "
        f"(secondary={m['secondary_lane_preservation']}, "
        f"tertiary={m['tertiary_comparability_flag']})"
    )
    # outcome map: both pass -> "provisionally accepted"; A pass + B fail ->
    # "experiment required" (redesign); A fail -> "rejected".
    if part_a_comparability == "PASS" and part_b_pass:
        verdict = "provisionally accepted"
    elif part_a_comparability == "PASS":
        verdict = "experiment required (Part B fail -> redesign the failover semantic)"
    else:
        verdict = "rejected"
    caveat = (
        "primary wall-clock is session-contended on :8090 (agent + arm share the "
        "single slot); the HARD proof is the two BINARY components + the "
        "failover-recovery cost term (clean on :8097), per the pre-registered G3 "
        "cost split. absolute wall-clock is recorded, not the decision basis."
    )
    out = {
        "motion": "21",
        "part": "B",
        "verdict": verdict,
        "part_a": {
            "comparability": part_a_comparability,
            "cognitive": part_a_cognitive,
        },
        "part_b": m,
        "caveat": caveat,
        "note": (
            "Failsafe lane = :8097 (LFM3) via a measured, named override — :8091 "
            "(spec-named) prefills at ~8 tok/s, disqualifying for debate-class "
            "recovery (~20h). Choosing :8097 over :8091 is itself a per-task "
            "routing override = the declared-key discipline Motion 21 tests."
        ),
    }
    with open(f"{SC}/m21b-adjudication.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    log(f"  VERDICT: {verdict}")
    log(f"  adjudication -> {SC}/m21b-adjudication.json")


PHASES = {
    "preflight": preflight,
    "repoint": repoint,
    "fire": fire,
    "capture": capture,
    "metrics": metrics,
    "restore": restore,
    "adjudicate": adjudicate,
}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in PHASES:
        print(f"usage: {sys.argv[0]} <{'|'.join(PHASES)}>")
        sys.exit(2)
    PHASES[sys.argv[1]]()


if __name__ == "__main__":
    main()
