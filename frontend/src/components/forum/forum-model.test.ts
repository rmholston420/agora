import { describe, expect, it } from "vitest";
import {
  FORUM_INVALIDATING_EVENTS,
  KIND_LABELS,
  forumPostsKey,
  forumThreadsKey,
} from "./forum-model";
import { EVENT_TYPES } from "../../api/events";

describe("forum model keys", () => {
  it("threads key is room-scoped and distinct per room", () => {
    expect(forumThreadsKey("r1")).toEqual(["forum", "threads", "r1"]);
    expect(forumThreadsKey("r1")).not.toEqual(forumThreadsKey("r2"));
  });

  it("posts key is thread-scoped", () => {
    expect(forumPostsKey("t1")).toEqual(["forum", "posts", "t1"]);
  });

  it("invalidating events cover the post-producing set only", () => {
    for (const e of [
      EVENT_TYPES.THREAD_CREATED,
      EVENT_TYPES.POST_CREATED,
      EVENT_TYPES.POST_PUBLISHED,
      EVENT_TYPES.OPERATOR_MESSAGE,
    ]) {
      expect(FORUM_INVALIDATING_EVENTS.has(e)).toBe(true);
    }
    // claim/objection/synthesis events must NOT invalidate the forum
    const forumEvents: string[] = [
      EVENT_TYPES.THREAD_CREATED,
      EVENT_TYPES.POST_CREATED,
      EVENT_TYPES.POST_PUBLISHED,
      EVENT_TYPES.OPERATOR_MESSAGE,
    ];
    for (const e of Object.values(EVENT_TYPES)) {
      if (!forumEvents.includes(e)) {
        expect(FORUM_INVALIDATING_EVENTS.has(e)).toBe(false);
      }
    }
  });

  it("kind labels cover every post kind exactly once each", () => {
    const keys = Object.keys(KIND_LABELS);
    expect(keys).toEqual(
      expect.arrayContaining([
        "finding",
        "question",
        "objection",
        "comment",
        "evidence_request",
        "operator_note",
        "synthesis",
        "framing",
      ]),
    );
    expect(new Set(keys).size).toBe(keys.length);
  });
});
