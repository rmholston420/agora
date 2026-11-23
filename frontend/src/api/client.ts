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

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, { signal, headers: { accept: "application/json" } });
  if (!r.ok) {
    let code: string | null = null;
    try {
      const body = (await r.json()) as { code?: string };
      code = body.code ?? null;
    } catch {
      code = null;
    }
    throw new ApiError(r.status, code, `GET ${path} -> ${r.status}`);
  }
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
  if (!r.ok) {
    let code: string | null = null;
    let detail: string | null = null;
    try {
      const body = (await r.json()) as { code?: string; detail?: unknown };
      code = body.code ?? null;
      detail = body.detail != null ? JSON.stringify(body.detail) : null;
    } catch {
      detail = null;
    }
    throw new ApiError(r.status, code, `POST ${path} -> ${r.status}${detail ? ` (${detail})` : ""}`);
  }
  return (await r.json()) as TRes;
}

async function delJson<TRes>(path: string, opts: { signal?: AbortSignal; idempotencyKey?: string } = {}): Promise<TRes> {
  const headers: Record<string, string> = { accept: "application/json" };
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;
  const r = await fetch(path, { method: "DELETE", signal: opts.signal, headers });
  if (!r.ok) {
    let code: string | null = null;
    try {
      const body = (await r.json()) as { code?: string };
      code = body.code ?? null;
    } catch {
      code = null;
    }
    throw new ApiError(r.status, code, `DELETE ${path} -> ${r.status}`);
  }
  return (await r.json()) as TRes;
}

