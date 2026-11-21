# Agora Build Status

Authoritative build contract: `docs/spec/AGORA_SPEC.md`.
Rules: task IDs and actual results (including failures) are recorded here. Unrun tests are `NOT RUN`, not passed. Phase gates require operator sign-off.

| Task | Depends | Owner | State | Branch/Commit | Acceptance evidence | Blocker | Phase approval |
|---|---|---|---|---|---|---|---|
| T0.1 Scaffold and instructions | — | hermes | DONE | main a6a480e | check-instructions PASS; loading verified (handoff) | — | — |
| T0.2 Compose dependencies | T0.1 | hermes | PASSED (2026-11-20) | main b2a15c5 | Postgres 16+vector :5435, Phoenix :6006, optional SearXNG :8889; persistence verified; ADR-0002 | — | — |
| T0.3 Backend toolchain | T0.1 | hermes | PASSED (2026-11-20) | main | uv project, FastAPI app factory, settings safety gate, UUIDv7, 16 tests; make check-backend green | — | — |
| T0.4 Frontend toolchain | T0.1 | hermes | PASSED (2026-11-20) | main 42ad537 | strict Vite 8/React/TS (pnpm 12, vitest 5), TanStack Query+zustand, SEC-5 sanitized renderer (13 tests), prod build | — | — |
| T0.5 Installed integration compatibility | T0.3 | hermes | PASSED (2026-11-20) | main 7229a99 | ADR-0001: real DBOS 3.6.0 / Pydantic AI 2.71.0 signatures, 3 spot-checks | — | — |
| T0.6 Offline guard and live preflight | T0.3, T0.4 | hermes | PASSED (2026-11-20) | main | 23/23: :8090+web denied, :5435 permitted, live tests gated on AGORA_LIVE+operator token | — | — |
| **P0 gate** | T0.1–T0.6 | operator | PASSED (2026-11-20) | main | `make check` exit 0 (instructions 8/8, backend ruff+mypy+23 tests, frontend lint+tsc+13 tests+build) | — | signed off (continuous-pacing directive) |
| T1.1 ORM and migrations | T0.2, T0.3, T0.5 | hermes | PASSED (2026-11-20) | main | 37 tables, §6.5 constraints/indexes, metadata-driven initial rev (FK cycles), 33/33 schema tests, disposable-DB downgrade/upgrade | — | — |
| T1.2 IDs and contracts | T0.3 | hermes | PASSED | 131/131 | 131 passed (74 contracts) | — | see handoff |
| T1.3 Transactional mutation service | T1.1, T1.2 | hermes | PASSED | 138/138 | 138 passed (7 T1.3) | — | see handoff |
| T1.4 Durable outbox | T1.3 | hermes | PASSED | 143/143 | 143 passed (5 T1.4) | — | see handoff |
| T1.5 Visibility grants and version constraints | T1.3 | hermes | PASSED | 148/148 | 148 passed (5 T1.5) | — | see handoff |
| **P1 gate** | T1.1–T1.5 | operator | PASSED (2026-11-20) | main ad08f3c | `make check` exit 0: backend ruff+mypy(26)+148 tests; frontend eslint+tsc+13 tests+build | — | signed off (continuous-pacing directive) |
| T2.1 Authentication/session | T0.3, T0.6 | hermes | PASSED | bearer+HttpOnly/Strict cookie sessions, Origin/CSRF on cookie state-changes, logout server-side invalidation, host-header validation, placeholder/prod token policy, dev loopback auto-login | T-AUTH-1 (cookie CSRF 403 ×2, logout invalidates 200→401, idempotent 2nd logout) + protected endpoints (401 ×3) + host 400 + lifetime expiry + autologin | 166 passed (unit 43: test_auth 15 + test_health 5; backend 166 total) | — |
| T2.2 CRUD and run acceptance | T1.3, T1.5, T2.1 | hermes | PASSED (2026-11-20) | main (post-a89de52) | 197 passed (27 T2.2 API + 4 OpenAPI contract); ruff/mypy 0; seed idempotent 2-run; ADR-0003 auditor role + rev 2f6b8c9d4a10 | — | — |
| T2.3 Snapshot and SSE | T2.2 | hermes | PASSED (2026-11-20) | main (post-32f247c) | 202 passed (5 SSE live: T-SSE-1..4 + 20-sub parity); ruff/mypy 0; 20 OpenAPI paths; §16.3 9-step stream + bounded replay + snapshot_seq; slow-consumer disconnect (drop flag) | — | — |
| T2.4 Commands and receipts | T2.3, T1.4 | hermes | PASSED (2026-11-20) | main (post-a309ec3) | 211 passed (9 T2.4 + 1 live-net race test); ruff/mypy 0; 25 OpenAPI paths; §15 control state machine (pause/resume/step/stop/message/nudge) + inject-evidence 202 stub; durable receipts byte-identical replay; T-STEP-1 transaction-level race (1 permit, [200,409]); global kill/holds fencing (hold-first, epoch bump, 503 resume, only clear-hold releases); ADR-0004/0005 | — | — |
| **P2 gate** | T2.1–T2.4 | operator | PASSED (2026-11-20) | self-verified | authenticated observation/control, no live inference | `make check` full chain green (ruff/format/mypy/pytest 211 + frontend lint/typecheck/test/build) | see T2.4 handoff |
| T3.1 Actions and permissions | T1.2 | hermes | PASSED (2026-11-20) | main (post-9c18015) | 971 passed (760 policy: T-ACT-1 no-effect invalid batch + T-ACT-2 exhaustive 7×8×9 role/phase/family + tool + note/yield matrices vs §14.4 oracle); ruff/mypy 0; core/policy.py pure (Phase/Role/Denial, §14.4 tables, authorized_tools §12, check_action, decide_batch §8.3); ADR-0006 matrix interpretations | — | — |
| T3.2 Gateways and attempts | T3.1, T1.3, T0.5, T0.6 | hermes | PASSED (2026-11-20) | main (post-529854f) | 981 passed (10 gateway: repair invalid-invalid-valid, 3-invalid fail, model_calls accounting, prompt cancel, no-hidden-retries, capability gate, replay dedupe); ruff/mypy 0; llm/gateway.py (FakeGateway+LiveGateway+AttemptRunner) + llm/attempts.py (make_db_recorder); +model_error ctor | — | — |
| T3.3 Context builder | T1.5, T3.1 | hermes | PASSED (2026-11-20) | main (post-96b4f67) | 994 passed (13 context: T-CTX-1 no peer work + exclusion manifest-only, T-CTX-2 cache identity input-sensitive, T-CTX-3 stored-hash==dispatched, T-INJ-2 closer-injection 3 forged terminators→1 bare, overflow→budget_denied, tools overflow→hard error, focus-preserving truncation, §10.1 order); ruff/mypy 0; core/context.py pure (9-section ordered context, escaped-delimiter wrap, §10.3 allocation+reallocate, §10.4 refusal-over-truncation) | — | — |
| T3.4 Controller | T3.1, T3.3, T1.3 | hermes | PASSED (2026-11-20) | main | 1006 passed (12 controller live: per-action mixed outcomes, invalid/malformed batch zero-effects, later-rejection-preserved-earlier, foreign-claim ownership_denied, stale version_conflict, uniform not_found missing-vs-other-run, yield/tool config-scoped, initial synthesis, auditor objection-assess upheld, new-thread creation); ruff/mypy 0; services/controller.py (execute_batch parse→decide→commit, 12 appliers, uniform not_found, action_outcomes audit); migration b7c9d2e4f6a8 + ADR-0007 (objection assessment target, spec §7.63/§14) | — | — |
| T3.5 Workflows and worker | T3.2, T3.4, T0.5 | hermes | PASSED (2026-11-20) | main (post-7679474) | 1010 passed (4 worker live: fake activation complete + recorded step order via dbos.operation_outputs, §9.3 persisted ModelResponse reused on recovery w/ zero new model_calls+context_bundles, §9.5 abandoned request→interrupted+usage_uncertain, no dispatch over scheduling_hold); ruff/mypy 0; runtime/{context_loader,workflow,worker}.py (5 @DBOS.step + 1 @DBOS.workflow, ActivationWorker + reconcile_on_startup); +ModelResponse model + migration c3d5a7f9e1b2 + ADR-0008 (compact activation-scoped logical keys fit request_id VARCHAR(64), deterministic recovery evidence) | — | — |
| T3.6 Scheduler, dispatcher, cancellation | T3.5, T2.4, T1.4 | hermes | PASSED (2026-11-20) | main | 1019 passed (9 T3.6 live: T-SLOT-1 cross-process gate exclusion+release+close, gate e2e worker run, §11.2 wake→activation+claim+event+outbox one pass, T-BUD frozen run.budget cap, hold/stepped-no-permit block, T-STEP-RT exactly-one stepped activation + permit consumed, T-EPOCH-RT pre-dispatch epoch fence → rejected_epoch zero-dispatch §7.6, T-REC-3 outbox→workflow act:<id> once + ack, §11.4 exhaustion→failed+restored wakes+single event); ruff/mypy 0; runtime/{gate,scheduler,dispatcher}.py + workflow epoch guard + worker dispatch_outbox; +2 settings; fixed Activation id pin (FK) + test_mutations global-outbox scope + slots headroom; ADR-0009 (advisory-lock gate, hold precedence, budget source, outbox contract, stepped guard) | — | — |
| T3.7 Protocol coordinator | T3.6 | hermes | PASSED (2026-11-20) | main | 1044 passed (20 unit: exhaustive §14.1 table, FOLLOWUP loop only on justified_followup, §14.6 classify cap-dominates, §18.1 no-false-supported, §14.3 caps; 5 live: T-PHASE-1 commit-time fence (late research write → phase_mismatch, zero commit, queued cancelled), forward FRAMING→INDEPENDENT→PUBLISH→CROSS_EXAM walk (gen bumps, one event, §14.4 entry assignments/wakes, PUBLISH system phase seeds none), T-IDEM §7.2 stable-key replay, run-start FRAMING dispatch idempotent, fake run to DONE + T-GAP (supported=claim+evidence, material objection→contested, bare claim→evidence gap, closure once)); ruff/mypy 0; protocol/transitions.py (pure table) + services/protocol.py (ProtocolCoordinator, _run_effect wrapper) + PhaseAssignment/RunClosure + migration e5f6a7b8c9d0 + run-start dispatch in rooms.py + ADR-0010 (service-not-REST transitions, commit-time fence, FOLLOWUP reviewer wake set) | — | — |
| T3.8 Crash harness | T3.7 | hermes | PLANNED | — | NOT RUN | — | — |
| **P3 gate** | T3.1–T3.8 | operator | PLANNED | — | fake protocol completes; no duplicate effects; pause fences late writes | — | pending |
| T4.1 Typed client and stream hook | T2.3, T0.4 | hermes | PLANNED | — | NOT RUN | — | — |
| T4.2 Rooms/wizard/agents | T4.1, T3.7 | hermes | PLANNED | — | NOT RUN | — | — |
| T4.3 Forum | T4.1 | hermes | PLANNED | — | NOT RUN | — | — |
| T4.4 Activity and inspector | T4.1, T3.3 | hermes | PLANNED | — | NOT RUN | — | — |
| T4.5 Controls and global state | T2.4, T3.6, T4.1 | hermes | PLANNED | — | NOT RUN | — | — |
| T4.6 Integrated fake E2E | T4.2–T4.5 | hermes | PLANNED | — | NOT RUN | — | — |
| T5.1 Hardened transport | T0.3, T0.6 | hermes | PLANNED | — | NOT RUN | — | — |
| T5.2 Extraction and passages | T5.1, T1.5 | hermes | PLANNED | — | NOT RUN | — | — |
| T5.3 Search providers | T5.1 | hermes | PLANNED | — | NOT RUN | — | — |
| T5.4 Library tools | T5.2 | hermes | PLANNED | — | NOT RUN | — | — |
| T5.5 Registry and durable tools | T5.2–T5.4, T3.5 | hermes | PLANNED | — | NOT RUN | — | — |
| T5.6 Citations, ledger, injection | T5.5, T4.1 | hermes | PLANNED | — | NOT RUN | — | — |
| T6.1 Publication and exhaustive policy | T5.6, T3.7 | hermes | PLANNED | — | NOT RUN | — | — |
| T6.2 Review/follow-up rounds | T6.1 | hermes | PLANNED | — | NOT RUN | — | — |
| T6.3 Complete budgets and deadlines | T6.2 | hermes | PLANNED | — | NOT RUN | — | — |
| T6.4 Synthesis and notebook | T6.3 | hermes | PLANNED | — | NOT RUN | — | — |
| **P6 gate — Functional MVP** | T6.1–T6.4 | operator | PLANNED | — | 9× §1.2 checks + check/test-fault/e2e | — | pending |
| T7.1 Capability suite | T3.2, T6.4 | hermes | PLANNED | — | NOT RUN | — | — |
| T7.2 GPU sampler and guard | T1.1, T4.1, T3.2 | hermes | PLANNED | — | NOT RUN | — | — |
| T7.3 Tracing | T3.5 | hermes | PLANNED | — | NOT RUN | — | — |
| T7.4 Live soaks | T7.1–T7.3, P6 | hermes | PLANNED | — | NOT RUN | — | — |
| **P7 gate — Live operational acceptance** | T7.1–T7.4 | operator | PLANNED | — | capability + soaks + recovery reports | — | pending |
| T8.1 Evaluation harness | P7 | hermes | PLANNED | — | NOT RUN | — | — |
| T8.2 Packaged app and restore | P7 | hermes | PLANNED | — | NOT RUN | — | — |

