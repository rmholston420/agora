# Agora integrated engineering and frontend usability audit — revision 2

## Executive summary

Agora should retain its React/TypeScript/TanStack Query/Zustand frontend and transactional backend, but reorganize the user experience around complete research tasks. Fix trust, recovery and semantic correctness before visual polish. The target is a calm research workspace with deep observability on demand, not a shallow chat UI and not an always-expanded control console.

This revision integrates the original 16 engineering findings (A01–A16) with 26 frontend findings (U01–U26), a unified implementation order, a concrete information architecture, accessibility targets and acceptance tests. These are 42 tracked entries, not 42 independent root causes: several frontend entries share infrastructure or dependency links with earlier engineering findings. There are 13 P1 and 13 P2 frontend entries; these are prioritization judgments, not CVSS scores or production incident counts.

### Highest-priority frontend corrections

1. Replace substring-based evidence/stance colors that can reverse meaning.
2. Make create/frame/start failures visible and recoverable.
3. Persist access to completed run results and honor evidence/results deep links.
4. Keep connection freshness, blockers and budget warnings visible in the ordinary view.
5. Complete first-use model/participant setup without requiring API calls.
6. Repair keyboard focus, labels and pointer-only table actions.
7. Keep emergency control access outside optional-panel crash boundaries.

### Integrated engineering prerequisite

The frontend must not claim stopped, connected, verified, complete or within budget unless the underlying contracts support those claims. A01/A02/A03/A04/A05/A06/A07/A08 therefore remain prerequisites for parts of the redesign. A more attractive dashboard cannot repair an unenforced browser boundary, a stop that only kills a driver, ignored limits or a non-contiguous event cursor.

## 1. Scope, snapshots and evidence levels

- Original engineering inspection: commit `7378d32fb888be0fa7d0680e8032177954f8e2d7`.
- Frontend inspection: commit `98e21423674cc1d235dbaed8dedffece89d61dfe`.
- The original findings are retained at their original snapshot; the entire backend was not independently re-audited against the newer commit.
- Method: read-only authenticated GitHub source inspection in multiple passes, plus offline calculations on exact CSS tokens and regex patterns.
- Not performed: browser rendering, screenshots, Playwright/Vitest execution, screen-reader use, user interviews, deployed-container inspection, live inference, repository changes or runtime performance measurement.
- The CSS and ForumConsole responses were truncated. Responsive/focus/motion conclusions that depend on unseen stylesheet portions remain verification requirements, not measured browser failures.

Evidence labels:

- Confirmed source behavior: follows directly from inspected control flow or component markup.
- Offline probe: a calculation over copied exact tokens/patterns, not imported TypeScript or browser execution.
- Design recommendation: a proposed improvement requiring implementation and task-based validation.
- Runtime verification needed: a hypothesis or risk whose actual impact depends on browser, data, deployment or unseen code.

### Frontend passes

1. Navigation, routing, authentication and first-use setup.
2. Dashboard, creation wizard, participant editing and model readiness.
3. Active discussion, command semantics, state freshness and cancellation feedback.
4. Thread reading, citations, claims, results and historical rediscovery.
5. Social governance, moderation, standing and administrative disclosure.
6. Keyboard semantics, labels, CSS tokens, small-screen layout and virtual lists.
7. Failure recovery, tests, implementation dependencies and regression gates.

### Directly inspected frontend evidence

All principal screen implementations were read: App, Rooms, RoomWizard, RoomDetail, Agents, AgentDetail, Models, SystemSettings, Activity and ActivationDetail, plus router.tsx. Shared code inspected included Forum, ForumConsole (partial), ClaimLedger, SynthesisNotebook, ControlRail, GlobalControls, BudgetBars, VirtualList, AppErrorBoundary, SdxModerationQueue, SdxRoles, SdxStanding, plain.ts and ui.ts. Styles were inspected partially. RoomWizard unit tests and the visual-language E2E test were read; other browser-test categories were inventoried, not all read or run. Earlier engineering inspection covers stream-state/transport and related backend contracts.

This is a broad multi-pass source audit, not an exhaustive audit of every frontend helper/component or a WCAG conformance certification.

## 2. What to preserve

- Discussion cards already use plain-language status and server-side paginated room search.
- Expert mode already exists and persists; evolve it into a detail preference rather than implementing a second product.
- Controls already wait for server acknowledgement; retain that trust property.
- Citation expansion already fetches exact stored passages and records verification mode; extend rather than replace it.
- Markdown sanitization and escaped inspector output should remain invariant during redesign.
- Virtualization and bounded selection options address real scale; retain scale protection while improving accessibility.
- Standing preserves sample sizes, unknowns and separate axes rather than a misleading composite score.
- Existing fake-mode E2E and integration infrastructure provides the foundation for deterministic journey tests.

## 3. Product diagnosis

The current UI partially translates names while leaving the underlying operator workflow exposed. Discussions and Participants coexist with agent IDs, activations, framing actors, epochs, raw capability reports and many social panels. Renaming alone does not remove the need to understand the internal architecture.

The first-use journey crosses Models -> API-only profile creation -> Participants -> Discussion wizard. The central reading surface is also an administrative surface. Results depend on transient run tracking. Error handling sometimes makes unavailable data look like waiting, empty data or an enabled system.

The target should answer four questions immediately:

1. What is this discussion trying to resolve?
2. What is happening, and can I trust that status?
3. What needs my attention or decision?
4. What evidence and results can I inspect or export?

## 4. Frontend findings register

### U01 [P1] First-use setup has an API-only dead end

Evidence: `frontend/src/routes/Models.tsx; Agents.tsx`.

Observed behavior: Models has no profile-creation journey; Agents explicitly tells an operator with no profiles to POST to the API. New participants silently use the first profile.

Recommendation: Add guided model connection, explicit profile/version selection, compatibility status and a complete browser-only setup path. Never make an arbitrary first profile the invisible default.

Acceptance: An empty installation can reach a first fake-mode discussion entirely through the browser; invalid endpoints and missing capabilities have actionable recovery.

### U02 [P1] Wizard mutation failures can be invisible

Evidence: `frontend/src/routes/RoomWizard.tsx: createMut, frameMut, startMut, extractIssues`.

Observed behavior: Create errors are reduced to extractable composition issues; generic errors can disappear. Frame and start mutation errors are not rendered.

Recommendation: Render persistent mutation errors beside the action, with field links, retry and preserved input. Distinguish rejected requests, connection failure and uncertain outcomes.

Acceptance: Create/frame/start failures each remain visible, preserve all input and permit a safe retry without duplicate rooms or runs.

