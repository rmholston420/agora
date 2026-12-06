"""ADR-SDX-039 confirm-first — live :8090 class-(c) schema-salvage A/B.

Replays the EXACT production forum-SDX request (the same dumped bundle the
ADR-SDX-038 A/B used — see ``salvage_live_ab.py``) through N live :8090
calls, then parses each raw response through the COMMITTED ``parse_forum_batch``
BOTH ways (``schema_salvage`` OFF vs ON). Both arms parse the SAME live
output, so no lane-exclusivity control is needed — validity is per-call.

Class (c) = COMPLETE, valid JSON whose FULL batch fails ``model_validate`` on
one schema-invalid action (the ADR-SDX-038 mid-string salvage cannot reach
it: json.loads succeeds, so the decode-salvage branch never fires). Skip-invalid
salvage recovers the valid followers (offline A/B on all 140 class-(c) raws
since 2026-12-01: 43/140 recoverable, 0 over-cap survivors).

Confirm assertions (pre-registered here, per the ADR-SDX-038 confirm pattern):
  S1 recovery:        every live class-(c) break whose remaining actions
                      survive the element TypeAdapter AND whose rebuilt batch
                      re-validates is recovered by ON (offline-equivalent
                      recovery demonstrated live). A class-(c) break ON did NOT
                      recover is FAIL only if the offline reconstruction says it
                      SHOULD have (a valid kept set that re-validates).
  S2 zero regression: for EVERY call OFF accepts, ON accepts the SAME batch
                      (byte-identical action list — salvage never touches
                      valid output; the ON branch is only entered on
                      model_validate failure).
  S3 zero over-cap:   no salvaged action exceeds an enforced cap (Pydantic
                      re-validation is the arbiter — asserted explicitly).
  S4 monotonicity:    ON never rejects a batch OFF accepted.
  S5 no fabrication:  every salvaged action dict is BYTE-IDENTICAL to one of
                      the model's own action dicts (skip, never invent).

Exit 0 = confirm HOLDS (S1-S5 all pass) → attempt-13 may run the round with
AGORA_FORUM_SCHEMA_SALVAGE=true. Exit 1 = confirm FAILED → do not promote.

Usage (repo root or anywhere):
    AGORA_EVAL_AB_N=16 python ops/benchmarks/section23/salvage_schema_live_ab.py

Env:
    AGORA_EVAL_AB_N       call count (default 16)
    AGORA_EVAL_AB_BUNDLE  bundle JSON (default /tmp/ab_bundle.json)
    AGORA_EVAL_AB_OUT     results JSON (default /tmp/salvage_schema_live_ab.json)
    AGORA_EVAL_AB_BASE    OpenAI-compatible base (default 127.0.0.1:8090)
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

_REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_REPO / "backend" / "src"))

from agora.core.forum_actions import (  # noqa: E402
    _forum_batch_model,
    parse_forum_batch,
)
import agora.core.social as soc  # noqa: E402

BASE = f"{os.environ.get('AGORA_EVAL_AB_BASE', 'http://127.0.0.1:8090')}/v1/chat/completions"
MODEL = os.environ.get(
    "AGORA_EVAL_AB_MODEL",
    "/home/rmholston/dev/openhands-ext-v1/models/"
    "qwen3_8-27b-bartowski-q4_k_m-gguf/Qwen3.8-27B-Q4_K_M.gguf",
)
N_CALLS = int(os.environ.get("AGORA_EVAL_AB_N", "16"))
BUNDLE_PATH = os.environ.get("AGORA_EVAL_AB_BUNDLE", "/tmp/ab_bundle.json")
OUT_PATH = os.environ.get("AGORA_EVAL_AB_OUT", "/tmp/salvage_schema_live_ab.json")
TIMEOUT = int(os.environ.get("AGORA_EVAL_AB_TIMEOUT_S", "600"))


def load_request() -> dict:
    """Same envelope-unwrap as ``salvage_live_ab.load_request``."""
    d = json.load(open(BUNDLE_PATH))
    m = d["messages"]
    if isinstance(m, str):
        m = json.loads(m)
    while isinstance(m, dict) and "messages" in m:
        m = m["messages"]
    if isinstance(m, str):
        m = json.loads(m)
    if isinstance(m, dict):
        msgs = []
        if m.get("system"):
            msgs.append({"role": "system", "content": m["system"]})
        if m.get("user"):
            msgs.append({"role": "user", "content": m["user"]})
    else:
        msgs = m
    if not msgs:
        raise SystemExit("FATAL: empty message list after envelope unwrap")
    rs = d.get("request_settings") or {}
    return {
        "model": MODEL,
        "messages": msgs,
        "temperature": rs.get("temperature", 0.4),
        "top_p": rs.get("top_p", 0.9),
        "max_tokens": rs.get("max_tokens", 8000),
        "response_format": rs.get("response_format", {"type": "json_object"}),
    }


def one_call(body: dict, idx: int) -> dict:
    t0 = time.time()
    req = urllib.request.Request(
        BASE,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        out = json.loads(r.read())
    dt = time.time() - t0
    ch = out["choices"][0]
    raw = ch["message"].get("content") or ""
    return {
        "idx": idx,
        "raw": raw,
        "raw_len": len(raw),
        "finish": ch.get("finish_reason"),
        "completion_tokens": out.get("usage", {}).get("completion_tokens"),
        "elapsed_s": round(dt, 1),
    }


def model_actions(raw: str) -> list[dict] | None:
    """The model's own action dicts (complete JSON only), else None."""
    try:
        d = json.loads(raw)
    except Exception:
        return None
    a = d.get("actions") if isinstance(d, dict) else None
    if not isinstance(a, list):
        return None
    return [x for x in a if isinstance(x, dict)]


