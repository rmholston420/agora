#!/usr/bin/env python3
"""ADR-0078 / spec v2 §8: behavioral verification of the sampling lattice on a
live llama.cpp lane.

The decisive A0 finding: llama.cpp ACCEPTS the non-standard sampling fields
(top_k, min_p, repeat_penalty, presence_penalty, frequency_penalty, seed,
chat_template_kwargs) with HTTP 200 even when they may not take effect.
"Acceptance != effect" (spec §8: "accepting a key does not establish that it
affects the model"). This harness is the behavioral A/B that establishes it —
each control is verified by an A/B where the ONLY difference is the control
under test, on the same endpoint, same model, same prompt, same seed.

A control is VERIFIED iff the A/B produces a statistically clear behavioral
difference; NOT VERIFIED otherwise (fail-closed — ambiguity is never
classified as verified). The evidence payload written here is exactly what
the ADR-0079 verification-record endpoint will persist, so the operator can
populate the ADR-0078 gate's verified-set from a real measurement instead of
a silent pass.

Usage (ONLY when the target lane is FREE — never during a benchmark round):
    python3 ops/capability/verify_sampling_controls.py \
        --base-url http://127.0.0.1:8090/v1 --model qwen3.8-27b-code
    python3 ops/capability/verify_sampling_controls.py --dry-run   # no HTTP

Output: ops/capability/out/sampling-controls-<UTC stamp>.json (+ stdout summary)

GPU-burn note: ~24 short calls (max_tokens 128-512), a few minutes total —
NOT a >=1h burn, but the lane must be free (no round in flight) for the
A/B to be interpretable (single slot, --parallel 1).
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as _dt
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------------------
# The A/B battery. Each case: the SAME prompt + seed + base settings on both
# draws; only `diff` varies. The effect metric is behavioral (output text or
# reasoning presence), never "the server returned 200".
# ---------------------------------------------------------------------------

# A prompt with genuine choice entropy (colors) for sampler A/Bs: top_k/min_p
# change WHICH candidate is drawn at high-entropy positions; seed fixes the
# RNG so any difference is attributable to the control, not to the draw.
CHOICE_PROMPT = (
    "Pick 8 different colors that evoke a northern winter forest in late "
    "November. Reply with ONLY the 8 color names, comma-separated, no "
    "numbering, no extra words."
)

# A prompt that pressures token repetition, for the penalty A/Bs: a
# high penalty measurably cuts the self-repetition rate. BOUNDED (the model
# loops in reasoning on open-ended prompts — see the case note below), and
# these cases run with enable_thinking=false so the measured text is real
# prose, not reasoning_content.
REPETITION_PROMPT = (
    "Write a 100-word paragraph about the four seasons in one year. "
    "You may reuse any word you like."
)

# A prompt that should trigger thinking on a Qwen3 thinking model: a
# multi-step reasoning request (the enable_thinking A/B checks whether
# reasoning_content is present/absent).
THINK_PROMPT = (
    "A lighthouse keeper logs foghorn blasts: 3 at 06:00, then twice that "
    "many an hour later, then one fewer than the previous hour, then the "
    "same again. How many blasts total over those four hours? Show the "
    "arithmetic step by step."
)

# NOTE (2026-12-07): :8090 (qwen3.8-27b-code) is a THINKING model — the
# budget is consumed by reasoning_content BEFORE content. At 128/256
# tokens both A/B arms returned empty content and the judge read that as
# "no observable effect" (the P9-1 output-limit artifact class). Budgets
# are sized so content survives the reasoning prefix; max_tokens counts
# the whole generation (reasoning + content) in llama.cpp.
BASE = {
    "temperature": 1.0,
    "top_p": 1.0,  # lift the soft cap so the sampler A/Bs are unconfounded
    "max_tokens": 1024,
    "stream": False,
}


@dataclasses.dataclass
class ABCase:
    name: str  # the lattice control under test
    prompt: str
    draw_a: dict  # full request settings for draw A
    draw_b: dict  # full request settings for draw B
    metric: str  # "diverges" | "repeat_rate" | "reasoning_toggle"
    expected: str  # human-readable expected behavioral difference


BATTERY: list[ABCase] = [
    ABCase(
        name="seed",
        prompt=CHOICE_PROMPT,
        draw_a={**BASE, "seed": 42},
        draw_b={**BASE, "seed": 43},
        metric="diverges",
        expected="same seed -> byte-identical output; different seed -> different output",
    ),
    ABCase(
        name="top_k",
        prompt=CHOICE_PROMPT,
        draw_a={**BASE, "seed": 42, "top_k": 1},  # greedy: only argmax
        draw_b={**BASE, "seed": 42, "top_k": 100},
        metric="diverges",
        expected="top_k=1 (greedy) vs top_k=100 with the same seed -> different draws",
    ),
    ABCase(
        name="min_p",
        prompt=CHOICE_PROMPT,
        draw_a={**BASE, "seed": 42, "min_p": 0.0},
        draw_b={**BASE, "seed": 42, "min_p": 0.8},  # harsh: only near-argmax
        metric="diverges",
        expected="min_p=0.0 vs 0.8 with the same seed -> different draws",
    ),
    ABCase(
        name="repeat_penalty",
        prompt=REPETITION_PROMPT,
        draw_a={**BASE, "seed": 7, "max_tokens": 512, "repeat_penalty": 1.0,
                "chat_template_kwargs": {"enable_thinking": False}},
        draw_b={**BASE, "seed": 7, "max_tokens": 512, "repeat_penalty": 2.0,
                "chat_template_kwargs": {"enable_thinking": False}},
        metric="repeat_rate",
        expected="repeat_penalty 2.0 (extreme) measurably lowers the self-repeat rate",
    ),
    ABCase(
        name="frequency_penalty",
        prompt=REPETITION_PROMPT,
        draw_a={**BASE, "seed": 7, "max_tokens": 512, "frequency_penalty": 0.0,
                "chat_template_kwargs": {"enable_thinking": False}},
        draw_b={**BASE, "seed": 7, "max_tokens": 512, "frequency_penalty": 3.0,
                "chat_template_kwargs": {"enable_thinking": False}},
        metric="repeat_rate",
        expected="frequency_penalty 3.0 (extreme) measurably lowers the self-repeat rate",
    ),
    ABCase(
        name="presence_penalty",
        prompt=REPETITION_PROMPT,
        draw_a={**BASE, "seed": 7, "max_tokens": 512, "presence_penalty": 0.0,
                "chat_template_kwargs": {"enable_thinking": False}},
        draw_b={**BASE, "seed": 7, "max_tokens": 512, "presence_penalty": 3.0,
                "chat_template_kwargs": {"enable_thinking": False}},
        metric="diverges",
        expected="presence_penalty 3.0 (extreme) with the same seed -> different draws",
    ),
    ABCase(
        name="chat_template_kwargs.enable_thinking",
        prompt=THINK_PROMPT,
        draw_a={**BASE, "seed": 42, "max_tokens": 512,
                "chat_template_kwargs": {"enable_thinking": False}},
        draw_b={**BASE, "seed": 42, "max_tokens": 512,
                "chat_template_kwargs": {"enable_thinking": True}},
        metric="reasoning_toggle",
        expected="enable_thinking=true -> non-empty reasoning_content; =false -> empty",
    ),
]

# Harness-validity control (not a lattice field): two IDENTICAL calls must be
# byte-identical. If they are not, the endpoint is non-deterministic for
# unrelated reasons and EVERY A/B verdict in this run is void.
SANITY = ABCase(
    name="__harness_sanity__",
    prompt=CHOICE_PROMPT,
    draw_a={**BASE, "seed": 99},
    draw_b={**BASE, "seed": 99},
    metric="diverges",
    expected="byte-identical (this is a sanity control, not a lattice field)",
)


def _post(base_url: str, model: str, settings: dict, prompt: str) -> dict:
    """One chat completion; returns {"content", "reasoning", "error", "http"}."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        **settings,
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"content": None, "reasoning": None, "http": e.code,
                "error": e.read()[:400].decode(errors="replace")}
    except Exception as e:  # noqa: BLE001 — a probe: ANY transport failure is evidence to record
        return {"content": None, "reasoning": None, "http": None,
                "error": f"{type(e).__name__}: {e}"}
    msg = data.get("choices", [{}])[0].get("message", {})
    return {
        "content": msg.get("content"),
        "reasoning": msg.get("reasoning_content"),
        "http": 200,
        "error": None,
    }