### U03 [P1] Wizard selection and server validation can get stuck

Evidence: `frontend/src/routes/RoomWizard.tsx: issues, setMember, agentOptions`.

Observed behavior: serverIssues overrides fresh local validation and is not reset when a member is edited. One shared agent search changes all capped select option lists without preserving selected options.

Recommendation: Invalidate server field errors when their inputs change; retain selected options independently of search; use per-seat searchable participant pickers.

Acceptance: Correcting a server-rejected member configuration re-enables progression; changing one search never hides existing selections.

### U04 [P2] Creation is not a resumable coherent task

Evidence: `frontend/src/routes/RoomWizard.tsx`.

Observed behavior: The UI promises three steps but creates the room before collecting the goal; both goal and run sections are numbered 3. Draft state is local, mode changes reset members, and editing a previously saved goal does not invalidate frameMut.isSuccess.

Recommendation: Use Question -> Team -> Limits and review, with explicit Save draft / Start actions. Preserve draft state and completed server IDs; warn on destructive mode changes; prevent launching with unsaved goal changes.

Acceptance: Refresh or navigation can resume safely; a changed goal must be saved or reverted before launch; the review shows exactly what will run.

### U05 [P1] Completed results are not reliably rediscoverable after reload

Evidence: `frontend/src/routes/RoomDetail.tsx: lastRunIdRef, notebookRunId`.

Observed behavior: The notebook points to active_run_id or an in-memory ref. A completed room whose active_run_id is cleared cannot recover the last run from this component after a fresh load.

Recommendation: Add authoritative room run history/latest-result metadata, stable run URLs and a run selector; load a completed result without prior client memory.

Acceptance: A bookmarked completed room and a browser restart both reopen the correct result, with access to previous runs.

### U06 [P1] Result errors are presented as ordinary waiting

Evidence: `frontend/src/components/SynthesisNotebook.tsx`.

Observed behavior: When query data is undefined, all states render no synthesis yet, including query errors; polling continues while data is absent.

Recommendation: Distinguish generating, waiting for closure, stopped without result, authorization expiry, offline, unavailable and failed states. Expose bounded retries and recovery actions.

Acceptance: Expected pending responses show waiting; 401, 404, server errors and transport failures show distinct truthful states.

### U07 [P2] The discussion page mixes too many jobs

Evidence: `frontend/src/routes/RoomDetail.tsx; components/forum-console/ForumConsole.tsx`.

Observed behavior: Default open-forum rendering mounts conversation, console, graph, norms, moderation, standing, roles and dynamics together; the composer appears after these panels. Expert mode hides some raw surfaces but not most governance panels.

Recommendation: Use persistent room header and local navigation: Overview, Conversation, Evidence, Results, Participants, Activity, plus conditional Governance. Keep diagnostics reachable without making them the reading surface.

Acceptance: Reading and posting require no navigation through unrelated administrative panels; deep links preserve the selected view.

### U08 [P1] Safety-relevant state is hidden or inferred from missing data

Evidence: `frontend/src/routes/RoomDetail.tsx; SystemSettings.tsx; components/GlobalControls.tsx`.

Observed behavior: Connection/cursor status is Expert-only, and budgets/run summary are hidden in plain mode. Missing global-state data defaults to not held; Settings can announce Scheduling enabled before the query has succeeded.

Recommendation: Always show connection freshness, acknowledged execution state, blocker reason, resource limit warnings and recovery action. Represent unknown separately from false.

Acceptance: Disconnects and failed global-state queries never appear as healthy or scheduling enabled; state changes use accessible status messaging.

### U09 [P2] Controls are technically correct but poorly explained

Evidence: `frontend/src/components/ControlRail.tsx; GlobalControls.tsx`.

Observed behavior: Pause/Step/Resume/Stop use raw terms; disabled explanations depend on title attributes; acknowledgements expose epochs. Global actions read Kill and Release without scope in the visible label.

Recommendation: Use Pause discussion, Run one work unit, Resume discussion, Stop discussion; show contextual help and durable explanations. Label the global action Stop all discussions and explain that releasing the hold does not itself restart stopped work. Preserve immediate emergency access.

Acceptance: A keyboard-only operator can discover why an action is disabled and distinguish room stop, global stop and hold release.

### U10 [P1] Connection failure is mistaken for a sign-in requirement

Evidence: `frontend/src/routes/App.tsx: AppLayout session bootstrap`.

Observed behavior: ensureSession rejection sets authed=false, sending network/server failures to the same sign-in card as invalid authentication. Initial authed state is not a shared session-expiry lifecycle.

Recommendation: Introduce a session/connection state model with connecting, authenticated, expired, offline and server-unavailable states. Preserve location and drafts during reauthentication; never persist the operator token.

Acceptance: Offline boot shows connection recovery, not a misleading credential rejection; an expired session can be renewed without losing work.

### U11 [P1] Evidence and stance colors can reverse meaning

Evidence: `frontend/src/components/ClaimLedger.tsx: statusKind; frontend/src/lib/plain.ts: stanceTone`.

Observed behavior: The first positive regex matches support inside unsupported/not_supported and verified inside unverified; stanceTone matches agree inside disagree. Exact-pattern offline probes confirm these branches.

Recommendation: Replace substring matching with exhaustive mappings of structured enums and an explicit unknown state. Free-form stance text should remain unclassified unless supported by a structured position. Keep text as well as color.

Acceptance: unsupported/unverified never get positive status tone; disagree never gets agreement tone; unknown strings remain neutral and readable.

### U12 [P2] Load more replaces the claim page

Evidence: `frontend/src/components/ClaimLedger.tsx: cursor, page, items`.

Observed behavior: A single useQuery changes cursor and replaces items, while the button says Load more and offers no previous-page navigation.

Recommendation: Either append through useInfiniteQuery or use honest Next/Previous pagination with page context. Preserve expanded claims and scroll position.

Acceptance: The first 50 claims remain reachable after advancing; button behavior matches its label; back navigation restores context.

### U13 [P2] Evidence reading requires decoding IDs and losing context

Evidence: `frontend/src/components/forum/Forum.tsx; ClaimLedger.tsx`.

Observed behavior: Posts render author identifiers, reply targets are shortened code without a jump action, and thread selection is local state. Citations expand exact passages, but claim evidence rows expose passage fragments without equivalent drill-down.

Recommendation: Resolve author names and roles, add stable thread/post/claim/passage URLs and back-links, implement an evidence inspector, and show source title/date/version and quote-match scope. Preserve the existing stored-passage provenance.

