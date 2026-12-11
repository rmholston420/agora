#!/usr/bin/env python3
"""a-1 Tier-2-existence evidence-pack extraction harness.

Builds the bounded evidence packs for the frozen 12-task a-1 manifest
(``ops/research/tier2-existence-manifest.json``). Each pack gives an arm the
task's QUESTION + the *evidence* sections of the source adjudication, with the
VERDICT-bearing sections EXCLUDED (they ARE the gold answer the arm must reach
independently) and the raw debate transcript frozen-for-integrity only (NOT
fed to the arm).

Two modes:
  --check   (default)  Verify all 24 sha256s, dry-run the section split +
                       leak-check, REPORT, write NOTHING. Safe to run anytime;
                       this is the "is a-1 green?" pre-verification.
  --build              Write the evidence packs + a pack manifest (sha256-
                       frozen, idempotent). Run at GO under the 12-point
                       pre-flight so the packs freeze at fire-time (decision:
                       extraction deferred to fire-time, not build-time).

Fail-closed: any sha256 mismatch, missing file, or a leak-check match aborts
with a non-zero exit and writes nothing (build mode) / reports (check mode).

Stdlib only. Deterministic (same input -> byte-identical packs).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST = os.path.join(REPO, "ops", "research", "tier2-existence-manifest.json")
PACK_DIR = os.path.join(REPO, "ops", "research", "tier2-existence-evidence")
PACK_MANIFEST = os.path.join(PACK_DIR, "packs-manifest.json")

# Answer-bearing sections to EXCLUDE from the evidence pack. Matched on the
# section header line, case-insensitive. The raw transcript is never included
# (frozen for integrity only).
#
# NOTE (a-1 pre-flight finding, 2026-12-11): for external-arc (D1/D2)
# adjudications the file is mostly PROCESS narration + the ANSWER — the
# "evidence" (argumentation, cited sources) lives in the transcript, not here.
# So the exclusion set is the FULL answer-bearing set (verdict + gates +
# telemetry + decision artifact + bolt + candidates): leaking the answer
# through the gate narrative is the worse failure (corrupts experiment
# validity), and the _EVIDENCE_FLOOR below then loudly flags the tasks that
# drop to intro-only — forcing the operator to decide a-1's evidence_policy
# (transcript-argumentation pack vs source-facts pack) before the GPU fire.
# This is NOT silently resolved by dumping the whole transcript.
_EXCLUDE_HEADER = re.compile(
    r"(?i)\bverdict\b|decision artifact|final (decision|verdict)"
    r"|adjudication result|bolt second opinion|candidate follow-up"
    r"|gate (results|verdicts)|^g1|protocol finding|seat telemetry"
    r"|strongest room findings|disagreement split|^\brecord\b"
)
_H2 = re.compile(r"^##\s+(.*)$")

# Minimum chars of kept (non-answer) evidence a task's pack must retain to be
# a usable single-agent input. Below this, the pack is effectively intro-only
# and the arm would be answering from almost nothing — a sufficiency floor,
# enforced alongside the leak-check so a-1 cannot silently ship near-empty packs.
_EVIDENCE_FLOOR = 1500


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sections(text: str):
    """Split an adjudication into (header, body) chunks on '##' headers.

    The title block before the first '##' is returned under header ''.
    """
    chunks = []
    header = ""
    body: list[str] = []
    for line in text.splitlines():
        m = _H2.match(line)
        if m:
            chunks.append((header, "\n".join(body).strip()))
            header = m.group(1).strip()
            body = []
        else:
            body.append(line)
    chunks.append((header, "\n".join(body).strip()))
    return [(h, b) for h, b in chunks if (h or b)]


def _content_ngrams(s: str, n: int = 4) -> list[str]:
    toks = re.findall(r"[a-z0-9']+", s.lower())
    return [" ".join(toks[i : i + n]) for i in range(len(toks) - n + 1) if len(toks) - n + 1 > i]


def extract_evidence(adjudication_text: str):
    kept, excluded = [], []
    for header, body in _sections(adjudication_text):
        if not body:
            continue
        if header and _EXCLUDE_HEADER.search(header):
            excluded.append(header)
        else:
            kept.append((header, body))
    return kept, excluded


def build_pack_text(task: dict, kept: list) -> str:
    parts = [
        f"# Evidence pack — {task['id']} ({task['arc']}/{task['difficulty']})",
        "",
        f"> Frozen a-1 Tier-2-existence evidence. Source: {task['evidence_source_file']}.",
        "> VERDICT / decision / bolt-opinion / candidate-motion sections EXCLUDED",
        "> (they are the gold answer). Raw transcript frozen for integrity only —",
        "> NOT included here. Bounded pack; no live search at run time.",
        "",
        "## Question",
        task["question"],
        "",
        "## Evidence (source sections, verdict excluded)",
        "",
    ]
    for header, body in kept:
        parts.append(f"### {header}" if header else "### (intro)")
        parts.append("")
        parts.append(body)
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", action="store_true",
                    help="write the packs + pack manifest (else: check only)")
    args = ap.parse_args()

    m = json.load(open(MANIFEST))
    tasks = m["tasks"]
    errors: list[str] = []
    report = []

    for task in tasks:
        tid = task["id"]
        row = {"id": tid, "arc": task["arc"], "diff": task["difficulty"]}

        # 1. sha256 integrity (fail-closed).
        for role in ("evidence_source_file", "transcript_file"):
            p = os.path.join(REPO, task[role])
            want = task[role.replace("_file", "_sha256")].strip()
            if not os.path.exists(p):
                errors.append(f"{tid}: missing {role} {p}")
                row["sha"] = f"MISSING {role}"
                break
            got = _sha256(p)
            if got != want:
                errors.append(f"{tid}: sha256 MISMATCH {role} got={got[:12]} want={want[:12]}")
                row["sha"] = "MISMATCH"
                break
        else:
            row["sha"] = "ok (2/2)"

        if row.get("sha") != "ok (2/2)":
            report.append(row)
            continue

        # 2. section split + leak-check (dry-run always).
        adj = open(os.path.join(REPO, task["evidence_source_file"]), encoding="utf-8").read()
        kept, excluded = extract_evidence(adj)
        pack_text = build_pack_text(task, kept)
        gold = task["gold_decision"]
        # A LEAK = gold-answer phrasing in the pack that is NOT merely the
        # question restating the concept. The question legitimately names the
        # concept ("Is the steppe a NECESSARY node?"); the arm's real task is
        # the DIRECTION + refinement, so question-shared ngrams are NOT leaks.
        # Subtracting the question ngrams isolates genuine answer-leaks (and
        # still catches a verdict section we failed to detect by header, since
        # its answer phrasing would not be in the question).
        gold_grams = set(_content_ngrams(gold, 4))
        question_grams = set(_content_ngrams(task["question"], 4))
        pack_grams = set(_content_ngrams(pack_text, 4))
        matched = sorted((gold_grams & pack_grams) - question_grams)
        row.update(kept=len(kept), excluded=excluded, pack_chars=len(pack_text),
                   leak_ngrams=len(matched), leak_examples=matched[:3])
        if matched:
            errors.append(f"{tid}: LEAK-CHECK matched {len(matched)} gold 4-gram(s) beyond the question: {matched[:3]}")
        # Sufficiency floor: a pack that lost its evidence to the (correct)
        # answer-exclusion is a corrupt single-agent input. Fail loud, not silent.
        if len(pack_text) < _EVIDENCE_FLOOR:
            errors.append(
                f"{tid}: SUFFICIENCY floor — kept evidence {len(pack_text)} chars < {_EVIDENCE_FLOOR}; "
                f"the adjudication carries no separable non-answer evidence for this task "
                f"(external-arc process-narration shape). a-1 evidence_policy needs a decision "
                f"before the GPU fire (transcript-argumentation pack vs source-facts pack).")
        report.append(row)

    print(f"a-1 evidence-pack harness — {'BUILD' if args.build else 'CHECK'} mode "
          f"({len(tasks)} tasks)")
    for r in report:
        leak = f"  LEAK {r['leak_ngrams']}" if r.get("leak_ngrams") else ""
        print(f"  {r['id']:6} {r['arc']:8} {r['diff']:6} sha={r['sha']:12} "
              f"kept={r.get('kept','-')} excluded={r.get('excluded',[])}{leak}")

    if errors:
        print("\nFAIL-CLOSED — " + str(len(errors)) + " problem(s):")
        for e in errors:
            print("  - " + e)
        return 1

    if args.build:
        os.makedirs(PACK_DIR, exist_ok=True)
        pm = {"name": "a-1-tier2-existence-evidence-packs",
              "manifest_sha256": m["manifest_sha256"], "packs": []}
        for task in tasks:
            adj = open(os.path.join(REPO, task["evidence_source_file"]), encoding="utf-8").read()
            kept, excluded = extract_evidence(adj)
            pack_text = build_pack_text(task, kept)
            d = os.path.join(PACK_DIR, task["id"])
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "evidence.md"), "w", encoding="utf-8") as f:
                f.write(pack_text)
            pm["packs"].append({
                "task_id": task["id"],
                "evidence_file": f"ops/research/tier2-existence-evidence/{task['id']}/evidence.md",
                "evidence_sha256": hashlib.sha256(pack_text.encode()).hexdigest(),
                "source_file": task["evidence_source_file"],
                "source_sha256": task["evidence_source_sha256"].strip(),
                "excluded_sections": excluded,
                "gold_decision": task["gold_decision"],   # grader-facing only, NOT in evidence.md
                "gold_source": task["gold_source"],
            })
        with open(PACK_MANIFEST, "w", encoding="utf-8") as f:
            json.dump(pm, f, indent=2, ensure_ascii=False)
        print(f"\nBUILD OK — {len(tasks)} packs + pack manifest written to {PACK_DIR}")
        for p in pm["packs"]:
            print(f"  {p['task_id']:6} {p['evidence_sha256'][:16]}  excl={p['excluded_sections']}")
    else:
        print("\nCHECK OK — all sha256s verified, extraction + leak-check clean, nothing written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
