---
name: agora-handoff
description: Record a completed Agora task for independent review.
---
Write docs/handoffs/<TASK-ID>.md containing:
- Task ID, branch, base commit, and implementation commit.
- Summary and files changed.
- Acceptance commands with actual pass/fail results and useful output tails.
- Tests added, including failure paths.
- Invariants and security controls checked.
- Migration and compatibility implications.
- Approved ADRs or unresolved deviations.
- Concrete limitations and suggested next task.
Do not claim approval or successful tests that did not occur.