Acceptance: A user can go claim -> passage -> source metadata -> originating post and return without losing reading position.

### U14 [P1] Keyboard access needs repair, not only ARIA additions

Evidence: `frontend/src/styles.css focus rules; components/SdxStanding.tsx`.

Observed behavior: The inspected CSS removes outlines from buttons and tabindex elements after declaring a global focus rule, requiring a computed-style audit of later overrides. Standing detail opens from a clickable tr with no keyboard equivalent.

Recommendation: Restore consistent focus-visible indicators; use a real expansion button in table rows; add skip navigation, route focus handling and appropriate focus return. Verify computed styles across all control classes.

Acceptance: Every actionable element works without a pointer and has visible unobscured focus; standing detail has a named keyboard-operable control.

### U15 [P1] Several controls lack durable accessible labels

Evidence: `frontend/src/routes/RoomWizard.tsx; components/forum-console/ForumConsole.tsx; routes/RoomDetail.tsx`.

Observed behavior: Wizard table selects/stance fields lack per-control labels; remove buttons use a symbol; many proposal inputs rely on placeholder text; the operator textarea has no explicit label.

Recommendation: Use Field primitives with stable ids, visible labels, descriptions, validation associations and named row actions; group related controls with fieldsets.

Acceptance: Accessible-name checks identify each participant/role/stance field by row context; proposal and composer controls have meaningful persistent names.

### U16 [P2] Faint placeholder token has insufficient contrast

Evidence: `frontend/src/styles.css: --faint, placeholder rules`.

Observed behavior: Offline WCAG calculations yield 2.89:1 for #535c68 on #0a0c10 and 2.68:1 on #12161c. Other inspected primary/secondary/muted token pairs pass 4.5:1 on those backgrounds.

Recommendation: Raise placeholder contrast to at least 4.5:1 where normal text requirements apply; do not use placeholder text instead of labels. Validate actual composites and all states in-browser.

Acceptance: Normal-sized placeholders meet the target in both themes and interaction states; disabled/decorative exceptions are handled deliberately.

### U17 [P2] Small-screen usability requires task-level reflow

Evidence: `frontend/src/styles.css: nav, card, tables; routes/App.tsx`.

Observed behavior: The inspected header is a dense fixed-height flex row with nav, expert toggle, build, GPU and global controls. Generic card overflow handles wide tables but is not a task-specific responsive design. The stylesheet response was truncated.

Recommendation: Build a responsive shell, compact status drawer and single-column forms; retain an always-reachable emergency action. Reflow ordinary content at 320 CSS pixels and reserve horizontal scrolling for genuinely two-dimensional data.

Acceptance: At narrow width and 400% desktop zoom, primary actions and focus remain reachable without page-level two-dimensional scrolling; verify later CSS overrides before declaring failures.

### U18 [P2] Virtualization needs an accessible navigation strategy

Evidence: `frontend/src/components/VirtualList.tsx; routes/Agents.tsx; Activity.tsx`.

Observed behavior: Only visible rows plus overscan are mounted; fixed row heights are 32/28 pixels in the inspected callers. The component has no list/table semantics, focus-preservation strategy or accessible paging fallback.

Recommendation: Prefer accessible server pagination for selection tables; where virtualization remains, preserve focused rows, support keyboard scroll/navigation, provide total/position semantics and test enlarged text.

Acceptance: All rows remain reachable without wheel input; filtering resets/clamps scroll; text enlargement does not overlap or hide controls.

### U19 [P2] Capability jobs expose acceptance but not a full lifecycle

Evidence: `frontend/src/routes/Models.tsx: ProfileRow`.

Observed behavior: The request button is disabled only while submission is pending, jobRef triggers list polling but is not cleared on completion, and acceptance text emphasizes HTTP/job internals.

Recommendation: Track accepted/queued/waiting-for-authorized-worker/running/completed/failed status through an authoritative job endpoint; suppress accidental duplicate submissions and stop polling at terminal state.

Acceptance: A delayed worker produces a clear waiting reason; completion stops polling; failures offer a relevant next action.

### U20 [P2] Participant editing has surprising input semantics

Evidence: `frontend/src/routes/AgentDetail.tsx`.

Observed behavior: Display name is trimmed on every keystroke and empty input becomes null, reverting to the old value. Instructions display an empty replacement field rather than current content; profile options may lose the current value because retention uses only edited local state.

Recommendation: Keep raw local input until validation/submission, show current instructions or a deliberate replacement flow with diff, preserve selected profile version, and provide dirty-state/save/conflict handling.

Acceptance: Spaces can be typed naturally; existing instructions are inspectable; instruction conflict recovery retains edits; selected profile stays visible.

### U21 [P2] Social workflows require raw identifiers and ambiguous acting identity

Evidence: `frontend/src/components/SdxRoles.tsx; SdxStanding.tsx; forum-console/ForumConsole.tsx`.

Observed behavior: Role assignment requests agent_id and ratings request post id. Proposal/voting actions default an acting member without an explicit user-level explanation of operator-on-behalf-of-member attribution.

Recommendation: Use entity pickers and contextual actions from the participant/post; visibly state actor, target and audit attribution. Separate protocol role, social duty and model identity in the presentation.

Acceptance: Users never need to copy internal IDs for routine actions; operator interventions cannot be mistaken for autonomous participant actions.

### U22 [P1] Some mutations allow repeated submission while pending

Evidence: `frontend/src/routes/RoomDetail.tsx: OperatorComposer; components/forum-console/ForumConsole.tsx: CreateProposalForm; components/SdxRoles.tsx`.

Observed behavior: Composer tracks sending but does not disable its buttons. Proposal creation and role actions use async handlers without a pending guard in the inspected paths.

Recommendation: Use shared mutation action primitives with immediate pending guards, stable action identities across retries, preserved drafts and explicit uncertain-outcome handling. Do not rely solely on UI disabling for deduplication.

Acceptance: Rapid clicks and delayed responses create one intended action; retries resolve the existing action rather than silently duplicating it.

### U23 [P2] Activity history can appear complete when it is partial

Evidence: `frontend/src/routes/Activity.tsx`.

Observed behavior: Backfill stops after 50 pages of 500 events; errors are swallowed. Activation metadata is requested with limit 500, and the UI has no backfill progress/completeness state. The stream cache is read imperatively.

Recommendation: Expose loaded range, backfill status, truncation and retry; add explicit pagination beyond the cap and reactive cache subscriptions; separate live activity from historical coverage.

Acceptance: Large rooms and failed history requests never claim a complete timeline; missing metadata is visible and recoverable.

