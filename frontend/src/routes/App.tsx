/**
 * App shell (T4.2): session bootstrap + nav. Server state lives in TanStack
 * Query (AGENTS.md); this only wires the router, the session, and the global
 * nav.
 *
 * §16.1: the operator token is a bearer credential. Dev loopback auto-login
 * mints the HttpOnly cookie with no token; prod requires it once — entered
 * here, sent only in the POST /api/session header, and never stored
 * (the session lives in the HttpOnly cookie).
 */
import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { GlobalControls } from "../components/GlobalControls";
import { GpuStrip } from "../components/GpuStrip";
import { ToastHost } from "../components/ToastHost";
import { useUiStore } from "../stores/ui";

export function AppLayout() {
  const [authed, setAuthed] = useState<boolean | null>(null); // null = booting
  const expertMode = useUiStore((s) => s.expertMode);
  const toggleExpertMode = useUiStore((s) => s.toggleExpertMode);

  useEffect(() => {
    let alive = true;
    api.ensureSession().then((ok) => alive && setAuthed(ok)).catch(() => alive && setAuthed(false));
    return () => {
      alive = false;
    };
  }, []);

  const version = useQuery({
    queryKey: ["app-version"],
    queryFn: ({ signal }) => api.version(signal),
    staleTime: Infinity, // the server build is fixed for the process lifetime
  });

  return (
    <div>
      <nav className="nav" aria-label="main">
        <span className="nav-brand">Agora</span>
        <NavLink to="/" end data-testid="nav-rooms">
          Discussions
        </NavLink>
        <NavLink to="/agents" data-testid="nav-agents">
          Participants
        </NavLink>
        <NavLink to="/models" data-testid="nav-models">
          Models
        </NavLink>
        <NavLink to="/settings/system" data-testid="nav-settings">
          Settings
        </NavLink>
        <button
          type="button"
          className={`btn btn-sm expert-toggle${expertMode ? " expert-on" : ""}`}
          data-testid="expert-toggle"
          aria-pressed={expertMode}
          title="Show technical detail (budgets, events, internals)"
          onClick={toggleExpertMode}
        >
          {expertMode ? "Expert: on" : "Expert: off"}
        </button>
        {version.data && (
          <span className="muted nav-version" data-testid="app-version" title="server build">
            {version.data.name} {version.data.version}
          </span>
        )}
        {authed && <GpuStrip />}
        {authed && <GlobalControls />}
      </nav>
      {authed === null ? (
        <p className="card muted" data-testid="booting">
          connecting…
        </p>
      ) : !authed ? (
        <SignInCard onSignedIn={() => setAuthed(true)} />
      ) : (
        <Outlet />
      )}
      <ToastHost />
    </div>
  );
}

function SignInCard({ onSignedIn }: { onSignedIn: () => void }) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.createSession({ token: token.trim() });
      const s = await api.inspectSession();
      if (s.session) {
        onSignedIn();
        return;
      }
      setError("Token rejected — check the operator token and try again.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card" onSubmit={(e) => void submit(e)} data-testid="sign-in">
      <h1>Operator sign-in</h1>
      <p className="muted">
        Enter the operator token (scripts/app-token.sh). Dev loopback auto-login is disabled in this
        deployment. The token is sent once to establish the browser session and is not stored.
      </p>
      <label>
        Operator token
        <input
          type="password"
          data-testid="sign-in-token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          autoComplete="off"
          autoFocus
          spellCheck={false}
        />
      </label>
      <button type="submit" data-testid="sign-in-submit" disabled={busy || !token.trim()}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
      {error !== null && (
        <span role="alert" data-testid="sign-in-error">
          {error}
        </span>
      )}
    </form>
  );
}
