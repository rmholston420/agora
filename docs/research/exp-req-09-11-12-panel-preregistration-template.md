# EXP REQ 09/11/12 — panel pre-registration template

Copy this file, fill every section, freeze before recruiting
(SHA-256 recorded in the freeze commit). Do not edit after the
first panelist starts.

- Requirement: 09 | 11 | 12
- Date frozen: __________
- Frozen by: __________
- Pilot result (flip rule, n=1 operator run): __________

## 1. Task set (exact wording)

1. __________
2. __________
3. __________
4. __________

## 2. Arms and counterbalancing

- Arms: __________
- Order scheme: __________
- Judge: __________ (blinded; ≠ arm designer)

## 3. Primary metrics and analysis rule

- Metrics (from `pilot.py` run-record schema): __________
- Analysis rule (exact formula): __________
- n gate: __________ (09/11: n ≥ 8; 12: n ≥ 6/arm)

## 4. Exclusion rules (decided before any panelist starts)

- __________

## 5. Stopping rule

Fixed n. No interim peeking. Deviations recorded in the results
note, never silently dropped.

## 6. Data handling

Run-records via `ops/research/exp_req_09_11_12/panel_export.py`
only. Schema version pinned: __________
