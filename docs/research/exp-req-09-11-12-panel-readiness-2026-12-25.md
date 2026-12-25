# EXP REQ 09/11/12 — panel-readiness pack (2026-12-25)

Companion to `exp-req-09-11-12-human-panel-scope-2026-12-23.md` and
`exp-req-09-11-12-pilot-packs-2026-12-24.md`. Pilot packs are built
(`ops/research/exp_req_09_11_12/pilot.py`, `panel_export.py`); this
pack freezes what must be true before a panel fires. Class C: the
panel is human and cannot be self-run — these gates exist so a
recruited panel never produces uninterpretable data.

## Panel gates (unchanged from scope)

- EXP REQ 09: n ≥ 8. EXP REQ 11: n ≥ 8. EXP REQ 12: n ≥ 6/arm.
- Pilot must pass first: n=1 operator pilot, timed, think-aloud,
  flip rule per pilot pack. A failed pilot → redesign, not recruit.
- Judge ≠ arm designer; judge is blinded to arm assignment.
- Same task set in every arm, counterbalanced order; record prior
  platform familiarity per participant.
- Record every metric from `pilot.py`'s run-record schema — no
  ad-hoc metrics added mid-panel.

## Pre-registration (freeze before recruiting)

Copy `docs/research/exp-req-09-11-12-panel-preregistration-template.md`
and freeze it (SHA-256 recorded in the freeze commit) with:

1. Task set (exact wording, from the pilot pack).
2. Arms and counterbalancing scheme.
3. Primary metrics + analysis rule (exact formula, no post-hoc).
4. Exclusion rules (e.g. incomplete run, prior exposure to the
   frozen task set) — decided before any panelist starts.
5. Stopping rule: fixed n (above); no peeking at interim results.
6. Data handling: run-records via `panel_export.py` only.

## Fire checklist (all must be green)

- [ ] Pilot flip rule passed for the specific requirement.
- [ ] Pre-registration frozen and committed (SHA recorded).
- [ ] Panelists recruited to gate n; consent + think-aloud briefing
      done; no panelist saw pilot results.
- [ ] Judge assigned, blinded, and briefed on the rubric only.
- [ ] `pilot.py` run-record schema version pinned in the freeze.
- [ ] Analysis script (metrics from run-records) dry-run on pilot
      data — must produce the pre-registered metrics without edits.
- [ ] Session log: every run-record exported via `panel_export.py`.

## Interpretation guardrails

- Pilot results are directional (n=1) — never quote pilot numbers
  as effect estimates.
- A panel result that contradicts the pilot is not a failure of the
  panel; report both, with the pilot's known bias (operator-run).
- Do not merge panels across requirements: 09/11/12 have different
  arms, metrics, and n gates.
