/**
 * Rooms list (T4.2): server state via TanStack Query; the "New room" button
 * opens the creation wizard.
 *
 * Discovery improvements: a title/topic search box (server-side `q`), and
 * Created / Last activity date columns — the server now carries
 * `created_at` and `last_activity_at` per room and orders by recency, so
 * recently used rooms surface first instead of an id-sorted dump.
 *
 * Pagination (ADR-0074 / §16.2): the server returns a keyset-cursor page
 * (default 50, max 500). The list uses `useInfiniteQuery` and a "Load more"
 * control so rooms beyond the first page are reachable in the UI (a plain
 * `useQuery` silently showed only page one).
 */
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useInfiniteQuery } from "@tanstack/react-query";
import { api, type RoomRow } from "../api/client";

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString();
}

export function Rooms() {
  const [q, setQ] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const rooms = useInfiniteQuery({
    queryKey: ["rooms", q, showArchived],
    queryFn: ({ pageParam, signal }) =>
      api.listRooms(q.trim() || undefined, {
        includeArchived: showArchived,
        cursor: pageParam,
        limit: 50,
        signal,
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => (lastPage.has_more ? lastPage.next_cursor : undefined),
  });

  const roomRows = useMemo(
    () => (rooms.data ? rooms.data.pages.flatMap((p) => p.rooms) : []),
    [rooms.data],
  );
  const hasMore = rooms.data
    ? rooms.data.pages[rooms.data.pages.length - 1]?.has_more
    : false;

  return (
    <main className="card">
      <header className="row">
        <h1>Rooms</h1>
        <input
          data-testid="rooms-search"
          className="input"
          placeholder="search title or topic…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="search rooms"
        />
        <label className="row muted">
          <input
            type="checkbox"
            data-testid="rooms-show-archived"
            checked={showArchived}
            onChange={(e) => setShowArchived(e.target.checked)}
          />{" "}
          show archived
        </label>
        <Link to="/rooms/new" className="btn" data-testid="new-room">
          + New room
        </Link>
      </header>
      {rooms.isError ? (
        <p role="alert" data-testid="rooms-error">
          Failed to load rooms.
        </p>
      ) : !rooms.data ? (
        <p className="muted">loading…</p>
      ) : roomRows.length === 0 ? (
        <p className="muted" data-testid="rooms-empty">
          {q ? `No rooms match “${q}”.` : "No rooms yet."}
        </p>
      ) : (
        <>
          <table className="list" data-testid="rooms-list">
            <thead>
              <tr>
                <th>Title</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Created</th>
                <th>Last activity</th>
                <th>Seq</th>
              </tr>
            </thead>
            <tbody>
              {roomRows.map((r: RoomRow) => {
                const created = r.created_at;
                const lastActivity = r.last_activity_at;
                const archived = r.archived;
                return (
                  <tr key={r.id}>
                    <td>
                      <Link to={`/rooms/${r.id}`} data-testid={`room-${r.id}`}>
                        {r.title}
                      </Link>
                      {r.topic ? <div className="muted room-topic">{r.topic}</div> : null}
                    </td>
                    <td>{r.mode}</td>
                    <td data-testid={`room-status-${r.id}`}>
                      {r.status}
                      {archived ? <span className="muted"> · archived</span> : null}
                    </td>
                    <td data-testid={`room-created-${r.id}`}>{fmtDate(created)}</td>
                    <td data-testid={`room-activity-${r.id}`}>{fmtDate(lastActivity)}</td>
                    <td>{r.last_seq}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {hasMore ? (
            <footer className="row" style={{ marginTop: "0.75rem", justifyContent: "center" }}>
              <button
                className="btn"
                data-testid="rooms-load-more"
                onClick={() => rooms.fetchNextPage()}
                disabled={rooms.isFetchingNextPage}
              >
                {rooms.isFetchingNextPage ? "loading…" : `Load more (showing ${roomRows.length})`}
              </button>
            </footer>
          ) : null}
        </>
      )}
    </main>
  );
}
