/**
 * Typed API client (spec §16). Loopback API at same-origin /api (Vite proxy → 8400).
 * Server state lives in TanStack Query; this module only does transport.
 *
 * Request/response shapes come from the generated OpenAPI types
 * (`generated/openapi.d.ts` — `components.schemas.*`), so a backend contract
 * change surfaces here as a type error at build time, not a runtime crash.
 */
import type { components } from "./generated/openapi";
import type { HealthStatus, RunSynthesis, VersionInfo } from "../lib/types";

export type Schemas = components["schemas"];

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string | null,
    message: string,
  ) {
    super(message);
  }
}

// --- stable error body: {code, message, details?} (wire contract) -------------
// The server's machine `message` (e.g. "early closure is denied: …") is the
// human-meaningful reason; surface it instead of a bare status string.
async function _errorFromResponse(
  r: Response,
  method: string,
  path: string,
): Promise<ApiError> {
  let code: string | null = null;
  let message: string | null = null;
  let detail: string | null = null;
  try {
    const body = (await r.json()) as {
      code?: string;
      message?: string;
      details?: unknown;
    };
    code = body.code ?? null;
    message = body.message ?? null;
    detail = body.details != null ? JSON.stringify(body.details) : null;
  } catch {
    code = null;
  }
  const serverMsg = message ? `: ${message}` : "";
  const detailSuffix = detail ? ` (${detail})` : "";
  return new ApiError(
    r.status,
    code,
    `${method} ${path} -> ${r.status}${serverMsg}${detailSuffix}`,
  );
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, {
    signal,
    headers: { accept: "application/json" },
  });
  if (!r.ok) throw await _errorFromResponse(r, "GET", path);
  return (await r.json()) as T;
}

