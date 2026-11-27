/**
 * Event catalog + named handlers (T4.1).
 *
 * The §7.5 event types are wire-visible strings — they are listed here as a
 * const enum surface so handlers are *named* (typed dispatch on
 * `event_type`) rather than string-scattered. Every event type the backend
 * emits (backend `core/events.py`) appears in `EVENT_TYPES`; the handler map
 * registers a named callback per type (plus a catch-all) and `dispatchEvent`
 * is the single entry point the stream hook calls.
 */

export const EVENT_TYPES = {
  // Room / run lifecycle
  ROOM_CREATED: "room.created",
  RUN_STARTED: "run.started",
  RUN_PAUSED: "run.paused",
  RUN_RESUMED: "run.resumed",
  RUN_COMPLETED: "run.completed",
  RUN_FAILED: "run.failed",
  RUN_AWAITING_OPERATOR: "run.awaiting_operator",
  RUN_PHASE_CHANGED: "run.phase_changed",
  RUN_STEP_REQUESTED: "run.step_requested",
  RUN_STEP_FINISHED: "run.step_finished",
  RUN_CLOSURE: "run.closure",
  // Phase / protocol
  PHASE_SEEDED: "phase.seeded",
  PHASE_TRANSITIONED: "phase.transitioned",
  // Activations
  ACTIVATION_QUEUED: "activation.queued",
  ACTIVATION_STARTED: "activation.started",
  ACTIVATION_COMPLETED: "activation.completed",
  ACTIVATION_FAILED: "activation.failed",
  ACTIVATION_CANCELLED: "activation.cancelled",
  ACTIVATION_CONTEXT_BUILT: "activation.context_built",
  ACTIVATION_REJECTED_EPOCH: "activation.rejected_epoch",
  // Model attempts
  MODEL_REQUESTED: "model.requested",
  MODEL_RESPONDED: "model.responded",
  MODEL_INTERRUPTED: "model.interrupted",
  MODEL_OUTPUT_INVALID: "model.output_invalid",
  // Claims / objections / assessment
  CLAIM_PROPOSED: "claim.proposed",
  CLAIM_REVISED: "claim.revised",
  CLAIM_WITHDRAWN: "claim.withdrawn",
  CLAIM_STATUS_CHANGED: "claim.status_changed",
  OBJECTION_RAISED: "objection.raised",
  OBJECTION_RESOLVED: "objection.resolved",
  OBJECTION_RESOLUTION_REQUESTED: "objection.resolution_requested",
  ASSESSMENT_RECORDED: "assessment.recorded",
  // Evidence / sources / passages
  EVIDENCE_LINKED: "evidence.linked",
  EVIDENCE_VERIFIED: "evidence.verified",
  SOURCE_FETCHED: "source.fetched",
  SOURCE_ACCESS_GRANTED: "source.access_granted",
  PASSAGES_INDEXED: "passages.indexed",
  // Actions / notes / synthesis
  ACTION_ACCEPTED: "action.accepted",
  ACTION_REJECTED: "action.rejected",
  NOTE_WRITTEN: "note.written",
  SYNTHESIS_COMPLETED: "synthesis.completed",
  SYNTHESIS_PARTIAL_CREATED: "synthesis.partial_created",
  // Threads / posts
  THREAD_CREATED: "thread.created",
  POST_CREATED: "post.created",
  POST_PUBLISHED: "post.published",
  // SOC-10 social: room-local `forum.*` + proposal/ballot/research/subscription
  // families (ADR-0061 §16-17). The backend emits these as room-stream events;
  // they are the live-invalidation signals for the social console (REST stays
  // authoritative, same rule as the forum).
  FORUM_SESSION_STARTED: "forum.session_started",
  FORUM_SESSION_CLOSED: "forum.session_closed",
  FORUM_POLICY_CHANGED: "forum.policy_changed",
  FORUM_CHARTER_CHANGED: "forum.charter_changed",
  FORUM_ARCHIVED: "forum.archived",
  FORUM_UNARCHIVED: "forum.unarchived",
  FORUM_RENEWAL_HELD: "forum.renewal_held",
  FORUM_RENEWAL_RELEASED: "forum.renewal_released",
  SUBSCRIPTION_CHANGED: "subscription.changed",
  REACTION_CHANGED: "reaction.changed",
  PROPOSAL_CREATED: "proposal.created",
  PROPOSAL_REVISED: "proposal.revised",
  PROPOSAL_SUBMITTED: "proposal.submitted",
  PROPOSAL_WITHDRAWN: "proposal.withdrawn",
  BALLOT_OPENED: "ballot.opened",
  BALLOT_VOTE_RECORDED: "ballot.vote_recorded",
  BALLOT_VOTE_WITHDRAWN: "ballot.vote_withdrawn",
  BALLOT_CANCELLED: "ballot.cancelled",
  BALLOT_CLOSED: "ballot.closed",
  RESEARCH_AUTHORIZATION_CREATED: "research.authorization_created",
  RESEARCH_AUTHORIZATION_REVOKED: "research.authorization_revoked",
  RESEARCH_AUTHORIZATION_EXPIRED: "research.authorization_expired",
  RESEARCH_LAUNCHED: "research.launched",
  RESEARCH_LAUNCH_FAILED: "research.launch_failed",
  RESEARCH_PUBLICATION_APPROVED: "research.publication_approved",
  RESEARCH_RESULT_PUBLISHED: "research.result_published",
  // Budget
  BUDGET_RESERVED: "budget.reserved",
  BUDGET_SETTLED: "budget.settled",
  BUDGET_WARNING: "budget.warning",
  BUDGET_EXHAUSTED: "budget.exhausted",
  // Tools
  TOOL_REQUESTED: "tool.requested",
  TOOL_COMPLETED: "tool.completed",
  TOOL_FAILED: "tool.failed",
  TOOL_DENIED: "tool.denied",
  // Operator
  OPERATOR_MESSAGE: "operator.message",
  OPERATOR_EVIDENCE_INJECTED: "operator.evidence_injected",
  OPERATOR_MODEL_CHANGED: "operator.model_changed",
  OPERATOR_AGENT_REASSIGNED: "operator.agent_reassigned",
  // System
  SYSTEM_SCHEDULING_HELD: "system.scheduling_held",
  SYSTEM_SCHEDULING_RELEASED: "system.scheduling_released",
  SYSTEM_THERMAL_HOLD: "system.thermal_hold",
  SYSTEM_THERMAL_RESUMED: "system.thermal_resumed",
  // Config (agent/model-profile CRUD echoes)
  CONFIG_AGENT_CREATED: "config.agent_created",
  CONFIG_AGENT_UPDATED: "config.agent_updated",
  CONFIG_MODEL_PROFILE_CREATED: "config.model_profile_created",
  CONFIG_MODEL_PROFILE_UPDATED: "config.model_profile_updated",
} as const;

