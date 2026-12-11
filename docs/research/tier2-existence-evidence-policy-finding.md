# a-1 Tier-2-existence — pre-flight finding: evidence-pack sufficiency

**Date:** 2026-12-11 · **Status:** **RESOLVED (2026-12-11)** — charter-based
pack design adopted (supersedes the a/b options below); packs built + frozen;
a-1 GPU fire is now unblocked by evidence policy. History preserved below.
**Trigger:** building the evidence-pack extraction harness
(`ops/research/extract_tier2_evidence.py`) as part of the max-ROI experiment
review. The manifest (`ops/research/tier2-existence-manifest.json`, frozen,
sha `a42b8fd0…`) is intact — all 24 source/transcript sha256s verify. But the
harness, which actually *builds* the packs, surfaces a defect the frozen
`evidence_policy` does not account for.

## The policy as frozen

Every task in the manifest carries:

> `evidence_policy`: "evidence = adjudication factual/evidence/source sections;
> VERDICT section EXCLUDED (it is the gold answer); frozen by file sha256; no
> live web search at run time."

Implicit assumption: each adjudication contains a **bounded, separable
non-answer evidence block** (the "factual/evidence/source sections") that can
be lifted out and handed to a single-agent arm, with only the verdict stripped.

## What the harness shows

The extraction splits each adjudication on `##` headers, excludes every
answer-bearing section (verdict, G1–G5 gate narrative, decision artifact, seat
telemetry, bolt opinion, candidate motions, protocol finding, disagreement
split, record), and enforces **two fail-closed gates**:

1. **Leak-check** — no gold-answer 4-gram (beyond the question's own phrasing)
   may remain in the pack. *Result: CLEAN for all 12.* (The one apparent
   "leak", ie-4's "steppe a necessary node", is the *question* restating the
   concept — correctly not a leak. The genuine gate-narrative leak, 19, is now
   excluded by the `^g1`/`gate` rule.)
2. **Sufficiency floor** — the kept (non-answer) evidence must be ≥ 1500 chars,
   else the pack is effectively intro-only and the arm answers from almost
   nothing. *Result: **FAILS for 6/12 tasks.***

| task | arc | difficulty | kept non-answer chars | verdict |
|------|-----|-----------|----------------------:|---------|
| ie-1 | external | easy | 8339 | ok |
| ie-3 | external | medium | 5059 | ok |
| b-3 | external | medium | 1499 | ok (borderline) |
| 06 | local | medium | 1680 | ok |
| 10 | local | medium | 1871 | ok |
| 14 | local | medium | 5985 | ok |
| ane-1 | external | easy | 1029 | **BELOW FLOOR** |
| ie-4 | external | hard | 1000 | **BELOW FLOOR** |
| ie-5 | external | hard | 1039 | **BELOW FLOOR** |
| 03 | local | easy | 1041 | **BELOW FLOOR** |
| 18 | local | hard | 1110 | **BELOW FLOOR** |
| 19 | local | hard | 861 | **BELOW FLOOR** |

## Root cause

External-arc (D1/D2) adjudications — and a few local (D3) ones — are written
**mostly as process narration + the answer**: gate results, seat telemetry,
and the substantive verdict *are* the file. The actual *evidence* (the
argumentation, the cited sources) lives in the **transcript**, not in a
discrete "evidence" section of the adjudication. So when the (correct) answer-
sections are stripped, what remains is the intro (~350–1100 chars) — no
bounded non-answer evidence to feed a single-agent arm.

This is **not** a harness bug and **not** a data-integrity problem. It is an
**under-specified experiment-design premise**: the frozen policy's "adjudication
factual sections" pointer does not resolve to a usable bounded block for 6/12
tasks.

## Why it matters (do not paper over)

a-1's whole point is a **non-inferiority comparison**: does a *sampled*
single-agent (Arm C) match a 4-seat T2 debate (Arm D) within band, at ≤ budget?
If 6/12 arms receive a near-empty evidence pack, they are answering from the
question alone — that does NOT measure "single-agent vs debate on the same
evidence," it measures "under-informed single-agent vs debate." The
non-inferiority verdict would be **invalid for those 6 tasks** (and the hard
stratification is exactly where those tasks are — ie-4/ie-5/18/19 are the
hard band the protocol weights).

## Decision needed (operator)

Pick the evidence-pack source policy, then re-freeze the affected packs. Two
viable options:

- **(a) Transcript-argumentation pack.** Build each pack from the *transcript's
  argumentative content* (the seats' evidence-bearing posts) with the
  synthesizer's final-recommendation posts excluded. Bounded by a per-task
  char cap. Pros: the real evidence, comparable across arms. Cons: needs a
  transcript-segmentation pass (transcripts are posts, not sections) — ~1 more
  harness file; the "which posts are the answer vs the evidence" split is
  coarser than section headers.
- **(b) Source-facts pack.** For each task, pull the *cited primary sources*
  (the web/docs the adjudication references) into the pack, dropping the
  platform's own narrative. Pros: maximally leak-free (no platform narrative at
  all). Cons: external-fetch at build time (contradicts "no live search at run
  time" — acceptable at *build* time under pre-flight, but must be re-frozen by
  sha); and some tasks' "evidence" is genuinely the platform's internal record,
  which (b) would lose.

**Recommendation:** (a), with (b) as a per-task fallback for the 2 external
tasks whose evidence is external primary sources (ie-1, ie-3 already pass, so
only ane-1 needs it on that side). Either way the 6 flagged packs are rebuilt
and re-sha256-frozen *under the 12-point pre-flight*, and the manifest's
`evidence_policy` string is updated to match — the freeze is re-done, not the
original silently overridden.

## Harness contract (committed alongside this note)

`ops/research/extract_tier2_evidence.py`:
- default (no flag) = **CHECK** mode: verify all sha256, dry-run extraction +
  both gates, report, write nothing. Safe anytime; this is the "is a-1 green?"
  pre-verification.
- `--build` = write packs + `packs-manifest.json` (sha256-frozen, idempotent)
  — run at GO under pre-flight, *after* the policy decision above is resolved
  (CHECK must be green first, so build is gated on the operator choice).

---

## RESOLUTION (2026-12-11): charter-based packs (neither a nor b)

Building the harness surfaced a better framing than the a/b options above.
The validity requirement (protocol §3) is *matched source access*: every arm
sees what the DEBATE saw. The debate's input was the **original charter**
(`ops/research/motions/<id>.md`) — not the adjudication (its output) and not
the transcript's argument posts (its work-product). So:

- **Pack = charter's task-input sections only** (whitelist: Motion | The
  structural tension | Scope and the key distinction | Scope, definitions,
  boundary | Evidence packet). Everything else dropped: Pre-committed
  adjudication checks, Decision artifact shape, Roles, Operating rules,
  D1/D2 operating protocol, Sequencing note (and any unknown section —
  fail-closed).