### U24 [P2] Test gates need usability outcomes and accessibility assertions

Evidence: `frontend/src/routes/RoomWizard.test.tsx; e2e/tests/t51-visual-language.spec.ts; prior A08`.

Observed behavior: Inspected wizard tests cover composition and happy progression but not mutation-failure recovery. The visual-language tests cover expert persistence and toast lifecycle, not rendered contrast, keyboard completion or responsive layouts. Other E2E categories exist but were not all inspected or executed.

Recommendation: Add semantic query tests, automated accessibility scans, keyboard-only journeys, narrow/zoom layouts, error/expiry/reload scenarios and task-based usability sessions. Keep explicitly authorized live suites separate.

Acceptance: CI exercises first-use setup, failed launch recovery, completed-result reload, evidence navigation and keyboard operation with deterministic fake fixtures.

### U25 [P1] Named deep links do not select their promised content

Evidence: `frontend/src/routes/router.tsx; routes/RoomDetail.tsx`.

Observed behavior: Evidence, notebook, forum and dynamics routes all render the same RoomDetail without selecting a section. Evidence is additionally hidden when Expert mode is off.

Recommendation: Use nested routes or a route-derived view state; evidence/results links must reveal the relevant view regardless of detail preference. Preserve query parameters and back-button behavior.

Acceptance: Opening /evidence in plain mode immediately exposes evidence; /notebook opens results; the browser back button restores the prior view.

### U26 [P1] A render crash removes the operator shell and overpromises recovery

Evidence: `frontend/src/components/AppErrorBoundary.tsx; routes/App.tsx`.

Observed behavior: The app-level boundary replaces the whole application with a reload card, so navigation/global controls inside it disappear. It asserts Your data is safe and reloading will recover the session although drafts are component-local and session validity is not guaranteed.

Recommendation: Keep a minimal resilient shell and emergency control path outside route/widget boundaries; isolate optional panels. Use precise recovery copy distinguishing committed data from potentially unsaved drafts, and offer draft recovery where implemented.

Acceptance: A malformed optional panel cannot remove emergency access or crash the discussion; recovery messaging never guarantees unsaved data or session preservation.

## 5. Proposed information architecture

### Application shell

Primary navigation: Discussions; Participants; Models; System. Avoid adding top-level destinations for every backend subsystem. Provide global search/command navigation as a later power-user enhancement, not a prerequisite for basic use.

The shell should contain:

- Global connection state with last successful synchronization.
- Global system status and an always-reachable Stop all discussions action.
- A compact system-health disclosure rather than permanently expanded GPU metrics.
- A persisted Detailed view preference replacing the socially loaded Expert on/off wording.
- Semantic main landmark, skip link, route title/focus management and responsive navigation.

Use a persistent hold banner that explains why new work is blocked and offers the authorized recovery action. Unknown global state must remain unknown, not become Scheduling enabled. Releasing a scheduling hold must not be presented as restarting stopped work.

### Discussion workspace

Header: title, concise objective, mode, selected run, acknowledged state, current work/blocker, last update and primary action. Keep IDs, epochs and raw phase enums in detail disclosures.

Local views:

| View | Primary job | Content |
|---|---|---|
| Overview | Understand and decide | Objective, readiness, current work, attention items, latest result |
| Conversation | Read and intervene | Thread navigation, readable posts, reply context, adjacent composer |
| Evidence | Inspect support | Claims, objections, sources, exact passages, source metadata |
| Results | Review outcomes | Complete/partial state, findings, disagreement, gaps, next tasks, run history |
| Participants | Understand the team | Names, protocol roles, model/profile identity, permissions and current activity |
| Activity | Diagnose execution | Human summaries first; raw events, exact contexts and physical attempts on demand |
| Governance | Manage optional social dynamics | Proposals, ballots, norms, moderation, social duties and standing; shown when relevant |

Evidence and Results should not require Detailed view. They are the purpose of research, not debugging internals. Mount expensive optional panels on demand where safe; important alerts should still be summarized in the header/Overview.

Suggested nested routes are proposals, not existing API commitments:

- /rooms/:roomId/overview
- /rooms/:roomId/conversation?thread=:id&post=:id
- /rooms/:roomId/evidence?claim=:id&passage=:id
- /rooms/:roomId/results?run=:id
- /rooms/:roomId/participants
- /rooms/:roomId/activity
- /rooms/:roomId/governance

Keep aliases from current routes so bookmarks and automation continue to work. A route must actually select/reveal its named view; it must not merely render the same long page.

### Workspace sketch

```text
Agora   Discussions  Participants  Models  System        Connected  Stop all

Discussion title                          Run history   [Pause] [Stop]
Question being investigated
Researching sources · last confirmed update 6 seconds ago
Attention: one source fetch failed [Review]

Overview  Conversation  Evidence  Results  Participants  Activity

[thread list] [readable discussion / claims / result] [optional evidence panel]
              [composer adjacent to the conversation]
```

This sketch defines hierarchy, not a rendered mockup. On narrow screens, use one content column and a full-screen or stacked inspector. Preserve the originating scroll/focus position when dismissing it.

## 6. Redesigned user journeys

### First use

1. Show an actionable readiness checklist, distinguishing fake/demo mode from authorized live mode.
2. Connect an existing model endpoint through a form; let the operator name the profile and inspect the exact version.
3. Explain capability testing: it performs authorized work, may wait for a worker, and can fail or remain untested. Do not equate Saved with Ready.
4. Create/select participants with explicit model assignment. If templates are offered, show the proposed names/roles and do not silently create live work.
5. Start a first discussion from a clear template or blank question.

No ordinary step should instruct the user to POST JSON or copy an internal UUID. Preserve manual/API workflows as an advanced alternative.

### Discussion creation

Use Question -> Team -> Limits and review.

Question: single authoritative objective, optional scope, desired output and constraints. Topic/title metadata must not be confused with the actual model-visible charter.

Team: role-based templates, per-seat participant search and visible model/capability readiness. Distinguish an AI participant, its model, its protocol role and its optional social duty.

Limits and review: named presets can be offered only when backed by measured, versioned budgets. Show exact wall/token/activation ceilings in a disclosure; never invent completion-time or energy estimates. Review the objective, team, permissions, effective ceilings and mode before launching.

Use explicit Save draft and Start discussion actions. Existing multi-request create/frame/start behavior must be resumable and idempotent rather than appearing atomic when it is not. Preserve the committed room ID after partial success. If goal text is edited after saving, mark it unsaved and require save/revert before start.

### Monitoring and intervention

