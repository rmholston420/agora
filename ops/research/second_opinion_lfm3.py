"""Second-model opinion: the Agora research-debate Evidence Auditor on
LFM3-1.7B-QAD-Q4 (:8097, CPU lane — zero GPU contention, runnable in
parallel with the :8090 forum debate and the :8092 Bolt auditor).

Companion to second_opinion_bolt.py — same ROLE, a THIRD independent model
family (LFM3, vs Bolt/Nemotron and the :8090 Qwen primary). On contested
motions you can now collect two independent second opinions (Bolt + LFM3)
that are genuinely different model families, not two views of one model.

WHY FREE-TEXT (vs the Bolt harness's strict JSON audit):
LFM3-1.7B is a THINKING model. Two live draws (budget 4096 and 8196) both
consumed 100% of the budget on reasoning_content (15,966 -> 30,747 chars)
and never emitted the audit JSON — a 1.7B model grinds through re-checks on
a multi-field schema without converging within a practical wall-clock
(~35 tok/s -> the full audit needs >900s, past the transport timeout).
That is the vendor-documented "repeats/re-checks loop" failure. So LFM3 is
NOT a reliable structured-JSON auditor. Bolt IS (non-thinking: no reasoning
budget to burn) and stays the JSON-audit lane.

What LFM3-1.7B DOES do reliably (both proven live, 2026-12-14):
- the judge / 2nd-reader role: a small, well-scoped JSON
  ({"supported": [bool, ...]}) in ~9.5s, exact-match on a 3-claim probe; and
- a free-text second opinion: a clear verdict label + short assessment.

This harness therefore asks for a FREE-TEXT opinion with a machine-parseable
verdict line up front (VERDICT: SUPPORTED|PARTIAL|NOT SUPPORTED), followed
by short labeled sections. It records the raw text and the parsed verdict;
it fails closed only on a missing/empty answer or transport failure.

Usage (lane-safe; :8097 must merely be up — no round dependency):
    uv run --project backend python ops/research/second_opinion_lfm3.py \
        --motion IE-1 \
        --artifact docs/research/adjudications/ie1.md \
        [--evidence docs/research/evidence/ie1.md]

Output: docs/research/second-opinion/<motion>-lfm3.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import NoReturn

REPO = Path(__file__).resolve().parents[2]
OUT_DIR = REPO / "docs" / "research" / "second-opinion"

BASE_URL = "http://127.0.0.1:8097/v1"
MODEL = "default"  # llama.cpp serves the model by file path; "default" aliases it
MAX_INPUT_CHARS = (
    120_000  # ~25k tokens at the 21.6%-undercount factor, under the 131k slot
)
MAX_OUTPUT_TOKENS = 8196  # free-text: reasoning scales with input length; 8k covers
# long adjudications (observed 16k chars of reasoning ~= 4k tokens on a big artifact)
VERDICT_RE = re.compile(r"VERDICT:\s*(SUPPORTED|PARTIAL|NOT SUPPORTED)", re.IGNORECASE)


def _die(msg: str) -> NoReturn:
    print(f"\n[RED] {msg}")
    sys.exit(2)


def _lane_ok() -> None:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/models", timeout=10) as r:
            data = json.loads(r.read())
        if not data.get("models"):
            _die(f"lane {BASE_URL} serves no models")
    except Exception as e:  # noqa: BLE001 — a failed lane probe reads as RED
        _die(f":8097 lane probe failed: {e}")


def _parse_verdict(text: str) -> str | None:
    m = VERDICT_RE.search(text)
    return m.group(1).upper() if m else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--motion", required=True, help="motion id, e.g. IE-1")
    ap.add_argument(
        "--artifact", required=True, help="path to the adjudication artifact (markdown)"
    )
    ap.add_argument(
        "--evidence",
        default=None,
        help="optional path to the evidence notes (markdown)",
    )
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

    prompt = (
        f"Motion: {args.motion}\n\n"
        "You are an evidence auditor for a structured research debate. You are a "
        "DIFFERENT model family than the one that produced the debate artifact, and "
        "your role is independent verification, not agreement. Audit the adjudication "
        "artifact (and, if given, the evidence notes): challenge the strongest factual "
        "claims, check that each cited source plausibly supports its claim, name the "
        "strongest surviving alternative the debate underweighted, and list where you "
        "dissent from the primary verdict and why. Do not invent sources that are not "
        "in the input; mark anything you cannot check as unverifiable.\n\n"
        "Respond in FREE TEXT (no JSON). Start with exactly one line of the form "
        "'VERDICT: SUPPORTED' | 'VERDICT: PARTIAL' | 'VERDICT: NOT SUPPORTED' for the "
        "primary verdict overall, then a few short labeled sections: "
        "'Claims:', 'Dissent:', 'Alternative:', 'Overall:' (2-3 sentences).\n\n"
        "Adjudication artifact to audit:\n\n" + text
    )

    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "top_p": 0.95,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "stream": False,
    }
    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    data: dict | None = None
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        _die(f"HTTP {e.code}: {e.read()[:400].decode(errors='replace')}")
    except Exception as e:  # noqa: BLE001 — any non-HTTP failure is a transport RED
        _die(f"transport failure: {e}")
    assert data is not None  # the except paths exit via _die (NoReturn)

    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = (msg.get("content") or "").strip()
    reasoning = msg.get("reasoning_content") or ""
    finish = choice.get("finish_reason")
    if not content:
        _die(
            f"empty answer (finish={finish}, reasoning={len(reasoning)} chars); "
            "the model burned the budget reasoning — raise MAX_OUTPUT_TOKENS and re-draw"
        )
    verdict = _parse_verdict(content)
    if verdict is None:
        # The answer is still a valid second opinion, just unparsed: keep it
        # verbatim and flag verdict=None rather than discarding the work.
        pass

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Sanitize the motion id for the filename (free text may contain '/').
    slug = re.sub(r"[^a-z0-9]+", "-", args.motion.lower()).strip("-")[:24]
    dest = out_dir / f"{slug}-lfm3.json"
    record = {
        "motion": args.motion,
        "verdict": verdict,
        "opinion": content,
        "overall_assessment": content,  # convenience: the raw opinion is the record
        "_source": {
            "model": "lfm3-1.7b-qad-q4",
            "lane": BASE_URL,
            "mode": "free-text (thinking model; not a structured-JSON auditor)",
            "artifact": str(art),
            "evidence": args.evidence,
            "finish": finish,
            "usage": data.get("usage"),
        },
    }
    dest.write_text(json.dumps(record, indent=2) + "\n")

    print(f"=== {args.motion} second opinion (LFM3-1.7B @ :8097) ===")
    print(f"  verdict={verdict or '(unparsed)'}  finish={finish}")
    print("  --- opinion ---")
    for line in content.splitlines()[:40]:
        print(f"  {line}")
    print(f"  -> {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
