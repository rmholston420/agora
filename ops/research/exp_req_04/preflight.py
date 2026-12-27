"""EXP REQ 04 Phase 1.5 live-burn pre-flight. Fail-closed: any red
check blocks the burn. Read-only; safe to run while another burn rides
:8090 (it will report the slot busy, which is the point).

Phase 1.5 scope is frozen (docs/research/exp-req-04-phase1-5-freeze-
2026-12-26.md): debate-factuality only, 2x2 arms (P0/P1 x S0/S1),
n=24 draws/arm, S-axis fidelity-failure endpoint via
phase15_verdict. Checks: :8090 health + mu_d loaded, no other live
burn on the slot, real_tasks() carries real passage IDs that pass
validate_gold_ids, corpus loadable with restricted sets in-corpus,
--phase15 verdict wiring present, git tree clean, no leaked
AGORA_LIVE flags, global_social day budget reset (best-effort,
read-only via the dev DB container; fail-closed on unreadable state).
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def _http_json(url: str, timeout: float = 10.0) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode()) if resp.status == 200 else None
    except Exception:
        return None


def _process_running(pattern: str) -> bool:
    try:
        out = subprocess.run(["pgrep", "-f", pattern], capture_output=True,
                             text=True, timeout=10).stdout.strip()
        return bool(out)
    except Exception:
        return True  # fail-closed on probe failure


def _day_budget_reset() -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            ["podman", "exec", "agora-postgres", "psql", "-U", "agora", "-d", "agora",
             "-tAc",
             "SELECT coalesce(sum((spent::jsonb->>'tokens')::bigint), 0) FROM "
             "resource_budget_scopes WHERE scope_type='global_social' "
             "AND window_start::date = CURRENT_DATE"],
            capture_output=True, text=True, timeout=15)
        if proc.returncode != 0 or not proc.stdout.strip().isdigit():
            return False, "budget unreadable (fail-closed)"
        spent = int(proc.stdout.strip())
        return spent == 0, f"global_social spent today={spent}"
    except Exception as exc:
        return False, f"budget probe failed: {exc}"


def _gold_gate() -> tuple[bool, str]:
    try:
        from exp_req_04.corpus import real_tasks
        from exp_req_04.phase15 import validate_gold_ids

        tasks = real_tasks()
        issues = validate_gold_ids(tasks)
        debate = [t for t in tasks if t.task_id == "debate-factuality"]
        if not debate:
            return False, "debate-factuality missing from real_tasks()"
        if issues:
            return False, f"gold-ID gate: {issues}"
        return True, f"{len(tasks)} tasks, debate-factuality gold ids real"
    except Exception as exc:
        return False, f"gold gate probe failed: {exc}"


def _corpus_gate() -> tuple[bool, str]:
    try:
        from exp_req_04.corpus import real_tasks
        from exp_req_04.driver import load_passages
        from exp_req_04.phase15 import restricted_set

        passages = {p.passage_id for p in load_passages()}
        if not passages:
            return False, "corpus empty"
        missing = {pid for t in real_tasks() for pid in restricted_set(t)
                   if pid not in passages}
        if missing:
            return False, f"restricted gold ids missing from corpus: {sorted(missing)[:5]}"
        return True, f"{len(passages)} passages, restricted sets in-corpus"
    except Exception as exc:
        return False, f"corpus probe failed: {exc}"


def preflight() -> list[Check]:
    models = _http_json("http://127.0.0.1:8090/v1/models") or {}
    loaded = [m.get("id") for m in models.get("data", [])
              if (m.get("status") or {}).get("value") == "loaded"]
    checks = [
        Check(":8090 healthy", bool(models), "router /v1/models"),
        Check("mu_d loaded", "mu_d" in loaded, f"loaded={loaded}"),
        Check("no exp_req_13 fire running", not _process_running("exp_req_13.variants"),
              "slot exclusive"),
        Check("no launch_debate burn running", not _process_running("launch_debate"),
              "no live debate"),
        Check("no exp_req_04 live driver running", not _process_running("exp_req_04.driver"),
              "no duplicate driver"),
    ]
    ok, detail = _gold_gate()
    checks.append(Check("gold-ID gate (real ids)", ok, detail))
    ok, detail = _corpus_gate()
    checks.append(Check("corpus + restricted sets", ok, detail))
    driver = ROOT / "ops/research/exp_req_04/driver.py"
    checks.append(Check("--phase15 verdict wired",
                        driver.exists() and "--phase15" in driver.read_text()
                        and "phase15_verdict" in driver.read_text(),
                        "S-axis endpoint"))
    try:
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
        checks.append(Check("git tree clean", dirty == "", "no dirty files"))
    except Exception:
        checks.append(Check("git tree clean", False, "git probe failed"))
    checks.append(Check("no AGORA_LIVE flags leaked",
                        not (os.environ.get("AGORA_LIVE") or os.environ.get("AGORA_LIVE_DISPATCH")
                             or os.environ.get("AGORA_LIVE_AUTH")), "live flags unset"))
    ok, detail = _day_budget_reset()
    checks.append(Check("global_social day budget reset", ok, detail))
    return checks


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    checks = preflight()
    if args.json:
        print(json.dumps([{"name": c.name, "ok": c.ok, "detail": c.detail} for c in checks], indent=2))
    else:
        for c in checks:
            print(f"{'GREEN' if c.ok else 'RED   '}  {c.name} — {c.detail}")
    return 0 if all(c.ok for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