function query(path: string, params: Record<string, string | number | undefined>): string {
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

export interface ActivationsPage {
  activations: ActivationOut[];
  limit: number;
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
  run: { id: string; state: string; phase: string | null; phase_generation: number | null; round: number | null } | null;
  context_bundles: InspectorContextBundle[];
  model_calls: InspectorModelCall[];
  tool_calls: InspectorToolCall[];
  action_outcomes: InspectorActionOutcome[];
  events: InspectorEvent[];
}

export const api = {
  health: (signal?: AbortSignal) => getJson<HealthStatus>("/health", signal),
  version: (signal?: AbortSignal) => getJson<VersionInfo>("/api/version", signal),

  // --- session (§16.2: dev loopback auto-login sets the HttpOnly cookie) ---
  inspectSession: (signal?: AbortSignal) => getJson<{ session: boolean; authenticated: boolean }>("/api/session", signal),
  /**
   * POST /api/session: dev loopback auto-login (no bearer) or explicit
   * operator token (§16.1: bearer API clients + HttpOnly browser session
   * cookies; the token is sent only in this request header and is never
   * stored — the resulting session lives in the HttpOnly cookie).
   * Idempotency-exempt.
   */
  createSession: async (opts: { token?: string; signal?: AbortSignal } = {}): Promise<void> => {
    const headers: Record<string, string> = { accept: "application/json" };
    if (opts.token) headers.authorization = `Bearer ${opts.token}`;
    const r = await fetch("/api/session", { method: "POST", signal: opts.signal, headers });
    if (!r.ok) throw new ApiError(r.status, null, `POST /api/session -> ${r.status}`);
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
  listAgents: (signal?: AbortSignal) => getJson<Schemas["AgentOut"][]>("/api/agents", signal),
  createAgent: (body: Schemas["AgentCreate"], signal?: AbortSignal) =>
    postJson<Schemas["AgentCreate"], Schemas["AgentOut"]>("/api/agents", body, {
      signal,
      idempotencyKey: newIdempotencyKey(),
    }),

  // --- model profiles ---
  listProfiles: (signal?: AbortSignal) => getJson<Schemas["ModelProfileOut"][]>("/api/model-profiles", signal),

  // --- capability reports (T7.1, §21.5) ---
  // The routes return untyped (202 receipt / report dict) payloads, so the
  // wire shapes live here.
  runCapabilityTest: (profileId: string, opts: { signal?: AbortSignal } = {}) =>
    postJson<null, CapabilityTestAccepted>(`/api/model-profiles/${encodeURIComponent(profileId)}/capability-test`, null, {
      signal: opts.signal,
      idempotencyKey: newIdempotencyKey(),
    }),
  getCapabilityReport: (reportId: string, signal?: AbortSignal) =>
    getJson<CapabilityReport>(`/api/capability-reports/${encodeURIComponent(reportId)}`, signal),

  // --- rooms ---
  listRooms: (signal?: AbortSignal) => getJson<Schemas["RoomDetail"][]>("/api/rooms", signal),
  getRoom: (roomId: string, signal?: AbortSignal) =>
    getJson<Schemas["RoomDetail"]>(`/api/rooms/${encodeURIComponent(roomId)}`, signal),
  createRoom: (body: Schemas["RoomCreate"], opts: { signal?: AbortSignal } = {}) =>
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
    postJson<Schemas["RunStart"], Schemas["RunOut"]>(`/api/rooms/${encodeURIComponent(roomId)}/runs`, {
      budget,
      phase_caps: phaseCaps,
      // T4.6: per-run opt-in for the §14.5 phase-exit driver (off by default —
      // parking runs stay put, preserving the T4.5 pause/step/kill acceptance).
      auto_phase_exit: autoPhaseExit,
    }, { signal, idempotencyKey: newIdempotencyKey() }),
  /** Operator structured framing (§16.2: frame = {objective, scope, deliverable, constraints}). */
  submitFrame: (roomId: string, frame: RoomFrame, signal?: AbortSignal) =>
    postJson<{ frame: RoomFrame }, unknown>(`/api/rooms/${encodeURIComponent(roomId)}/frame`, { frame }, {
      signal,
      idempotencyKey: newIdempotencyKey(),
    }),
  addMember: (roomId: string, body: Schemas["RoomMemberIn"], signal?: AbortSignal) =>
    postJson<Schemas["RoomMemberIn"], unknown>(`/api/rooms/${encodeURIComponent(roomId)}/members`, body, {
      signal,
      idempotencyKey: newIdempotencyKey(),
    }),
  removeMember: (roomId: string, agentId: string, signal?: AbortSignal) =>
    delJson<unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/members?agent_id=${encodeURIComponent(agentId)}`,
      { signal, idempotencyKey: newIdempotencyKey() },
    ),
  roomCommand: (roomId: string, command: string, body: unknown = null, signal?: AbortSignal) =>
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
    getJson<ThreadsPage>(`/api/rooms/${encodeURIComponent(roomId)}/threads`, signal),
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
    getJson<PassageDetail>(`/api/passages/${encodeURIComponent(passageId)}`, signal),

  // --- claim ledger (T5.6, §16.2 / §17.2) ---
  // The ledger routes return untyped (dict) payloads; the wire shapes live here.
  listClaims: (roomId: string, opts: { cursor?: string; limit?: number; signal?: AbortSignal } = {}) =>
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
  listActivations: (
    opts: { roomId?: string; agentId?: string; state?: string; limit?: number; signal?: AbortSignal },
  ) =>
    getJson<ActivationsPage>(
      query("/api/activations", {
        room_id: opts.roomId,
        agent_id: opts.agentId,
        state: opts.state,
        limit: opts.limit,
      }),
      opts.signal,
    ),
  getActivation: (activationId: string, signal?: AbortSignal) =>
    getJson<ActivationDetail>(`/api/activations/${encodeURIComponent(activationId)}`, signal),

  // --- runs + budgets (T4.5, §16.2 / §17.2) ---
  getRun: (runId: string, signal?: AbortSignal) =>
    getJson<Schemas["RunOut"]>(`/api/runs/${encodeURIComponent(runId)}`, signal),

  // --- run synthesis / closure (T4.6, §18.1) ---
  getRunSynthesis: (runId: string, signal?: AbortSignal) =>
    getJson<RunSynthesis>(`/api/runs/${encodeURIComponent(runId)}/synthesis`, signal),

  // --- global kill / hold (T4.5, §15.5 / SEC-9) ---
  getGlobalState: (signal?: AbortSignal) =>
    getJson<{ scheduling_hold: boolean; kill_generation: number; thermal_hold: boolean }>(
      "/api/global/state",
      signal,
    ),
  globalKill: (signal?: AbortSignal) =>
    postJson<null, { kill_generation: number; hold: boolean }>("/api/global/kill", null, {
      signal,
      idempotencyKey: newIdempotencyKey(),
    }),
  globalClearHold: (signal?: AbortSignal) =>
    postJson<null, { scheduling_hold: boolean; kill_generation: number }>("/api/global/clear-hold", null, {
      signal,
      idempotencyKey: newIdempotencyKey(),
    }),
};
