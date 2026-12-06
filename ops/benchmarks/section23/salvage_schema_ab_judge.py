"""ADR-SDX-039 A/B judge — re-derive the full S1-S5 verdict from a saved
``salvage_schema_live_ab.py`` results JSON.

Why a separate judge: run-to-run harness fixes (the S1-oracle-on-all-breaks
change) postdate run 2; the judge re-derives S1 from the SAVED raw responses
with the verified oracle (0 mismatches over all 159 real class-(c) raws,
``salvage_schema_oracle_check.py``), so the verdict is code-version-robust
whatever harness revision produced the rows.

Usage:
    uv run python ops/benchmarks/section23/salvage_schema_ab_judge.py \
        /tmp/salvage_schema_live_ab2.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/rmholston/dev/agora/backend/src")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agora.core.forum_actions import parse_forum_batch  # noqa: E402
from salvage_schema_live_ab import should_recover_offline  # noqa: E402


def main() -> int:
    rows = json.load(open(sys.argv[1]))
    good = [r for r in rows if "error" not in r]
    n = len(good)
    if not n:
        print("FAILED: no calls completed")
        return 1

    # S1: re-derive should_recover from the saved raw (authoritative,
    # harness-version-independent) for every class-(c) break.
    s1_bugs = []
    c_breaks = 0
    for r in good:
        own_valid = False
        try:
            import json as _j
            _j.loads(r["raw"])
            own_valid = True
        except Exception:
            own_valid = False
        off_b, _ = parse_forum_batch(r["raw"], sdx=True, schema_salvage=False)
        on_b, _ = parse_forum_batch(r["raw"], sdx=True, schema_salvage=True)
        if own_valid and off_b is None:
            c_breaks += 1
            should, _ = should_recover_offline(r["raw"])
            salvaged = on_b is not None
            if should and not salvaged:
                s1_bugs.append(r["idx"])
    s1 = not s1_bugs

    s2 = all(
        r["on_accept"] and r["n_on"] == r["n_off"]
        for r in good
        if r["off_accept"]
    )
    s3 = all(not r.get("cap_violations") for r in good if r["on_accept"])
    s4 = all(r["on_accept"] for r in good if r["off_accept"])
    s5 = all(not r.get("fabricated") for r in good if r["salvaged"])

    n_tok = sum(r["completion_tokens"] for r in good)
    salvaged = [r for r in good if r["salvaged"]]
    okn = sum(1 for r in good if r["break_class"] == "ok")
    b_breaks = sum(1 for r in good if r["break_class"] == "decode-fail")
    print(
        f"== JUDGE ({sys.argv[1]}) — {n}/{len(rows)} calls, {n_tok} completion tokens ==\n"
        f"  ok: {okn}   class-(c) breaks: {c_breaks} (salvaged: {len(salvaged)})   "
        f"class-(b) breaks: {b_breaks}\n"
        f"  S1 recovery (should-recover => recovered):       {'PASS' if s1 else 'FAIL missed=' + str(s1_bugs)}\n"
        f"  S2 zero-regression (OFF-ok => ON identical):     {'PASS' if s2 else 'FAIL'}\n"
        f"  S3 zero-over-cap among ON-accepted:              {'PASS' if s3 else 'FAIL'}\n"
        f"  S4 monotonicity (ON never rejects OFF-ok):       {'PASS' if s4 else 'FAIL'}\n"
        f"  S5 no-fabrication (salvaged == model's own):     {'PASS' if s5 else 'FAIL'}\n"
    )
    holds = s1 and s2 and s3 and s4 and s5
    print(
        "CONFIRM "
        + (
            "HOLDS — attempt-13 may run the round with AGORA_FORUM_SCHEMA_SALVAGE=true"
            if holds
            else "FAILED — do not promote the schema salvage flag"
        )
    )
    return 0 if holds else 1


if __name__ == "__main__":
    sys.exit(main())
