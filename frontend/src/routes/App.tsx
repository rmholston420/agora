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
import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { GlobalControls } from "../components/GlobalControls";
import { GpuStrip } from "../components/GpuStrip";
import { ToastHost } from "../components/ToastHost";
import { useUiStore } from "../stores/ui";

export function AppLayout() {
  // Session/connection state model (U10): a transport/server failure at
  // bootstrap is "unreachable", never a credential rejection — offline boot
  // must show connection recovery, not the sign-in card.
  const [sessionState, setSessionState] = useState<"booting" | "authenticated" | "signed-out" | "unreachable">("booting");
  const [attempt, setAttempt] = useState(0);
  const expertMode = useUiStore((s) => s.expertMode);
  const toggleExpertMode = useUiStore((s) => s.toggleExpertMode);
  const mainRef = useRef<HTMLElement>(null);
  const location = useLocation();

  // U14: move keyboard focus to the main landmark on navigation so screen
  // readers and keyboard users land on new content, not stale chrome.
  useEffect(() => {
    if (sessionState === "authenticated") mainRef.current?.focus({ preventScroll: true });
  }, [location.pathname, sessionState]);

  useEffect(() => {
    let alive = true;
    api
      .ensureSession()
      .then((ok) => alive && setSessionState(ok ? "authenticated" : "signed-out"))
      .catch(() => alive && setSessionState("unreachable"));
    return () => {
      alive = false;
    };
  }, [attempt]);

  const version = useQuery({
    queryKey: ["app-version"],
    queryFn: ({ signal }) => api.version(signal),
    staleTime: Infinity, // the server build is fixed for the process lifetime
  });

  return (
    <div>
      <a href="#main" data-testid="skip-to-content">
        Skip to content
      </a>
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
        {sessionState === "authenticated" && <GpuStrip />}
        {sessionState === "authenticated" && <GlobalControls />}
      </nav>
      {sessionState === "booting" ? (
        <p className="card muted" data-testid="booting">
          connecting…
        </p>
      ) : sessionState === "unreachable" ? (
        <ConnectionCard onRetry={() => setAttempt((n) => n + 1)} />
      ) : sessionState === "signed-out" ? (
        <SignInCard onSignedIn={() => setSessionState("authenticated")} />
      ) : (
        <main id="main" tabIndex={-1} ref={mainRef}>
          <Outlet />
        </main>
      )}
      <ToastHost />
    </div>
  );
}

function ConnectionCard({ onRetry }: { onRetry: () => void }) {
  return (
    <section className="card" data-testid="connection-error" role="alert">
      <h1>Cannot reach the server</h1>
      <p className="muted">
        The connection failed, so this is not a sign-in problem — no token was rejected. Check that
        the server is running and reachable, then retry. Any work already in progress is preserved
        on the server.
      </p>
      <button type="button" data-testid="connection-retry" onClick={onRetry}>
        Retry connection
      </button>
    </section>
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
