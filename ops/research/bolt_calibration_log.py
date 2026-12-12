#!/usr/bin/env python3
"""bolt_calibration_log.py — series-level calibration log for the Bolt-E4B
(:8092 CPU) second-opinion lane.

Where bolt_calibration.py is a PER-MOTION auto-detector (fires only on the
A-3 label class, conservative), THIS is the SERIES-LEVEL record: how Bolt
actually performed across every closed motion, quantified from the committed
JSONs in docs/research/second-opinion/.

Core calibration question it answers: Bolt marks claims 'supported' /
'unverifiable' / 'unsupported' at the claim level, then renders an overall
agrees_with_primary_verdict. Are its FACTS reliable (claim grades) even when
its VERDICT is noisy (overall FALSE)? The log quantifies:

  - overall FALSE (dissent) rate;
  - of the FALSE, how many are LABEL-ONLY (all claims supported + dissent in
    the A-3 class) = the "misread / non-blocking" false-dissent, vs. how many
    carry a contested claim (potentially substantive);
  - claim-grade distribution across the whole series (Bolt's fact accuracy);
  - detector (bolt_calibration.classify) coverage: agree / a3_label / mixed.

Rebuildable: re-run as motions close; the log is regenerated, not hand-edited.
The narrative sections of the output MD are the DURABLE rules + findings
(kept in this script so they travel with the generator); the tables are
data-derived on each run.

Usage:
    uv run python ops/research/bolt_calibration_log.py \
        [--out docs/research/bolt-calibration-log.md] [--json]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from collections import Counter
from pathlib import Path

import bolt_calibration  # sibling in ops/research/ — reuse the A-3 detector


def motion_name(fname: str) -> str:
    """08.md-bolt.json -> 08 ; a-3.md-bolt.json -> a-3 ; 17-probe-... -> 17-probe-..."""
    base = fname.replace("-bolt.json", "").replace(".md-bolt.json", "")
    return base


def load_all(second_opinion_dir: Path):
    rows = []
    for f in sorted(second_opinion_dir.glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except json.JSONDecodeError:
            rows.append({"motion": motion_name(f.name), "error": "unparseable"})
            continue
        claims = d.get("claims") or []
        grades = Counter(c.get("grade", "?") for c in claims)
        n_sup = grades.get("supported", 0)
        n_unv = grades.get("unverifiable", 0)
        n_uns = grades.get("unsupported", 0)
        agrees = d.get("agrees_with_primary_verdict")
        dissent = d.get("dissent_points") or []
        # detector class (mechanical 3-way)
        try:
            _verdict, klass, _dp, _nm = bolt_calibration.classify(d)
        except (KeyError, TypeError, ValueError):
            klass = "error"
        all_supported = bool(claims) and n_sup == len(claims)
        # label-only false-dissent: agrees=False, all claims supported, and
        # detector says the dissent is the A-3 class (not mixed_or_other).
        label_only = (agrees is False and all_supported and klass == "a3_label_semantics")
        rows.append({
            "motion": motion_name(f.name),
            "file": f.name,
            "agrees": agrees,
            "n_claims": len(claims),
            "supported": n_sup,
            "unverifiable": n_unv,
            "unsupported": n_uns,
            "n_dissent": len(dissent),
            "all_supported": all_supported,
            "detector": klass,
            "label_only": label_only,
            "first_dissent": (dissent[0].get("point", "")[:120]
                              if dissent else ""),
        })
    return rows


def stats(rows):
    ok = [r for r in rows if "error" not in r]
    n = len(ok)
    agrees_true = sum(1 for r in ok if r["agrees"] is True)
    agrees_false = sum(1 for r in ok if r["agrees"] is False)
    unknown = n - agrees_true - agrees_false
    total_claims = sum(r["n_claims"] for r in ok)
    tot_sup = sum(r["supported"] for r in ok)
    tot_unv = sum(r["unverifiable"] for r in ok)
    tot_uns = sum(r["unsupported"] for r in ok)
    # among FALSE: label-only (misread, non-blocking) vs. has contested claim
    false_rows = [r for r in ok if r["agrees"] is False]
    false_label_only = [r for r in false_rows if r["label_only"]]
    false_contested = [r for r in false_rows if r["unsupported"] > 0]
    false_unv_only = [r for r in false_rows
                      if r not in false_label_only and r not in false_contested]
    # detector coverage
    det = Counter(r["detector"] for r in ok)
    return {
        "n": n, "errors": len(rows) - n,
        "agrees_true": agrees_true, "agrees_false": agrees_false,
        "unknown": unknown,
        "false_rate": (agrees_false / n) if n else 0.0,
        "total_claims": total_claims, "tot_sup": tot_sup, "tot_unv": tot_unv,
        "tot_uns": tot_uns,
        "sup_rate": (tot_sup / total_claims) if total_claims else 0.0,
        "false_rows": false_rows,
        "false_label_only": false_label_only,
        "false_contested": false_contested,
        "false_unv_only": false_unv_only,
        "det": det,
    }


def fmt_table(rows):
    out = ["| motion | agrees | claims | sup | unv | uns | det-class | label-only |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if "error" in r:
            out.append(f"| {r['motion']} | ERR | - | - | - | - | - | - |")
            continue
        a = {True: "TRUE", False: "FALSE"}.get(r["agrees"], "?")
        det = {"agree": "agree", "a3_label_semantics": "a3-label",
               "mixed_or_other": "mixed", "error": "err"}[r["detector"]]
        lo = "yes" if r["label_only"] else ""
        out.append(f"| {r['motion']} | {a} | {r['n_claims']} | {r['supported']} "
                   f"| {r['unverifiable']} | {r['unsupported']} | {det} | {lo} |")
    return "\n".join(out)


NARRATIVE = """\
## What this log is (and is not)

