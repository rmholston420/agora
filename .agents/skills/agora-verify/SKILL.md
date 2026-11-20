---
name: agora-verify
description: Verify an Agora implementation task before handoff.
---
1. Read the current task packet and relevant invariants.
2. Start local dependencies with ./scripts/dev-up.sh when required.
3. Run make check and every packet acceptance command.
4. Run make test-fault for runtime changes.
5. Run make e2e for frontend or operator-flow changes.
6. Verify tests made no live-model or public-network requests.
7. Inspect the diff for unrelated changes, credentials, and missing migrations.
8. Capture actual results and continue to agora-handoff.
