# ADR-0003 — ProtocolRole.auditor is a distinct role (spec §14.2)

- Date: 2026-11-20
- Status: accepted (T2.2, spec-faithful policy)

## Context
§14.2's composition table and §14.4's permission matrix treat **auditor**
(assess claims, dispose objections — "Auditor-only objection disposition")
and **critic** (challenge claims) as *distinct* roles: 3-agent research is
"investigator, auditor, synthesizer" and 5-agent debate is "two investigators,
critic, auditor, synthesizer". The T1.1 `ProtocolRole` enum only carried
`chair/investigator/critic/synthesizer/operator` — auditor was missing, so
every §14.2-valid research composition was unrepresentable.

## Decision
Add `auditor` as a real, distinct `ProtocolRole` value (not an alias to
`critic`): the permission matrix gives auditor duties critic does not have and
vice versa. Wire aliasing stays one-directional: the wire also accepts the
legacy label `auditor`→`auditor` and `critic`→`critic` (no legacy alias needed
since T1.5 never shipped auditor-as-critic). PG enum extended via migration
`ALTER TYPE agora.protocol_role ADD VALUE IF NOT EXISTS 'auditor'` (in-PG-
transaction-safe for ADD VALUE since PG 12 when not used in a new type's
default).

## Consequences
- Room/run composition validation (T2.2) enforces §14.2 exactly:
  - `research`: exactly 1 auditor, exactly 1 synthesizer, investigators 1-4
    (3-6 members total);
  - `debate`: exactly 2 investigators, 1 critic, 1 auditor, 1 synthesizer,
    optional 1 moderator (chair); 5-6 members total;
  - `independent`: not a valid room mode (§14 has no such composition) — 422.
- Unsupported compositions fail room/run validation with
  `validation_error` + a stable `details.issues` list (§14.2: "fail
  room/run validation rather than silently omitting review").
