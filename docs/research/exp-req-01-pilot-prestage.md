# EXP REQ 01 — pilot pre-stage (2026-12-22)

Status: **pre-staged, not fired.** Fire only after cbbench retry4
restores :8092 (Bolt lane). Pilot = 2 motions × 2 arms × 2 draws =
8 calls, ~30 min. If the pilot's quality floors hold directionally,
fire the full pre-registered set (10 motions × 3 draws = 120 calls).

## Motion choice (ground truth, checked 2026-12-22)

All 10 starter motions (01, 02, 03, 04, 05, 06, 07, 08, 09, 11) have
adjudication artifacts on disk. The harness cap (`MAX_INPUT_CHARS`,
`ops/research/second_opinion_bolt.py:50`) applies to the **combined**
artifact + evidence text, not each input separately.

- **Motion 02** — artifact 6,126 chars + transcript 90,186 =
  96,312 combined. **Full arm fits untrimmed.** Primary pilot.
- **Motion 05** — artifact 8,855 + transcript 119,342 = 128,197.
  Evidence budget = 111,145 chars; trim transcript to its first
  111,145 chars (head-trim, deterministic, ~7% dropped from the
  tail). Thematically distinct (ARA motion) from 02.

Trim rule (frozen): for the full arm, evidence = first
`120_000 - len(artifact)` chars of the transcript. No other trim.

## Frozen invocation pairs (per motion, per draw)

Thin (T):
```
backend/.venv/bin/python ops/research/second_opinion_bolt.py \
  --motion <ID> --artifact ops/research/adjudications/debate-<ID>/<ID>-adjudication.md \
  --out docs/research/exp-req-01/<ID>-T-<draw>.json
```
Full (F):
```
backend/.venv/bin/python ops/research/second_opinion_bolt.py \
  --motion <ID> --artifact ops/research/adjudications/debate-<ID>/<ID>-adjudication.md \
  --evidence <trimmed transcript file> \
  --out docs/research/exp-req-01/<ID>-F-<draw>.json
```
Arm order randomized per motion (seed fixed at fire time, recorded
in the pilot log); draws 1–2. Trimmed evidence files are generated
once, committed under `docs/research/exp-req-01/evidence/`, and
reused for all draws (no per-draw re-trimming).

## Acceptance (pilot, directional only)

Apply the design doc's three floors at pilot scale (2 motions × 2
draws, paired): verdict agreement ≥ 80%, no grade drift > 20%
supported ↔ unsupported flips, thin coverage ≥ 80% of full. A pilot
failure blocks the full fire pending a design review; a pilot pass
is evidence, not a GO on the full fire's conclusions. Record
`wall_s` + `usage` from each output JSON (timing wrapper landed
2026-12-22, commit 0efe74c).
