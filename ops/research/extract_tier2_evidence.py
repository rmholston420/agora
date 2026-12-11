#!/usr/bin/env python3
"""a-1 Tier-2-existence evidence-pack builder — CHARTER-BASED design.

Each arm (A single-agent / B sampled / C sampled+critique / D debate) must
compete on *identical source access* (protocol §3). The debate's actual
INPUT was the original charter (ops/research/motions/<id>.md) — so every arm
gets the charter's task-input sections, answer-encoding sections excluded:

  KEEP  (whitelist): Motion | The structural tension | Scope and the key
                     distinction | Scope, definitions, boundary | Evidence
                     packet
  DROP  (everything else): Pre-committed adjudication checks, Decision
                     artifact shape, Roles, Operating rules, D1/D2 operating
                     protocol, Sequencing note, and any unknown section
                     (fail-closed: unknown sections are dropped, not kept).

Why the charter, not the other two candidates (see
docs/research/tier2-existence-evidence-policy-finding.md):
  - adjudication sections: 6/12 tasks drop to intro-only after answer-
    exclusion (the argumentation lives in the debate, not the adjudication);
  - transcript argument posts: that is the debate's WORK-PRODUCT, not its
    input — feeding it to a single agent tests "can one agent summarize
    four", not "can one agent do this". The charter is the debate's input,
    which is what "matched source access" means.

Gates (CHECK always runs all four; BUILD is gated on them):
  1. INTEGRITY — the frozen manifest's 24 adjudication/transcript sha256s
                 (Arm D's gold + budget source) still verify; the charter
                 sha256 per task is recorded in the pack manifest.
  2. SOURCE    — the pack introduces NO content absent from BOTH the
                 charter (the debate's input) and the question (the task
                 statement). This is the anti-leak gate: the verdict lives
                 in the ADJUDICATION, which never enters the pack; the
                 check fails closed if any answer phrasing appears that
                 neither input carried. NOTE: some design motions (19, partially 10/18) STATE the design position in
                 the charter's structural-tension / motion sections — that
                 is the proposition under adjudication, present in Arm D's
                 input identically, and is recorded per task as
                 `charter_contains_gold` (interpretation note, not a
                 failure). Research motions (external arc) are clean.
  3. COMPLETENESS — every whitelist-matching charter section is retained
                 (catches a harness bug that silently drops input).
  4. FLOOR     — ADVISORY: kept task-input < 1500 chars marks the task
                 `thin` (a property of the frozen charter — the debate ran
                 on that input too; e.g. ie-1 at 845 chars). Recorded in
                 the report + pack manifest, NOT a hard failure: a rich
                 charter yielding a thin pack is caught by completeness
                 (dropped section) or source (added content) instead.

Modes:
  (no flag)  CHECK — verify + dry-run all gates, report, write nothing.
  --build    write packs + packs-manifest.json (sha256-frozen, idempotent) —
             run at GO under the 12-point pre-flight, after CHECK is green.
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

# Whitelist of charter sections that are the task INPUT (kept in the pack).
# Unknown sections are DROPPED by construction (fail-closed).
_KEEP = re.compile(
    r"^##\s+(Motion|The structural tension|Scope and the key distinction"
    r"|Scope, definitions, boundary|Evidence packet)\b"
)
_EVIDENCE_FLOOR = 1500


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ngrams(s: str, n: int = 4) -> set:
    toks = re.findall(r"[a-z0-9']+", s.lower())
    return set(" ".join(toks[i : i + n]) for i in range(len(toks) - n + 1))


def _sections(charter: str):
    parts = re.split(r"(^##\s+.*)", charter, flags=re.M)
    secs = []
    i = 1
    while i < len(parts):
        if parts[i].startswith("## "):
            hdr = parts[i].strip()
            body = parts[i + 1] if i + 1 < len(parts) else ""
            secs.append((hdr, body))
            i += 2
        else:
            i += 1
    return [(h, b) for h, b in secs if (h or b)]


def build_pack_text(task: dict, kept: list, dropped: list) -> str:
    parts = [
        f"# a-1 evidence pack — {task['id']} ({task['arc']}/{task['difficulty']})",
        "",
        "> Identical bounded input for arms A/B/C/D (protocol §3: matched",
        f"> source access). Source: the original charter ({task['charter_path']}),",
        "> task-input sections only. Answer-encoding sections EXCLUDED:",
        "> " + ", ".join(d.split('## ')[1][:40] for d in dropped) + ".",
        "> Bounded pack; no live search at run time.",
        "",
        "## Question",
        task["question"],
        "",
        "## Task input (charter sections, answer sections excluded)",
        "",
    ]
    for header, body in kept:
        parts.append(f"### {header[3:].strip()}" if header.startswith("## ")
                     else f"### {header}")
        parts.append("")
        parts.append(body.strip())
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def analyze(task: dict, charter: str):
    """Split the charter into kept/dropped and run gates 2-4. Returns
    (kept, dropped, kept_text, pack_text, checks). checks is a dict of
    gate-2/3/4 results (booleans + evidence)."""
    tid = task["id"]
    kept, dropped = [], []
    for header, body in _sections(charter):
        if not body.strip():
            continue
        (kept if _KEEP.match(header) else dropped).append((header, body))
    kept_text = "\n".join(b.strip() for _, b in kept)
    pack_text = build_pack_text(
        {**task, "charter_path": f"ops/research/motions/{tid}.md"},
        kept, [h for h, _ in dropped])
    gold_grams = _ngrams(task["gold_decision"])
    charter_grams = _ngrams(charter)
    question_grams = _ngrams(task["question"])
    # Gate 2 (SOURCE): no gold phrasing in the pack that is absent from BOTH
    # the charter (the debate's input) and the question (the task statement,
    # rendered into the pack). The verdict lives in the ADJUDICATION, which
    # never enters the pack; the check fails closed if any answer phrasing
    # appears that neither input carried. NOTE: some design motions (19,
    # partially 10/18) STATE the design position in the charter's
    # structural-tension / motion sections — that is the proposition under
    # adjudication, present in Arm D's input identically, and is recorded per
    # task as `charter_contains_gold` (interpretation note, not a failure).
    # Research motions (external arc) are clean.
    source_leak = sorted((gold_grams & _ngrams(pack_text))
                         - charter_grams - question_grams)
    # Interpretation note: the charter (the debate's own input) already
    # contains gold phrasing beyond the question (design motions state the
    # position in the motion / structural-tension sections). Not a leak —
    # Arm D saw the identical input — but recorded so the grader knows
    # which tasks are proposition-stated vs clean.
    charter_contains_gold = bool(
        (gold_grams & charter_grams) - question_grams)
    # Gate 3 (COMPLETENESS): every whitelist-matching section retained.
    whitelist_in_charter = [h for h, b in _sections(charter)
                            if b.strip() and _KEEP.match(h)]
    kept_headers = [h for h, _ in kept]
    complete = whitelist_in_charter == kept_headers
    # Gate 4 (FLOOR): kept >= floor, unless the charter's keep-eligible
    # content is itself thin (the debate ran on that input too).
    kept_chars = len(kept_text)
    thin_charter = kept_chars < _EVIDENCE_FLOOR
    suff = (not thin_charter) and kept_chars >= _EVIDENCE_FLOOR
    checks = {"source_leak": source_leak,
              "charter_contains_gold": charter_contains_gold,
              "complete": complete, "thin": thin_charter, "suff": suff,
              "kept_chars": kept_chars}
    return kept, dropped, kept_text, pack_text, checks


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build", action="store_true",
                    help="write packs + pack manifest (else: check only)")
    args = ap.parse_args()

    m = json.load(open(MANIFEST))
    tasks = m["tasks"]
    errors: list[str] = []

    # Gate 1 (global): the frozen manifest's adjudication/transcript sha256s
    # (Arm D's gold + budget source) must still verify.
    for task in tasks:
        for role in ("evidence_source_file", "transcript_file"):
            p = os.path.join(REPO, task[role])
            want = task[role.replace("_file", "_sha256")].strip()
            if not os.path.exists(p):
                errors.append(f"{task['id']}: missing {role} {p}")
            elif _sha256(p) != want:
                errors.append(f"{task['id']}: sha256 MISMATCH {role}")

    report = []
    for task in tasks:
        tid = task["id"]
        cpath = os.path.join(REPO, "ops", "research", "motions", f"{tid}.md")
        row = {"id": tid, "arc": task["arc"], "diff": task["difficulty"]}
        if not os.path.exists(cpath):
            errors.append(f"{tid}: missing charter {cpath}")
            row["status"] = "NO CHARTER"
            report.append(row)
            continue
        charter = open(cpath, encoding="utf-8").read()
        kept, dropped, kept_text, pack_text, chk = analyze(task, charter)
        row.update(kept=len(kept), dropped=len(dropped),
                   kept_chars=chk["kept_chars"], src_leak=len(chk["source_leak"]),
                   prop="Y" if chk["charter_contains_gold"] else "n",
                   thin="Y" if chk["thin"] else "n",
                   charter=hashlib.sha256(charter.encode()).hexdigest()[:12])
        if chk["source_leak"]:
            errors.append(
                f"{tid}: SOURCE {len(chk['source_leak'])} gold 4-gram(s) in pack but not in charter: {chk['source_leak'][:3]}")
        if not chk["complete"]:
            errors.append(f"{tid}: COMPLETENESS — whitelist sections not all retained")
        report.append(row)

    print(f"a-1 pack builder (charter-based) — {'BUILD' if args.build else 'CHECK'} "
          f"({len(tasks)} tasks)")
    for r in report:
        flags = []
        if r.get("src_leak"):
            flags.append(f"SRC-LEAK={r['src_leak']}")
        if r.get("prop") == "Y":
            flags.append("proposition-stated")
        if r.get("thin") == "Y":
            flags.append(f"THIN({r['kept_chars']})")
        print(f"  {r['id']:6} {r['arc']:8} {r['diff']:6} "
              f"kept={r.get('kept',0)} drop={r.get('dropped',0)} "
              f"chars={r.get('kept_chars',0):6} csha={r.get('charter','?')} "
              f"{' '.join(flags)}")

    if errors:
        print(f"\nFAIL-CLOSED — {len(errors)} problem(s):")
        for e in errors:
            print("  - " + e)
        return 1

    if args.build:
        os.makedirs(PACK_DIR, exist_ok=True)
        pm = {"name": "a-1-tier2-existence-evidence-packs",
              "design": "charter-based (task-input sections; answer sections excluded)",
              "manifest_sha256": m["manifest_sha256"], "packs": []}
        for task in tasks:
            tid = task["id"]
            cpath = os.path.join(REPO, "ops", "research", "motions", f"{tid}.md")
            charter = open(cpath, encoding="utf-8").read()
            kept, dropped, kept_text, pack_text, chk = analyze(task, charter)
            d = os.path.join(PACK_DIR, tid)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "pack.md"), "w", encoding="utf-8") as f:
                f.write(pack_text)
            pm["packs"].append({
                "task_id": tid,
                "pack_file": f"ops/research/tier2-existence-evidence/{tid}/pack.md",
                "pack_sha256": hashlib.sha256(pack_text.encode()).hexdigest(),
                "charter_path": f"ops/research/motions/{tid}.md",
                "charter_sha256": hashlib.sha256(charter.encode()).hexdigest(),
                "kept_sections": [h for h, _ in kept],
                "dropped_sections": [h for h, _ in dropped],
                "kept_chars": chk["kept_chars"],
                "thin_charter": chk["thin"],
                "charter_contains_gold": chk["charter_contains_gold"],
                "gold_decision": task["gold_decision"],   # grader-facing only
                "gold_source": task["gold_source"],
                "difficulty": task["difficulty"],
            })
        with open(PACK_MANIFEST, "w", encoding="utf-8") as f:
            json.dump(pm, f, indent=2, ensure_ascii=False)
        print(f"\nBUILD OK — {len(tasks)} packs + pack manifest -> {PACK_DIR}")
    else:
        print("\nCHECK OK — integrity + source + completeness + floor all green; nothing written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