The normal view should show working, waiting, paused, stopping, stopped, completed, failed and unknown/stale as distinct states, with current blocker and a relevant action. Avoid percentages when the remaining research work is not measurable.

A useful status sentence is data-backed: Waiting for the inference slot; Paused by you; Worker unavailable; Checking sources. Do not manufacture a natural-language narrative from absent telemetry. Use last confirmed update rather than claiming real-time health from cached state.

Keep the composer beside the conversation. Explain Add note versus Request response: whether the command merely records text or can schedule additional work. Disable duplicate submission while pending and retain text on failure or uncertain outcomes.

### Results and evidence

Results must survive reload, session renewal and process restart. Provide run history and stable result links. Separate Result generation pending, Partial result, No result produced and Failed to load result.

Within evidence review, distinguish:

- Quote matched stored passage.
- Source metadata/provenance.
- Claim supported by an assessment.
- Independent factual correctness, which is not guaranteed by a quote match or model verdict.

Show a claim alongside exact supporting/contradicting passages and objection history. Reuse the passage inspector from both post citations and claim evidence. Offer stable post/thread/source links and explicit private-draft badges. Results export should state selected run, completeness and provenance; do not imply export UI already exists.

### Recovery

Use one error presentation model: what failed, whether the intended action committed, what remains safe, and the next valid action. Preserve drafts where safe. Do not persist tokens or indiscriminately persist potentially sensitive research content; make draft-storage policy explicit.

Connection failure is not invalid credentials. Missing data is not zero. Unknown hold status is not scheduling enabled. A failed result request is not ordinary generation delay. A crashed optional panel should not remove global emergency controls.

## 7. Accessibility and visual design

### Verification targets

Use WCAG 2.2 AA as the implementation target, not a compliance claim. The W3C standard specifies 4.5:1 normal-text contrast, visible keyboard focus, reflow at the equivalent of 320 CSS pixels, and programmatically determinable status messages. Target-size minimum is 24 by 24 CSS pixels subject to exceptions; adopt roughly 40–44 pixels for comfortable primary controls where practical, without calling 44 pixels an AA requirement.

Sources: W3C WCAG 2.2, https://www.w3.org/TR/WCAG22/ ; quick reference, https://www.w3.org/WAI/WCAG22/quickref/ .

Modal inspectors require actual focus containment, Escape behavior and focus return; nonmodal inspectors must not claim aria-modal. If ARIA tabs are chosen, implement arrow-key/activation behavior. Alternatively, use ordinary route links with aria-current rather than styling links as incomplete ARIA widgets.

Sources: W3C APG dialog pattern, https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/ ; tabs pattern, https://www.w3.org/WAI/ARIA/apg/patterns/tabs/ .

### Offline contrast results

These are calculations on inspected solid tokens, not measured rendered composites:

| Token | On #0a0c10 | On #12161c | Normal-text 4.5:1 target |
|---|---:|---:|---|
| fg #e8ecf2 | 16.51 | 15.30 | Pass |
| fg-2 #a8b1bd | 9.03 | 8.37 | Pass |
| muted #79828e | 5.03 | 4.66 | Pass |
| faint #535c68 | 2.89 | 2.68 | Below target |

The existing palette is not generally low-contrast. Fix the specific faint token and test overlays, opacity, hover, disabled states and remaining backgrounds before making broader claims.

### Visual direction

Keep the existing dark-first, restrained surfaces, Inter/JetBrains typography and semantic color approach. Add a light/system option and a comfortable/compact density preference as user-controlled enhancements. Use 15–16 pixel body text and a 60–80 character reading measure as initial design hypotheses to validate, not universal accessibility rules.

Use typography and spacing to separate the research narrative from instrumentation. Build three clear layers: application chrome, primary research surface and optional inspector. Status color should reinforce explicit text, never substitute for it. Avoid repeated all-caps microheadings and tiny badges as the only hierarchy.

Purposeful motion should explain newly arrived content or changed state without moving the reading position. Provide a New posts available action rather than force-scrolling. Verify reduced-motion behavior across the complete stylesheet; the truncated source does not establish its absence. Do not add a 3D graph or animated background to the critical reading surface merely for spectacle.

### Shared component contracts

Introduce/reuse PageHeader, AsyncState, Field, EntityPicker, MutationAction, StatusBadge, ConnectionBanner, ResourceSummary, EvidenceInspector and ActionConfirmation. Exact names are illustrative.

- Field: visible label, description, error association and focus target.
- EntityPicker: selected-value retention, readable names, keyboard support and bounded/server search.
- MutationAction: pending guard, stable action identity, error/uncertain/success states and retry policy.
- StatusBadge: exhaustive enum mapping, unknown state and text label.
- AsyncState: loading, empty, disabled feature, forbidden, unavailable, stale and error are distinct.
- ResourceSummary: spent/reserved/remaining/uncertain semantics preserved; ordinary view shows meaningful limits and warnings, detailed view shows full accounting.

Keep current libraries unless an audited component demonstrably reduces accessibility risk. Do not introduce a second router, global state framework or large visual toolkit merely to reorganize screens.

## 8. Unified implementation roadmap

### Phase 0 — Trust and recovery hotfixes

Engineering: A01–A08 as applicable. Frontend: U02/U03/U05/U06/U08/U10/U11/U14/U15/U22/U25/U26. Split these into reviewable patches rather than a single 13-feature release.

Order within the patch train: status mapping and visible errors; safe pending guards; keyboard/label fixes; session/unknown state; stable result lookup/deep links; resilient shell. Browser and durable stop/budget fixes remain backend prerequisites for relevant UI claims.

Exit: focused offline regressions and full ordinary gates green; no unsupported status gets a positive badge; no failed start disappears; completed result reload works; emergency access survives optional-panel errors.

### Phase 1 — Coherent setup and creation

U01/U04/U19/U20 plus profile/capability backend support where needed. Deliver browser-only first use, explicit model choices, resumable creation, immutable launch review and authoritative job state.

Exit: from an empty disposable fake deployment, an operator completes setup and starts a discussion without opening a terminal; failure and refresh scenarios preserve the correct draft/server state.

### Phase 2 — Workspace and research navigation

U07/U09/U12/U13/U21/U25. Introduce nested room views behind a reversible UI flag; migrate current components rather than rewriting domain logic. Build shared passage inspection, readable names, contextual governance actions and run history.

Exit: Conversation/Evidence/Results are reachable by stable links, keyboard and back button; no routine action requires copying IDs; no primary action is buried beneath optional governance panels.

### Phase 3 — Responsive/accessibility/performance hardening

