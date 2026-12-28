# Agora Agent Instructions

The authoritative build contract is docs/spec/AGORA_SPEC.md.

## Roles
- Hermes plans, implements, reviews, verifies, and maintains docs/STATUS.md.
- One task packet per branch; Hermes implements the packet, then runs the verification pass (a separate Hermes pass is verification, not independent human review — record that limitation in handoffs).

## Workflow
- Branch: task/<TASK-ID>-<slug>.
- Read the task packet and relevant specification sections before editing.
- Use the agora-verify and agora-handoff skills.
- Stop when requirements conflict or an invariant cannot be preserved.

## Hard requirements
- Tests use fake inference and fixture network services.
- Live inference and public-network tests require explicit opt-in.
- Domain effects use the transactional event mutation service.
- Model outputs are untrusted and controller-authorized.
- Research HTTP uses the hardened transport.
- Never commit credentials or edit an applied migration.
- Do not add infrastructure without an approved ADR.
- Keep changes scoped to the task packet.
- Do not create alternative project instruction files.

## Verification
- Run make check.
- Run make test-fault when runtime behavior changes.
- Run make e2e when frontend or operator behavior changes.
- Write docs/handoffs/<TASK-ID>.md.

## Ambiguity

If a task is under-specified — more than one plausible interpretation, and no
test, spec, or other artifact in the directory disambiguates it — do not edit
code. State what is ambiguous and ask for clarification instead of guessing.
