#!/usr/bin/env python3
"""ADR-0079 live acceptance: the blocked -> allowed -> (delete) -> blocked
gate round-trip, run against the PACKAGED API with REAL verification records.

This is the residual acceptance that ADR-0079's implementation left as
"lane must be FREE, post-round" (the verify-control endpoint has never been
exercised live — `model_control_verifications` held 0 rows when this was
written). It is the gate half of the ADR-0078/0079 settings-surface work;
the behavioral battery (`verify_sampling_controls.py`) is the evidence half
and MUST run first (its JSON is the only accepted evidence source — this
script never fabricates a verdict).

Steps (each fail-closed; exit 2 on the first RED, exit 0 only on a full
green round-trip):
  0.  preflight: API healthy; :8090 lane FREE (requests_processing == 0);
      battery file present, run_valid, and the chosen control VERIFIED.
  1.  create a scratch profile dispatching to the battery's lane/model with
      required_verified_controls=[control]  (POST /api/model-profiles).
  2.  GATE PROBE A (must BLOCK): 0 records -> empty verified set ->
      resolve_dispatch(settings, required=[c]) not allowed.
  3.  POST /verify-control with the battery's REAL verdict/evidence
      (Idempotency-Key; lane + model = the profile's dispatch target).
      Expect 201 + lane_match=true.
  4.  idempotent REPLAY (same key + body) -> byte-identical record id.
  5.  GET /verifications -> the record listed with lane_match=true.
  6.  GATE PROBE B (must ALLOW): 1 verified record on the matching
      lane/model -> verified set {c} -> resolve_dispatch allowed.
  7.  SQL-delete the record -> GATE PROBE C (must BLOCK again).
  8.  cleanup: SQL-delete the scratch profile's version + profile rows
      (created here, deleted here; no DELETE endpoint exists).

The gate probes mirror `runtime/workflow.py::_profile_sampling_gate`
exactly: required from the version row, verified set from the stored
records via `sampling.verified_controls_from_records` (lane/model transfer
rule), then `sampling.resolve_dispatch`.

Usage (ONLY when :8090 is free — the battery's precondition; the round-trip
itself is zero-GPU):
    uv run --project backend python ops/capability/adr0079_roundtrip.py \
        --battery ops/capability/out/sampling-controls-<stamp>.json
    uv run --project backend python ops/capability/adr0079_roundtrip.py --dry-run

Lane-safety note: steps 1-8 touch only SCRATCH rows (profile
`rt-0079-*` + its record) and one config-scoped API event; a benchmark round
on other profiles is unaffected — but the battery in step 0's evidence
requires the lane, so run this after the round, with the battery.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import NoReturn

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend" / "src"))

API_DEFAULT = "http://127.0.0.1:18400"  # packaged API (container :8400, loopback)
NAME_PREFIX = "rt-0079-"


def _die(step: int, msg: str) -> NoReturn:
    print(f"\n[RED step {step}] {msg}")
    sys.exit(2)


def _ok(step: int, msg: str) -> None:
    print(f"[ok  step {step}] {msg}")


def _token(args) -> str:
    if args.token:
        return args.token
    if os.environ.get("AGORA_OPERATOR_TOKEN"):
        return os.environ["AGORA_OPERATOR_TOKEN"].strip()
    out = subprocess.run(
        ["docker", "exec", "agora-app-worker", "sh", "-c", "printenv AGORA_OPERATOR_TOKEN"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if not out:
        _die(0, "no operator token (env or worker container)")
    return out


def _http(method: str, url: str, token: str, body: dict | None = None,
          idem: str | None = None) -> tuple[int, dict]:
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    if idem:
        headers["Idempotency-Key"] = idem
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"detail": raw[:400].decode(errors="replace")}


def _db_dsn() -> str:
    raw = Path("/tmp/worker_dburl.txt").read_text().strip()
    return raw.replace("+asyncpg", "").replace("@postgres:", "@172.25.0.3:")


async def _records(version_id: str) -> list[dict]:
    import asyncpg
    conn = await asyncpg.connect(_db_dsn())
    try:
        rows = await conn.fetch(
            "select control, verdict, lane, model from model_control_verifications "
            "where profile_version_id=$1 order by created_at, id", version_id)
        return [dict(r) for r in rows]
    finally:
        await conn.close()


def _gate_probe(control: str, settings: dict, records: list[dict], version_id: str,
                endpoint: str, model: str) -> tuple[bool, tuple]:
    """Mirror workflow.py::_profile_sampling_gate's core (pure functions)."""
    from agora.llm.sampling import resolve_dispatch, verified_controls_from_records
    recs = [{**r, "profile_version_id": version_id} for r in records]
    verified = verified_controls_from_records(
        recs, profile_version_id=version_id, target_endpoint=endpoint, target_model=model)
    d = resolve_dispatch(settings, required=[control], verified=verified)
    return d.allowed, tuple(d.blocking)