def _repeat_rate(text: str | None) -> float | None:
    """Fraction of non-first word-tokens that were seen earlier in the same
    text (case-folded, punctuation stripped). None = no text.

    CALIBRATION CAVEAT (2026-12-07, post-run metric review): this is a
    WORD-LEVEL type-token proxy, not a clean self-repetition measure. A
    healthy single-topic 100-word paragraph (the battery's bounded prompt)
    naturally re-uses its topic word and scores ~0.39 — ABOVE a non-patho-
    logical draw. So the metric conflates "topic vocabulary" with "patho-
    logical echo". It is sound for the gate's purpose (does the control
    move the number, directionally — no false-positive risk), but read the
    accompanying `bigram_rate` (n-gram, far more discriminating) as the
    primary pathology signal: healthy prose ~0.06, pathological echo ~0.49.
    """
    if not text:
        return None
    toks = [re.sub(r"[^\w']", "", w.lower()) for w in text.split()]
    toks = [t for t in toks if t]
    if len(toks) < 4:
        return None
    seen: set[str] = set()
    repeats = 0
    for t in toks[1:]:
        if t in seen:
            repeats += 1
        seen.add(t)
    return repeats / (len(toks) - 1)


def _bigram_rate(text: str | None) -> float | None:
    """Fraction of non-first consecutive word-pairs repeated in the text.
    Far more discriminating than the word-level rate (healthy single-topic
    prose ~0.06 vs pathological echo ~0.49), because it requires the same
    ADJACENT pair to recur, which normal prose does not. Recorded as the
    primary pathology signal alongside `repeat_rate` (word-level, legacy)."""
    if not text:
        return None
    toks = [re.sub(r"[^\w]", "", w.lower()) for w in text.split()]
    toks = [t for t in toks if t]
    if len(toks) < 4:
        return None
    bgs = [(toks[i], toks[i + 1]) for i in range(len(toks) - 1)]
    seen: set[tuple[str, str]] = set()
    repeats = 0
    for b in bgs[1:]:
        if b in seen:
            repeats += 1
        seen.add(b)
    return repeats / (len(bgs) - 1)