export type EventType = (typeof EVENT_TYPES)[keyof typeof EVENT_TYPES];

/** One delivered room event (envelope + typed-ish payload). */
export interface RoomEvent {
  id: string;
  room_seq: number;
  event_type: EventType | (string & {});
  actor_type?: string;
  actor_id?: string;
  run_id?: string | null;
  activation_id?: string | null;
  schema_version?: number;
  causation_id?: string | null;
  correlation_id?: string | null;
  payload: unknown;
  created_at?: string;
}

/** Named handler for a single event type. */
export type EventHandler<E = RoomEvent> = (event: E) => void;

/**
 * Handler map: one named slot per event type plus a `default` catch-all for
 * unknown/future types (spec §7.5: unknown types must be tolerated, not
 * throw — a schema_version bump must not crash the console).
 */
export type EventHandlers = Partial<Record<EventType, EventHandler>> & {
  default?: EventHandler;
};

/**
 * Dispatch one event to its named handler (falling back to `default`, then
 * to no-op). Pure — no React, no cache: the hook owns what each named
 * handler does.
 */
export function dispatchEvent(handlers: EventHandlers, event: RoomEvent): boolean {
  const h = (handlers as Record<string, EventHandler | undefined>)[event.event_type] ?? handlers.default;
  if (!h) return false;
  h(event);
  return true;
}