## Decisions
- 2026-11-20: Operator approved direct Hermes implementation (no OpenHands dispatch); podman + compose for dependencies; continuous pacing through P6 with per-gate reports (pause on blockers or at P6 gate); P7 live model = qwen3.8-27b-code @ :8090.

## Notes
- 2026-11-20: T3.7 protocol coordinator — pure §14.1 transition table (protocol/transitions.py) + ProtocolCoordinator service (services/protocol.py). Transitions are runtime-driven (service, one §7.2-keyed MutationService effect), NOT operator REST — §16.2 has no such routes (ADR-0010). Fence: queued prior-phase assignments cancelled in-effect; running activations fenced at COMMIT by the §7.6 phase-generation check (T-PHASE-1: late write → phase_mismatch, zero commit), §7.6 finalize still succeeds. FOLLOWUP entry wakes the §14.4 reviewer set (investigator+critic+auditor). Gap report (§18.1) is mechanical and never falsely claims supported evidence; persisted once to run_closures at closure. Migration head e5f6a7b8c9d0 (40 tables).
- P0–P6 run in fake mode; no live inference before P7 preconditions (routing, authorization, monitoring, capability) are met.
- 2026-11-20: P1 gate — atomic (§7.1 ten-step, 50-way concurrency seq 1-50), auditable (event+receipt per effect, NOTIFY hint), replay-safe (T-IDEM-1/2, effect keys §7.2), epoch/phase fenced (T-EPOCH-1/2, §7.6 restricted finalizer), outbox iff commit + SKIP LOCKED leasing (T1.4), visibility grants + independent isolation + T-VER-1 (T1.5).
