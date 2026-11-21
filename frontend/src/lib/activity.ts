/**
 * Activity timeline model (spec §17.2): filter agent/category/outcome and
 * group by activation. Pure — no React, no fetch: the Activity view feeds
 * replayed room events + an activation meta map, and the acceptance test
 * drives this with 5,000 synthetic events (never described as benchmark data).
 */
export interface TimelineEvent {
  id: string;
  room_seq: number;
  event_type: string;
  actor_type?: string | null;
  actor_id?: string | null;
  run_id?: string | null;
  activation_id?: string | null;
  payload: unknown;
  created_at?: string | null;
}

export interface ActivationMeta {
  handle: string | null;
  state: string | null;
}

export interface TimelineFilters {
  /** Keep only activations whose agent handle matches ("" = all). */
  agent: string;
  /** Keep only events whose type starts with this prefix ("" = all). */
  category: string;
  /** Keep only activations in this state ("" = all). "" groups pass through. */
  outcome: string;
  /** Group events under per-activation headers (vs. a flat stream). */
  groupBy: boolean;
}

export interface TimelineEntry {
  /** Stable dedup-safe key for the virtual list. */
  key: string;
  kind: "header" | "event";
  activationId: string | null;
  handle: string | null;
  state: string | null;
  event: TimelineEvent | null;
}

/** Distinct event-type prefixes present (for the category filter control). */
export function eventCategories(events: TimelineEvent[]): string[] {
  const set = new Set<string>();
  for (const e of events) {
    const dot = e.event_type.indexOf(".");
    set.add(dot > 0 ? e.event_type.slice(0, dot) : e.event_type);
  }
  return [...set].sort();
}

/** Distinct agent handles present (for the agent filter control). */
export function agentHandles(
  events: TimelineEvent[],
  meta: Map<string, ActivationMeta>,
): string[] {
  const set = new Set<string>();
  for (const e of events) {
    const aid = e.activation_id;
    if (aid && meta.has(aid)) {
      const h = meta.get(aid)?.handle;
      if (h) set.add(h);
    }
  }
  return [...set].sort();
}

/**
 * Build the flat, virtualizable entry list. Room-level events (no activation)
 * form a single "room" group first when grouping. An event that no longer
 * matches the filters is dropped; an activation group that ends up empty is
 * dropped too (no orphan headers).
 */
export function buildTimeline(
  events: TimelineEvent[],
  meta: Map<string, ActivationMeta>,
  filters: TimelineFilters,
): TimelineEntry[] {
  const matches = (e: TimelineEvent): boolean => {
    if (filters.category && !e.event_type.startsWith(filters.category)) return false;
    const aid = e.activation_id;
    if (aid) {
      const m = meta.get(aid);
      if (filters.agent && m?.handle !== filters.agent) return false;
      if (filters.outcome && m?.state !== filters.outcome) return false;
    } else if (filters.agent || filters.outcome) {
      // Room-level events are only shown when no activation filter is set.
      return false;
    }
    return true;
  };

  const sorted = [...events].sort((a, b) => a.room_seq - b.room_seq);
  const filtered = sorted.filter(matches);

  if (!filters.groupBy) {
    return filtered.map((e) => ({
      key: `ev:${e.id}`,
      kind: "event" as const,
      activationId: e.activation_id ?? null,
      handle: e.activation_id ? (meta.get(e.activation_id)?.handle ?? null) : null,
      state: e.activation_id ? (meta.get(e.activation_id)?.state ?? null) : null,
      event: e,
    }));
  }

  // Group by activation in first-appearance order; null → "room" group first.
  const order: (string | null)[] = [];
  const byGroup = new Map<string | null, TimelineEvent[]>();
  for (const e of filtered) {
    const aid = e.activation_id ?? null;
    if (!byGroup.has(aid)) {
      byGroup.set(aid, []);
      order.push(aid);
    }
    byGroup.get(aid)!.push(e);
  }
  // Room-level group (null) is ordered first for scan-ability.
  order.sort((a, b) => (a === null ? -1 : b === null ? 1 : 0));

  const entries: TimelineEntry[] = [];
  for (const aid of order) {
    const group = byGroup.get(aid)!;
    if (group.length === 0) continue;
    const m = aid ? (meta.get(aid) ?? { handle: null, state: null }) : { handle: null, state: null };
    entries.push({
      key: `hdr:${aid ?? "room"}`,
      kind: "header",
      activationId: aid,
      handle: m.handle,
      state: m.state,
      event: null,
    });
    for (const e of group) {
      entries.push({
        key: `ev:${e.id}`,
        kind: "event",
        activationId: aid,
        handle: m.handle,
        state: m.state,
        event: e,
      });
    }
  }
  return entries;
}
