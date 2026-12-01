/**
 * Home / discussions dashboard (GUI redesign P1).
 *
 * Replaces the raw operator table with plain-language status cards for a
 * non-technical operator: a discussion is something that is "Discussing",
 * "Paused", or "Ready", with a one-line "what's happening" blurb and a
 * relative last-active time. The raw values (status/mode/seq) stay in data
 * attributes and testids so the E2E contract and the expert view (P4) are
 * untouched.
 *
 * Server state: keyset-paginated `useInfiniteQuery` (ADR-0074 / §16.2) —
 * search is server-side `q`, "Load more" fetches the next cursor page.
 */
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useInfiniteQuery } from "@tanstack/react-query";
import { api, type RoomRow } from "../api/client";
import { plainMode, plainStatus, relativeTime, roomBlurb } from "../lib/plain";

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleDateString();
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
      <header className="page-head">
        <div>
          <h1>Discussions</h1>
          <p className="page-desc">
            Every conversation your participants are having — what's running, what's waiting, and what finished.
          </p>
        </div>
        <div className="page-tools">
          <input
            data-testid="rooms-search"
            className="input"
            placeholder="Search discussions…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="search discussions"
          />
          <label className="switch">
            <input
              type="checkbox"
              data-testid="rooms-show-archived"
              checked={showArchived}
              onChange={(e) => setShowArchived(e.target.checked)}
            />
            <span className="switch-track" aria-hidden="true" />
            <span className="switch-label">show archived</span>
          </label>
          <Link to="/rooms/new" className="btn btn-primary" data-testid="new-room">
            New discussion
          </Link>
        </div>
      </header>
      {rooms.isError ? (
        <p role="alert" data-testid="rooms-error">
          Couldn't load your discussions. Check the connection and try again.
        </p>
      ) : !rooms.data ? (
        <div className="dash" data-testid="rooms-list">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="dash-card skeleton" aria-hidden="true" />
          ))}
        </div>
      ) : roomRows.length === 0 ? (
        <div className="empty" data-testid="rooms-empty">
          {q ? `No discussions match “${q}”.` : "No discussions yet."}
          {!q && (
            <>
              <br />
              <Link to="/rooms/new" className="btn btn-primary" style={{ marginTop: 8 }}>
                Start your first discussion
              </Link>
            </>
          )}
        </div>
      ) : (
        <>
          <div className="dash" data-testid="rooms-list">
            {roomRows.map((r: RoomRow) => {
              const activity = relativeTime(r.last_activity_at ?? r.created_at);
              return (
                <article key={r.id} className="dash-card" data-archived={r.archived || undefined}>
                  <Link to={`/rooms/${r.id}`} data-testid={`room-${r.id}`}>
                    <h3 className="dash-title">{r.title}</h3>
                  </Link>
                  {r.topic ? <p className="muted dash-topic">{r.topic}</p> : null}
                  <div className="row chips">
                    <span className="chip chip-mode" data-testid={`room-mode-${r.id}`}>
                      {plainMode(r.mode)}
                    </span>
                    <span
                      className={`chip chip-${r.status}`}
                      data-testid={`room-status-${r.id}`}
                      title={r.status}
                    >
                      {plainStatus(r.status)}
                    </span>
                  </div>
                  <p className="dash-blurb" data-testid={`room-blurb-${r.id}`}>
                    {roomBlurb(r.status, activity, r.archived)}
                  </p>
                  <p className="muted dash-meta">
                    started {fmtDate(r.created_at)}
                    {r.member_count > 0 ? ` · ${r.member_count} participant${r.member_count === 1 ? "" : "s"}` : ""}
                  </p>
                </article>
              );
            })}
          </div>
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