def _settings_for(control: str, prof_cfg: dict, draw_b: dict) -> dict:
    """Effective outbound settings for the gate probe: the profile's non-null
    sampling fields + the control under test at a concrete value (draw_b)."""
    s: dict = {}
    for k in ("temperature", "top_p", "top_k", "min_p", "repeat_penalty",
              "presence_penalty", "frequency_penalty", "seed"):
        v = prof_cfg.get(k)
        if v is not None:
            s[k] = v
    if control.startswith("chat_template_kwargs."):
        sub = control.split(".", 1)[1]
        s["chat_template_kwargs"] = {sub: draw_b.get("chat_template_kwargs", {}).get(sub, True)}
    elif control in ("top_k", "min_p", "repeat_penalty", "frequency_penalty",
                     "presence_penalty", "seed"):
        s[control] = draw_b.get(control, 40 if control == "top_k" else 0.0)
    else:
        _die(0, f"no probe setting known for control {control!r}")
    return s


def _dsn_cols() -> str:
    return _db_dsn()


async def _sql_delete(dsn: str, q: str, *args) -> int:
    import asyncpg
    conn = await asyncpg.connect(dsn)
    try:
        r = await conn.execute(q, *args)
        return int(r.split()[-1])
    finally:
        await conn.close()


async def main_async(args) -> int:
    # ---- STEP 0: preflight (fail-closed) --------------------------------
    token = _token(args)
    st, body = _http("GET", f"{args.api}/api/health/live", token)
    if st != 200:
        _die(0, f"API unhealthy: HTTP {st} {body}")
    _ok(0, f"API healthy at {args.api}")

    # battery evidence — the ONLY accepted verdict source.
    bat_path = Path(args.battery)
    if not bat_path.exists():
        _die(0, f"battery file missing: {bat_path} (run verify_sampling_controls.py first)")
    bat = json.loads(bat_path.read_text())
    if not bat.get("run_valid"):
        _die(0, "battery run_valid=false (sanity control failed) — no verdict is usable")
    by_name = {r["control"]: r for r in bat["results"] if r["control"] != "__harness_sanity__"}
    if args.control:
        ctrl = args.control
    else:
        # prefer a native (name <= 32 chars, the required_verified_controls cap)
        ctrl = next((c for c, r in by_name.items()
                     if r["verdict"] == "verified" and len(c) <= 32), None)
        if ctrl is None:
            ctrl = next((c for c, r in by_name.items() if r["verdict"] == "verified"), None)
    if ctrl is None:
        _die(0, "no VERIFIED control in the battery — nothing to round-trip")
    ev = by_name[ctrl]
    if ev["verdict"] != "verified":
        _die(0, f"control {ctrl!r} verdict={ev['verdict']} (need verified)")
    if len(ctrl) > 32:
        _die(0, f"control name {ctrl!r} is {len(ctrl)} chars > 32 (schema cap)")
    _ok(0, f"battery {bat_path.name}: control={ctrl!r} VERIFIED ({ev['reason']})")

    # lane must be free (battery precondition + keeps the probes unconfounded).
    lane_metrics = bat["base_url"].rsplit("/v1", 1)[0] + "/metrics"
    try:
        import urllib.request as _ur
        raw = _ur.urlopen(lane_metrics, timeout=10).read().decode()
        proc = [int(ln.split()[-1]) for ln in raw.splitlines()
                if ln.startswith("llamacpp:requests_processing ")]
        if proc and proc[0] != 0:
            _die(0, f"lane BUSY (requests_processing={proc[0]}) — wait for the round to finish")
        _ok(0, f"lane FREE ({bat['base_url']})")
    except Exception as e:
        _die(0, f"lane probe failed: {e}")

    endpoint, model = bat["base_url"], bat["model"]

    # ---- STEP 1: scratch profile with the required control --------------
    name = f"{NAME_PREFIX}{uuid.uuid4().hex[:8]}"
    st, body = _http("POST", f"{args.api}/api/model-profiles", token, {
        "name": name,
        "endpoint": endpoint,
        "model_id": model,
        "temperature": 1.0, "top_p": 1.0,
        "required_verified_controls": [ctrl],
        "input_limit": 32768, "output_limit": 4096,
    }, f"rt0079-create-{uuid.uuid4().hex}")
    if st != 201 or not body.get("id"):
        _die(1, f"scratch profile create failed: HTTP {st} {body}")
    prof_id, ver_id = body["id"], body.get("current_version_id")
    prof_cfg = body.get("current_config") or {}
    if not ver_id:
        _die(1, "no current_version_id in the create response")
    _ok(1, f"scratch profile {name} (version {ver_id[:8]}) requires {ctrl!r}")

    settings = _settings_for(ctrl, prof_cfg, ev.get("draw_b") or {})
    dsn = _dsn_cols()
    try:
        # ---- STEP 2: gate probe A — must BLOCK (0 records) --------------
        recs = await _records(ver_id)
        allowed, blocking = _gate_probe(ctrl, settings, recs, ver_id, endpoint, model)
        if allowed or blocking != (ctrl,):
            _die(2, f"probe A expected BLOCKED on {ctrl!r}, got allowed={allowed} blocking={blocking}")
        _ok(2, f"probe A BLOCKED (blocking={blocking}) — CFG-005 fail-closed default live")

        # ---- STEP 3: POST verify-control (real evidence) ----------------
        idem = f"rt0079-{uuid.uuid4().hex}"
        vbody = {
            "control": ctrl, "verdict": "verified",
            "reason": ev["reason"], "evidence": ev.get("evidence") or {},
            "lane": endpoint, "model": model, "run_utc": bat.get("run_utc") or "",
        }
        st, body = _http("POST", f"{args.api}/api/model-profiles/{prof_id}/verify-control",
                         token, vbody, idem)
        if st != 201 or body.get("lane_match") is not True:
            _die(3, f"verify-control failed: HTTP {st} lane_match={body.get('lane_match')} {body}")
        rec_id = body["id"]
        _ok(3, f"record {rec_id[:8]} stored (lane_match=true, verdict=verified)")

        # ---- STEP 4: idempotent replay ----------------------------------
        st2, body2 = _http("POST", f"{args.api}/api/model-profiles/{prof_id}/verify-control",
                           token, vbody, idem)
        if st2 != 201 or body2.get("id") != rec_id:
            _die(4, f"replay not idempotent: HTTP {st2} id={body2.get('id')} (want {rec_id})")
        _ok(4, "idempotent replay byte-identical (same record id)")

        # ---- STEP 5: read surface ---------------------------------------
        st, rows = _http("GET", f"{args.api}/api/model-profiles/{prof_id}/verifications", token)
        if st != 200 or not any(r["id"] == rec_id and r.get("lane_match") is True for r in rows):
            _die(5, f"record not listed with lane_match=true: HTTP {st} {rows}")
        _ok(5, "GET /verifications lists the record (lane_match=true)")

        # ---- STEP 6: gate probe B — must ALLOW --------------------------
        recs = await _records(ver_id)
        allowed, blocking = _gate_probe(ctrl, settings, recs, ver_id, endpoint, model)
        if not allowed or blocking:
            _die(6, f"probe B expected ALLOWED, got allowed={allowed} blocking={blocking}")
        _ok(6, "probe B ALLOWED — the gate opened from the stored record (blocked->allowed)")

        # ---- STEP 7: delete record -> must BLOCK again -------------------
        n = await _sql_delete(dsn, "delete from model_control_verifications where id=$1", rec_id)
        if n != 1:
            _die(7, f"record delete affected {n} rows (want 1)")
        recs = await _records(ver_id)
        allowed, blocking = _gate_probe(ctrl, settings, recs, ver_id, endpoint, model)
        if allowed or blocking != (ctrl,):
            _die(7, f"probe C expected BLOCKED, got allowed={allowed} blocking={blocking}")
        _ok(7, "probe C BLOCKED again — (delete)->blocked confirmed")

        # ---- STEP 8: cleanup scratch rows --------------------------------
        # FK order: null the profile's current_version first (the profile row
        # still references the version), then version, then profile.
        await _sql_delete(
            dsn, "update model_profiles set current_version=null "
            "where id=$1 and current_version=$2", prof_id, ver_id)
        await _sql_delete(dsn, "delete from model_profile_versions where id=$1", ver_id)
        n = await _sql_delete(dsn, "delete from model_profiles where id=$1 and name=$2",
                              prof_id, name)
        if n != 1:
            _die(8, f"profile cleanup affected {n} rows (want 1) — INVESTIGATE before re-running")
        _ok(8, f"scratch profile {name} removed")

        print("\n=== ADR-0079 LIVE ROUND-TRIP: PASS ===")
        print(f"control={ctrl!r} lane={endpoint} model={model}")
        print("blocked (0 records) -> verified record -> allowed -> delete -> blocked")
        return 0
    finally:
        # belt-and-braces: never leave the scratch profile behind, even on RED.
        # FK order: verifications (cascade) -> null the profile's current_version
        # (model_profiles_current_version_fkey) -> versions -> profile.
        try:
            await _sql_delete(
                dsn, "delete from model_control_verifications "
                "where profile_version_id=$1", ver_id)
            await _sql_delete(
                dsn, "update model_profiles set current_version=null "
                "where id=$1 and current_version=$2", prof_id, ver_id)
            await _sql_delete(dsn, "delete from model_profile_versions where id=$1", ver_id)
            await _sql_delete(dsn, "delete from model_profiles where id=$1 and name=$2", prof_id, name)
        except Exception:
            pass
        print(f"\n[cleanup] scratch rows for {name} purged (best-effort; check on RED)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--api", default=API_DEFAULT)
    ap.add_argument("--token", default=None,
                    help="operator token (default: env AGORA_OPERATOR_TOKEN, else worker container)")
    ap.add_argument("--battery", required=True,
                    help="verify_sampling_controls.py output JSON (the evidence source)")
    ap.add_argument("--control", default=None,
                    help="which verified control to round-trip (default: first native one)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.dry_run:
        print("DRY RUN — plan: preflight -> scratch profile (required=[control]) -> "
              "probe BLOCKED -> POST verify-control (battery evidence) -> replay -> list -> "
              "probe ALLOWED -> delete record -> probe BLOCKED -> cleanup.")
        print(f"  api={args.api}  battery={args.battery}  control={args.control or 'auto'}")
        return 0
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
