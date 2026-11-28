/**
 * Forum console model (SOC-10 10e): pure query keys + constants, no JSX — kept
 * out of the component file so react-refresh sees a component-only module (same
 * convention as `forum-model.ts`).
 */
import { EVENT_TYPES } from "../../api/events";

export const socialRootKey = (roomId: string) => ["social", roomId] as const;
// Every projection key extends the room root prefix, so invalidating
// socialRootKey(roomId) reaches all of them (TanStack prefix match).
export const socialProposalsKey = (roomId: string) => ["social", roomId, "proposals"] as const;
export const socialProposalKey = (roomId: string, proposalId: string) =>
  ["social", roomId, "proposal", proposalId] as const;
export const socialBallotKey = (roomId: string, ballotId: string) =>
  ["social", roomId, "ballot", ballotId] as const;
export const socialLaunchesKey = (roomId: string) => ["social", roomId, "launches"] as const;
export const socialPublicationsKey = (roomId: string, launchId: string) =>
  ["social", roomId, "publications", launchId] as const;
export const socialScopeReportKey = (roomId: string) => ["social", roomId, "scope-report"] as const;
export const socialAuthorizationKey = (roomId: string, authorizationId: string) =>
  ["social", roomId, "authorization", authorizationId] as const;

/** Social event types that invalidate the console's REST projections (§17.3). */
export const SOCIAL_INVALIDATING_EVENTS: ReadonlySet<string> = new Set([
  EVENT_TYPES.FORUM_SESSION_STARTED,
  EVENT_TYPES.FORUM_SESSION_CLOSED,
  EVENT_TYPES.FORUM_POLICY_CHANGED,
  EVENT_TYPES.FORUM_CHARTER_CHANGED,
  EVENT_TYPES.FORUM_ARCHIVED,
  EVENT_TYPES.FORUM_UNARCHIVED,
  EVENT_TYPES.FORUM_RENEWAL_HELD,
  EVENT_TYPES.FORUM_RENEWAL_RELEASED,
  EVENT_TYPES.PROPOSAL_CREATED,
  EVENT_TYPES.PROPOSAL_REVISED,
  EVENT_TYPES.PROPOSAL_SUBMITTED,
  EVENT_TYPES.PROPOSAL_WITHDRAWN,
  EVENT_TYPES.BALLOT_OPENED,
  EVENT_TYPES.BALLOT_VOTE_RECORDED,
  EVENT_TYPES.BALLOT_VOTE_WITHDRAWN,
  EVENT_TYPES.BALLOT_CANCELLED,
  EVENT_TYPES.BALLOT_CLOSED,
  EVENT_TYPES.RESEARCH_AUTHORIZATION_CREATED,
  EVENT_TYPES.RESEARCH_AUTHORIZATION_REVOKED,
  EVENT_TYPES.RESEARCH_AUTHORIZATION_EXPIRED,
  EVENT_TYPES.RESEARCH_LAUNCHED,
  EVENT_TYPES.RESEARCH_LAUNCH_FAILED,
  EVENT_TYPES.RESEARCH_PUBLICATION_APPROVED,
  EVENT_TYPES.RESEARCH_RESULT_PUBLISHED,
]);

/** Proposal lifecycle state → display label. */
export const PROPOSAL_STATE_LABELS: Record<string, string> = {
  draft: "Draft",
  discussion: "Discussion",
  ballot_open: "Ballot open",
  recommended: "Recommended",
  rejected: "Rejected",
  expired: "Expired",
  withdrawn: "Withdrawn",
};

/** The states a proposal can still be revised / submitted / ballot-opened from. */
export const DRAFT_STATES = new Set(["draft"]);
export const DISCUSSION_STATES = new Set(["discussion", "rejected", "expired", "recommended"]);
export const RECOMMENDED_STATES = new Set(["recommended"]);

/** Ballot choice → label. */
export const BALLOT_CHOICE_LABELS: Record<string, string> = {
  approve: "Approve",
  reject: "Reject",
  abstain: "Abstain",
};

/** Research authorization / launch / publication state labels. */
export const AUTHZ_STATE_LABELS: Record<string, string> = {
  pending: "Pending",
  consumed: "Consumed",
  revoked: "Revoked",
  expired: "Expired",
};

export const LAUNCH_STATUS_LABELS: Record<string, string> = {
  launched: "Launched",
  failed: "Failed",
};

export const PUBLICATION_STATE_LABELS: Record<string, string> = {
  pending: "Pending",
  published: "Published",
};

/** Research child composition roles (§14.2 research: 1 inv + 1 aud + 1 syn). */
export const RESEARCH_ROLES = ["investigator", "auditor", "synthesizer"] as const;
