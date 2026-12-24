/**
 * Activity timeline (spec §17.2 / T4.4) at `/rooms/:id/activity`.
 *
 * Data: the room's authoritative event history (bounded REST replay,
 * `after_seq=0`) + the room's activations (for agent/state meta). The
 * stream hook (`useRoomStream`) keeps the cache live, so the timeline
 * observes committed activity without a reload (§1.4). Grouping/filtering
 * is pure (`lib/activity.ts`); the long list is virtualized so a 5,000-event
 * room keeps far fewer than 200 rows mounted (§17.3).
 *
 * Each event row links to the activation inspector (`/activations/:id`).
 */
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ActivationMeta } from "../api/client";
import { entityError } from "../lib/errors";
import {
  emptyRoomEventCache,
  roomEventsKey,
  upsertRoomEvent,
  type RoomEventCache,
} from "../api/room-cache";
import { useRoomStream } from "../api/useRoomStream";
import {
  agentHandles,
  buildTimeline,
  eventCategories,
  type TimelineEntry,
  type TimelineEvent,
} from "../lib/activity";
import type { RoomEvent } from "../api/events";
import { VirtualList } from "../components/VirtualList";
import { windowRowCount } from "../lib/virtual";
import { computeWindow } from "../lib/virtual";

const ROW = 28; // fixed px row height (headers share it for uniform band math)
const HEIGHT = 480; // scroll container px