- **Why not transcript argument posts (option a as originally framed):**
  handing a single agent the debate's arguments tests "can one agent
  summarize four agents" — not "can one agent do this task." Wrong measure.
- **Why not the adjudication (original frozen policy):** 6/12 tasks drop to
  intro-only after answer-exclusion (the argumentation lives in the debate,
  not the adjudication).
- **Four fail-closed gates** (harness): (1) INTEGRITY — the manifest's 24
  adjudication/transcript sha256s (Arm D's gold + budget source) verify;
  charter sha256 recorded per pack. (2) SOURCE — no gold-answer 4-gram in
  the pack that is absent from BOTH charter and question (the verdict lives
  in the adjudication, which never enters the pack). (3) COMPLETENESS —
  every whitelist-matching charter section retained. (4) FLOOR — advisory
  only: thin frozen charters are recorded, not failed (the debate ran on
  that input too).

**Build result (frozen, 2026-12-11):** 12/12 packs green. 10/12 carry
2959–10990 chars of task input; **ie-1 is THIN (845 chars)** — its charter
has no Evidence-packet section (recorded in the pack manifest as
`thin_charter`; Arm D ran on the same thin input, so it is comparable).
**10 and 19 are `charter_contains_gold`** — design motions that state the
design position in the motion/structural-tension sections (the proposition
under adjudication; Arm D saw it identically; recorded for the grader, not
a leak). External-arc tasks are clean.

**Consequence for the a-1 fire:** the evidence-policy blocker is GONE.
Remaining pre-fire items are the standard ≥1h-GPU ones: exclusive :8090
slot, 12-point pre-flight dry-run, 10-min status lines, the Arm D pilot
(3-task seed-0 budget calibration), and the A/B/C runner (which reads these
frozen packs). The packs are committed and sha256-pinned — a charter edit
now changes a-1's input and invalidates the freeze (same rule as the
manifest).
