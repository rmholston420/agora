/**
 * App shell (T4.2): session bootstrap + nav. Server state lives in TanStack
 * Query (AGENTS.md); this only wires the router, the dev loopback session,
 * and the global nav.
 */
import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../api/client";
import { useUiStore } from "../stores/ui";

export function AppLayout() {
  const [authed, setAuthed] = useState<boolean | null>(null); // null = booting
  const killVisible = useUiStore((s) => s.globalKillVisible);

  useEffect(() => {
    let alive = true;
    api.ensureSession().then((ok) => alive && setAuthed(ok)).catch(() => alive && setAuthed(false));
    return () => {
      alive = false;
    };
  }, []);

  return (
    <div>
      <nav className="nav" aria-label="main">
        <span className="nav-brand">Agora</span>
        <NavLink to="/" end data-testid="nav-rooms">
          Rooms
        </NavLink>
        <NavLink to="/agents" data-testid="nav-agents">
          Agents
        </NavLink>
        {killVisible && (
          <span role="status" aria-label="global-kill-banner" className="nav-status">
            global controls: available
          </span>
        )}
      </nav>
      {authed === null ? (
        <p className="card muted" data-testid="booting">
          connecting…
        </p>
      ) : !authed ? (
        <p className="card" role="alert" data-testid="unauthenticated">
          API session unavailable — is the dev stack up? (scripts/dev-up.sh)
        </p>
      ) : (
        <Outlet />
      )}
    </div>
  );
}