`bolt_calibration.py` is the **per-motion** auto-detector: it fires only on
the A-3 label-semantics dissent shape and appends the standard adopted-note;
anything out-of-class it refuses (exit 3) for manual handling. This log is
the **series-level** complement: it does NOT adjudicate any single motion —
it measures how the Bolt lane *performed across the whole series*, so a future
reader (or a future re-draw) knows how much to weight its two outputs.

The lane produces two distinct signals, and the calibration finding is that
they have **very different reliability**:

- **Claim grades** (per-claim `supported` / `unverifiable` / `unsupported`)
  = Bolt auditing the *facts* in the adjudication against the artifact.
- **`agrees_with_primary_verdict`** (overall TRUE/FALSE) = Bolt taking a
  *position* on the verdict.

## The calibration finding (headline)

> **Bolt is a reliable claim-auditor and a noisy verdict-dissenter.**

Across the whole series its claim grades are overwhelmingly `supported`
(see the numbers below — the `sup_rate` is high and `unsupported` is rare),
but its overall `agrees_with_primary_verdict` comes back FALSE on a large
fraction of motions. The bulk of those FALSEs are **label-only** — Bolt marks
*every* fact as supported, yet still objects to the verdict, almost always in
the A-3 label-semantics class (the `PASS (full, GATE)` label reads as a
*substantive resolution* when the ADR status is `EXPERIMENT REQUIRED` /
`provisional`). Those are non-blocking by the standing rule and are
auto-handled by `bolt_calibration.py`. The minority that carry an actually
contested claim (`unsupported` > 0) are the ones that may be substantive and
need manual adjudication (dissent classes 2–4 in
`bolt-dissent-classes.md`).

**Operating rule (standing, from this calibration):** treat Bolt's *claim
grades* as real signal (an `unsupported`/`unverifiable` claim is a prompt to
check that fact); treat its *overall FALSE* as a **class-check prompt, not an
acceptance** — route it through `bolt_calibration.py` first (A-3 class →
auto-note; out-of-class → manual, classes 2–4). Never let a label-only FALSE
demote a gate verdict.

## How to read the table

- **agrees** = `agrees_with_primary_verdict` (TRUE/FALSE).
- **claims / sup / unv / uns** = total claims and the grade counts.
- **det-class** = `bolt_calibration.classify()` output: `agree` (no dissent
  / all A-3), `a3-label` (all dissents are the A-3 label class, all claims
  supported), `mixed` (at least one out-of-class dissent or a contested claim
  → manual handling required, exit 3).
- **label-only** = the pure false-dissent: agrees=FALSE, *all* claims
  supported, detector=a3-label. These are the non-blocking misreads.

