"""Canonical pre-GPU-burn transport checks (ADR-0041 §21.5, Motion 21B lessons).

The launcher's 12-point pre-fire double-check lives in ``launch_debate.sh``
(fail-closed bash, ``PRE_FLIGHT_ONLY=1`` dry-run). This module is the
STANDALONE + importable home for the two *transport* checks that are the
actual "gotchas" — the ones that produced two degenerate (0-completion)
Motion 21B fires on 2026-12-15:

  1. ``endpoint_equality`` — the SEAT PVID's ``model_profile_versions.endpoint``
     MUST equal the worker's ``AGORA_MODEL_BASE_URL``. Per-call transport is
     PVID-scoped, not worker-scoped (workflow._resolve_gateway "Default" branch
     only when the two are equal). A mismatch opens a fresh per-call
     direct-to-endpoint gateway per seat that bypasses the shared boot gateway
     / research proxy -> green fire, model_calls land, 0 completions reach the
     proxy. (This is launcher point 11b.)

  2. ``endpoint_capability_demonstrated`` — the worker's §21.5 boot tripwire
     opens only if SOME profile version whose endpoint == the worker's
     ``AGORA_MODEL_BASE_URL`` has a USABLE capability report. After a repoint
     to a new endpoint (e.g. a proxy), no report -> every activation stops at
     capability_blocked before any HTTP call -> 0 model calls. (This is the
     M21B driver's point 11.)

Both are READ-ONLY. Run standalone before any :8090 repoint/proxy burn, or
import the functions into a Python driver so it stops re-deriving them:

    # CLI (read-only, exits 1 on any RED):
    backend/.venv/bin/python ops/research/preflight.py \
        --pvid <seat-pvid> --worker-url http://host.docker.internal:8090/v1

    # import:
    from ops.research.preflight import endpoint_equality, endpoint_capability_demonstrated
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import urllib.request
from collections.abc import Callable

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The packaged DB (agora-app-postgres, docker-internal postgres). Read-only here.
PG_CONTAINER = "agora-app-postgres"


def sql(q: str, pg_container: str = PG_CONTAINER) -> str:
    """Run a read-only query against the packaged postgres and return stripped text."""
    r = subprocess.run(
        f"docker exec {pg_container} psql -U agora -d agora -tAc {q!r}",
        shell=True,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if r.returncode != 0:
        raise RuntimeError(f"psql rc={r.returncode}: {r.stderr.strip()}")
    return r.stdout.strip()


def _norm(url: str) -> str:
    """Normalize a base URL for comparison: drop a single trailing slash."""
    return url.rstrip("/") if url else url


def endpoint_equality(
    pvid: str,
    worker_url: str,
    *,
    sql_fn: Callable[[str], str] = sql,
) -> tuple[bool, str, str, str]:
    """Check the seat PVID endpoint == the worker's AGORA_MODEL_BASE_URL.

    Returns (ok, pvid_endpoint, worker_endpoint, detail). Never raises on a
    missing row (returns ok=False with a diagnostic).
    """
    try:
        q = f"select rtrim(endpoint,'/') from model_profile_versions where id={_q(pvid)} "
        pvid_ep = _norm(sql_fn(q))
    except RuntimeError as e:
        return False, "", worker_url, f"could not read seat PVID endpoint: {e}"
    if not pvid_ep:
        return False, "", worker_url, f"seat PVID {pvid} not found in model_profile_versions"
    wkr_ep = _norm(worker_url)
    ok = pvid_ep == wkr_ep
    if ok:
        detail = f"seat PVID endpoint {pvid_ep} == worker {wkr_ep} (shared boot gateway)"
    else:
        detail = (
            f"seat PVID endpoint {pvid_ep} != worker {wkr_ep} — per-seat direct "
            "gateways would bypass the boot gateway/proxy"
        )
    return ok, pvid_ep, wkr_ep, detail


def endpoint_capability_demonstrated(
    worker_url: str,
    *,
    sql_fn: Callable[[str], str] = sql,
) -> tuple[int, bool, str]:
    """Mirror the worker §21.5 boot tripwire: count USABLE capability reports
    whose version endpoint == the worker's AGORA_MODEL_BASE_URL.

    Returns (n_reports, ok, detail). ok=False with n=0 means the tripwire stays
    closed and the run degenerates to 0 model calls.
    """
    ep = _norm(worker_url)
    try:
        n = int(
            sql_fn(
                "select count(*) from capability_reports cr "
                "join model_profile_versions v on v.id = cr.profile_version_id "
                f"where cr.usable and rtrim(v.endpoint,'/') = '{ep}';"
            )
        )
    except (RuntimeError, ValueError) as e:
        return 0, False, f"capability-report count query failed: {e}"
    ok = n > 0
    if ok:
        detail = f"{n} usable capability report(s) for {ep} (tripwire opens)"
    else:
        detail = (
            f"0 usable capability report(s) for {ep} — §21.5 tripwire stays "
            "closed; earn one (POST /api/model-profiles/<id>/capability-test) then re-check"
        )
    return n, ok, detail


def failsafe_capacity(
    failsafe_url: str,
    seat_width: int,
    timeout_s: float,
    *,
    safety: float = 0.5,
    max_tokens: int = 500,
    model: str | None = None,
) -> dict:
    """ADR-0085 §1 measured failsafe-capacity gate (Motion 21B capacity finding).

    Fire ``seat_width`` concurrent debate-length (``max_tokens``) completions at
    the failsafe lane and apply the pre-registered gate::

        worst_wall * seat_width <= timeout_s * safety

    where ``worst_wall`` is the slowest single-request wall measured at
    ``seat_width`` concurrency and ``timeout_s`` is the platform per-call model
    timeout (the worker's AGORA_MODEL_TIMEOUT_S). A RED here means the lane
    cannot carry LIVE debate-class failover at this seat-width — the run must
    fall back to audit-only (ADR-0085 §3) or reduce the seat-width.

    Also reports ``effective_slots`` (serial_wall / concurrent_wall) the way
    the ADR's probe tabulated it (:8097 @ --parallel 1 ≈ 1.0, @ --parallel 2
    ≈ 2.69). Effective slots below ``seat_width`` is the "no margin" case the
    ADR pushes to audit-only-by-default even when the hard floor passes.

    Read-only against the DB; this is a brief CPU/GPU burn of the FAILSAFE lane
    (not :8090) — the whole point is to measure the lane before failing over to
    it. Never raises on a connection failure (returns ok=False with a detail).
    """
    import concurrent.futures as _cf
    import json as _json
    import time as _t

    base = _norm(failsafe_url)
    if model is None:
        # llama.cpp ignores the model field (single loaded model), but send a
        # real id when we can resolve one so a pickier endpoint still 200s.
        try:
            with urllib.request.urlopen(base + "/models", timeout=10) as resp:
                m = _json.loads(resp.read().decode())
            model = (m.get("data") or [{}])[0].get("id", "default")
        except (OSError, ValueError, IndexError):
            model = "default"

    url = base + "/chat/completions"
    payload = _json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": "Count up from 1 to 60, one integer per line."}],
            "max_tokens": max_tokens,
            "temperature": 0.1,
            "stream": False,
        }
    ).encode()
    req_timeout = max(120.0, timeout_s * safety * 2)

    def _one(_: int) -> float:
        t0 = _t.monotonic()
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=req_timeout) as resp:
            resp.read()
        return _t.monotonic() - t0

    try:
        with _cf.ThreadPoolExecutor(max_workers=max(1, seat_width)) as ex:
            walls = list(ex.map(_one, range(seat_width)))
    except Exception as e:  # noqa: BLE001 — a probe failure is a RED, not a crash
        return {"ok": False, "detail": f"failsafe capacity probe failed to reach {base}: {e}"}

    worst = max(walls)
    serial = sum(walls)
    effective = serial / worst if worst else float(seat_width)
    budget = timeout_s * safety
    ok = worst * seat_width <= budget
    detail = (
        f"worst_wall={worst:.1f}s × seat_width={seat_width} = {worst * seat_width:.1f}s "
        f"vs budget {budget:.1f}s (timeout {timeout_s:.0f}s × safety {safety}); "
        f"effective_slots={effective:.2f}; model={model}"
    )
    return {
        "ok": ok,
        "worst_wall": worst,
        "per_request": walls,
        "batch_wall": worst,
        "effective_slots": effective,
        "seat_width": seat_width,
        "budget": budget,
        "detail": detail,
    }


def _q(v: str) -> str:
    """Produce a single-quoted SQL string literal (doubled inner quotes)."""
    return "'" + v.replace("'", "''") + "'"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Canonical pre-GPU-burn transport checks (read-only).")
    ap.add_argument("--pvid", required=True, help="seat profile-version id (the PVID the launcher will fire)")
    ap.add_argument(
        "--worker-url",
        required=True,
        help="the worker's AGORA_MODEL_BASE_URL the seats must route through (e.g. http://host.docker.internal:8090/v1)",
    )
    # ADR-0085 failsafe-capacity gate (Motion 21B capacity finding). The mode
    # lever is fail-closed: audit_only is the default — a debate-class
    # failover only RECORDS the evidence event and re-fires the failed arm on
    # the primary lane after recovery, so no live-continuation capacity is
    # required of the failsafe lane. live requires the measured probe below.
    ap.add_argument(
        "--mode",
        choices=["audit_only", "live"],
        default="audit_only",
        help="ADR-0085 debate-class failover mode. audit_only (default, fail-closed) "
        "records the evidence event + re-fires on primary; live requires the "
        "failsafe lane to pass the measured capacity gate.",
    )
    ap.add_argument(
        "--failsafe-url",
        default=None,
        help="failsafe lane base URL (e.g. http://127.0.0.1:8097/v1); required for --mode live",
    )
    ap.add_argument("--seat-width", type=int, default=4, help="debate-class seat width (default 4)")
    ap.add_argument(
        "--timeout-s",
        type=float,
        default=600.0,
        help="platform per-call model timeout (worker AGORA_MODEL_TIMEOUT_S; debate-class is 600s)",
    )
    ap.add_argument(
        "--safety", type=float, default=0.5, help="ADR-0085 §1 capacity safety factor (default 0.5)"
    )
    ap.add_argument(
        "--max-tokens", type=int, default=500, help="debate-length completion size for the capacity probe"
    )
    args = ap.parse_args(argv)

    reds = 0
    ok, pvid_ep, wkr_ep, detail = endpoint_equality(args.pvid, args.worker_url)
    print(f"{'[GREEN]' if ok else '[RED]  '} 1. endpoint-equality: {detail}")
    reds += 0 if ok else 1

    n, ok2, detail2 = endpoint_capability_demonstrated(args.worker_url)
    print(f"{'[GREEN]' if ok2 else '[RED]  '} 2. §21.5 tripwire: {detail2}")
    reds += 0 if ok2 else 1

    if args.mode == "audit_only":
        print(
            "[GREEN] 3. ADR-0085 failover mode: audit_only (fail-closed default) — "
            "failover records the evidence event + re-fires the failed arm on primary; "
            "no live-continuation capacity required of the failsafe lane."
        )
    else:  # live — the failsafe lane WILL carry live completions -> measured gate
        if not args.failsafe_url:
            print("[RED]   3. ADR-0085 live mode requires --failsafe-url (got none).")
            reds += 1
        else:
            msg = f"[.....]  3. ADR-0085 live mode: measuring {args.failsafe_url}"
            msg += f" at seat-width {args.seat_width} ..."
            print(msg)
            cap = failsafe_capacity(
                args.failsafe_url,
                args.seat_width,
                args.timeout_s,
                safety=args.safety,
                max_tokens=args.max_tokens,
            )
            cap_ok = cap["ok"]
            # No-margin case: effective slots below seat-width -> the ADR pushes
            # to audit_only-by-default even if the hard floor passes.
            margin_ok = cap.get("effective_slots", 0.0) >= args.seat_width
            ok3 = cap_ok and margin_ok
            if margin_ok:
                extra = ""
            else:
                extra = (
                    f" (effective_slots {cap['effective_slots']:.2f} < seat_width "
                    f"{args.seat_width}: NO MARGIN — ADR-0085 §3 audit_only)"
                )
            tag = "[GREEN]" if ok3 else "[RED]  "
            print(f"{tag} 3. ADR-0085 capacity: {cap['detail']}{extra}")
            reds += 0 if ok3 else 1

    if reds:
        print(f"\n[RED] {reds} check(s) failed — do NOT repoint/fire; clear before burning :8090.")
        return 1
    print("\n[GREEN] transport pre-flight clean — repoint/fire is safe from a transport standpoint.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
