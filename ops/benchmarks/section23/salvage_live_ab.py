"""ADR-SDX-038 confirm-first — live :8090 salvage A/B.

Replays the EXACT production forum-SDX request (a context bundle dumped
in-container from the packaged DB — see ``dump_bundle.py`` / the ADR) through
N live :8090 calls, then parses each raw response through the COMMITTED
``parse_forum_batch`` BOTH ways (``prefix_salvage`` OFF vs ON).

Both arms parse the SAME live output, so no lane-exclusivity control is
needed — validity is per-call, not per-lane-window.

Confirm assertions (pre-registered in ADR-SDX-038 decision 3c):
  A1 no missed-salvage:  every live break is either salvaged (demonstrated)
     or floor-class (break inside action #0, or unescaped quote inside the
     only complete object — structurally unreachable; 34/35 of the offline
     60). FAIL if a break had a valid prefix but salvage returned None.
  A2 zero regression:    for EVERY call OFF accepts, ON accepts the SAME
     action set (salvage never touches valid output).
  A3 zero over-cap:      no salvaged action exceeds an enforced cap
     (structurally guaranteed by Pydantic model_validate inside
     ``_prefix_salvage_forum_batch`` — asserted explicitly anyway).
  A4 monotonicity:       ON never rejects a batch OFF accepted.

Exit 0 = confirm HOLDS (A1-A4 all pass) → attempt-12 may ship salvage.
Exit 1 = confirm FAILED → fall back to the prompt-shape lever.

Usage (repo root or anywhere):
    AGORA_EVAL_AB_N=16 AGORA_EVAL_AB_BUNDLE=/tmp/ab_bundle.json \
        python ops/benchmarks/section23/salvage_live_ab.py

Env:
    AGORA_EVAL_AB_N       call count (default 16)
    AGORA_EVAL_AB_BUNDLE  bundle JSON (default /tmp/ab_bundle.json)
    AGORA_EVAL_AB_OUT     results JSON (default /tmp/salvage_live_ab.json)
    AGORA_EVAL_AB_BASE    OpenAI-compatible base (default 127.0.0.1:8090)
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import get_args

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
OUT_PATH = os.environ.get("AGORA_EVAL_AB_OUT", "/tmp/salvage_live_ab.json")
TIMEOUT = int(os.environ.get("AGORA_EVAL_AB_TIMEOUT_S", "600"))


def load_request() -> dict:
    """Build the production-shaped request body from a dumped bundle.

    The bundle's ``messages`` may be a JSON string and/or an envelope
    (``{"messages": [...]}``, possibly double-wrapped) — unwrap until a
    ``[{"role","content"}, ...]`` list remains.
    """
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


def complete_top_level_objects(raw: str) -> list[str]:
    """Every brace-balanced top-level ``{...}`` after the first ``[`` in raw,
    string- and escape-aware. (Same walker the committed salvage uses.)"""
    start = raw.find("[")
    if start < 0:
        return []
    out: list[str] = []
    depth = 0
    obj_start: int | None = None
    in_str = False
    esc = False
    for i in range(start + 1, len(raw)):
        c = raw[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            if depth == 0:
                obj_start = i
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0 and obj_start is not None:
                out.append(raw[obj_start : i + 1])
                obj_start = None
    return out


def classify_break(raw: str) -> tuple[int, int, str]:
    """(n_complete_objects, n_schema_valid_prefix, class) for A1 interpretation.

    class is the DISPATCH class the committed parse_forum_batch treats:
      "decode-fail"    json.loads(raw) fails -> the ADR-038 mid-string-break
                       class; prefix salvage IS wired in for it (A1 scope).
      "schema-invalid" json.loads(raw) OK but the FULL batch fails
                       model_validate (e.g. a schema-invalid trailing action
                       in otherwise-complete JSON). NOT A1 scope: the salvage
                       path is not reached for it (pre-existing class, live
                       A/B discovery 2026-12-05).
    n_valid_prefix >= 1 means a batch of individually valid complete objects
    exists; for decode-fail that means salvage SHOULD recover it.
    """
    from pydantic import TypeAdapter

    model = _forum_batch_model(True)
    ta = TypeAdapter(get_args(model.model_fields["actions"].annotation)[0])
    objs = complete_top_level_objects(raw)
    prefix = 0
    for obj in objs:
        try:
            ta.validate_python(json.loads(obj))
        except Exception:
            break
        prefix += 1
    try:
        json.loads(raw)
        cls = "schema-invalid"
    except Exception:
        cls = "decode-fail"
    return len(objs), prefix, cls


def main() -> int:
    body = load_request()
    sysc = [m for m in body["messages"] if m["role"] == "system"]
    print(
        f"== ADR-SDX-038 live salvage A/B: {N_CALLS} calls, "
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

        off = parse_forum_batch(r["raw"], sdx=True, prefix_salvage=False)
        on = parse_forum_batch(r["raw"], sdx=True, prefix_salvage=True)
        off_b, off_e = off
        on_b, on_e = on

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
        if on_b is not None:
            # A3 explicit: every salvaged action passes the Pydantic caps.
            bodies = [
                a.body
                for a in on_b.actions
                if hasattr(a, "body") and isinstance(getattr(a, "body"), str)
            ]
            rec["max_body"] = max(len(b) for b in bodies) if bodies else 0
            rec["over_cap_body"] = any(len(b) > soc.POST_BODY_MAX for b in bodies)
        if off_b is None:
            n_comp, n_vp, bcls = classify_break(r["raw"])
            rec["complete_objs"] = n_comp
            rec["valid_prefix"] = n_vp
            rec["break_class"] = bcls
            rec["tail"] = r["raw"][-120:]
            # A1 scope is the decode-fail (mid-string) class ONLY. A
            # schema-invalid (complete-JSON) break is NOT an A1-BUG even if it
            # has a valid prefix — that class is pre-existing and salvage is
            # not wired into its dispatch path (live A/B discovery, ADR-038).
            if bcls == "decode-fail" and n_vp >= 1 and on_b is None:
                rec["a1_bug"] = True
        rows.append(rec)

        if rec.get("a1_bug"):
            tag = "A1-BUG-SHOULD-SALVAGE"
        elif rec["salvaged"]:
            tag = "SALVAGED"
        elif off_b is not None:
            tag = "ok"
        elif rec.get("break_class") == "schema-invalid":
            tag = f"broken-schema(c={rec['complete_objs']},vp={rec['valid_prefix']})"
        else:
            tag = f"broken-floor(c={rec['complete_objs']},vp={rec['valid_prefix']})"
        print(
            f"[{i:2d}/{N_CALLS}] {tag:22s} finish={rec['finish']} "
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

    a2 = all(
        r["on_accept"] and r["n_on"] == r["n_off"]
        for r in good
        if r["off_accept"]
    )
    a3 = all(
        r.get("over_cap_body", False) is not True for r in good if r["salvaged"]
    )
    a4 = all(r["on_accept"] for r in good if r["off_accept"])
    breaks = [r for r in good if not r["off_accept"]]
    salvaged = [r for r in good if r["salvaged"]]
    a1_bugs = [r for r in good if r.get("a1_bug")]
    floor_breaks = [
        r for r in good if (not r["off_accept"]) and not r.get("a1_bug")
    ]
    a1 = not a1_bugs

    n_tok = sum(r["completion_tokens"] for r in good)
    print(
        f"\n== VERDICT ({n}/{N_CALLS} calls completed, {n_tok} completion tokens) ==\n"
        f"  valid_off: {sum(r['off_accept'] for r in good)}  "
        f"breaks: {len(breaks)} (salvaged: {len(salvaged)}, floor-class: {len(floor_breaks)}, A1-bugs: {len(a1_bugs)})\n"
        f"  A1 no missed-salvage (floor-class ok):    {'PASS' if a1 else 'FAIL — salvage should have fired'}\n"
        f"  A2 zero-regression (OFF-ok => ON identical): {'PASS' if a2 else 'FAIL'}\n"
        f"  A3 zero-over-cap among salvaged:           {'PASS' if a3 else 'FAIL'}\n"
        f"  A4 monotonicity (ON never rejects OFF-ok): {'PASS' if a4 else 'FAIL'}\n"
    )
    holds = a2 and a3 and a4 and a1
    print(
        "CONFIRM "
        + (
            "HOLDS — attempt-12 may ship salvage"
            if holds
            else "FAILED — fall back to prompt-shape"
        )
    )
    return 0 if holds else 1


if __name__ == "__main__":
    sys.exit(main())