def _judge(case: ABCase, a: dict, b: dict) -> dict:
    """Fail-closed classification. VERIFIED only on a clear behavioral
    difference; any error / ambiguity -> not verified (with the reason)."""
    if a["error"] or b["error"]:
        return {"verdict": "not_verified",
                "reason": f"transport error: A={a['error'] or a['http']} B={b['error'] or b['http']}"}
    if case.metric == "diverges":
        same = a["content"] == b["content"]
        if case.name == "__harness_sanity__":
            return {"verdict": "verified" if same else "not_verified",
                    "reason": "sanity: identical calls " + ("byte-identical" if same else "DIVERGED (run void)"),
                    "evidence": {"a": a["content"], "b": b["content"]}}
        return {"verdict": "verified" if not same else "not_verified",
                "reason": ("A/B differ -> control affects the draw"
                           if not same else
                           "A/B byte-identical despite differing control -> no observable effect"),
                "evidence": {"a": a["content"], "b": b["content"]}}
    if case.metric == "repeat_rate":
        ra, rb = _repeat_rate(a["content"]), _repeat_rate(b["content"])
        ba, bb = _bigram_rate(a["content"]), _bigram_rate(b["content"])
        if ra is None or rb is None:
            return {"verdict": "not_verified", "reason": "no parseable text", "evidence": {}}
        # the penalized draw (B) must be clearly lower (>= 0.02 absolute gap
        # OR B == 0 while A > 0) — below that, ambiguous, not verified.
        gap = ra - rb
        if gap >= 0.02 or (rb == 0.0 and ra > 0.0):
            return {"verdict": "verified", "reason": f"repeat rate fell {ra:.3f} -> {rb:.3f} (gap {gap:.3f})",
                    "evidence": {"repeat_rate_a": round(ra, 4), "repeat_rate_b": round(rb, 4),
                                 "bigram_rate_a": round(ba, 4) if ba is not None else None,
                                 "bigram_rate_b": round(bb, 4) if bb is not None else None}}
        return {"verdict": "not_verified",
                "reason": f"repeat rates {ra:.3f} vs {rb:.3f} — gap {gap:.3f} below the 0.02 threshold (ambiguous)",
                "evidence": {"repeat_rate_a": round(ra, 4), "repeat_rate_b": round(rb, 4),
                             "bigram_rate_a": round(ba, 4) if ba is not None else None,
                             "bigram_rate_b": round(bb, 4) if bb is not None else None}}
    if case.metric == "reasoning_toggle":
        ra = bool(a["reasoning"] and a["reasoning"].strip())  # enable_thinking=False
        rb = bool(b["reasoning"] and b["reasoning"].strip())  # enable_thinking=True
        if not ra and rb:
            return {"verdict": "verified",
                    "reason": "reasoning present only with enable_thinking=true",
                    "evidence": {"reasoning_len_false": len(a["reasoning"] or ""),
                                 "reasoning_len_true": len(b["reasoning"] or "")}}
        return {"verdict": "not_verified",
                "reason": f"reasoning presence not toggled (false={ra} true={rb}) — ambiguous",
                "evidence": {"reasoning_len_false": len(a["reasoning"] or ""),
                             "reasoning_len_true": len(b["reasoning"] or "")}}
    raise ValueError(f"unknown metric {case.metric!r}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://127.0.0.1:8090/v1")
    ap.add_argument("--model", default="qwen3.8-27b-code")
    ap.add_argument("--out-dir", default=None,
                    help="default: <repo>/ops/capability/out")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan; make NO HTTP calls")
    args = ap.parse_args()

    out_dir = Path(args.out_dir) if args.out_dir else (
        Path(__file__).resolve().parent / "out")

    if args.dry_run:
        print(f"DRY RUN — no HTTP calls. Plan for {args.base_url} ({args.model}):")
        for i, c in enumerate([SANITY] + BATTERY, 1):
            da, db = c.draw_a, c.draw_b
            diff = {k: (da.get(k), db.get(k)) for k in set(da) | set(db) if da.get(k) != db.get(k)}
            print(f"  {i}. {c.name:38s} metric={c.metric:18s} diff={diff}")
            print(f"      expected: {c.expected}")
        print(f"  total calls: {2 * (1 + len(BATTERY))}")
        print("  (requires the target lane FREE — never during a benchmark round)")
        return 0

    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    results = []
    run_valid = True
    for c in [SANITY] + BATTERY:
        print(f"[probe] {c.name}: A={ {k: v for k, v in c.draw_a.items() if k != 'stream'} } "
              f"B={ {k: v for k, v in c.draw_b.items() if k != 'stream'} }")
        a = _post(args.base_url, args.model, c.draw_a, c.prompt)
        b = _post(args.base_url, args.model, c.draw_b, c.prompt)
        j = _judge(c, a, b)
        if c.name == "__harness_sanity__" and j["verdict"] != "verified":
            run_valid = False
            print(f"[probe] SANITY FAILED — run VOID (endpoint non-deterministic?): {j['reason']}")
        print(f"[probe] {c.name}: {j['verdict'].upper()} — {j['reason']}")
        results.append({"control": c.name, **j,
                        "expected": c.expected,
                        "draw_a": {k: v for k, v in c.draw_a.items()},
                        "draw_b": {k: v for k, v in c.draw_b.items()}})

    out = {
        "harness": "sampling-control-behavioral-verification",
        "adr": "ADR-0078 (gate) / ADR-0079 (evidence record)",
        "spec_section": "v2 §8 (accepting a key does not establish effect)",
        "base_url": args.base_url,
        "model": args.model,
        "run_utc": stamp,
        "run_valid": run_valid,
        "results": results,
    }
    dest = out_dir / f"sampling-controls-{stamp}.json"
    dest.write_text(json.dumps(out, indent=2) + "\n")
    print(f"\n=== summary (run_valid={run_valid}) -> {dest} ===")
    for r in results:
        if r["control"] == "__harness_sanity__":
            continue
        print(f"  {r['control']:40s} {r['verdict'].upper():14s} {r['reason']}")
    if not run_valid:
        print("  SANITY control failed — NO control in this run is verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
