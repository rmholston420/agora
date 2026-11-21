/**
 * Rooms list (T4.2): server state via TanStack Query; the "New room" button
 * opens the creation wizard.
 */
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { components } from "../api/generated/openapi";

type RoomDetail = components["schemas"]["RoomDetail"];

export function Rooms() {
  const rooms = useQuery({ queryKey: ["rooms"], queryFn: ({ signal }) => api.listRooms(signal) });

  return (
    <main className="card">
      <header className="row">
        <h1>Rooms</h1>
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
      ) : rooms.data.length === 0 ? (
        <p className="muted">No rooms yet.</p>
      ) : (
        <table className="list" data-testid="rooms-list">
          <thead>
            <tr>
              <th>Title</th>
              <th>Mode</th>
              <th>Status</th>
              <th>Seq</th>
            </tr>
          </thead>
          <tbody>
            {rooms.data.map((r: RoomDetail) => (
              <tr key={r.id}>
                <td>
                  <Link to={`/rooms/${r.id}`} data-testid={`room-${r.id}`}>
                    {r.title}
                  </Link>
                </td>
                <td>{r.mode}</td>
                <td data-testid={`room-status-${r.id}`}>{r.status}</td>
                <td>{r.last_seq}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
