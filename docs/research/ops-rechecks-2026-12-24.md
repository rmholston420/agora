# Ops re-checks 2026-12-24 evening

- **Tavily (#16):** keyed probe from `agora-app-worker` → still
  HTTP 432 (plan usage limit). Reset 2027-01-01 per ADR-0087.
  §23 v7 already closed; no re-arm needed.
- **Test isolation (#18, scoped):** `tests/conftest.py` strips
  leaked `AGORA_*` env except a keep-set (incl. `AGORA_LIVE*`,
  intentional — live tests authorize via those). Hermetic scratch
  DB pair by default. `pytest tests/unit/test_db_target_guard.py`
  → 13 passed, scratch pair created/dropped cleanly. Full suite
  not re-run while the Leg 2 ff/mt fire owns :8090.
- **EXP REQ 02 gates (#13/#14):** gate 5 clears — retry5 banked,
  :8092 healthy. Gate 6 (≥1 h pre-flight, `ops/research/preflight.py`)
  is fire-time only; charter still NOT FIRED.
- **EXP REQ 20 Arm B (#12):** 12/12 pass under the backend venv
  with `PYTHONPATH=.:../../backend/src` from `ops/research/`.
  The contract module exists (`backend/src/agora/contracts/lifecycle.py`).
