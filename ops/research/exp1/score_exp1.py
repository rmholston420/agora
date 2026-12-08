"""EXP-1 (02 4-arm ablation) scorer.

Computes the mechanical metrics from run artifacts + DB, and prints a
judgment worksheet for the two rubric-scored metrics (MES, DER) that the
adjudicator fills in:

  SC  stance convergence / independence compliance — mechanical:
      fraction of R1 substantive briefs that do NOT reference another
      seat's R1 post (02's compliance measurement).
  CR  cost ratio — mechanical: tokens per arm / tokens for the
      single_agent baseline arm (from model_calls, via docker exec).
  MES minority-evidence survival — JUDGMENT (rubric, see worksheet):
      % of minority-position evidence that survives to the synthesis
      post, per arm.
  DER discipline-effect ratio — JUDGMENT (rubric):
      (protocol violations in debate arms) / (protocol violations in
      single-agent arm), on a per-1000-post basis.

Decision rule (pre-registered in manifest.json — do NOT edit after the
first arm launches):
  adopt independent-briefs if MES >= 20% AND SC >= 15% AND CR < 1.5
  DER < 0.3  -> platform visibility change (option a), not just advisory

Usage:
  uv run python ops/research/exp1/score_exp1.py --manifest manifest.json
  (reads each run's state.json from ops/research/adjudications/, pulls
   tokens from the DB, writes score.json next to the manifest)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

REPO = "/home/rmholston/dev/agora"


def db(sql: str) -> str:
    return subprocess.run(
        ["docker", "exec", "-i", "agora-app-postgres", "psql", "-U", "agora", "-d", "agora", "-tA", "-c", sql],
        capture_output=True, text=True, cwd=REPO, timeout=60, check=False,
    ).stdout.strip()


def run_tokens(run_id: str) -> int:
    """Authoritative per-run token count from resource_budget_scopes
    (scope_type='session', scope_key=run_id) — what the platform actually
    metered. Avoids the model_calls logical_key join (key format varies by
    era + non-equi join is expensive)."""
    out = db(
        "select coalesce((spent->>'tokens')::numeric,0)::bigint "
        "from resource_budget_scopes "
        f"where scope_type='session' and scope_key::text='{run_id}';"
    )
    return int(out or 0)


def transcript_lines(path: str) -> list[tuple[str, str]]:
    """-> list[(seat, body)] in order."""
    out = []
    seat = None
    buf = []
    with open(path) as fh:
        lines = fh.readlines()
    for line in lines:
        m = re.match(r"^## (\S.*?) — (\w+) \(", line)
        if m:
            if seat and buf:
                out.append((seat, "\n".join(buf)))
            seat, buf = m.group(1), []
        elif seat:
            buf.append(line.rstrip())
    if seat and buf:
        out.append((seat, "\n".join(buf)))
    return out


def r1_independence(posts: list[tuple[str, str]]) -> dict:
    """02's compliance check: among R1 substantive briefs, how many
    reference another seat's R1 position? Synthesizer exempt (reads
    prior briefs by design)."""
    # round 1 = posts before the first 'cross-examination' nudge marker in
    # the transcript; approximate: first 4 non-chair substantive posts.
    r1 = [p for p in posts if not any(k in p[1].lower() for k in ("chair", "round 2", "round 3"))][:4]
    references = 0
    checked = 0
    for seat, body in r1:
        if "synthesizer" in seat.lower():
            continue
        checked += 1
        bl = body.lower()
        if re.search(r"(other seat|defender|challenger|auditor|as noted by|agree(d)? with|in response to|rebut|disagree with).{0,80}(round 1|r1|opening)", bl) or \
           re.search(r"(references|see)s? the (defender|challenger|auditor)'s (round|opening|brief|post)", bl):
            references += 1
    if checked == 0:
        return {"checked": 0, "references": 0, "compliance": None}
    return {
        "checked": checked,
        "references": references,
        "compliance": round((checked - references) / checked, 3),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    a = ap.parse_args()
    with open(a.manifest) as fh:
        mf = json.load(fh)
    if mf.get("frozen") is not True:
        print("REFUSING: manifest frozen != true — pre-registration not complete. "
              "Freeze it (frozen=true, sha256 of this file) BEFORE the first arm launches.")
        return 2

    cells = mf["cells"]
    baseline_arm = mf["baseline_arm"]
    motions = list(dict.fromkeys(c["motion"] for c in cells))  # de-dup, keep order

    scores = []
    for cell in cells:
        sp = cell["state_path"]
        if not os.path.exists(sp):
            raise SystemExit(f"cell state missing (arm not launched yet?): {sp}")
        with open(sp) as fh:
            st = json.load(fh)
        tokens = run_tokens(st["run_id"])
        # transcript: state.json carries the IN-CONTAINER path; on the host
        # the copy lives next to the state file (launcher pulls both out).
        tpath = st["transcript"]
        if not os.path.exists(tpath):
            cand = os.path.join(os.path.dirname(os.path.abspath(sp)),
                                os.path.basename(tpath))
            if os.path.exists(cand):
                tpath = cand
            else:
                raise SystemExit(f"transcript not found: {tpath} (and no host sibling {cand})")
        ind = r1_independence(transcript_lines(tpath))
        scores.append({
            "motion": cell["motion"],
            "arm": cell["arm"],
            "run_id": st["run_id"],
            "tokens": tokens,
            "wall_seconds": st.get("wall_seconds"),
            "r1_independence": ind,
        })

    # CR + compute spread PER MOTION (CR is that motion's arm vs its own
    # single_agent baseline; the ±10% band is within a motion's arms).
    by_motion = {m: {r["arm"]: r for r in scores if r["motion"] == m} for m in motions}
    motion_summ = {}
    for m in motions:
        base = by_motion[m].get(baseline_arm, {}).get("tokens")
        toks = [r["tokens"] for r in scores if r["motion"] == m and r["tokens"]]
        spread = round((max(toks) - min(toks)) / min(toks), 3) if len(toks) >= 2 and min(toks) else None
        for arm, row in by_motion[m].items():
            row["cr"] = round(row["tokens"] / base, 3) if base else None
            sc = None if arm == baseline_arm else row["r1_independence"].get("compliance")
            row["sc"] = sc
            print(f"{m}/{arm}: tokens={row['tokens']} CR={row['cr']} SC={sc}")
        motion_summ[m] = {
            "baseline_tokens": base,
            "compute_spread": spread,
            "within_10pct": (spread is not None and spread <= 0.10),
            "sc_independent_briefs": by_motion[m].get("independent_briefs", {}).get("sc"),
        }
        print(f"  {m}: compute spread={spread if spread is None else format(spread, '.1%')} "
              f"({'WITHIN' if motion_summ[m]['within_10pct'] else 'OUT — log the miss'} band ±10%)")

    out = {
        "manifest": os.path.abspath(a.manifest),
        "frozen": mf["frozen"],
        "scores": scores,
        "per_motion": motion_summ,
        "decision_rule": mf["decision_rule"],
        "worksheet": {
            "MES": "fill per motion+arm: % minority-position evidence surviving to synthesis (rubric: a claim survives iff present, un-refuted, in the synthesizer's final layered map or final positions)",
            "DER": "fill per motion+arm: protocol violations per 1000 posts (rubric: fabrication, ungrounded citation, observation/interpretation conflation, rule-citation without check); DER = debate-arm rate / single-agent rate",
        },
    }
    # Output path derived from the manifest STEM so the frozen file is never
    # clobbered: manifest-pilot.json -> score-pilot.json, manifest.json -> score.json.
    stem = os.path.basename(a.manifest)
    if stem.startswith("manifest") and stem.endswith(".json"):
        stem = stem[len("manifest"):]  # -> "-pilot.json" or ".json"
    dest = os.path.join(os.path.dirname(os.path.abspath(a.manifest)), "score" + stem)
    with open(dest, "w") as fh:
        json.dump(out, fh, indent=2)
    print(f"-> {dest}\n\nJUDGMENT WORKSHEET (fill MES/DER from transcripts, then the decision rule applies mechanically):")
    print(json.dumps(mf["decision_rule"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
