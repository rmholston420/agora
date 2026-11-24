/**
 * Event catalog + dispatch tests (T4.1, spec §7.5): named handlers per event
 * type, a catch-all for unknown/future types, and the guarantee that an
 * unknown type is TOLERATED (never throws) — a schema_version bump must not
 * crash the console.
 */
import { describe, expect, it, vi } from "vitest";
import {
  EVENT_TYPES,
  dispatchEvent,
  type EventHandlers,
  type RoomEvent,
} from "./events";

function evt(event_type: string): RoomEvent {
  return { id: `evt-${event_type}`, room_seq: 1, event_type, payload: {} };
}

describe("EVENT_TYPES catalog", () => {
  it("every catalog value is unique (no duplicate wire strings)", () => {
    const values = Object.values(EVENT_TYPES);
    expect(new Set(values).size).toBe(values.length);
  });

  it("covers the §7.5 core families", () => {
    expect(EVENT_TYPES.ROOM_CREATED).toBe("room.created");
    expect(EVENT_TYPES.RUN_AWAITING_OPERATOR).toBe("run.awaiting_operator");
    expect(EVENT_TYPES.MODEL_OUTPUT_INVALID).toBe("model.output_invalid");
    expect(EVENT_TYPES.ACTION_REJECTED).toBe("action.rejected");
    expect(EVENT_TYPES.TOOL_DENIED).toBe("tool.denied");
  });
});

describe("dispatchEvent", () => {
  it("routes a known type to its named handler only", () => {
    const onCreated = vi.fn();
    const onPost = vi.fn();
    const handlers: EventHandlers = { [EVENT_TYPES.ROOM_CREATED]: onCreated, [EVENT_TYPES.POST_CREATED]: onPost };
    const handled = dispatchEvent(handlers, evt("room.created"));
    expect(handled).toBe(true);
    expect(onCreated).toHaveBeenCalledTimes(1);
    expect(onPost).not.toHaveBeenCalled();
  });

  it("falls back to the default handler for an unknown/future type (tolerated, not thrown)", () => {
    const onDefault = vi.fn();
    const handlers: EventHandlers = { default: onDefault };
    // A brand-new type not in the catalog: must not throw.
    const handled = dispatchEvent(handlers, evt("some.future.type"));
    expect(handled).toBe(true);
    expect(onDefault).toHaveBeenCalledTimes(1);
  });

  it("prefers the named handler over the default when both exist", () => {
    const onPost = vi.fn();
    const onDefault = vi.fn();
    const handlers: EventHandlers = { [EVENT_TYPES.POST_CREATED]: onPost, default: onDefault };
    dispatchEvent(handlers, evt("post.created"));
    expect(onPost).toHaveBeenCalledTimes(1);
    expect(onDefault).not.toHaveBeenCalled();
  });

  it("returns false (no-op) when neither a named nor a default handler exists", () => {
    const handlers: EventHandlers = {};
    expect(dispatchEvent(handlers, evt("orphan.type"))).toBe(false);
  });

  it("does not throw on an unknown type even with an empty handler map", () => {
    expect(() => dispatchEvent({}, evt("never.seen"))).not.toThrow();
  });
});