U16/U17/U18/U23/U24 and A11–A16 as relevant. Fix placeholder contrast, task-level reflow, virtual-list access, history completeness and performance instrumentation. Add accessibility and visual-state CI coverage.

Exit: manual keyboard and screen-reader sampling plus automated scans; narrow/zoom layouts pass the defined journeys; large fixture datasets remain responsive without silently truncating history.

### Phase 4 — Usability validation and visual refinement

Test with the operator and, where possible, several unfamiliar users. Measure problems, revise language/layout, and rerun. Do not report sample-size significance from a handful of sessions.

Track task completion, time to first useful discussion, wrong-model selections, recovery success, ability to explain current state, evidence-tracing success and accidental duplicate actions. Establish baselines before asserting percentage improvements.

No calendar estimates are promised: implementation duration depends on existing API support, migration constraints and regression results.

## 9. Cross-layer dependency map

| User-facing promise | Engineering dependency | Frontend work |
|---|---|---|
| Stop means no new work | A02/A05 durable lifecycle and fencing | U08/U09/U26 truthful controls and resilient shell |
| Accepted limits are real | A03/A07 launch/config fidelity | U04/U08 budget review and warnings |
| Live view is trustworthy | A04/A11/A12 cursor/reconnect/fanout | U08/U10/U23 freshness and completeness |
| Completed results stay available | A05/A09 durable IDs/artifacts | U05/U06/U25 result history and routes |
| Source retrieval is contained | A01 enforced browser networking | U13 accurate provenance and denial feedback |
| Ready means usable | A06/A14/A16 readiness/capability checks | U01/U19 exact profile/job readiness |
| Evidence presentation is honest | A15 metric definitions | U11/U13 correct labels and scope of verification |
| A tested image matches development | A08 production-path CI | U24 full journey/accessibility gates |

## 10. Regression and usability acceptance matrix

1. Empty installation -> connect model/profile -> participant -> first fake discussion, entirely in browser.
2. Invalid profile/endpoint -> clear diagnosis without a false Ready badge.
3. Create/frame/start fails -> persistent error, preserved draft and safe retry.
4. Saved goal is edited -> start requires save/revert; review matches actual launch.
5. Member search changes -> previous seat selections remain visible and valid.
6. Rejected server composition is corrected -> stale error no longer locks the form.
7. Completed discussion reloaded -> correct run/result appears without prior ref state.
8. /evidence and /notebook opened in plain mode -> promised content is selected and visible.
9. Offline/expired session -> distinguish states; restore location/draft on successful recovery.
10. Global-state request fails -> Unknown, not Scheduling enabled.
11. Rapid duplicate clicks -> one intended message/proposal/role action, with stable retry identity.
12. unsupported/not_supported/unverified/disagree -> never positive semantic tone.
13. Quote-match badge -> explicitly describes passage matching, not truth certification.
14. Keyboard-only -> setup, creation, controls, evidence, standing expansion and back navigation.
15. Narrow 320 CSS pixel layout and desktop 400% zoom -> primary workflow reflows without loss; inspect exceptions deliberately.
16. Virtual list -> all rows reachable, filter scroll resets, focused row remains operable, enlarged text remains readable.
17. Large claim ledger -> earlier items remain reachable after Load more.
18. Large activity history -> completeness and backfill failure are visible; continuation exists beyond caps.
19. Capability job queued/running/failed/completed -> appropriate state, no uncontrolled resubmission, polling stops on completion.
20. Optional panel render throws -> shell and emergency access remain available, recovery copy is accurate.
21. Packet/stream/open failures -> replay restores contiguous events; stale UI is visibly stale.
22. Stop during active model work -> durable worker behavior and UI acknowledgement agree.

Proposed CI additions: semantic component queries, accessibility scan integration (new dev dependency if selected), deterministic Playwright journey fixtures, desktop/narrow screenshots, keyboard paths, reload/auth/network fault scenarios and generated API-contract drift checks. Automated accessibility scanning supplements, not replaces, keyboard/screen-reader review. Existing live tests remain authorization-gated.

## 11. Original engineering audit retained for context

The following material is the original source-audit report, preserved at its original snapshot. Its evidence limits still apply. New frontend detail above supplements it; no statement here means the old findings were fixed or re-tested.

---

# Agora multi-pass static audit and improvement plan

## Executive summary

Snapshot: `7378d32fb888be0fa7d0680e8032177954f8e2d7`, obtained through the authenticated GitHub connector. Read-only inspection; no repository changes, live model calls, migrations, secret scanning, test-suite execution or deployed-container inspection.

The transactional core is worth keeping. Prioritize security-boundary correctness, a durable launch lifecycle, configuration fidelity and end-to-end verification before additional agents or larger experiments. This is a multi-pass, risk-directed static audit, not an exhaustive every-file or runtime certification. Some large source responses were truncated, notably mutations.py, debate_session.py and STATUS.md; claims about those files are limited to visible portions.

Passes: repository inventory and historical-audit reconciliation; security and network boundaries; launch/run/budget contract tracing; event delivery and database concurrency; CI/test/deployment fidelity; metrics and maintainability.

Source evidence below uses repository paths and symbols at the pinned commit. P1 means address before relying on the affected feature for unattended work; P2 means next hardening cycle. No demonstrated externally exploitable P0 is claimed.

## Preserve these strengths

- MutationService atomically combines domain changes, room sequence allocation, effect receipts, outbox records and notification hints.
- InferenceGate uses dedicated PostgreSQL advisory-lock connections rather than a process-only semaphore.
- Streaming treats the event table as authority and notifications as hints, and bounds subscriber queues.
- Authentication separates bearer credentials from browser session cookies and checks hosts and state-changing request origins.
- Evaluation functions separate collection from pure computation and explicitly distinguish ledger support labels from objective correctness.
- Real integration, crash/recovery and restore test categories already exist. Expand their automated execution instead of replacing them.

## Detailed findings

### A01 [P1] Browser transport does not enforce its validated network destination

Source: `backend/src/agora/tools/browser_fetch.py: BrowserFetcher.fetch, _render, default_chromium`.

Evidence: The resolved address is recorded as connected_to but is not passed to Chromium. page.goto receives the original URL; no request interception or destination-enforcing proxy is installed. Redirects and subresources are not address-validated here.

Improvement: Keep browser mode disabled until an isolated destination-enforcing proxy/network boundary covers every browser connection, and validate actual destination telemetry. Add controlled redirect, subresource, DNS-change, environment-isolation and resource-cap tests.

