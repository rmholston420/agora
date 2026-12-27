#!/usr/bin/env python3
"""Second-model opinion: the Agora research-debate Evidence Auditor on
nemotron-bolt-e4b (:8092, CPU lane — zero GPU contention, runnable in
parallel with the :8090 forum debate).

Context: the debate topic set (docs/research/agora-research-debate-topics.md)
calls for an "evidence auditor checking quotations, chronology, provenance,
and source independence". The primary forum runs on :8090 (Qwen3.8-27B);
this harness takes the produced adjudication artifact + evidence notes and
gets a SECOND, independent model opinion from the CPU lane (Bolt-E4B, whose
capability report: research family usable=true, json_object mode, 2026-12-04).

Deliberate design choices:
- Research-duties call (Bolt's verified capability), NOT a forum member —
  Bolt's forum-family report is usable=false (config-mismatched run; the
  §21.5 gate would block forum dispatch fail-closed until re-tested).
- json_object mode with an explicit audit schema (Bolt's selected_mode).
- The output is an ADJUNCT, never an overwrite: the primary artifact stands;
  the diff (agreement/dissent) is recorded alongside for the final
  adjudication. Cross-model vs same-model opinion diversity is itself a
  datum for motion A-2.
- Fail-closed: transport error / unparseable JSON / empty audit -> exit 2.
  (Bolt is non-thinking: no reasoning_content budget to burn.)

Usage (lane-safe; :8092 must merely be up — no round dependency):
    uv run --project backend python ops/research/second_opinion_bolt.py \
        --motion IE-1 \
        --artifact docs/research/adjudications/ie1.md \
        [--evidence docs/research/evidence/ie1.md]

Output: docs/research/second-opinion/<motion>-bolt.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import NoReturn

REPO = Path(__file__).resolve().parents[2]
OUT_DIR = REPO / "docs" / "research" / "second-opinion"

# Lane parameterization (EXP REQ 01 mu_d re-baseline design 2026-12-27):
# env overrides, defaults unchanged (Bolt CPU lane).
BASE_URL = os.environ.get("SECOND_OPINION_BASE_URL", "http://127.0.0.1:8092/v1")
MODEL = os.environ.get("SECOND_OPINION_MODEL", "nemotron-bolt-e4b")
MAX_INPUT_CHARS = 120_000  # ~25k tokens at the 21.6%-undercount factor, well under 65k slot
MAX_OUTPUT_TOKENS = 2048

SYSTEM_PROMPT = (
    "You are an evidence auditor for a structured research debate. You are a "
    "DIFFERENT model than the one that produced the debate artifact, and your "
    "role is independent verification, not agreement. Audit the provided "
    "adjudication artifact (and, if given, the evidence notes): grade every "
    "material factual claim as supported / unsupported / unverifiable given "
    "the evidence shown; check that each citation plausibly supports its "
    "claim; challenge the confidence rating; name the strongest surviving "
    "alternative the debate underweighted; list the dissent points where you "
    "disagree with the primary verdict and why. Do not invent sources that "
    "are not in the input; mark anything you cannot check as unverifiable. "
    "Reply with ONLY the JSON object matching the schema."
)

AUDIT_SCHEMA = {
    "description": (
        "The audit JSON object. Schema: "
        '{"motion": <str>, '
        '"claims": [{"claim": <str, the audited claim in <=40 words>, '
        '"grade": "supported"|"unsupported"|"unverifiable", '
        '"note": <str, one line: which evidence supports/contradicts/absent>}], '
        '"confidence_assessment": <str, is the stated confidence justified? one para>, '
        '"strongest_surviving_alternative": <str, the underweighted alternative>, '
        '"dissent_points": [{"point": <str>, "why": <str>}], '
        '"agrees_with_primary_verdict": <bool>, '
        '"overall_assessment": <str, 2-3 sentences>}'
    )
}


def _die(msg: str) -> NoReturn:
    print(f"\n[RED] {msg}")
    sys.exit(2)


def _lane_ok() -> None:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/models", timeout=10) as r:
            data = json.loads(r.read())
        # OpenAI/llama.cpp router shape: data[].id. Legacy lane shape:
        # models[] with name/model fields.
        names = [m.get("id") for m in data.get("data", [])]
        if not names:
            names = [m.get("name") or m.get("model") for m in data.get("models", [])]
        names = [n for n in names if n]
        if MODEL not in names:
            _die(f"lane {BASE_URL} does not serve {MODEL} (serves: {names})")
    except Exception as e:
        _die(f":8092 lane probe failed: {e}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--motion", required=True, help="motion id, e.g. IE-1")
    ap.add_argument("--artifact", required=True,
                    help="path to the adjudication artifact (markdown)")
    ap.add_argument("--evidence", default=None,
                    help="optional path to the evidence notes (markdown)")
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args()

    art = Path(args.artifact)
    if not art.exists():
        _die(f"artifact missing: {art}")
    text = art.read_text()
    if args.evidence:
        ev = Path(args.evidence)
        if ev.exists():
            text += f"\n\n## Evidence notes\n\n{ev.read_text()}"
    if len(text) > MAX_INPUT_CHARS:
        _die(f"input {len(text)} chars > {MAX_INPUT_CHARS} cap (trim the artifact)")

    _lane_ok()

    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": (
                f"Motion: {args.motion}\n\n"
                f"Adjudication artifact to audit:\n\n{text}\n\n"
                "Audit it now, per your role and the response schema."
            )},
        ],
        "temperature": 1.0,
        "top_p": 0.95,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "stream": False,
        "response_format": {"type": "json_object"},
    }
    # the schema travels in the system prompt as text (llama.cpp json_object
    # requires the word "json" to appear in the messages — it does, twice).
    body["messages"][1]["content"] += "\n\nResponse schema:\n" + AUDIT_SCHEMA["description"]

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    data: dict | None = None
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        _die(f"HTTP {e.code}: {e.read()[:400].decode(errors='replace')}")
    except Exception as e:
        _die(f"transport failure: {e}")
    wall_s = round(time.monotonic() - t0, 1)
    assert data is not None  # the except paths exit via _die (NoReturn)

    choice = (data.get("choices") or [{}])[0]
    content = (choice.get("message") or {}).get("content")
    if choice.get("finish_reason") == "length":
        _die("review truncated at max_tokens (finish=length) — raise the cap, do not guess")
    if not content:
        _die("empty content from the review call")
    try:
        audit = json.loads(content)
    except json.JSONDecodeError as e:
        _die(f"review output is not valid JSON: {e}; head={content[:200]!r}")
    for field in ("motion", "claims", "agrees_with_primary_verdict", "overall_assessment"):
        if field not in audit:
            _die(f"audit JSON missing required field {field!r}")
    if not audit.get("claims"):
        _die("audit has no claims — the auditor did its job incompletely")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Sanitize the motion id for the filename: --motion is free text and may
    # contain '/' (Path.name would take everything after the last slash -> a
    # stray filename like 'flip it?)-bolt.json'). Keep a short, safe slug.
    slug = re.sub(r"[^a-z0-9]+", "-", args.motion.lower()).strip("-")[:24]
    dest = out_dir / f"{slug}-bolt.json"
    audit["_source"] = {"model": MODEL, "lane": BASE_URL,
                        "artifact": str(art), "evidence": args.evidence,
                        "usage": data.get("usage"), "finish": choice.get("finish_reason"),
                        "wall_s": wall_s}
    dest.write_text(json.dumps(audit, indent=2) + "\n")

    grades = {}
    for c in audit["claims"]:
        grades[c.get("grade", "?")] = grades.get(c.get("grade", "?"), 0) + 1
    print(f"=== {args.motion} second opinion ({MODEL} @ {BASE_URL}) ===")
    print(f"  agrees_with_primary={audit['agrees_with_primary_verdict']}")
    print(f"  claims graded: {grades}")
    for d in audit.get("dissent_points", [])[:5]:
        print(f"  DISSENT: {d.get('point')} — {d.get('why')}")
    print(f"  overall: {audit['overall_assessment']}")
    print(f"  usage: {data.get('usage')}")
    print(f"  -> {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
