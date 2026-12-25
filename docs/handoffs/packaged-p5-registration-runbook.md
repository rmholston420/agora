# Packaged-stack P5 registration runbook

The packaged stack (`deploy/compose.app.yaml`, containers
`agora-app-worker` / `agora-app-postgres`, API on host `127.0.0.1:18400`)
has its own database. Model-definition approval is per-DB: the dev-DB
approval of `p5-hierarchical-beta-binomial` 1.0.0 (2026-12-25) does
**not** carry over. Reproduce the registration + approval inside the
packaged stack at deploy time.

## Preconditions

1. The packaged stack is built from a tree containing INT-EV-08
   (`bb766cc` or later) and migrated to head (`ev0094`). Verify inside
   the worker container: `docker exec agora-app-worker /app/.venv/bin/alembic current`
   → `ev0094`.
2. Feature flags on, exported in the shell before any recreate
   (compose inline `${VAR:-false}` defaults shadow `env_file` on
   recreate — the ADR-0082 trap):

   ```bash
   export AGORA_FEATURE_STATISTICS=true AGORA_FEATURE_EVIDENCE_APPRAISAL=true
   ```

3. The `agora-statistics` worker image contains the P5 deps
   (PyMC 6.5.1 / scipy 1.18.1 / arviz 1.4.0 — in the backend lockfile
   since INT-EV-08). Verify: `docker exec agora-app-worker /app/.venv/bin/python -c "import pymc, arviz, scipy; print(pymc.__version__, arviz.__version__, scipy.__version__)"`.
4. Operator token via environment, never inline:
   `docker exec agora-app-worker sh -c 'printenv AGORA_OPERATOR_TOKEN'`.

## Register (API, unapproved)

```bash
curl -s -X POST http://127.0.0.1:18400/api/model-definitions \
  -H "Authorization: Bearer $AGORA_OPERATOR_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"plugin_id": "p5-hierarchical-beta-binomial", "version": "1.0.0"}'
# → 201 with "approval_status": "unapproved"; note the returned "id".
```

Registration is idempotent on `(plugin_id, version)`. There is no API
endpoint to approve: the API always registers `unapproved` by design.

## Approve (DB state transition, inside the stack)

Mirror the dev-DB approval script. Run inside the worker container
against the packaged DB (`postgres:5432`):

```bash
docker exec -i agora-app-worker /app/.venv/bin/python - <<'PY'
import asyncio
from sqlalchemy import text
from agora.settings import AgoraSettings
from agora.db.session import make_engine, make_session_factory, session_scope

async def main():
    factory = make_session_factory(make_engine(AgoraSettings()))
    async with session_scope(factory) as s:
        r = await s.execute(text(
            "UPDATE model_definitions SET approval_status='approved' "
            "WHERE plugin_id='p5-hierarchical-beta-binomial' AND version='1.0.0' "
            "RETURNING id, approval_status"))
        print(r.first())

asyncio.run(main())
PY
```

Verify by re-reading the row (same session pattern, `SELECT`). If the
UPDATE returns no row, registration was skipped — go back to step 2.

## Smoke check

Queue a run via `POST /api/model-runs` (feature-gated) with the
synthetic fixture from `docs/handoffs/p5-synthetic-walkthrough-2026-12-25.md`
and confirm the persisted result is `ok` with zero divergences and
R-hat ≤ 1.01. A `denied` result means the approval transition did not
land (definitions are per-DB; check the packaged DB, not the dev DB).

## Notes

- Restart the worker after any code/schema change — it holds
  in-memory settings and module state.
- PyMC runs only inside the `agora-statistics` queue worker; the API
  process never imports it.