export function Activity() {
  const { roomId = "" } = useParams();
  const qc = useQueryClient();

  const room = useQuery({ queryKey: ["room", roomId], queryFn: ({ signal }) => api.getRoom(roomId, signal) });
  const snapshotSeq = room.data?.snapshot_seq ?? 0;
  useRoomStream(roomId, { enabled: room.data !== undefined, initialAfterSeq: snapshotSeq });

  // Activation meta (handle/state) for every activation in this room.
  const acts = useQuery({
    queryKey: ["activations", roomId],
    queryFn: ({ signal }) => api.listActivations({ roomId, limit: 500, signal }),
  });

  const cache = qc.getQueryData<RoomEventCache>(roomEventsKey(roomId));
  const [agent, setAgent] = useState("");
  const [category, setCategory] = useState("");
  const [outcome, setOutcome] = useState("");
  const [groupBy, setGroupBy] = useState(true);

  const [backfill, setBackfill] = useState<{
    status: "loading" | "complete" | "truncated" | "error";
    through: number;
  }>({ status: "loading", through: 0 });
  const [backfillAttempt, setBackfillAttempt] = useState(0);

  // Backfill full history via bounded REST replay (§16.3): page 500 at a time
  // from after_seq=0 until exhausted. The stream (starting at snapshot_seq)
  // coexists: upserts are dedup-by-seq, so overlap never double-inserts.
  // U23: the 50-page cap and transport failures are surfaced as coverage
  // state — a capped/errored backfill never claims a complete timeline.
  useEffect(() => {
    if (!roomId) return;
    const ctrl = new AbortController();
    let cancelled = false;
    setBackfill({ status: "loading", through: 0 });
    (async () => {
      let afterSeq = 0;
      let through = 0;
      for (let i = 0; i < 50; i++) {
        if (cancelled || ctrl.signal.aborted) return;
        const page = await api.roomEvents(roomId, {
          afterSeq,
          limit: 500,
          signal: ctrl.signal,
        });
        if (cancelled || ctrl.signal.aborted) return;
        const old = qc.getQueryData<RoomEventCache>(roomEventsKey(roomId));
        let c = old ?? emptyRoomEventCache(roomId);
        for (const e of page.events as RoomEvent[]) {
          c = upsertRoomEvent(c, e).cache;
          if (e.room_seq > through) through = e.room_seq;
        }
        qc.setQueryData(roomEventsKey(roomId), c);
        if (!page.has_more) {
          setBackfill({ status: "complete", through });
          return;
        }
        afterSeq = page.next_after_seq ?? afterSeq;
      }
      if (!cancelled) setBackfill({ status: "truncated", through });
    })().catch(() => {
      if (ctrl.signal.aborted) return;
      if (!cancelled) setBackfill((b) => ({ ...b, status: "error" }));
    });
    return () => {
      cancelled = true;
      ctrl.abort();
    };
  }, [roomId, qc, backfillAttempt]);

  const events: TimelineEvent[] = useMemo(
    () => (cache ? [...cache.bySeq.values()].sort((a, b) => a.seq - b.seq) : []),
    [cache],
  );
  const meta = useMemo(() => {
    const m = new Map<string, ActivationMeta>();
    for (const a of acts.data?.activations ?? []) {
      m.set(a.id, { handle: a.handle, state: a.state });
    }
    return m;
  }, [acts.data]);

  const handles = useMemo(() => agentHandles(events, meta), [events, meta]);
  const categories = useMemo(() => eventCategories(events), [events]);

  const entries = useMemo(
    () => buildTimeline(events, meta, { agent, category, outcome, groupBy }),
    [events, meta, agent, category, outcome, groupBy],
  );

  if (room.isError) {
    return (
      <main className="card">
        <h1>Activity</h1>
        <p role="alert">{entityError(room.error, "Room")}</p>
      </main>
    );
  }

  return (
    <main className="card">
      <header className="row">
        <h1>Activity</h1>
        <span className="muted">
          {room.data?.title} · {events.length} loaded events
          {backfill.status !== "complete" && ` · history ${backfill.status}`}
        </span>
        <Link to={`/rooms/${encodeURIComponent(roomId)}`} data-testid="back-to-room">
          ← room
        </Link>
      </header>

      {backfill.status !== "loading" && backfill.status !== "complete" && (
        <p role={backfill.status === "error" ? "alert" : "status"} data-testid="backfill-status">
          {backfill.status === "truncated"
            ? `History truncated: showing events through seq ${backfill.through} (50-page cap). Live events continue to arrive; earlier history is not shown.`
            : "History backfill failed — live events still arrive, but earlier history may be missing."}
          <button type="button" data-testid="backfill-retry" onClick={() => setBackfillAttempt((a) => a + 1)}>
            Retry history
          </button>
        </p>
      )}
      {acts.isError && (
        <p role="alert" data-testid="activations-error">
          Activation metadata failed to load — agent names and states may be missing. History itself is unaffected.
        </p>
      )}
      <section aria-label="filters" className="row">
        <label>
          Agent{" "}
          <select data-testid="filter-agent" value={agent} onChange={(e) => setAgent(e.target.value)}>
            <option value="">all</option>
            {handles.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
        </label>
        <label>
          Category{" "}
          <select data-testid="filter-category" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">all</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label>
          Outcome{" "}
          <select data-testid="filter-outcome" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            <option value="">all</option>
            <option value="completed">completed</option>
            <option value="failed">failed</option>
            <option value="running">running</option>
            <option value="queued">queued</option>
          </select>
        </label>
        <label className="row">
          <input
            type="checkbox"
            data-testid="filter-group"
            checked={groupBy}
            onChange={(e) => setGroupBy(e.target.checked)}
          />{" "}
          group by activation
        </label>
        <span className="muted" data-testid="timeline-count">
          {entries.length} rows · {windowRowCount(computeWindow({ total: entries.length, scrollTop: 0, viewportHeight: HEIGHT, rowHeight: ROW }))} mounted
        </span>
      </section>

      <VirtualList
        items={entries}
        rowHeight={ROW}
        height={HEIGHT}
        testId="activity-list"
        keyFor={(e) => e.key}
        renderRow={(e) => <ActivityRow entry={e} />}
      />
    </main>
  );
}

function ActivityRow({ entry }: { entry: TimelineEntry }) {
  if (entry.kind === "header") {
    return (
      <div className="row muted" data-testid="timeline-header">
        <strong>{entry.activationId ? entry.handle ?? "activation" : "room"}</strong>
        {entry.state ? <span>· {entry.state}</span> : null}
        {entry.activationId ? (
          <Link to={`/activations/${encodeURIComponent(entry.activationId)}`}>inspect</Link>
        ) : null}
      </div>
    );
  }
  const e = entry.event!;
  return (
    <div className="row" data-testid="timeline-event" data-seq={e.room_seq}>
      <span className="muted">#{e.room_seq}</span>
      {entry.handle ? <span className="muted">{entry.handle}</span> : null}
      <code>{e.event_type}</code>
      {e.activation_id ? (
        <Link className="muted" to={`/activations/${encodeURIComponent(e.activation_id)}`}>
          →
        </Link>
      ) : null}
    </div>
  );
}
