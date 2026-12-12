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

# The A-3 label-semantics dissent (6+ applications: A-3, 18, 19, 20, 06, 07, 08):
# Bolt accepts the content but objects that the "PASS" (gate) label reads as a
# *substantive resolution*, when the artifact's real status is a provisional
# design / EXPERIMENT REQUIRED. The surface phrasing varies, so the test is
# two-part, not a single literal string:
#   (a) a reference to the verdict label — "PASS" / "verdict" / "the gate";
#   (b) a strength/resolution qualifier — "too strong", "overstates",
#       "implies (a) resolution", "definitive", "provisional", "EXPERIMENT
#       REQUIRED", "pending ... measurement", "not (yet/substantively)
#       settled/resolved", "procedural".
# Both must appear in a dissent point's text for that point to be A-3 class.
A3_LABEL = re.compile(r"\bPASS\b|\bverdict\b|\bthe\s+gate\b|\bgate\s+verdict\b", re.IGNORECASE)
A3_STRENGTH = re.compile(
    r"too\s+strong|overstat\w+|imply(ing)?\s+(?:a\s+)?(?:substantive\s+)?(?:resolution|approval|settle)"
    r"|definitive|resolution|resolv\w+|settl\w+|provisional"
    r"|experiment\s+required|pending[^.]{0,25}measurement"
    r"|not[^.]{0,20}(?:substantively|fully|yet)[^.]{0,20}(?:settled|resolved)"
    r"|procedural",
    re.IGNORECASE,
)


def _is_a3(text: str) -> bool:
    """True if a dissent point is the A-3 label-semantics class (both parts)."""
    return bool(A3_LABEL.search(text) and A3_STRENGTH.search(text))


def _all_dissents_match_a3(dissent_points: list[dict]) -> tuple[bool, list[str]]:
    """Return (all_match, non_matching_points). Empty list → (True, [])."""
    non_matching: list[str] = []
    for d in dissent_points:
        text = f"{d.get('point','')} {d.get('why','')}"
        if not _is_a3(text):
            non_matching.append(d.get("point", "")[:200])
    return (len(non_matching) == 0), non_matching


def _all_claims_supported(claims: list[dict]) -> bool:
    """A-3 dissents accept ALL content claims and object only to the label.
    If any claim is graded other than 'supported', the dissent is substantive
    (out-of-class) — do not auto-note."""
    if not claims:
        return True
    return all(c.get("grade") == "supported" for c in claims)


def classify(bolt: dict) -> tuple[str, str, list[dict], list[str]]:
    """Classify the Bolt JSON. Returns (verdict_str, class, dissent_points,
    non_matching_points). class is one of: 'agree', 'a3_label_semantics',
    'mixed_or_other'."""
    agrees = bolt.get("agrees_with_primary_verdict")
    dissent = bolt.get("dissent_points") or []
    claims = bolt.get("claims") or []
    if agrees is True and not dissent:
        return "TRUE", "agree", dissent, []
    all_match, non_matching = _all_dissents_match_a3(dissent)
    if all_match and dissent and _all_claims_supported(claims):
        # A false verdict whose *only* dissent is the A-3 class AND which
        # accepts every content claim → label semantics, non-blocking.
        return ("TRUE" if agrees else "FALSE"), "a3_label_semantics", dissent, non_matching
    if not dissent:
        return ("TRUE" if agrees else "FALSE"), "agree", dissent, []
    # Dissent exists but a point is out-of-class (or a content claim is
    # contested) → do NOT auto-note. Return the non-matching points so the
    # operator can see them.
    return ("TRUE" if agrees else "FALSE"), "mixed_or_other", dissent, non_matching


def build_note(verdict: str, motion: str, claims: list[dict],
               dissent_points: list[dict] | None = None) -> str:
    supported = sum(1 for c in claims if c.get("grade") == "supported")
    total = len(claims)
    dissent_points = dissent_points or []
    if verdict == "TRUE":
        line1 = (f"- **agrees_with_primary_verdict: TRUE** — "
                 f"{supported}/{total} claims supported.")
        if not dissent_points:
            body = (
                f"- Claims graded: **{supported}/{total} supported.**\n"
                f"- (No dissent; straightforward agreement.)"
            )
        else:
            # agrees overall BUT raised a note (e.g. the inverse-flavor A-3:
            # PASS *under*-states, not over-states). Don't call it
            # "straightforward agreement" — report the dissent honestly.
            first = dissent_points[0].get("point", "")[:160]
            body = (
                f"- Claims graded: **{supported}/{total} supported.**\n"
                f"- Bolt agreed overall but raised an A-3 label-semantics note "
                f"(gate status ≠ settlement). First dissent: {first}\n"
                f"- Non-blocking: the gate verdict (PASS full) is already "
                f"separated from the substantive ADR status in the header. "
                f"Same class as A-3/18/19/20/06/07 (inverse-flavor = 11/ie-3)."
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

    note = build_note(verdict, motion, bolt.get("claims", []), bolt.get("dissent_points", []))
    if args.dry_run:
        print("\n[dry-run] note that would be appended:\n")
        print(note)
        return 0

    _changed, action = apply(adj_path, note)
    print(f"\nACTION: {action}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
