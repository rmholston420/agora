/**
 * Room detail (T4.2): consistent snapshot + live stream. The snapshot's
 * `snapshot_seq` seeds the stream cursor (§16.3: fetch snapshot, then stream
 * `after_seq=snapshot_seq`). Room events land in the query cache via
 * `useRoomStream`; T4.3/T4.4 render them as forum/activity.
 */
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "../api/client";
import { useRoomStream } from "../api/useRoomStream";
import { orderedEvents, roomEventsKey, type RoomEventCache } from "../api/room-cache";
import { EVENT_TYPES } from "../api/events";

export function RoomDetail() {
  const { roomId = "" } = useParams();
  const qc = useQueryClient();
  const room = useQuery({ queryKey: ["room", roomId], queryFn: ({ signal }) => api.getRoom(roomId, signal) });

  // Seed the stream at the snapshot's consistent seq (§16.3).
  const snapshotSeq = room.data?.snapshot_seq ?? 0;
  const stream = useRoomStream(roomId, { enabled: room.data !== undefined, initialAfterSeq: snapshotSeq });

  const cache = qc.getQueryData<RoomEventCache>(roomEventsKey(roomId));
  const latest = cache ? orderedEvents(cache).slice(-20) : [];

  if (room.isError) {
    return (
      <main className="card">
        <h1>Room</h1>
        <p role="alert">Room not found.</p>
      </main>
    );
  }

  return (
    <main className="card">
      <header className="row">
        <h1>{room.data?.title ?? "…"}</h1>
        <span className="muted" data-testid="room-mode">
          {room.data?.mode}
        </span>
        <strong data-testid="room-detail-status">{room.data?.status}</strong>
        <span className="muted">run: <span data-testid="room-run-id">{room.data?.active_run_id ?? "none"}</span></span>
      </header>
      {room.data?.topic && <p className="muted">{room.data.topic}</p>}

      <section aria-label="members" className="row">
        <h2>Members</h2>
        <ul data-testid="room-members">
          {(room.data?.members ?? []).map((m) => (
            <li key={m.id} data-testid={`member-${m.protocol_role}`}>
              {m.handle ?? m.agent_id} <span className="muted">· {m.protocol_role}</span>
              {m.initial_stance ? <em> · {m.initial_stance}</em> : null}
            </li>
          ))}
        </ul>
      </section>

      {room.data?.frame && (
        <section aria-label="frame">
          <h2>Frame</h2>
          <pre data-testid="room-frame">{JSON.stringify(room.data.frame, null, 2)}</pre>
          <p className="muted">by {room.data.frame_by}</p>
        </section>
      )}

      <section aria-label="stream">
        <h2>
          Stream <span className="muted" data-testid="stream-status">{stream.status}</span>
          <span className="muted"> · cursor {stream.lastSeq} · resyncs {stream.resyncs}</span>
        </h2>
        <ol className="event-log" data-testid="event-log">
          {latest.length === 0 && <li className="muted">waiting for events…</li>}
          {latest.map((e) => (
            <li key={e.id} data-testid={`event-${e.event_type}`} data-seq={e.room_seq}>
              <span className="muted">#{e.room_seq}</span> {e.event_type}
              {e.event_type === EVENT_TYPES.NOTE_WRITTEN ? ` — ${JSON.stringify(e.payload)}` : ""}
            </li>
          ))}
        </ol>
      </section>
      <p>
        <Link to="/rooms" data-testid="back-to-rooms">
          ← rooms
        </Link>
      </p>
    </main>
  );
}