Confidence / limitation: Confirmed static implementation gap; actual deployment exposure depends on enabling browser mode.

### A02 [P1] Stopping a driver is not stopping its debate run

Source: `backend/src/agora/api/operator.py: debate_stop, _kill_debate_driver; ops/research/debate_session.py: _open_session, _stop`.

Evidence: The stop endpoint signals the API child process group and immediately marks the record stopped. The driver creates durable runs executed by the separate worker. No durable room/run stop is issued by the endpoint.

Improvement: Persist room_id/run_id on the launch. Fence/cancel the durable run first, terminate and reap the driver second, and only report stopped after confirmation or expose stopping/stop_failed.

Confidence / limitation: Confirmed endpoint behavior; residual worker activity needs an isolated integration test.

### A03 [P1] Accepted budget ceilings are not faithfully transmitted to the driver

Source: `backend/src/agora/api/operator.py: _spawn_debate_driver; ops/research/debate_session.py: SESSION_TOKENS, DEEP_*, _ceilings`.

Evidence: The API exports AGORA_DEBATE_SESSION_TOKENS, but SESSION_TOKENS is fixed at 5,000,000. Deep mode reads AGORA_DEBATE_DEEP_* while the API exports SESSION_* variables.

Improvement: Use one versioned launch manifest shared by API and driver. Assert that requested, accepted, driver-effective and persisted run ceilings match for every arm.

Confidence / limitation: Confirmed cross-file contract mismatch.

### A04 [P1] Frontend advances its contiguous cursor across missing events

Source: `frontend/src/api/stream-state.ts: feedFrame`.

Evidence: A jump of up to REORDER_WINDOW is accepted; skipped sequence numbers are marked seen. A later missing event is rejected as a duplicate because its sequence is below lastSeq.

Improvement: With the ordered-server contract, require seq == lastSeq + 1 and replay on any gap. Alternatively buffer out-of-order frames without advancing the contiguous cursor.

Confidence / limitation: Confirmed reducer behavior; normal ordered transport may mask the defect.

### A05 [P1] Launch admission is neither durable nor idempotent

Source: `backend/src/agora/services/operator_debate.py: LaunchRegistry, launch, validate_launch; backend/src/agora/api/operator.py: debate`.

Evidence: Launch IDs equal motion-arm, dictionary registration overwrites an existing record, spawning happens before registration, and backlog checking does not reserve anything. Registry state disappears on restart.

Improvement: Create durable unique launch IDs, scoped idempotency receipts, transactional reservations, and an outbox/supervisor handoff. Reconcile startup state.

Confidence / limitation: Confirmed design gap; concurrent admission should be tested across processes.

### A06 [P1] Readiness database probe cannot run correctly in the async route

Source: `backend/src/agora/main.py: health, _probe_database`.

Evidence: The async handler invokes a synchronous helper that creates an event loop and calls run_until_complete in the already-running event-loop thread. Exceptions become unreachable. The connection arguments also omit the DSN password.

Improvement: Use an awaited bounded SELECT 1 through the app engine, expose actual readiness separately from liveness, and test reachable and unreachable authenticated databases.

Confidence / limitation: Confirmed static call-path defect; no repository runtime execution performed.

### A07 [P1] Durable deployment flags are overridden by inline Compose values

Source: `deploy/.env.deploy; deploy/compose.app.yaml: worker.environment`.

Evidence: env_file sets salvage flags true and search fallbacks degoog,openserp, but inline ${VAR:-false} and ${VAR:-} values override them when interpolation inputs are absent.

Improvement: Choose one configuration source. Validate resolved Compose configuration under a scrubbed environment and produce an allowlisted redacted effective-config manifest.

Confidence / limitation: Confirmed conflicting configuration definitions.

### A08 [P1] Pull-request CI does not verify the production path

Source: `.github/workflows/check.yml; frontend/package.json; deploy/Dockerfile`.

Evidence: CI runs unit tests but not the integration tree or packaged image smoke tests. Frontend CI omits pnpm build. CI requests pnpm 10 while package.json and Dockerfile pin 12.21.0; Node is 22 in CI and 20 in Docker. Backend commands omit frozen-lock enforcement.

Improvement: Align toolchains, use frozen dependency resolution, run frontend build and offline DB integration tests, and build/smoke-test the packaged image. Pin actions and mutable dependency images.

Confidence / limitation: Confirmed workflow/configuration mismatch; current Actions run results were not inspected.

### A09 [P2] Launcher filesystem and child lifecycle are insufficiently constrained

Source: `backend/src/agora/api/operator.py: DebateRequest, _spawn_debate_driver; backend/src/agora/services/operator_debate.py: LaunchRecord`.

Evidence: Motion IDs enter predictable /tmp paths without a slug constraint. Driver stdout/stderr are discarded, Popen handles are not retained, status has no completion monitor, and accepted out_dir is not used by the spawn implementation.

Improvement: Use server-generated per-launch directories, bounded payloads, typed immutable request manifests, persistent artifacts, child reaping and exit-code monitoring. Never accept arbitrary filesystem paths.

Confidence / limitation: Confirmed static behavior; endpoint is operator-authenticated, so this is not an anonymous write claim.

### A10 [P2] Attached/detached launch policy is not implemented by a supervisor

Source: `backend/src/agora/services/operator_debate.py: disconnect_action; backend/src/agora/api/operator.py`.

Evidence: disconnect_action returns a string but the launch endpoint does not wire it to a heartbeat, lease, disconnect watcher or supervisor.

Improvement: Define ownership through a renewable operator lease, not the lifetime of a POST connection. Persist lease expiry and reconcile attached launches on restart.

Confidence / limitation: Confirmed missing integration in the inspected launch path.

### A11 [P2] Broadcaster recovery performs unbounded historical work

Source: `backend/src/agora/services/streaming.py: _poll_room, register, unregister`.

Evidence: A fresh tracked room starts at sequence zero. Polling selects full Event rows without LIMIT and emits a hint for every historical row into queues capped at 100.

Improvement: Poll a high-water mark or latest sequence and emit one coalesced wake hint. Bound any historical scan; clients should replay authoritative events in bounded pages.

Confidence / limitation: Confirmed implementation; operational impact depends on room history and consumer scheduling.

### A12 [P2] SSE transport errors can escape the reconnect machinery

Source: `frontend/src/api/room-stream.ts: runRoomStream; frontend/src/api/useRoomStream.ts`.

Evidence: Initial and reconnect openStream calls can reject outside the body-read try/catch. The hook discards the returned promise without a rejection handler. Malformed JSON is replaced with an empty payload that can still advance the cursor.

