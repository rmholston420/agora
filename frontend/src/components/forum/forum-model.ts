/**
 * Forum model (T4.3): pure constants/keys, no JSX — kept out of the component
 * file so react-refresh sees a component-only module.
 */
import { EVENT_TYPES } from "../../api/events";

export const forumThreadsKey = (roomId: string) => ["forum", "threads", roomId] as const;
export const forumPostsKey = (threadId: string) => ["forum", "posts", threadId] as const;

/** Post-producing events that must invalidate the forum projection (§17.3). */
export const FORUM_INVALIDATING_EVENTS: ReadonlySet<string> = new Set([
  EVENT_TYPES.THREAD_CREATED,
  EVENT_TYPES.POST_CREATED,
  EVENT_TYPES.POST_PUBLISHED,
  EVENT_TYPES.OPERATOR_MESSAGE,
]);

/** Kind → display label (spec: "kinds"). */
export const KIND_LABELS: Record<string, string> = {
  finding: "Finding",
  question: "Question",
  objection: "Objection",
  comment: "Comment",
  evidence_request: "Evidence request",
  operator_note: "Operator note",
  synthesis: "Synthesis",
  framing: "Framing",
};