async function postJson<TReq, TRes>(
  path: string,
  body: TReq | null,
  opts: { signal?: AbortSignal; idempotencyKey?: string } = {},
): Promise<TRes> {
  const headers: Record<string, string> = {
    accept: "application/json",
  };
  if (body !== null) headers["content-type"] = "application/json";
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;
  const r = await fetch(path, {
    method: "POST",
    signal: opts.signal,
    headers,
    body: body === null ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw await _errorFromResponse(r, "POST", path);
  return (await r.json()) as TRes;
}

async function delJson<TRes>(
  path: string,
  opts: { signal?: AbortSignal; idempotencyKey?: string } = {},
): Promise<TRes> {
  const headers: Record<string, string> = { accept: "application/json" };
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;
  const r = await fetch(path, {
    method: "DELETE",
    signal: opts.signal,
    headers,
  });
  if (!r.ok) throw await _errorFromResponse(r, "DELETE", path);
  return (await r.json()) as TRes;
}

async function patchJson<TReq, TRes>(
  path: string,
  body: TReq | null,
  opts: { signal?: AbortSignal; idempotencyKey?: string } = {},
): Promise<TRes> {
  const headers: Record<string, string> = {
    accept: "application/json",
  };
  if (body !== null) headers["content-type"] = "application/json";
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;
  const r = await fetch(path, {
    method: "PATCH",
    signal: opts.signal,
    headers,
    body: body === null ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw await _errorFromResponse(r, "PATCH", path);
  return (await r.json()) as TRes;
}

function query(
  path: string,
  params: Record<string, string | number | undefined>,
): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined) qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `${path}?${s}` : path;
}

/**
 * Idempotency (§16.2): mutation endpoints require the `Idempotency-Key`
 * header. Keys are stable per logical user action (a UUID minted once per
 * page load / action) — replaying the same key with the same body returns
 * the original result, so double-clicks and retries are safe.
 */
export const newIdempotencyKey = (): string =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `ik-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

/** Build the fetch headers for a mutation request (JSON + idempotency key). */
export const mutationHeaders = (key: string): Record<string, string> => ({
  "content-type": "application/json",
  accept: "application/json",
  "Idempotency-Key": key,
});

export interface RoomEventPage {
  room_id: string;
  events: unknown[];
  next_after_seq: number | null;
  has_more: boolean;
}

export interface RoomFrame {
  objective: string;
  scope?: string;
  deliverable?: string;
  constraints?: string;
}

export interface RunBudget {
  max_activations?: number;
  [key: string]: unknown;
}

// --- capability reports (T7.1, §21.5) ---
// The report endpoint returns a dict (no response_model), so the wire shape
// is declared here. `test_results` carries the honest per-test detail, the
// per-mode selection outcome, and the fingerprint (unknowns stay "unknown").
export interface CapabilityTestResult {
  passed: boolean;
  metric: string | null;
  detail?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface CapabilityReport {
  id: string;
  profile_version_id: string;
  selected_mode: string | null;
  usable: boolean;
  suite_version: string;
  server_fingerprint: string;
  runtime_fingerprint: string | null;
  tested_at: string | null;
  created_at: string | null;
  test_results: {
    usable: boolean;
    selected_mode: string | null;
    block_reason?: string | null;
    mode_selection?: Record<string, string>;
    fingerprint?: Record<string, unknown>;
    tests?: Record<string, CapabilityTestResult>;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}

export interface CapabilityTestAccepted {
  accepted: boolean;
  state: string;
  profile_id: string;
  job_ref: string;
  command_id: string;
}

// --- sampling-control verification records (ADR-0079) ---
// Wire shapes (house pattern: the routes return plain dicts). `lane_match` is
// a RELEVANCE flag recomputed by the backend on every read — it is NOT what
// opens the gate. The gate opens a control only when lane_match AND
// verdict === "verified".
export interface ModelControlVerificationIn {
  control: string;
  verdict: "verified" | "not_verified";
  reason: string;
  evidence: Record<string, unknown>;
  lane: string;
  model: string;
  run_utc: string;
}

export interface ModelControlVerification extends ModelControlVerificationIn {
  id: string;
  profile_version_id: string;
  created_at: string;
  lane_match: boolean;
}

// --- forum (T4.3) ---
export interface ForumThread {
  id: string;
  room_id: string;
  run_id: string | null;
  title: string;
  creator: string;
  post_count: number;
  created_at: string;
}

export interface ThreadsPage {
  room_id: string;
  threads: ForumThread[];
}

export interface ForumCitation {
  id: string;
  passage_id: string;
  quote: string;
  verification_mode: string | null;
  verification_version: number | null;
}

export interface ForumPost {
  id: string;
  thread_id: string | null;
  room_id: string;
  run_id: string | null;
  author: string;
  kind: string;
  body: string;
  reply_target: string | null;
  visibility: string;
  citations: ForumCitation[];
  created_at: string;
}

export interface PostsPage {
  thread_id: string;
  room_id: string;
  posts: ForumPost[];
  next_cursor: string | null;
  has_more: boolean;
}

/** One stored passage (spec §13.1 / §16.2) — the exact text the citation
 * points at, its char offsets in the normalized source, provenance, and the
 * verification mode recorded when the citation was attached. */
export interface PassageDetail {
  id: string;
  source_version_id: string;
  ordinal: number;
  text: string;
  char_start: number;
  char_end: number;
  prev_id: string | null;
  next_id: string | null;
  provenance: {
    source_id: string;
    url: string | null;
    title: string | null;
    fetched_at: string | null;
    fetch_status: string | null;
  };
  citations: {
    id: string;
    post_id: string;
    quote: string;
    verification_mode: string | null;
    verification_version: number | null;
    match_offsets: { start: number; end: number } | null;
  }[];
}

// --- claim ledger (T5.6, §16.2 / §17.2) ---
export interface ClaimLedgerItem {
  id: string;
  room_id: string;
  author: string;
  current_version: number;
  withdrawn: boolean;
  status: string | null;
  statement: string | null;
  created_at: string;
}

export interface ClaimLedgerPage {
  room_id: string;
  items: ClaimLedgerItem[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface ClaimVersionOut {
  id: string;
  version: number;
  statement: string;
  scope: string | null;
  confidence: string | null;
  rationale: string | null;
  status: string | null;
  visibility: string | null;
  created_at: string;
}

export interface ClaimEvidenceOut {
  id: string;
  claim_version: number;
  passage_id: string;
  relation: string | null;
  quote: string | null;
  verification: string | null;
  added_by: string | null;
  created_at: string;
}

export interface ClaimObjectionOut {
  id: string;
  target_claim_version_id: string;
  author: string;
  typed_issue: string | null;
  rationale: string | null;
  requested_resolution: string | null;
  disposition: string | null;
  created_at: string;
}

export interface ClaimAssessmentOut {
  id: string;
  target_version: number | null;
  reviewer: string | null;
  verdict: string | null;
  rationale: string | null;
  created_at: string;
}

export interface ClaimDetail {
  id: string;
  room_id: string;
  run_id: string | null;
  author: string;
  current_version: number;
  withdrawn: boolean;
  created_at: string;
  versions: ClaimVersionOut[];
  evidence: ClaimEvidenceOut[];
  objections: ClaimObjectionOut[];
  assessments: ClaimAssessmentOut[];
}

// --- gpu telemetry (T4.x, §16.2 / §17.2 / §19.2) ---
export interface GpuSampleOut {
  timestamp: string | null;
  device_key: string;
  temperature: number | null;
  utilization: number | null;
  used_memory: number | null;
  total_memory: number | null;
  power: number | null;
  power_limit: number | null;
  sm_clock: number | null;
  throttle_reasons: string | null;
  available: boolean;
}

export interface GpuTelemetry {
  available: boolean;
  since: string;
  sample_count: number;
  samples: GpuSampleOut[];
  thermal_hold: boolean;
  scheduling_hold: boolean;
  sample_interval_s: number;
  pause_temp_c: number;
  resume_temp_c: number;
  retention_days: number;
}

// --- activations / activity (T4.4, §16.2 / §17.2) ---
export interface ActivationOut {
  id: string;
  room_id: string;
  run_id: string | null;
  agent_id: string;
  handle: string | null;
  epoch: number;
  phase_generation: number;
  state: string;
  decision_counter: number;
  model_calls: number;
  context_bundles: number;
  error: string | null;
  started_at: string | null;
  ended_at: string | null;
  created_at: string;
}

/** Room discovery list row (GET /api/rooms) — the list surface carries the
 * additive discovery fields (created/last-activity/archived) on top of the
 * base detail fields the row renders. */
export interface RoomRow {
  id: string;
  title: string;
  topic: string | null;
  mode: string;
  status: string;
  control_epoch: number;
  last_seq: number;
  active_run_id: string | null;
  member_count: number;
  created_at: string;
  last_activity_at: string | null;
  archived: boolean;
}

/** §16.2 list envelope (ADR-0074): rooms page + opaque keyset cursor. */
export interface RoomsPage {
  rooms: RoomRow[];
  limit: number;
  next_cursor: string | null;
  has_more: boolean;
}

/** G6 live run-summary (§16.2 / §19.2): resources, failures, GPU, outcome.
 * `final` is false while the run is non-terminal (numbers still accruing). */
export interface RunSummary {
  run_id: string;
  room_id: string;
  final: boolean;
  state: string;
  phase: string;
  stop_reason: string | null;
  started_at: string | null;
  ended_at: string | null;
  budget: Record<string, number>;
  spent: Record<string, number>;
  reserved: Record<string, number>;
  attempts: { total: number; outcomes: Record<string, number> };
  tools: { accepted: number; rejected: number };
  gpu: {
    available: boolean;
    sample_count: number;
    peak_temp_c: number | null;
    thermal_holds: unknown[];
    [k: string]: unknown;
  };
  thermal_hold_active: boolean;
  interrupted_usage: Record<string, unknown>;
}

/** SDX S3 (T3.6) — the interaction graph node (an agent member): declared
 * lineage family (color), protocol role (outline), Louvain community (index,
 * null when the agent is outside any ≥2-member community). */
export interface DynamicsGraphNode {
  id: string;
  handle: string;
  display_name: string;
  family: string;
  role: string;
  community: number | null;
}

/** SDX S3 (T3.6) — a typed, weighted interaction edge (reply / mention /
 * reaction; the projection's edge direction: replyer→parent-author, etc.). */
export interface DynamicsGraphEdge {
  src: string;
  dst: string;
  type: string;
  weight: number;
}

/** SDX S3 (T3.6) — the room's interaction graph (spec §9.1/§13, T3.6). */
export interface DynamicsGraph {
  room_id: string;
  nodes: DynamicsGraphNode[];
  edges: DynamicsGraphEdge[];
  communities: string[][];
}

// --- SDX S4 (T4.1/T4.7): moderation norms + queue (spec §8/§13/§14.4) -----------

/** SDX S4 — an operator-approved immutable room norms version (T4.1). */
export interface SdxNorms {
  norm_id: string;
  version: number;
  body_md: string;
  norm_keys: string[];
  approved_by_operator_at: string | null;
}

/** SDX S4 — the room's norms (spec §13 GET /rooms/{id}/norms): the latest
 * immutable operator-approved version, or `null` when none is approved yet. */
export interface SdxNormsPage {
  room_id: string;
  norms: SdxNorms | null;
}

/** SDX S4 — the result of approving a new norms version (spec §13 POST). */
export interface SdxNormsApproved {
  accepted: boolean;
  norm_id: string;
  version: number;
  norm_keys: string[];
}

/** SDX S4 — a moderation signal (similarity evidence / flag / observation). */
export interface SdxSignal {
  signal_id: string;
  target: { kind: string; id: string };
  source_kind: string;
  source_ref: string;
  norm_key: string;
  severity: string;
  details: Record<string, unknown>;
  created_at: string;
}

/** SDX S4 — an applied-action log entry for a case. */
export interface SdxCaseAction {
  action_id: string;
  action: string;
  actor_kind: string;
  actor_ref: string;
  params: Record<string, unknown>;
  created_at: string;
}

/** SDX S4 — the content-state projection for a case's target. */
export interface SdxContentState {
  labels: Record<string, unknown>[];
  collapsed: boolean;
  quarantined: boolean;
  tombstoned_for_agents: boolean;
}

/** SDX S4 — a moderation case (spec §14.4: the full queue row — case table +
 * case detail in one payload; the target preview carries the FULL content
 * even when tombstoned). */
export interface SdxModerationCase {
  case_id: string;
  room_id: string;
  target: { kind: string; id: string };
  status: string;
  opened_by_rule: string;
  norm_key: string | null;
  reviewer_agent_id: string | null;
  same_family_review: boolean;
  finding: Record<string, unknown> | null;
  sanction_level: string | null;
  appeal_id: string | null;
  target_preview: {
    kind: string;
    id: string;
    author: string | null;
    body: string | null;
  };
  signals: SdxSignal[];
  flagger_families: string[];
  content_state: SdxContentState | null;
  norms_version: number | null;
  norm_keys: string[];
  actions: SdxCaseAction[];
  appeal: {
    appeal_id: string;
    agent_id: string;
    rationale: string;
    status: string;
    decided_by: string | null;
    decided_at: string | null;
  } | null;
  created_at: string;
}

/** SDX S4 — the room's moderation queue (spec §13 GET .../moderation/cases). */
export interface SdxCasesPage {
  room_id: string;
  cases: SdxModerationCase[];
  count: number;
}

/** SDX S5 (T5.1): one agent's latest standing snapshot (spec §14.5).
 * Axes are counts + bounded rates + sample sizes — NO composite score, no
 * composite sort (the server orders rows by agent id). */
export interface SdxStandingAxisCell {
  count: number;
  total: number;
  rate: number | null;
  value: number | null;
}

export interface SdxStandingAgent {
  agent_id: string;
  agent_name: string;
  formula_version: string;
  window_start: string;
  window_end: string;
  axes: Record<string, SdxStandingAxisCell | null>;
  sample_sizes: Record<string, number>;
}

export interface SdxStandingPage {
  room_id: string;
  count: number;
  agents: SdxStandingAgent[];
}

/** SDX S5 (T5.4): the §9.3 intervention A/B evaluation report (Markdown). */
export interface SdxEvalReport {
  room_id: string;
  markdown: string;
}

// --- SDX S1 (T1.5/T1.6): roles + rotation policies (spec §11.2, §13, §14.5) ----

/** A single room role assignment (spec §13 roster row; append-only, never deleted). */
export interface SdxRoleAssignment {
  id: string;
  agent_id: string;
  role_key: string;
  role_version: number;
  starts_at: string;
  ends_at: string | null;
  assigned_by_kind: string;
  assigned_by_ref: string;
  ended_reason: string | null;
  /** "active" | "pending" — server splits on starts_at vs now. */
  state: "active" | "pending";
}

/** GET /rooms/{id}/roles — active + pending assignments. */
export interface SdxRoleRoster {
  room_id: string;
  active: SdxRoleAssignment[];
  pending: SdxRoleAssignment[];
}

/** An approved role-rotation-policy version (newest per role first in the list). */
export interface SdxRotationPolicy {
  id: string;
  room_id: string;
  role_key: string;
  version: number;
  /** selector / seed / tiebreak (validated server-side). */
  rule: Record<string, unknown>;
  approved_by_operator_at: string;
  created_at: string;
}

/** GET /rooms/{id}/role-rotation-policies. */
export interface SdxRotationPolicyPage {
  room_id: string;
  policies: SdxRotationPolicy[];
}

// --- SDX S2 (T2.x): stances + sealed ballots (spec §13, §6.3) -------------------

/** A stance revision (revision history of a single stance). Wire shape per
 * `StanceService._revision_rows` — change basis, not a rationale string. */
export interface SdxStanceRevision {
  revision_id: string;
  position: string;
  confidence: number;
  change_basis: string | null;
  justification_check: Record<string, unknown>;
  unjustified_shift: boolean;
  created_at: string;
}

/** One stance toward a target (operator console sees the full sealed payload). */
export interface SdxStance {
  stance_id: string;
  agent_id: string;
  target: { kind: string; id: string };
  role_context: string | null;
  position: string;
  confidence: number;
  rationale: string | null;
  evidence_refs: string[];
  /** "public" | "sealed". */
  visibility: string;
  created_at: string;
  ballot_id: string | null;
  revisions: SdxStanceRevision[];
}

/** GET /targets/{kind}/{id}/stances. */
export interface SdxStancesPage {
  target: { kind: string; id: string };
  stances: SdxStance[];
}

/** GET /rooms/{id}/ballots/{ballot_id}/seal-status — the sealed-ballot reveal window. */
export interface SdxSealStatus {
  ballot_id: string;
  sealed_opens_at: string | null;
  sealed_closes_at: string | null;
  revealed_at: string | null;
  sealed_stance_count: number;
}

// --- SDX S3 (T3.x): dynamics alerts + intervention policy (spec §13, T3.4) ------

/** A dynamics alert (open/acknowledged/resolved/expired). */
export interface SdxDynamicsAlert {
  id: string;
  alert_type: string;
  scope_kind: string;
  scope_id: string;
  status: "open" | "acknowledged" | "resolved" | "expired";
  recommendation: string | null;
  metric_snapshot_ids: string[];
  opened_at: string;
  closed_at: string | null;
}

/** GET /rooms/{id}/dynamics/alerts. */
export interface SdxAlertsPage {
  room_id: string;
  items: SdxDynamicsAlert[];
}

/** One intervention-policy version (append-only; highest version = current). */
export interface SdxInterventionPolicy {
  version: number;
  rules: Record<string, unknown>;
  evaluation_mode: string;
  seed: string;
  approved_by_operator_at: string | null;
  created_at: string;
}

/** GET /rooms/{id}/intervention-policy. */
export interface SdxInterventionPolicyPage {
  room_id: string;
  current_version: number | null;
  policies: SdxInterventionPolicy[];
}

// --- ADR-SDX-002: declared model lineage (NOT verified) -------------------------

/** A declared model-lineage row for a profile version (DECLARED, not verified). */
export interface ModelLineageOut {
  profile_id: string;
  profile_name: string;
  profile_version_id: string;
  profile_version: number;
  family: string;
  weights_id: string;
  quant: string;
  runtime: string;
  system_prompt_hash: string | null;
  sampling_class: string;
  fingerprint: string;
  declared: boolean;
}

/** GET /model-lineages?limit=N. `count` = rows on this page; `total` = the
 * unbounded row count (the dev DB holds thousands; the console shows the
 * newest tail only). */
export interface ModelLineagesPage {
  items: ModelLineageOut[];
  count: number;
  total: number;
}

export interface ActivationsPage {
  activations: ActivationOut[];
  limit: number;
  next_cursor: string | null;
  has_more: boolean;
}

/** Per-activation display meta (handle + state) for grouping/filtering. */
export interface ActivationMeta {
  handle: string | null;
  state: string | null;
}

export interface InspectorContextBundle {
  id: string;
  decision_number: number;
  repair_number: number;
  messages: unknown;
  request_settings: unknown;
  manifest: unknown;
  content_hash: string | null;
  renderer_version: string | null;
  token_count: number | null;
  token_estimate: number | null;
  created_at: string;
}

export interface InspectorModelCall {
  id: string;
  logical_key: string;
  attempt: number;
  request_id: string;
  context_bundle_id: string | null;
  outcome: string;
  usage: unknown;
  finish_reason: string | null;
  effective_settings: unknown;
  raw_response: string | null;
  started_at: string | null;
  ended_at: string | null;
}

export interface InspectorToolCall {
  id: string;
  logical_key: string;
  attempt: number;
  decision_number: number;
  tool_name: string;
  args: unknown;
  authorization: unknown;
  denial_reason: string | null;
  result: unknown;
  refs: unknown;
  outcome: string;
}

export interface InspectorActionOutcome {
  id: string;
  decision_number: number;
  action_key: string;
  input_hash: string | null;
  state: string;
  machine_reason: string | null;
  result_ref: string | null;
}

export interface InspectorEvent {
  id: string;
  room_seq: number;
  event_type: string;
  actor_type: string | null;
  actor_id: string | null;
  payload: unknown;
  created_at: string;
}

export interface ActivationDetail {
  activation: ActivationOut;
  run: {
    id: string;
    state: string;
    phase: string | null;
    phase_generation: number | null;
    round: number | null;
  } | null;
  context_bundles: InspectorContextBundle[];
  model_calls: InspectorModelCall[];
  tool_calls: InspectorToolCall[];
  action_outcomes: InspectorActionOutcome[];
  events: InspectorEvent[];
}

// --- SOC-10 social (forum / proposals / ballots / research) wire shapes ---------
// The social routes return untyped (`dict`) payloads, so the wire shapes live
// here (house pattern: capability reports, claim ledger, gpu telemetry). A
// backend contract change surfaces as a type error at build time.

// 10a: forum reads
export interface ForumRoomSummary {
  room_id: string;
  mode: string;
  status: string;
  base_status: string;
  archived: boolean;
  archived_at: string | null;
  renewal_hold_reason: string | null;
  active_session_run_id: string | null;
  last_session_run_id: string | null;
  thread_count: number;
}

export interface ForumRenewal {
  room_id: string;
  can_renew: boolean;
  renewal_hold_reason: string | null;
  auto_renew: boolean;
}

export interface ScopeReportEntry {
  scope: string;
  scope_id: string;
  key: string;
  window: [string | null, string | null];
  report: Record<
    string,
    { spent: number; reserved: number; uncertain: number }
  >;
}

export interface ForumScopeReport {
  room_id: string;
  active_session_run_id: string | null;
  scopes: ScopeReportEntry[];
}

// 10b: proposals + ballots
export interface ProposalListItem {
  proposal_id: string;
  author_id: string;
  current_version: number;
  state: string;
  active_ballot_id: string | null;
  last_completed_ballot_id: string | null;
  created_at: string;
}

export interface ProposalDetail {
  proposal_id: string;
  room_id: string;
  author_id: string;
  origin_thread_id: string | null;
  current_version: number;
  /** SDX S2: the stance target_id (target_kind="proposal_version"). */
  current_version_id: string;
  state: string;
  active_ballot_id: string | null;
  last_completed_ballot_id: string | null;
  content: Record<string, unknown>;
  content_sha256: string;
  execution_state: string;
}

export interface BallotTally {
  ballot_id: string;
  proposal_id: string;
  proposal_version: number;
  state: string;
  closes_at: string;
  approve: number;
  reject: number;
  abstain: number;
  electorate_size: number;
  /** Active per-voter rows (agent/choice/revision) — the CAS source for withdraw. */
  votes: { agent_id: string; choice: string; revision: number }[];
}

// 10c/10d: research lifecycle
export interface ResearchAuthorizationOut {
  id: string;
  room_id: string;
  proposal_id: string;
  proposal_version: number;
  state: string;
  payload_sha256: string;
  launch_payload: Record<string, unknown> | null;
  consumed_launch_id: string | null;
  expires_at: string | null;
}

export interface ResearchLaunchOut {
  id: string;
  authorization_id: string;
  origin_room_id: string;
  child_room_id: string | null;
  child_run_id: string | null;
  status: string;
  payload_sha256: string;
  errors: Record<string, unknown>;
}

export interface ResearchPublicationOut {
  id: string;
  launch_id: string;
  artifact_id: string;
  manifest: Record<string, unknown>;
  manifest_sha256: string;
  origin_post_id: string | null;
  state: string;
}

// Mutation result shapes (`asdict` of the service result dataclasses)
export interface ChallengeCreated {
  challenge_id: string;
  payload_sha256: string;
  expires_at: string;
  replayed: boolean;
}

export interface AuthorizationOut {
  authorization_id: string;
  state: string;
  payload_sha256: string;
  replayed: boolean;
}

export interface ResearchLaunched {
  launch_id: string;
  authorization_id: string;
  child_room_id: string;
  child_run_id: string;
  replayed: boolean;
}

export interface PublicationApproved {
  publication_id: string;
  launch_id: string;
  manifest_sha256: string;
  replayed: boolean;
}

export interface ResearchPublished {
  publication_id: string;
  post_id: string;
  replayed: boolean;
}

// Request body shapes (mirror the `*In` Pydantic schemas)
export interface ProposalContent {
  title: string;
  question: string;
  motivation: string;
  expected_value: string;
  scope: string;
  suggested_method: string;
  requested_outcome: string;
  requested_mode: "research" | "debate";
  known_objections?: string[];
  evidence_refs?: string[];
  suggested_agent_handles?: string[];
}

export interface ProposalCreateIn {
  agent_id: string;
  content: ProposalContent;
  origin_thread_id?: string | null;
}

export interface ProposalReviseIn {
  agent_id: string;
  rationale: string;
  expected_version: number;
  title: string;
  question: string;
  motivation: string;
  expected_value: string;
  scope: string;
  suggested_method: string;
  requested_outcome: string;
  requested_mode: "research" | "debate";
  known_objections?: string[];
  evidence_refs?: string[];
  suggested_agent_handles?: string[];
}

export interface ProposalSubmitIn {
  agent_id: string;
}

export interface ProposalWithdrawIn {
  agent_id: string;
  rationale: string;
}

export interface BallotOpenIn {
  duration_seconds?: number | null;
}

export interface BallotVoteIn {
  agent_id: string;
  choice: "approve" | "reject" | "abstain";
  rationale: string;
  expected_vote_revision: number;
}

export interface BallotVoteWithdrawIn {
  rationale: string;
  expected_vote_revision: number;
}

export interface BallotCancelIn {
  rationale: string;
}

export interface LaunchMemberIn {
  agent_handle: string;
  role: string;
}

export interface ChallengeSpecIn {
  members: LaunchMemberIn[];
  child_mode: "research" | "debate";
  brief: string;
  child_title?: string | null;
  budget?: Record<string, unknown> | null;
  grants?: Record<string, unknown> | null;
  publication_policy?: "none" | "approved_only" | "auto";
  ttl_hours?: number | null;
}

export interface ChallengeCreateIn {
  proposal_id: string;
  spec: ChallengeSpecIn;
}

export interface PublicationApproveIn {
  artifact_id: string;
}

export const api = {
  health: (signal?: AbortSignal) => getJson<HealthStatus>("/health", signal),
  version: (signal?: AbortSignal) =>
    getJson<VersionInfo>("/api/version", signal),

  // --- session (§16.2: dev loopback auto-login sets the HttpOnly cookie) ---
  inspectSession: (signal?: AbortSignal) =>
    getJson<{ session: boolean; authenticated: boolean }>(
      "/api/session",
      signal,
    ),
  /**
   * POST /api/session: dev loopback auto-login (no bearer) or explicit
   * operator token (§16.1: bearer API clients + HttpOnly browser session
   * cookies; the token is sent only in this request header and is never
   * stored — the resulting session lives in the HttpOnly cookie).
   * Idempotency-exempt.
   */
  createSession: async (
    opts: { token?: string; signal?: AbortSignal } = {},
  ): Promise<void> => {
    const headers: Record<string, string> = { accept: "application/json" };
    if (opts.token) headers.authorization = `Bearer ${opts.token}`;
    const r = await fetch("/api/session", {
      method: "POST",
      signal: opts.signal,
      headers,
    });
    if (!r.ok)
      throw new ApiError(r.status, null, `POST /api/session -> ${r.status}`);
  },
  /**
   * Boot a browser session once per page load: try the existing cookie; on a
   * 401 (none/expired) mint one via the dev loopback auto-login. Returns true
   * when the app is authenticated.
   */
  async ensureSession(): Promise<boolean> {
    try {
      const s = await api.inspectSession();
      return s.session;
    } catch {
      await api.createSession();
      const s = await api.inspectSession();
      return s.session;
    }
  },

  // --- agents ---
  listAgents: (signal?: AbortSignal) =>
    getJson<Schemas["AgentOut"][]>("/api/agents", signal),
  createAgent: (body: Schemas["AgentCreate"], signal?: AbortSignal) =>
    postJson<Schemas["AgentCreate"], Schemas["AgentOut"]>("/api/agents", body, {
      signal,
      idempotencyKey: newIdempotencyKey(),
    }),
  getAgent: (agentId: string, signal?: AbortSignal) =>
    getJson<Schemas["AgentOut"]>(
      `/api/agents/${encodeURIComponent(agentId)}`,
      signal,
    ),
  patchAgent: (
    agentId: string,
    body: Schemas["AgentPatch"],
    signal?: AbortSignal,
  ) =>
    patchJson<Schemas["AgentPatch"], Schemas["AgentOut"]>(
      `/api/agents/${encodeURIComponent(agentId)}`,
      body,
      {
        signal,
        idempotencyKey: newIdempotencyKey(),
      },
    ),

  // --- model profiles ---
  listProfiles: (signal?: AbortSignal) =>
    getJson<Schemas["ModelProfileOut"][]>("/api/model-profiles", signal),
  createModelProfile: (body: Schemas["ModelProfileCreate"]) =>
    postJson<Schemas["ModelProfileCreate"], Schemas["ModelProfileOut"]>(
      "/api/model-profiles",
      body,
      {
        idempotencyKey: newIdempotencyKey(),
      },
    ),

  // --- capability reports (T7.1, §21.5) ---
  // The routes return untyped (202 receipt / report dict) payloads, so the
  // wire shapes live here.
  runCapabilityTest: (profileId: string, opts: { signal?: AbortSignal } = {}) =>
    postJson<null, CapabilityTestAccepted>(
      `/api/model-profiles/${encodeURIComponent(profileId)}/capability-test`,
      null,
      {
        signal: opts.signal,
        idempotencyKey: newIdempotencyKey(),
      },
    ),
  getCapabilityReport: (reportId: string, signal?: AbortSignal) =>
    getJson<CapabilityReport>(
      `/api/capability-reports/${encodeURIComponent(reportId)}`,
      signal,
    ),

  // --- sampling-control verification records (ADR-0079) ---
  // Wire shapes live here (house pattern): the routes return plain dicts. A
  // record opens the ADR-0078 fail-closed gate only when verdict ===
  // "verified" AND it was measured on the profile version's dispatch lane
  // (lane_match is a RELEVANCE flag, not an effect flag — the backend
  // recomputes it against the version's endpoint + model on every read).
  listVerifications: (profileId: string, signal?: AbortSignal) =>
    getJson<ModelControlVerification[]>(
      `/api/model-profiles/${encodeURIComponent(profileId)}/verifications`,
      signal,
    ),
  recordVerification: (
    profileId: string,
    body: ModelControlVerificationIn,
    opts: { signal?: AbortSignal } = {},
  ) =>
    postJson<ModelControlVerificationIn, ModelControlVerification>(
      `/api/model-profiles/${encodeURIComponent(profileId)}/verify-control`,
      body,
      { signal: opts.signal, idempotencyKey: newIdempotencyKey() },
    ),

  // --- rooms ---
  listRooms: (
    q?: string,
    opts?: {
      includeArchived?: boolean;
      cursor?: string;
      limit?: number;
      signal?: AbortSignal;
    },
  ) => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (opts?.includeArchived) params.set("include_archived", "true");
    if (opts?.cursor) params.set("cursor", opts.cursor);
    if (opts?.limit) params.set("limit", String(opts.limit));
    const qs = params.toString();
    return getJson<RoomsPage>(
      "/api/rooms" + (qs ? `?${qs}` : ""),
      opts?.signal,
    );
  },
  getRoom: (roomId: string, signal?: AbortSignal) =>
    getJson<Schemas["RoomDetail"]>(
      `/api/rooms/${encodeURIComponent(roomId)}`,
      signal,
    ),
  listRoomRuns: (roomId: string, signal?: AbortSignal) =>
    getJson<Schemas["RunListItem"][]>(`/api/rooms/${encodeURIComponent(roomId)}/runs`, signal),
  createRoom: (
    body: Schemas["RoomCreate"],
    opts: { signal?: AbortSignal } = {},
  ) =>
    postJson<Schemas["RoomCreate"], Schemas["RoomDetail"]>("/api/rooms", body, {
      signal: opts.signal,
      idempotencyKey: newIdempotencyKey(),
    }),
  startRun: (
    roomId: string,
    budget: RunBudget = {},
    phaseCaps: Record<string, number> = {},
    signal?: AbortSignal,
    autoPhaseExit: boolean = false,
  ) =>
    postJson<Schemas["RunStart"], Schemas["RunOut"]>(
      `/api/rooms/${encodeURIComponent(roomId)}/runs`,
      {
        budget,
        phase_caps: phaseCaps,
        // T4.6: per-run opt-in for the §14.5 phase-exit driver (off by default —
        // parking runs stay put, preserving the T4.5 pause/step/kill acceptance).
        auto_phase_exit: autoPhaseExit,
      },
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  /** Operator structured framing (§16.2: frame = {objective, scope, deliverable, constraints}). */
  submitFrame: (roomId: string, frame: RoomFrame, signal?: AbortSignal) =>
    postJson<{ frame: RoomFrame }, unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/frame`,
      { frame },
      {
        signal,
        idempotencyKey: newIdempotencyKey(),
      },
    ),
  addMember: (
    roomId: string,
    body: Schemas["RoomMemberIn"],
    signal?: AbortSignal,
  ) =>
    postJson<Schemas["RoomMemberIn"], unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/members`,
      body,
      {
        signal,
        idempotencyKey: newIdempotencyKey(),
      },
    ),
  removeMember: (roomId: string, agentId: string, signal?: AbortSignal) =>
    delJson<unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/members?agent_id=${encodeURIComponent(agentId)}`,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  roomCommand: (
    roomId: string,
    command: string,
    body: unknown = null,
    signal?: AbortSignal,
  ) =>
    postJson<unknown, unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/commands/${encodeURIComponent(command)}`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  /** Bounded REST replay (§16.3) — the resync fetch the stream driver uses. */
  roomEvents: (
    roomId: string,
    opts: { afterSeq?: number; limit?: number; signal?: AbortSignal },
  ) =>
    getJson<RoomEventPage>(
      query(`/api/rooms/${encodeURIComponent(roomId)}/events`, {
        after_seq: opts.afterSeq,
        limit: opts.limit,
      }),
      opts.signal,
    ),

  // --- forum (T4.3, §16.2) ---
  listThreads: (roomId: string, signal?: AbortSignal) =>
    getJson<ThreadsPage>(
      `/api/rooms/${encodeURIComponent(roomId)}/threads`,
      signal,
    ),
  threadPosts: (
    threadId: string,
    opts: { cursor?: string; limit?: number; signal?: AbortSignal },
  ) =>
    getJson<PostsPage>(
      query(`/api/threads/${encodeURIComponent(threadId)}/posts`, {
        cursor: opts.cursor,
        limit: opts.limit,
      }),
      opts.signal,
    ),
  getPassage: (passageId: string, signal?: AbortSignal) =>
    getJson<PassageDetail>(
      `/api/passages/${encodeURIComponent(passageId)}`,
      signal,
    ),

  // --- SOC-10 social: forum reads (10a) ---
  forumSummary: (roomId: string, signal?: AbortSignal) =>
    getJson<ForumRoomSummary>(
      `/api/rooms/${encodeURIComponent(roomId)}/forum`,
      signal,
    ),
  forumRenewal: (roomId: string, signal?: AbortSignal) =>
    getJson<ForumRenewal>(
      `/api/rooms/${encodeURIComponent(roomId)}/forum/renewal`,
      signal,
    ),
  forumScopeReport: (roomId: string, signal?: AbortSignal) =>
    getJson<ForumScopeReport>(
      `/api/rooms/${encodeURIComponent(roomId)}/scope-report`,
      signal,
    ),

  // --- SOC-10 social: proposals + ballots (10b) ---
  listProposals: (
    roomId: string,
    opts: { state?: string; authorId?: string; signal?: AbortSignal } = {},
  ) =>
    getJson<ProposalListItem[]>(
      query(`/api/rooms/${encodeURIComponent(roomId)}/proposals`, {
        state: opts.state,
        author_id: opts.authorId,
      }),
      opts.signal,
    ),
  getProposal: (roomId: string, proposalId: string, signal?: AbortSignal) =>
    getJson<ProposalDetail>(
      `/api/rooms/${encodeURIComponent(roomId)}/proposals/${encodeURIComponent(proposalId)}`,
      signal,
    ),
  createProposal: (
    roomId: string,
    body: ProposalCreateIn,
    signal?: AbortSignal,
  ) =>
    postJson<ProposalCreateIn, ProposalDetail>(
      `/api/rooms/${encodeURIComponent(roomId)}/proposals`,
      body,
      {
        signal,
        idempotencyKey: newIdempotencyKey(),
      },
    ),
  submitProposal: (
    roomId: string,
    proposalId: string,
    body: ProposalSubmitIn,
    signal?: AbortSignal,
  ) =>
    postJson<ProposalSubmitIn, ProposalDetail>(
      `/api/rooms/${encodeURIComponent(roomId)}/proposals/${encodeURIComponent(proposalId)}/submit`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  reviseProposal: (
    roomId: string,
    proposalId: string,
    body: ProposalReviseIn,
    signal?: AbortSignal,
  ) =>
    postJson<ProposalReviseIn, ProposalDetail>(
      `/api/rooms/${encodeURIComponent(roomId)}/proposals/${encodeURIComponent(proposalId)}/revise`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  withdrawProposal: (
    roomId: string,
    proposalId: string,
    body: ProposalWithdrawIn,
    signal?: AbortSignal,
  ) =>
    postJson<ProposalWithdrawIn, ProposalDetail>(
      `/api/rooms/${encodeURIComponent(roomId)}/proposals/${encodeURIComponent(proposalId)}/withdraw`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  openBallot: (
    roomId: string,
    proposalId: string,
    body: BallotOpenIn,
    signal?: AbortSignal,
  ) =>
    postJson<BallotOpenIn, BallotTally>(
      `/api/rooms/${encodeURIComponent(roomId)}/proposals/${encodeURIComponent(proposalId)}/ballots`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  getBallot: (roomId: string, ballotId: string, signal?: AbortSignal) =>
    getJson<BallotTally>(
      `/api/rooms/${encodeURIComponent(roomId)}/ballots/${encodeURIComponent(ballotId)}`,
      signal,
    ),
  castBallot: (
    roomId: string,
    ballotId: string,
    body: BallotVoteIn,
    signal?: AbortSignal,
  ) =>
    postJson<BallotVoteIn, unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/ballots/${encodeURIComponent(ballotId)}/votes`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  withdrawBallotVote: (
    roomId: string,
    ballotId: string,
    agentId: string,
    body: BallotVoteWithdrawIn,
    signal?: AbortSignal,
  ) =>
    postJson<BallotVoteWithdrawIn, unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/ballots/${encodeURIComponent(ballotId)}/votes/${encodeURIComponent(agentId)}/withdraw`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  closeBallot: (roomId: string, ballotId: string, signal?: AbortSignal) =>
    postJson<null, unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/ballots/${encodeURIComponent(ballotId)}/close`,
      null,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  cancelBallot: (
    roomId: string,
    ballotId: string,
    body: BallotCancelIn,
    signal?: AbortSignal,
  ) =>
    postJson<BallotCancelIn, unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/ballots/${encodeURIComponent(ballotId)}/cancel`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),

  // --- SOC-10 social: research lifecycle (10c) + publication (10d) ---
  createResearchChallenge: (
    roomId: string,
    body: ChallengeCreateIn,
    signal?: AbortSignal,
  ) =>
    postJson<ChallengeCreateIn, ChallengeCreated>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/challenges`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  confirmResearchChallenge: (
    roomId: string,
    challengeId: string,
    signal?: AbortSignal,
  ) =>
    postJson<null, AuthorizationOut>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/challenges/${encodeURIComponent(challengeId)}/confirm`,
      null,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  getResearchAuthorization: (
    roomId: string,
    authorizationId: string,
    signal?: AbortSignal,
  ) =>
    getJson<ResearchAuthorizationOut>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/authorizations/${encodeURIComponent(authorizationId)}`,
      signal,
    ),
  revokeResearchAuthorization: (
    roomId: string,
    authorizationId: string,
    signal?: AbortSignal,
  ) =>
    postJson<null, AuthorizationOut>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/authorizations/${encodeURIComponent(authorizationId)}/revoke`,
      null,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  launchResearch: (
    roomId: string,
    authorizationId: string,
    signal?: AbortSignal,
  ) =>
    postJson<null, ResearchLaunched>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/authorizations/${encodeURIComponent(authorizationId)}/launch`,
      null,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  listResearchLaunches: (
    roomId: string,
    opts: { authorizationId?: string; signal?: AbortSignal } = {},
  ) =>
    getJson<ResearchLaunchOut[]>(
      query(`/api/rooms/${encodeURIComponent(roomId)}/research/launches`, {
        authorization_id: opts.authorizationId,
      }),
      opts.signal,
    ),
  getResearchLaunch: (roomId: string, launchId: string, signal?: AbortSignal) =>
    getJson<ResearchLaunchOut>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/launches/${encodeURIComponent(launchId)}`,
      signal,
    ),
  listPublications: (roomId: string, launchId: string, signal?: AbortSignal) =>
    getJson<ResearchPublicationOut[]>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/launches/${encodeURIComponent(launchId)}/publications`,
      signal,
    ),
  approvePublication: (
    roomId: string,
    launchId: string,
    body: PublicationApproveIn,
    signal?: AbortSignal,
  ) =>
    postJson<PublicationApproveIn, PublicationApproved>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/launches/${encodeURIComponent(launchId)}/publications/approve`,
      body,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  publishResearchResult: (
    roomId: string,
    publicationId: string,
    signal?: AbortSignal,
  ) =>
    postJson<null, ResearchPublished>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/publications/${encodeURIComponent(publicationId)}/publish`,
      null,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  getPublication: (
    roomId: string,
    publicationId: string,
    signal?: AbortSignal,
  ) =>
    getJson<ResearchPublicationOut>(
      `/api/rooms/${encodeURIComponent(roomId)}/research/publications/${encodeURIComponent(publicationId)}`,
      signal,
    ),

  // --- claim ledger (T5.6, §16.2 / §17.2) ---
  // The ledger routes return untyped (dict) payloads; the wire shapes live here.
  listClaims: (
    roomId: string,
    opts: { cursor?: string; limit?: number; signal?: AbortSignal } = {},
  ) =>
    getJson<ClaimLedgerPage>(
      query(`/api/rooms/${encodeURIComponent(roomId)}/claims`, {
        cursor: opts.cursor,
        limit: opts.limit,
      }),
      opts.signal,
    ),
  getClaim: (claimId: string, signal?: AbortSignal) =>
    getJson<ClaimDetail>(`/api/claims/${encodeURIComponent(claimId)}`, signal),

  // --- gpu telemetry (T4.x, §16.2 / §17.2 / §19.2) ---
  gpuTelemetry: (opts: { since?: string; signal?: AbortSignal } = {}) =>
    getJson<GpuTelemetry>(
      query(`/api/telemetry/gpu`, { since: opts.since }),
      opts.signal,
    ),

  // --- activations / activity (T4.4, §16.2 / §17.2) ---
  listActivations: (opts: {
    roomId?: string;
    agentId?: string;
    state?: string;
    cursor?: string;
    limit?: number;
    signal?: AbortSignal;
  }) =>
    getJson<ActivationsPage>(
      query("/api/activations", {
        room_id: opts.roomId,
        agent_id: opts.agentId,
        state: opts.state,
        cursor: opts.cursor,
        limit: opts.limit,
      }),
      opts.signal,
    ),
  getActivation: (activationId: string, signal?: AbortSignal) =>
    getJson<ActivationDetail>(
      `/api/activations/${encodeURIComponent(activationId)}`,
      signal,
    ),

  // --- runs + budgets (T4.5, §16.2 / §17.2) ---
  getRun: (runId: string, signal?: AbortSignal) =>
    getJson<Schemas["RunOut"]>(
      `/api/runs/${encodeURIComponent(runId)}`,
      signal,
    ),

  /** G6: live run-summary (§18.1) — acknowledged ledger state for a run,
   * whether it is still active (`final: false`) or closed (`final: true`). */
  getRunSummary: (runId: string, signal?: AbortSignal) =>
    getJson<RunSummary>(
      `/api/runs/${encodeURIComponent(runId)}/summary`,
      signal,
    ),

  // --- SDX S3 (T3.6): social dynamics observability (spec §9.1/§13) -----------
  // The interaction graph: nodes (agents, family + role + community) and
  // typed weighted edges. `dict[str, Any]` on the wire → local shapes below.
  getDynamicsGraph: (roomId: string, signal?: AbortSignal) =>
    getJson<DynamicsGraph>(
      `/api/rooms/${encodeURIComponent(roomId)}/dynamics/graph`,
      signal,
    ),
  getDynamicsSummary: (roomId: string, signal?: AbortSignal) =>
    getJson<Record<string, unknown>>(
      `/api/rooms/${encodeURIComponent(roomId)}/dynamics/summary`,
      signal,
    ),

  // --- SDX S4 (T4.1/T4.7): moderation norms + queue (spec §13/§14.4) -----------
  // Flag-gated on the server (`mode_not_enabled` → 422 when SDX is off): the
  // components render a muted note on that error, like the S3 graph.
  getSdxNorms: (roomId: string, signal?: AbortSignal) =>
    getJson<SdxNormsPage>(
      `/api/rooms/${encodeURIComponent(roomId)}/norms`,
      signal,
    ),
  approveSdxNorms: (
    roomId: string,
    body: { body_md: string; norm_keys?: string[] },
  ) =>
    postJson<{ body_md: string; norm_keys?: string[] }, SdxNormsApproved>(
      `/api/rooms/${encodeURIComponent(roomId)}/norms`,
      body,
      { idempotencyKey: newIdempotencyKey() },
    ),
  getSdxCases: (
    roomId: string,
    status: string | undefined,
    signal?: AbortSignal,
  ) =>
    getJson<SdxCasesPage>(
      `/api/rooms/${encodeURIComponent(roomId)}/moderation/cases` +
        (status ? `?status=${encodeURIComponent(status)}` : ""),
      signal,
    ),
  applySdxCaseAction: (
    caseId: string,
    body: {
      sanction: string;
      reason: string;
      label_text?: string | null;
      norm_key?: string | null;
    },
  ) =>
    postJson<typeof body, Record<string, unknown>>(
      `/api/moderation/cases/${encodeURIComponent(caseId)}/actions`,
      body,
      { idempotencyKey: newIdempotencyKey() },
    ),
  decideSdxAppeal: (
    appealId: string,
    body: { outcome: "upheld" | "reversed" },
  ) =>
    postJson<{ outcome: "upheld" | "reversed" }, Record<string, unknown>>(
      `/api/moderation/appeals/${encodeURIComponent(appealId)}:decide`,
      body,
      { idempotencyKey: newIdempotencyKey() },
    ),

  // --- SDX S5 (T5.1/T5.4): standing + operator ratings + A/B report ---
  getSdxStanding: (roomId: string, signal?: AbortSignal) =>
    getJson<SdxStandingPage>(
      `/api/rooms/${encodeURIComponent(roomId)}/standing`,
      signal,
    ),
  getSdxEvalReport: (
    roomId: string,
    from: string | undefined,
    to: string | undefined,
    signal?: AbortSignal,
  ) =>
    getJson<SdxEvalReport>(
      `/api/rooms/${encodeURIComponent(roomId)}/dynamics/eval-report?from=${encodeURIComponent(
        from ?? "",
      )}&to=${encodeURIComponent(to ?? "")}`,
      signal,
    ),
  rateSdxContent: (body: {
    room_id: string;
    target_kind: "post" | "thread_digest";
    target_id: string;
    rating: "not_useful" | "somewhat" | "useful";
  }) =>
    postJson<typeof body, Record<string, unknown>>("/api/ratings", body, {
      idempotencyKey: newIdempotencyKey(),
    }),

  // --- SDX S1 (T1.5/T1.6): roles + rotation policies --------------------------
  // Operator-facing; mutations are idempotent (server requires the key).
  getSdxRoles: (roomId: string, signal?: AbortSignal) =>
    getJson<SdxRoleRoster>(
      `/api/rooms/${encodeURIComponent(roomId)}/roles`,
      signal,
    ),
  assignSdxRole: (
    roomId: string,
    body: { agent_id: string; role_key: string },
  ) =>
    postJson<typeof body, Record<string, unknown>>(
      `/api/rooms/${encodeURIComponent(roomId)}/roles`,
      body,
      { idempotencyKey: newIdempotencyKey() },
    ),
  endSdxRole: (
    roomId: string,
    assignmentId: string,
    body: { reason: string },
  ) =>
    postJson<typeof body, Record<string, unknown>>(
      `/api/rooms/${encodeURIComponent(roomId)}/roles/${encodeURIComponent(assignmentId)}/end`,
      body,
      { idempotencyKey: newIdempotencyKey() },
    ),
  getSdxRotationPolicies: (roomId: string, signal?: AbortSignal) =>
    getJson<SdxRotationPolicyPage>(
      `/api/rooms/${encodeURIComponent(roomId)}/role-rotation-policies`,
      signal,
    ),
  approveSdxRotationPolicy: (
    roomId: string,
    body: { role_key: string; rule: Record<string, unknown> },
  ) =>
    postJson<typeof body, Record<string, unknown>>(
      `/api/rooms/${encodeURIComponent(roomId)}/role-rotation-policies`,
      body,
      { idempotencyKey: newIdempotencyKey() },
    ),

  // --- SDX S2 (T2.x): stances + sealed ballots ---------------------------------
  getSdxStances: (targetKind: string, targetId: string, signal?: AbortSignal) =>
    getJson<SdxStancesPage>(
      `/api/targets/${encodeURIComponent(targetKind)}/${encodeURIComponent(targetId)}/stances`,
      signal,
    ),
  getSdxSealStatus: (roomId: string, ballotId: string, signal?: AbortSignal) =>
    getJson<SdxSealStatus>(
      `/api/rooms/${encodeURIComponent(roomId)}/ballots/${encodeURIComponent(ballotId)}/seal-status`,
      signal,
    ),

  // --- SDX S3 (T3.x): dynamics alerts + intervention policy --------------------
  getSdxAlerts: (roomId: string, status?: string, signal?: AbortSignal) =>
    getJson<SdxAlertsPage>(
      `/api/rooms/${encodeURIComponent(roomId)}/dynamics/alerts${
        status ? `?status=${encodeURIComponent(status)}` : ""
      }`,
      signal,
    ),
  ackSdxAlert: (
    roomId: string,
    alertId: string,
    action: "acknowledge" | "resolve",
  ) =>
    postJson<{ action: string }, Record<string, unknown>>(
      `/api/rooms/${encodeURIComponent(roomId)}/dynamics/alerts/${encodeURIComponent(alertId)}/ack`,
      { action },
      { idempotencyKey: newIdempotencyKey() },
    ),
  getSdxInterventionPolicy: (roomId: string, signal?: AbortSignal) =>
    getJson<SdxInterventionPolicyPage>(
      `/api/rooms/${encodeURIComponent(roomId)}/intervention-policy`,
      signal,
    ),
  approveSdxInterventionPolicy: (
    roomId: string,
    body: {
      rules: Record<string, unknown>;
      evaluation_mode: string;
      seed?: string;
    },
  ) =>
    postJson<typeof body, Record<string, unknown>>(
      `/api/rooms/${encodeURIComponent(roomId)}/intervention-policy`,
      body,
      { idempotencyKey: newIdempotencyKey() },
    ),

  // --- ADR-SDX-002: declared model lineage -------------------------------------
  getModelLineages: (signal?: AbortSignal, limit = 200) =>
    getJson<ModelLineagesPage>(`/api/model-lineages?limit=${limit}`, signal),

  // --- run synthesis / closure (T4.6, §18.1) ---
  getRunSynthesis: (runId: string, signal?: AbortSignal) =>
    getJson<RunSynthesis>(
      `/api/runs/${encodeURIComponent(runId)}/synthesis`,
      signal,
    ),

  // --- global kill / hold (T4.5, §15.5 / SEC-9) ---
  getGlobalState: (signal?: AbortSignal) =>
    getJson<{
      scheduling_hold: boolean;
      kill_generation: number;
      thermal_hold: boolean;
      /** §16.2 / ADR-0075: live in-flight cancellation view (map room_id → counts). */
      cancellation_progress?: {
        mode: string;
        per_room: Record<string, { in_flight: number; queued: number }>;
      };
    }>("/api/global/state", signal),
  globalKill: (signal?: AbortSignal) =>
    postJson<null, { kill_generation: number; hold: boolean }>(
      "/api/global/kill",
      null,
      {
        signal,
        idempotencyKey: newIdempotencyKey(),
      },
    ),
  globalClearHold: (signal?: AbortSignal) =>
    postJson<null, { scheduling_hold: boolean; kill_generation: number }>(
      "/api/global/clear-hold",
      null,
      {
        signal,
        idempotencyKey: newIdempotencyKey(),
      },
    ),
};