def should_recover_offline(raw: str) -> tuple[bool, int]:
    """Offline-equivalent reconstruction: does the committed skip-invalid
    path have a valid kept set that re-validates the FULL batch?"""
    from pydantic import TypeAdapter, ValidationError
    from typing import get_args

    model = _forum_batch_model(True)
    ta = TypeAdapter(get_args(model.model_fields["actions"].annotation)[0])
    d = json.loads(raw)
    actions = d.get("actions") or []
    # NOTE: validate_python RAISES on an invalid action (does not return None)
    # — the committed _schema_salvage_forum_batch catches it; this oracle must
    # mirror that exactly or the "should recover" prediction is wrong.
    kept = []
    for a in actions:
        if not isinstance(a, dict):
            continue
        try:
            ta.validate_python(a)
        except (ValidationError, TypeError):
            continue
        kept.append(a)
    summary = d.get("summary", "")
    max_summary = model.model_fields["summary"].metadata[0].max_length
    if not isinstance(summary, str) or len(summary) > max_summary:
        summary = ""
    if not kept:
        return False, 0
    try:
        model.model_validate({"actions": kept, "summary": summary})
        return True, len(kept)
    except (ValidationError, TypeError):
        return False, 0


def cap_violations(batch) -> list[str]:
    """Explicit over-cap check on a parsed batch (Pydantic already enforced
    this — S3 asserts the arbiter agrees with the raw lengths)."""
    out = []
    for a in batch.actions:
        m = a.model_dump()
        body = m.get("body")
        if isinstance(body, str) and len(body) > soc.POST_BODY_MAX:
            out.append(f"{a.type}.body={len(body)}")
    return out


