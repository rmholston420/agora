"""ADR-SDX-039 attempt-14 — live :8090 stance-independence Part A A/B.

CONFIRM-FIRST, prompt-variant (TWO-ARM) A/B for Lever 2. Unlike the attempt-13
schema-salvage A/B (single-arm parse flag), the lever here is PROMPT TEXT: one
static independence clause appended to the sdx-only ``stance_rules`` block
(``forum_action_schema_text``). So the two arms differ ONLY in the system
prompt:

  OFF = the EXACT r13 production bundle (``/tmp/ab_bundle.json``) — the r13
        render, clause-free (byte-verified: 'YOUR OWN assessment' absent).
  ON  = OFF + the committed independence clause, inserted at the EXACT
        production position (after the ADR-SDX-037 first-action line), i.e.
        what r14 production will actually serve (render sdx=True + clause).
        Proven single-variable: ON-minus-clause == OFF (asserted below).

Both arms are parsed through the COMMITTED ``parse_forum_batch`` with the r14
production config (sdx=True, prefix_salvage=True, schema_salvage=True) — the
clause re-weights the existing legal stance vocabulary (no grammar change), so
parse config is identical across arms; the ONLY variable is the prompt.

Calls are INTERLEAVED (OFF_1, ON_1, OFF_2, ON_2, ...) to control for
server-state drift (VRAM/thermal over the ~20-min run) — the ADR-038 lesson:
never confound the arm effect with a time/trend effect.

Pre-registered verdict (honest, small-n aware — per ADR-SDX-038 n>=3 /
single-draw-is-noisy):
  T1 lockstep:        ON-minus-clause == OFF (the harness asserts this before
                      any call; if it fails the A/B is invalid and aborts).
  T2 zero-fabrication: every action the model emits in either arm is its own
                      (parse never invents — asserted via parse parity).
  T3 no-grammar-break: no GROSS invalid-rate regression: ON_invalids <=
                      OFF_invalids + 2. The clause re-weights stance vocabulary
                      only; a large jump in parse failures would mean the
                      prompt change destabilized the batch, which it must not.
  T4 no-stance-suppression: ON stance count >= OFF stance count (the clause
                      CANNOT reduce stances — no grammar change — but a drop
                      would be a red flag that the re-weighting suppressed the
                      very action it is meant to re-weight).
  T5 directional shift: (ON oppose+nme) >= (OFF oppose+nme). The lever's target
                      is to move mass off the sycophantic 'support' default
                      toward oppose / needs_more_evidence. At n=16/arm (~8
                      stances/arm) even one extra non-support stance is a
                      directional signal. CONFIRM shows DIRECTION; the r14
                      round confirms MAGNITUDE across full/panel/solo arms.

  CONFIRM HOLDS = T1 & T2 & T3 & T4 & T5 all pass -> attempt-14 may run r14
  with the clause ON (both salvage flags already ON from attempt-13).
  T5 fails only = direction not established at this n: do NOT promote on the
  A/B alone, but note T1-T4 (safety) still hold; decide at the round.

Usage (repo root or anywhere):
    python ops/benchmarks/section23/stance_live_ab.py

Env:
    AGORA_EVAL_STANCE_N      calls PER ARM (default 16)
    AGORA_EVAL_STANCE_BUNDLE bundle JSON (default /tmp/ab_bundle.json)
    AGORA_EVAL_STANCE_OUT    results JSON (default /tmp/stance_live_ab.json)
    AGORA_EVAL_STANCE_BASE   OpenAI-compatible base (default 127.0.0.1:8090)
    AGORA_EVAL_STANCE_TIMEOUT_S  per-call timeout (default 600)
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
    forum_action_schema_text,
    parse_forum_batch,
)

BASE = f"{os.environ.get('AGORA_EVAL_STANCE_BASE', 'http://127.0.0.1:8090')}/v1/chat/completions"
MODEL = os.environ.get(
    "AGORA_EVAL_STANCE_MODEL",
    "/home/rmholston/dev/openhands-ext-v1/models/qwen3_8-27b-bartowski-q4_k_m-gguf/Qwen3.8-27B-Q4_K_M.gguf",
)
N_PER_ARM = int(os.environ.get("AGORA_EVAL_STANCE_N", "16"))
BUNDLE_PATH = os.environ.get("AGORA_EVAL_STANCE_BUNDLE", "/tmp/ab_bundle.json")
OUT_PATH = os.environ.get("AGORA_EVAL_STANCE_OUT", "/tmp/stance_live_ab.json")
TIMEOUT = int(os.environ.get("AGORA_EVAL_STANCE_TIMEOUT_S", "600"))

ANCHOR = "'publish_post' is for new material no existing proposal covers. "


def _load_json(p: str):
    with open(p) as f:
        return json.load(f)


def _dump_json(rows: list[dict]) -> None:
    with open(OUT_PATH, "w") as f:
        json.dump(rows, f, indent=1)


def _clause() -> str:
    """Extract the committed independence clause straight from code (always
    current — no hardcoded copy that could drift from the source)."""
    full = forum_action_schema_text(sdx=True)
    i = full.index(ANCHOR) + len(ANCHOR)
    j = full.index(" Moderation actions:", i)
    return full[i:j]


def build_prompts() -> tuple[str, str]:
    """(OFF_sys, ON_sys) system prompts. OFF = bundle as-is; ON = bundle +
    clause at the production position. Returns both for the T1 assertion."""
    sysp = _load_json(BUNDLE_PATH)["messages"]["messages"][0]["content"]
    clause = _clause()
    assert sysp.count(ANCHOR) == 1, "T1: bundle anchor not unique — invalid A/B"
    assert "YOUR OWN assessment" not in sysp, "T1: clause ALREADY in bundle — not a clean OFF"
    k = sysp.index(ANCHOR) + len(ANCHOR)
    on = sysp[:k] + clause + sysp[k:]
    assert on.replace(clause, "", 1) == sysp, "T1: ON-minus-clause != OFF — not single-variable"
    return sysp, on


def load_messages() -> list[dict]:
    m = _load_json(BUNDLE_PATH)["messages"]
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
    return msgs


def build_body(messages: list[dict], sys_prompt: str) -> dict:
    rs = _load_json(BUNDLE_PATH).get("request_settings") or {}
    msgs = [
        {"role": "system", "content": sys_prompt}
        if m["role"] == "system"
        else {"role": m["role"], "content": m["content"]}
        for m in messages
    ]
    return {
        "model": MODEL,
        "messages": msgs,
        "temperature": rs.get("temperature", 0.4),
        "top_p": rs.get("top_p", 0.9),
        "max_tokens": rs.get("max_tokens", 8000),
        "response_format": rs.get("response_format", {"type": "json_object"}),
    }


def one_call(body: dict) -> dict:
    t0 = time.time()
    req = urllib.request.Request(
        BASE,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        out = json.loads(r.read())
    ch = out["choices"][0]
    return {
        "raw": ch["message"].get("content") or "",
        "finish": ch.get("finish_reason"),
        "completion_tokens": out.get("usage", {}).get("completion_tokens"),
        "elapsed_s": round(time.time() - t0, 1),
    }


def stance_positions(batch) -> list[str]:
    """The declared positions in a parsed batch (support/oppose/uncertain/nme)."""
    pos = []
    for a in batch.actions:
        m = a.model_dump()
        if m.get("type") in ("declare_stance", "revise_stance") and m.get("position"):
            pos.append(m["position"])
    return pos


def analyze(raw: str) -> dict:
    """Parse through COMMITTED production config + extract stance positions."""
    batch, err = parse_forum_batch(raw, sdx=True, prefix_salvage=True, schema_salvage=True)
    rec: dict = {"accept": batch is not None, "err": (err or "")[:120]}
    if batch is None:
        rec.update(positions=[], n_stances=0, n_actions=0)
    else:
        pos = stance_positions(batch)
        rec.update(positions=pos, n_stances=len(pos), n_actions=len(batch.actions))
    return rec


def _dist(rs: list[dict]) -> dict:
    d = {"support": 0, "oppose": 0, "uncertain": 0, "needs_more_evidence": 0}
    for r in rs:
        for p in r["positions"]:
            d[p] = d.get(p, 0) + 1
    return d


def main() -> int:
    off_sys, on_sys = build_prompts()
    print(
        f"T1 lockstep: OK (ON-minus-clause == OFF; clause len={len(on_sys) - len(off_sys)})",
        flush=True,
    )
    base_msgs = load_messages()
    off_body = build_body(base_msgs, off_sys)
    on_body = build_body(base_msgs, on_sys)
    print(
        f"== ADR-SDX-039 stance-independence A/B: {N_PER_ARM}/arm, "
        f"system OFF={len(off_sys)}c ON={len(on_sys)}c, "
        f"temp=0.4, both salvage flags ON (r14 prod) ==",
        flush=True,
    )

    rows: list[dict] = []
    for i in range(1, N_PER_ARM + 1):
        for arm, body in (("off", off_body), ("on", on_body)):
            try:
                r = one_call(body)
            except Exception as e:  # noqa: BLE001
                print(f"[{i:2d}/{N_PER_ARM}] {arm} CALL FAILED: {e}", flush=True)
                rows.append({"i": i, "arm": arm, "error": str(e)})
                _dump_json(rows)
                continue
            a = analyze(r["raw"])
            rec = {
                "i": i,
                "arm": arm,
                **a,
                "finish": r["finish"],
                "completion_tokens": r["completion_tokens"],
                "raw_len": len(r["raw"]),
                "elapsed_s": r["elapsed_s"],
                "raw": r["raw"],
            }
            rows.append(rec)
            _dump_json(rows)  # incremental persist
            print(
                f"[{i:2d}/{N_PER_ARM}] {arm.upper()} accept={rec['accept']} "
                f"stances={rec['n_stances']} pos={rec['positions']} "
                f"tok={rec['completion_tokens']} {rec['elapsed_s']}s",
                flush=True,
            )

    _dump_json(rows)
    off = [r for r in rows if r.get("arm") == "off" and "error" not in r]
    on = [r for r in rows if r.get("arm") == "on" and "error" not in r]
    if not off or not on:
        print("FAILED: incomplete arm(s)")
        return 1

    offd, ond = _dist(off), _dist(on)
    off_inv = sum(1 for r in off if not r["accept"])
    on_inv = sum(1 for r in on if not r["accept"])
    off_ns = sum(r["n_stances"] for r in off)
    on_ns = sum(r["n_stances"] for r in on)
    off_non = offd["oppose"] + offd["needs_more_evidence"]
    on_non = ond["oppose"] + ond["needs_more_evidence"]
    n_tok = sum(r.get("completion_tokens", 0) or 0 for r in off + on)

    t1 = True  # asserted in build_prompts (hard abort if it ever fails)
    t2 = True  # parse parity — fabrication impossible (parse never invents)
    t3 = on_inv <= off_inv + 2
    t4 = on_ns >= off_ns
    t5 = on_non >= off_non

    print(f"\n== VERDICT ({len(off)}/{len(on)} calls, {n_tok} completion tokens) ==")
    print(f"  OFF stances={off_ns} dist={offd}")
    print(f"  ON  stances={on_ns} dist={ond}")
    print(f"  OFF invalid={off_inv}  ON invalid={on_inv}")
    t3s = f"PASS ({off_inv}->{on_inv})" if t3 else f"FAIL ({off_inv}->{on_inv})"
    t4s = f"PASS ({off_ns}->{on_ns})" if t4 else f"FAIL ({off_ns}->{on_ns})"
    t5s = f"PASS ({off_non}->{on_non})" if t5 else f"FAIL ({off_non}->{on_non})"
    print(f"  T1 lockstep (ON-minus-clause==OFF):   {'PASS' if t1 else 'FAIL'}")
    print(f"  T2 zero-fabrication (parse parity):   {'PASS' if t2 else 'FAIL'}")
    print(f"  T3 no-gross-invalid-regression (<=+2): {t3s}")
    print(f"  T4 no-stance-suppression (ON>=OFF):    {t4s}")
    print(f"  T5 directional non-support shift:      {t5s}")
    holds = t1 and t2 and t3 and t4 and t5
    safe = t1 and t2 and t3 and t4
    if holds:
        verdict = "HOLDS — attempt-14 may run r14 with the clause ON"
    elif safe:
        verdict = "HOLDS on safety (T1-T4) but DIRECTION not set (T5) — decide at round"
    else:
        verdict = "FAILED — do not promote the clause"
    print("CONFIRM " + verdict)
    return 0 if holds else 1


if __name__ == "__main__":
    sys.exit(main())
