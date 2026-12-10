#!/usr/bin/env python3
"""bolt_calibration.py — auto-detect the recurring A-3-class Bolt dissent and
append the standard adopted-note to a debate adjudication (proposal 3).

Background: since A-3, the ADR-0083 close pipeline has repeatedly hit the
same Bolt-E4B (:8092) dissent shape: Bolt flags `agrees_with_primary_verdict
= FALSE` because the adjudication's "PASS (full, GATE)" label *implies
resolution*, while the ADR status is "EXPERIMENT REQUIRED" / the design
choice is a "provisional" / "conservative provisional". Every time this is the
*same label-ambiguity class*, not new counter-evidence, and the adopted
response is the same note (the adjudication header already separates the gate
verdict from the ADR status).

This script detects that dissent shape in a Bolt JSON and, if it is the
*sole* dissent (or all dissents are in that class), appends the standard
adopted-note block to the adjudication — replacing the placeholder
"(append when `:8092` returns)" if present, or appending a "## Bolt second
opinion" section if the section does not yet exist.

It is *conservative by design*: it only fires when (a) the JSON parses, and
(b) every dissent point matches the label-semantics pattern, or (c) there is
no dissent at all and the verdict is a simple agree/disagree. When it detects
a dissent OUTSIDE the known class, it prints the dissent for manual
adjudication and appends NOTHING (no auto-note).

Usage:
    python3 ops/research/bolt_calibration.py \
        --bolt docs/research/second-opinion/08.md-bolt.json \
        --adjudication ops/research/adjudications/debate-08/08-adjudication.md \
        [--motion 08] [--dry-run]

Exit codes: 0 = note appended (or already present), 3 = no auto-note
(out-of-class dissent, manual handling needed), 2 = usage/parse error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# The A-3 label-semantics dissent: "PASS (full, GATE)" implies resolution,
# but the artifact is "EXPERIMENT REQUIRED" / "not a motion settlement" /
# "provisional" / "gate verdict, not a substantive outcome".
A3_PATTERN = re.compile(
    r"""
    PASS\s*\(full.*?(?:GATE|gate)            # the gate verdict label
    .*?
    (
        EXPERIMENT\s+REQUIRED                # ADR status is open
        | not\s+a\s+motion\s+settlement
        | provisional
        | conservative\s+provisional
        | gate\s+verdict
        | procedural\s+gate
        | not\s+(?:substantively|fully)\s+settled
        | motion\s+was\s+not\s+(?:fully\s+)?settled
        | not\s+(?:yet)\s+resolved
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _all_dissents_match_a3(dissent_points: list[dict]) -> tuple[bool, list[str]]:
    """Return (all_match, non_matching_points). Empty list → (True, [])."""
    non_matching: list[str] = []
    for d in dissent_points:
        text = f"{d.get('point','')} {d.get('why','')}"
        if not A3_PATTERN.search(text):
            non_matching.append(d.get("point", "")[:200])
    return (len(non_matching) == 0), non_matching


def classify(bolt: dict) -> tuple[str, str, list[dict], list[str]]:
    """Classify the Bolt JSON. Returns (verdict_str, class, dissent_points,
    non_matching_points). class is one of: 'agree', 'a3_label_semantics',
    'mixed_or_other'."""
    agrees = bolt.get("agrees_with_primary_verdict")
    dissent = bolt.get("dissent_points") or []
    if agrees is True and not dissent:
        return "TRUE", "agree", dissent, []
    all_match, non_matching = _all_dissents_match_a3(dissent)
    if all_match and dissent:
        # A false verdict whose *only* dissent is the A-3 class.
        return ("TRUE" if agrees else "FALSE"), "a3_label_semantics", dissent, non_matching
    if not dissent:
        return ("TRUE" if agrees else "FALSE"), "agree", dissent, []
    # Dissent exists but at least one point is OUTSIDE the A-3 class → do not
    # auto-note. Return the non-matching points so the operator can see them.
    return ("TRUE" if agrees else "FALSE"), "mixed_or_other", dissent, non_matching


def build_note(verdict: str, motion: str, claims: list[dict]) -> str:
    supported = sum(1 for c in claims if c.get("grade") == "supported")
    total = len(claims)
    if verdict == "TRUE":
        line1 = "- **agrees_with_primary_verdict: TRUE**"
        body = (
            f"- Claims graded: **{supported}/{total} supported.**\n"
            f"- (No A-3-class dissent; straightforward agreement.)"
        )
    else:
        line1 = "- **agrees_with_primary_verdict: FALSE** (label-semantics, A-3 class)."
        body = (
            f"- Claims graded: **{supported}/{total} supported.**\n"
            f"- Dissent (non-blocking, label-semantics, A-3 class): the "
            f"`PASS (full, GATE)` label reads as a *resolution*, but the "
            f"artifact's ADR status is `EXPERIMENT REQUIRED` / the design "
            f"choice is a `provisional` — the gate verdict is not a motion "
            f"settlement.\n"
            f"- Adopted: the adjudication header already states "
            f"`PASS (full) = the gate verdict, not a motion settlement`. The "
            f"PASS is a *procedural gate status*; the substantive ADR status "
            f"is recorded separately. Same class as A-3/18/19/20/06/07."
        )
    return (
        f"## Bolt second opinion\n\n"
        f"Bolt-E4B (:8092 CPU) — "
        f"`docs/research/second-opinion/{motion}.md-bolt.json`:\n\n"
        f"{line1}\n{body}\n"
    )


def apply(adjudication: Path, note: str) -> tuple[bool, str]:
    """Replace the placeholder, or append the section. Returns (changed,
    action_taken)."""
    if not adjudication.exists():
        return False, f"adjudication not found: {adjudication}"
    text = adjudication.read_text()
    if "## Bolt second opinion" in text and "(append when `:8092` returns)" not in text:
        # Already has a real Bolt section (e.g. hand-written earlier). Don't
        # clobber it — idempotent no-op.
        return False, "Bolt section already present (no change)"
    placeholder = "(append when `:8092` returns)"
    if placeholder in text:
        new = text.replace(placeholder, note.strip())
        adjudication.write_text(new)
        return True, "placeholder replaced"
    # No placeholder, no section → append.
    if not text.endswith("\n"):
        text += "\n"
    adjudication.write_text(text + "\n" + note)
    return True, "section appended"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bolt", required=True)
    ap.add_argument("--adjudication", required=True)
    ap.add_argument("--motion", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    bolt_path = Path(args.bolt)
    adj_path = Path(args.adjudication)
    motion = args.motion or bolt_path.name.split(".")[0]

    try:
        bolt = json.loads(bolt_path.read_text())
    except json.JSONDecodeError as e:
        print(f"ERROR: could not parse Bolt JSON {bolt_path}: {e}", file=sys.stderr)
        return 2

    verdict, klass, _dissent, non_matching = classify(bolt)
    print(f"Bolt verdict: {verdict} | class: {klass}")
    print(f"  claims: {sum(1 for c in bolt.get('claims',[]) if c.get('grade')=='supported')}"
          f"/{len(bolt.get('claims',[]))} supported")
    if non_matching:
        print("  OUT-OF-CLASS dissent point(s) — NOT auto-noting:")
        for p in non_matching:
            print(f"    - {p}")

    if klass == "mixed_or_other":
        print("\nACTION: manual adjudication required (dissent outside the A-3 class).")
        print("        No note appended.")
        return 3

    note = build_note(verdict, motion, bolt.get("claims", []))
    if args.dry_run:
        print("\n[dry-run] note that would be appended:\n")
        print(note)
        return 0

    _changed, action = apply(adj_path, note)
    print(f"\nACTION: {action}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