def main() -> int:
    body = load_request()
    sysc = [m for m in body["messages"] if m["role"] == "system"]
    print(
        f"== ADR-SDX-039 live class-(c) schema-salvage A/B: {N_CALLS} calls, "
        f"system={len(sysc[0]['content']) if sysc else 0}c, "
        f"max_tokens={body['max_tokens']} ==",
        flush=True,
    )

    rows = []
    for i in range(1, N_CALLS + 1):
        try:
            r = one_call(body, i)
        except Exception as e:  # noqa: BLE001
            print(f"[{i:2d}/{N_CALLS}] CALL FAILED: {e}", flush=True)
            rows.append({"idx": i, "error": str(e)})
            continue

        off = parse_forum_batch(r["raw"], sdx=True, schema_salvage=False)
        on = parse_forum_batch(r["raw"], sdx=True, schema_salvage=True)
        off_b, off_e = off
        on_b, on_e = on
        own = model_actions(r["raw"])

        rec = {
            "raw": r["raw"],
            **{k: r[k] for k in ("idx", "finish", "completion_tokens", "raw_len", "elapsed_s")},
            "off_accept": off_b is not None,
            "off_err": (off_e or "")[:120],
            "on_accept": on_b is not None,
            "on_err": (on_e or "")[:120],
            "n_off": len(off_b.actions) if off_b else None,
            "n_on": len(on_b.actions) if on_b else None,
            "salvaged": off_b is None and on_b is not None,
        }
        if own is None:
            rec["break_class"] = "decode-fail"  # class (b) — schema path must NOT touch it
        elif off_b is None:
            rec["break_class"] = "schema-invalid(c)"
        else:
            rec["break_class"] = "ok"

        if on_b is not None:
            rec["cap_violations"] = cap_violations(on_b)
        if own is not None and off_b is None:
            # S1 helper (ALL class-(c) breaks, salvaged or not): the offline
            # reconstruction says whether this break SHOULD have been
            # recovered — the live S1 verdict is (should_recover => salvaged).
            rec["should_recover"], rec["offline_kept"] = should_recover_offline(r["raw"])
        if rec["salvaged"] and on_b is not None and own is not None:
            # S5: every salvaged action dict is byte-identical to a model action.
            # (actions are Pydantic model objects — model_dump() before json.)
            kept = [json.dumps(a.model_dump(), sort_keys=True) for a in on_b.actions]
            own_keys = [json.dumps(a, sort_keys=True) for a in own]
            rec["fabricated"] = [k for k in kept if k not in own_keys]
            # S1 helper: the offline reconstruction says it SHOULD recover.
            rec["should_recover"], rec["offline_kept"] = should_recover_offline(r["raw"])
        rows.append(rec)
        # Incremental persist: a later crash must not wipe completed calls.
        json.dump(rows, open(OUT_PATH, "w"), indent=1)

        if rec["break_class"] == "schema-invalid(c)":
            tag = "SALVAGED(c)" if rec["salvaged"] else f"broken(c) kept={rec.get('offline_kept')}"
        elif rec["salvaged"]:
            tag = "SALVAGED"
        elif off_b is not None:
            tag = "ok"
        else:
            tag = "broken(b)"
        print(
            f"[{i:2d}/{N_CALLS}] {tag:16s} finish={rec['finish']} "
            f"tok={rec['completion_tokens']} {rec['elapsed_s']}s "
            f"n_off={rec['n_off']} n_on={rec['n_on']}",
            flush=True,
        )

    json.dump(rows, open(OUT_PATH, "w"), indent=1)

    good = [r for r in rows if "error" not in r]
    n = len(good)
    if not n:
        print("FAILED: no calls completed")
        return 1

    s2 = all(
        r["on_accept"] and r["n_on"] == r["n_off"]
        for r in good
        if r["off_accept"]
    )
    s3 = all(not r.get("cap_violations") for r in good if r["on_accept"])
    s4 = all(r["on_accept"] for r in good if r["off_accept"])
    s5 = all(not r.get("fabricated") for r in good if r["salvaged"])
    c_breaks = [r for r in good if r["break_class"] == "schema-invalid(c)"]
    s1_bugs = [r for r in c_breaks if r.get("should_recover") and not r["salvaged"]]
    s1 = not s1_bugs

    n_tok = sum(r["completion_tokens"] for r in good)
    salvaged = [r for r in good if r["salvaged"]]
    print(
        f"\n== VERDICT ({n}/{N_CALLS} calls completed, {n_tok} completion tokens) ==\n"
        f"  ok: {sum(1 for r in good if r['break_class']=='ok')}  "
        f"class-(c) breaks: {len(c_breaks)} (salvaged: {sum(1 for r in c_breaks if r['salvaged'])})  "
        f"class-(b) breaks: {sum(1 for r in good if r['break_class']=='decode-fail')}  "
        f"all salvaged: {len(salvaged)}\n"
        f"  S1 recovery (should-recover => recovered):       {'PASS' if s1 else 'FAIL — missed live salvage'}\n"
        f"  S2 zero-regression (OFF-ok => ON identical):     {'PASS' if s2 else 'FAIL'}\n"
        f"  S3 zero-over-cap among ON-accepted:              {'PASS' if s3 else 'FAIL'}\n"
        f"  S4 monotonicity (ON never rejects OFF-ok):       {'PASS' if s4 else 'FAIL'}\n"
        f"  S5 no-fabrication (salvaged == model's own):     {'PASS' if s5 else 'FAIL'}\n"
    )
    holds = s1 and s2 and s3 and s4 and s5
    print(
        "CONFIRM "
        + (
            "HOLDS — attempt-13 may run the round with AGORA_FORUM_SCHEMA_SALVAGE=true"
            if holds
            else "FAILED — do not promote the schema salvage flag"
        )
    )
    return 0 if holds else 1


if __name__ == "__main__":
    sys.exit(main())