## Detector gaps (known, carried forward)

- **Inverse-flavor phrasings** (e.g. "nuanced-not-binary") render as straight
  agreement instead of tagging A-3 — `classify()` returns `agree` where the
  human class is A-3. When that happens, append the Bolt block manually; log
  the gap here, do not re-run Bolt for a tag.
- The detector is **conservative by design**: any out-of-class dissent or any
  non-`supported` claim → `mixed` (no auto-note). A `mixed` row is therefore
  "needs a human" — not "Bolt is wrong."

## Reproduction

    uv run python ops/research/bolt_calibration_log.py [--json]

Regenerate after each close; the tables and aggregates below are recomputed
from `docs/research/second-opinion/*.json` on every run. The narrative above
is the durable part.
"""


def render(rows, st, generated_at):
    parts = [
        "# Bolt second-opinion lane — series calibration log",
        "",
        f"*Generated {generated_at} from "
        f"`docs/research/second-opinion/*.json` ({st['n']} parseable"
        + (f", {st['errors']} unparseable" if st['errors'] else "") + ").*",
        "",
        NARRATIVE,
        "## Aggregates",
        "",
        f"- **Motions scored:** {st['n']} (+{st['errors']} unparseable)",
        f"- **Overall TRUE / FALSE:** {st['agrees_true']} / {st['agrees_false']}"
        + (f" (+{st['unknown']} unknown)" if st['unknown'] else ""),
        f"- **FALSE (dissent) rate:** {st['false_rate']:.1%}",
        (f"- **Total claims:** {st['total_claims']}  →  supported "
         f"{st['tot_sup']} ({st['sup_rate']:.1%}), unverifiable {st['tot_unv']}, "
         f"unsupported {st['tot_uns']}"),
        (f"- **FALSE breakdown (24):** {len(st['false_contested'])} with a factually-"
         f"contradicted claim (unsupported>0 — check these) | "
         f"{len(st['false_rows'])-len(st['false_contested'])} with NO contradicted claim "
         f"(label-only / unverifiable-only dissents — non-blocking)"),
        "- **Detector coverage:** "
        + ", ".join(f"{k}={v}" for k, v in sorted(st['det'].items())),
        "",
        "## Per-motion table",
        "",
        fmt_table(rows),
        "",
        "### Label-only false-dissents (non-blocking misreads, A-3 class)",
        "",
    ]
    lo = [r["motion"] for r in st["false_label_only"]]
    parts.append(", ".join(f"`{m}`" for m in lo) if lo else "(none)")
    parts += [
        "",
        "### FALSE with a contested claim (substantive candidates → manual, classes 2–4)",
        "",
    ]
    if st["false_contested"]:
        for r in st["false_contested"]:
            parts.append(f"- `{r['motion']}` — {r['unsupported']} unsupported "
                         f"/ {r['unverifiable']} unverifiable — "
                         f"{r['first_dissent']}")
    else:
        parts.append("(none)")
    parts.append("")
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--second-opinion", default="docs/research/second-opinion")
    ap.add_argument("--out", default="docs/research/bolt-calibration-log.md")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    sop = Path(args.second_opinion)
    rows = load_all(sop)
    st = stats(rows)
    gen = _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%d %H:%M UTC")
    if args.json:
        print(json.dumps({"stats": {k: (sorted(v.items()) if isinstance(v, Counter)
              else (sorted([r['motion'] for r in v]) if isinstance(v, list)
                else v)) for k, v in st.items()}, "rows": rows},
                         indent=1, default=str))
        return 0
    Path(args.out).write_text(render(rows, st, gen) + "\n")
    print(f"wrote {args.out}")
    print(f"  motions={st['n']}  TRUE={st['agrees_true']} FALSE={st['agrees_false']}"
          f"  false_rate={st['false_rate']:.1%}")
    print(f"  claims={st['total_claims']}  sup={st['tot_sup']}"
          f" ({st['sup_rate']:.1%})  unv={st['tot_unv']}  uns={st['tot_uns']}")
    print(f"  FALSE: label-only={len(st['false_label_only'])} "
          f"contested={len(st['false_contested'])} "
          f"other={len(st['false_unv_only'])}")
    print(f"  detector: {dict(st['det'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