Improvement: Use one iterative abort-aware connection loop enclosing open/read/close, explicit authentication states, validated envelopes and cursor advancement only after successful validation.

Confidence / limitation: Confirmed code paths; test with rejected initial fetch and malformed frames.

### A13 [P2] Every normal room mutation takes the same exclusive singleton lock

Source: `backend/src/agora/services/mutations.py: _lock_canonical, execute_multi_room`.

Evidence: Every normal mutation first locks the same system_state row FOR UPDATE, serializing otherwise independent rooms. Config-scoped mutations take no canonical locks before receipt lookup.

Improvement: Measure wait time first. Preserve kill/hold linearization while considering shared/exclusive control locks or another proven fence. Make config receipt races converge to the original result rather than uniqueness errors.

Confidence / limitation: Confirmed lock structure; performance magnitude and config-race handling need runtime tests.

### A14 [P2] Preflight proves endpoint history rather than exact requested capability

Source: `backend/src/agora/services/operator_preflight.py: run_transport_preflight; backend/src/agora/api/operator.py: debate`.

Evidence: Usable reports are counted across all profile versions at the endpoint. pvid_usable supplied to launch means merely that the requested version exists. The route takes worker URL from API settings.

Improvement: Keep transport preflight explicit, but separately check the requested PVID, capability family and current runtime fingerprint. Get worker identity/configuration from a worker heartbeat.

Confidence / limitation: Confirmed scope of these checks; downstream activation gates may still reject safely.

### A15 [P2] Some research metrics do not measure their labels

Source: `backend/src/agora/eval/metrics.py: compute_metrics`.

Evidence: Position diversity is distinct labels / stance count, so unanimity yields 1/n and falls as the same stance is repeated. Disagreement preservation is contested / all findings, without an original-disagreement denominator. Missing token values contribute zero to tokens_total.

Improvement: Version metric definitions; use normalized entropy for position diversity, a pre/post disagreement denominator for retention, and observed-token totals plus completeness flags for uncertain usage. Preserve raw counts.

Confidence / limitation: Confirmed formulas; interpretability and comparability issue, not a claim that every reported metric is invalid.

### A16 [P2] Startup readiness and authentication contracts need tightening

Source: `deploy/entrypoint.sh: wait_for_db; backend/src/agora/auth.py: origin_allowed; backend/src/agora/main.py: lifespan`.

Evidence: Startup queries pg_database but does not check the scalar result and does not connect to DBOS using its own DSN. Origin comparison drops scheme. API shutdown stops the broadcaster but does not explicitly dispose its engine.

Improvement: Probe both DSNs with SELECT 1, use full canonical origins, dispose app-owned resources, log degraded startup dependencies, and add positive readiness tests.

Confidence / limitation: Confirmed implementation details; deployment implications depend on topology.

## Implementation order and exit gates

### Stage 1: contain and correct

Keep browser rendering disabled until its network contract is enforced. Repair durable stop semantics, budget forwarding, contiguous SSE cursor handling, async health, and Compose source-of-truth conflicts. Exit only after focused offline regressions demonstrate the actual boundaries, not only mocked helpers.

### Stage 2: make launches durable

Add a durable launch record and idempotency receipt, transactional admission, a worker-owned launch supervisor and versioned request manifest. Suggested states: accepted -> starting -> running -> stopping -> stopped/completed/failed, with explicit recovery and failure reasons. Store run/room IDs, effective ceilings, owner lease, worker identity, timestamps and artifact locations. Preserve current DBOS recovery and control-epoch guarantees rather than building a parallel runtime.

### Stage 3: production-path verification

Align pnpm/Node across CI and image builds; freeze Python resolution. Run ordinary unit and PostgreSQL integration tests on pull requests, frontend production builds, image build/smoke tests and OpenAPI regeneration drift checks. Schedule fault/restore/browser-network suites against isolated disposable resources. Live model/net jobs remain explicitly operator-authorized.

### Stage 4: performance and measurement

Coalesce broadcaster hints, benchmark cross-room mutation contention, consider an API-scoped pool without changing DBOS loop ownership assumptions, and add metric definition/version/completeness metadata. Evaluate changes on frozen paired fixtures before costly live burns.

## Required regression scenarios

1. Browser cannot reach controlled denied destinations through redirects or subresources; actual connections match recorded policy decisions.
2. Concurrent identical launch requests return one durable launch and spawn once; changed payload with reused key conflicts.
3. API restarts preserve launch lookup and stop capability; early child exit becomes failed/completed and is reaped.
4. Stop fences the durable worker run and prevents additional inference, not just driver execution.
5. Every arm receives exactly the accepted wall/token/activation ceilings in its frozen run policy.
6. Reducer input 100 -> 102 -> 101 never permanently loses event 101 or advances the contiguous cursor across the gap.
7. Initial stream connection rejection and reconnect rejection both recover without unhandled promises; authentication expiry has an explicit state.
8. Large-room broadcaster polling remains bounded and does not enqueue a wake for each historical event.
9. Health reports reachable against a credential-required disposable database and unhealthy when it is unavailable.
10. Resolved Compose configuration under scrubbed interpolation inputs matches declared durable defaults.
11. Repeated identical stance labels do not change a distributional diversity metric merely by increasing sample size.
12. DBOS DSN missing/wrong credentials causes readiness failure rather than a false-ready result.

## Existing audit reconciliation

The earlier audit at docs/research/agora-audit-and-implementation-plan-2026-12-23.md used an older commit. Its no-CI finding is superseded by check.yml. STATUS.md now explicitly identifies itself as historical. Forage and OpenSERP healthcheck commands have been revised in Compose; deployed health was not checked here. Historical green test counts are not results of this audit. Preserve existing fixes rather than blindly replaying old findings.

## Limits and conclusion

Not verified: current Actions results, branch protection, dependency vulnerability advisories, repository-history secrets, full migration chain, restored-backup validity, production performance, external model quality, all workflow/controller logic, or visual accessibility/usability. No numerical readiness score is justified by this inspection alone.

The central improvement is to make the operational shell around the transactional core equally durable and testable: one launch contract, one configuration source, enforced network boundaries, truthful metrics, and verification of real process boundaries.


---

## Integrated conclusion

The highest-value improvement is not a new theme. It is a trustworthy path from question to evidence-backed result: complete browser setup, resumable creation, truthful state, durable stop/results, lossless event recovery and accessible interaction. Preserve deep instrumentation, but organize it behind task-oriented views and meaningful disclosure. Regenerate readiness claims only from observed gates; this report did not run the application or its suites.
